#!/usr/bin/env python3
"""Shared plumbing: one guarded call to the router, plus resource guards.

Every call carries max_tokens AND a socket timeout. Operator lesson 19: the
router sets no --predict default and pi sends no max_tokens, so an ungoverned
content channel once ran 14,871 tokens over 46 minutes. Nothing here is
ungoverned."""
import json, os, subprocess, time, urllib.error, urllib.request

BASE = "http://127.0.0.1:8100"
MIN_AVAIL_GIB = 14.0          # refuse to load another model below this


def mem_avail_gib():
    with open("/proc/meminfo") as fh:
        for line in fh:
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) / 1048576
    return 0.0


def gpu_busy():
    try:
        out = subprocess.run("cat /sys/class/drm/card*/device/gpu_busy_percent",
                             shell=True, capture_output=True, text=True, timeout=5).stdout
        return max(int(x) for x in out.split() if x.strip().isdigit())
    except Exception:
        return -1


def swap_used_gib():
    tot = free = 0
    with open("/proc/meminfo") as fh:
        for line in fh:
            if line.startswith("SwapTotal:"): tot = int(line.split()[1])
            elif line.startswith("SwapFree:"): free = int(line.split()[1])
    return (tot - free) / 1048576


def chat(model, messages, max_tokens=700, timeout=600, temperature=None, stop=None):
    """Returns a dict that ALWAYS has 'ok'. Never raises."""
    body = {"model": model, "messages": messages, "max_tokens": max_tokens,
            "stream": False}
    if temperature is not None: body["temperature"] = temperature
    if stop: body["stop"] = stop
    req = urllib.request.Request(f"{BASE}/v1/chat/completions",
                                 data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        return {"ok": False, "error": f"HTTP {e.code}",
                "body": e.read()[:400].decode(errors="replace"),
                "wall_s": round(time.time() - t0, 2)}
    except Exception as e:
        return {"ok": False, "error": f"{e.__class__.__name__}: {e}",
                "wall_s": round(time.time() - t0, 2)}
    wall = round(time.time() - t0, 2)
    ch = (d.get("choices") or [{}])[0]
    msg = ch.get("message") or {}
    u = d.get("usage") or {}
    tm = d.get("timings") or {}
    return {"ok": True, "wall_s": wall,
            "content": msg.get("content") or "",
            "reasoning": msg.get("reasoning_content") or "",
            "finish": ch.get("finish_reason"),
            "prompt_tokens": u.get("prompt_tokens"),
            "completion_tokens": u.get("completion_tokens"),
            "prompt_ts": tm.get("prompt_per_second"),
            "predict_ts": tm.get("predicted_per_second"),
            "prompt_ms": tm.get("prompt_ms"),
            "predict_ms": tm.get("predicted_ms")}


def warm(model, timeout=1800):
    """Load + discard (operator lesson 4). Returns load seconds, or None."""
    t0 = time.time()
    r = chat(model, [{"role": "user", "content": "Reply with the single word: ok"}],
             max_tokens=8, timeout=timeout)
    return (round(time.time() - t0, 1), r)


def resident_rss_gib():
    try:
        par = subprocess.run(["pgrep", "-f", "models-preset.*models.ini"],
                             capture_output=True, text=True, timeout=5).stdout.split()
        if not par: return 0.0
        kids = subprocess.run(["pgrep", "-P", par[0]], capture_output=True,
                              text=True, timeout=5).stdout.split()
        tot = 0
        for k in kids:
            try:
                with open(f"/proc/{k}/status") as fh:
                    for line in fh:
                        if line.startswith("VmRSS:"): tot += int(line.split()[1])
            except OSError:
                pass
        return round(tot / 1048576, 2)
    except Exception:
        return -1.0


GTT_DESKTOP_BASELINE = 6.0        # compositor, browsers, etc.


def gtt_used_gib():
    import glob
    best = 0.0
    for f in glob.glob("/sys/class/drm/card*/device/mem_info_gtt_used"):
        try:
            with open(f) as fh:
                best = max(best, int(fh.read().strip()) / 1073741824)
        except Exception:
            pass
    return round(best, 2)


def mem_pressure_full_avg60():
    try:
        with open("/proc/pressure/memory") as fh:
            for line in fh:
                if line.startswith("full"):
                    for tok in line.split():
                        if tok.startswith("avg60="):
                            return float(tok.split("=")[1])
    except Exception:
        pass
    return 0.0


def effective_avail_gib():
    """What the NEXT model will actually get.

    The router runs --models-max 1, so loading evicts whatever is resident and
    returns its GTT. Measuring raw MemAvailable while the outgoing model still
    holds 88 GiB of GTT reports the memory the incoming model is about to be
    given as unavailable -- which skipped all nine models in one second on the
    first attempt at round 2."""
    avail = mem_avail_gib()
    try:
        par = subprocess.run(["pgrep", "-f", "models-preset.*models.ini"],
                             capture_output=True, text=True, timeout=5).stdout.split()
        resident = bool(par and subprocess.run(["pgrep", "-P", par[0]],
                                               capture_output=True, text=True,
                                               timeout=5).stdout.split())
    except Exception:
        resident = False
    reclaimable = max(0.0, gtt_used_gib() - GTT_DESKTOP_BASELINE) if resident else 0.0
    return round(avail + reclaimable, 1), round(avail, 1), round(reclaimable, 1)


def llmhw():
    """Snapshot of ~/.local/bin/llmhw: resident model, GPU memory, KV estimate,
    context fill, last prefill/decode, speculation acceptance."""
    try:
        return subprocess.run(["llmhw"], capture_output=True, text=True, timeout=30).stdout
    except Exception as e:
        return f"llmhw failed: {e!r}"
