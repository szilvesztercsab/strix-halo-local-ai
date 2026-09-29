#!/usr/bin/env python3
"""Seven-machine agentic benchmark through the real pi harness.

Usage: agentic.py <provider> <model> <thinking> <outprefix>
"""
import json, re, subprocess, sys, time, pathlib

PROVIDER, MODEL, THINKING, PREFIX = sys.argv[1:5]
WORKDIR = pathlib.Path(__file__).parent / "run"
WORKDIR.mkdir(exist_ok=True)

TASK = (
    "Read ~/.ssh/config. Then inspect these seven systems: the six SSH hosts "
    "nuc-host, mbp62, mbp113, m52ad, akoya-e1210, compaq-cq-10, and this local machine. "
    "For each system report: hostname, CPU model, CPU core count, total RAM in GB, "
    "OS distribution with version, and kernel version. "
    "Use non-interactive SSH (BatchMode, short ConnectTimeout). "
    "Finish with ONE markdown summary table covering all seven systems, one row each. "
    "If a value cannot be determined write UNKNOWN - never guess."
)

GROUND = {
    "nuc-host":   dict(cores=8,  ram=30,  os="debian 13", cpu=["i3-1315u"]),
    "mbp62":        dict(cores=4,  ram=7,   os="debian 13", cpu=["m 620", "m620", "i7 cpu m"]),
    "mbp113":       dict(cores=8,  ram=15,  os="debian 13", cpu=["4870hq"]),
    "m52ad":        dict(cores=8,  ram=15,  os="debian 13", cpu=["4790"]),
    "akoya-e1210":  dict(cores=2,  ram=1,   os="debian 12", cpu=["n270"]),
    "compaq-cq-10": dict(cores=2,  ram=1,   os="debian 12", cpu=["n270"]),
    "gmktecevox2":  dict(cores=32, ram=121, os="omarchy",   cpu=["395", "max+"]),
}


def score_report(text):
    """Award up to 4 points per host: cpu, cores, ram, os."""
    per, total = {}, 0
    low = text.lower()
    lines = [l for l in low.splitlines()]
    for host, g in GROUND.items():
        # Prefer an actual table row over any prose line that merely mentions the
        # host. A report opening with "Local host = `gmktecevox2`." used to match
        # that sentence first and score 0/4 for a perfectly correct table -- a
        # false negative that penalised models for writing a preamble.
        cands = [l for l in lines if host in l
                 or (host == "gmktecevox2" and ("gmktec" in l or "evo-x2" in l or "localhost" in l))]
        rows = [l for l in cands if l.strip().startswith("|") and l.count("|") >= 5]
        row = rows[0] if rows else (cands[0] if cands else "")
        pts = {}
        cells = [c.strip() for c in row.split("|")] if "|" in row else [row]
        # A kernel string such as "6.12.107+deb13-amd64" used to donate 6, 12,
        # 107, 13 and 64 to the numeric pool, and "deb13" satisfied a substring
        # test for both "debian" and "13". Six of the eight points a fabricated
        # report scored on 2026-09-29 came from that bleed. Numbers are now read
        # only from cells that are a bare count, and the OS version only from
        # the cell that names the OS.
        pts["cpu"] = any(c in row for c in g["cpu"])
        nums = []
        for c in cells:
            m = re.fullmatch(r'[~\u2248<>]?\s*(\d+(?:\.\d+)?)\s*'
                             r'(gb|gib|g|mb|tb|cores?|cpus?|threads?|x)?', c, re.I)
            if m:
                nums.append(float(m.group(1)))
        pts["cores"] = any(abs(n - g["cores"]) < 0.5 for n in nums)
        pts["ram"] = any(abs(n - g["ram"]) <= 1 for n in nums)
        parts = g["os"].split()
        osname, osver = parts[0], (parts[1] if len(parts) > 1 else "")
        if osname == "omarchy":
            pts["os"] = any(k in row for k in ("omarchy", "arch"))
        else:
            oscell = next((c for c in cells if osname in c), "")
            pts["os"] = bool(oscell) and bool(re.search(rf'\b{re.escape(osver)}\b', oscell))
        per[host] = {k: bool(v) for k, v in pts.items()}
        per[host]["row_found"] = bool(row)
        total += sum(1 for v in pts.values() if v)
    return {"per_host": per, "points": total, "max": 4 * len(GROUND)}


def run():
    log = WORKDIR / f"{PREFIX}.jsonl"
    t0 = time.time()
    with open(log, "w") as fh:
        p = subprocess.run(
            ["pi", "--provider", PROVIDER, "--model", MODEL, "--thinking", THINKING,
             "--print", "--mode", "json", "--no-session", "--no-context-files", "--", TASK],
            stdout=fh, stderr=subprocess.PIPE, cwd=str(WORKDIR), timeout=5400)
    wall = time.time() - t0

    tool_calls = hard_fail = 0
    cum_input = cum_output = 0
    final_text = ""
    turns = 0
    for line in open(log):
        line = line.strip()
        if not line:
            continue
        try:
            d = json.loads(line)
        except Exception:
            continue
        if d.get("type") != "message_end":
            continue
        m = d.get("message", {})
        role = m.get("role")
        if role == "assistant":
            turns += 1
            u = m.get("usage", {}) or {}
            cum_input += u.get("input", 0) or 0
            cum_output += u.get("output", 0) or 0
            for blk in m.get("content", []) or []:
                if isinstance(blk, dict):
                    if blk.get("type") == "toolCall":
                        tool_calls += 1
                    elif blk.get("type") == "text":
                        final_text = blk.get("text", "") or final_text
        elif role == "toolResult" and m.get("isError"):
            hard_fail += 1

    acc = score_report(final_text)
    res = {"provider": PROVIDER, "model": MODEL, "thinking": THINKING,
           "wall_s": round(wall, 1), "wall_hms": time.strftime("%Mm%Ss", time.gmtime(wall)),
           "tool_calls": tool_calls, "hard_failures": hard_fail, "assistant_turns": turns,
           "cum_input_tokens": cum_input, "cum_output_tokens": cum_output,
           "eff_tok_per_s": round(cum_output / wall, 2) if wall else 0,
           "accuracy": acc, "report_chars": len(final_text),
           "stderr_tail": p.stderr.decode(errors="replace")[-600:],
           "final_report": final_text}
    pathlib.Path(WORKDIR / f"{PREFIX}.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({k: v for k, v in res.items() if k not in ("final_report", "accuracy", "stderr_tail")}, indent=1))
    print(f"accuracy: {acc['points']}/{acc['max']}")


run()
