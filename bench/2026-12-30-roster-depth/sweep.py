#!/usr/bin/env python3
"""Decode/prefill sweep of the live llama.cpp router: first request after load, then shallow, 2k, 28k and 100k context.

Usage: sweep.py [model ...]   (no args: every preset section)
Appends one JSON line per model/depth to results.jsonl; finished cells are skipped on rerun.
A watchdog kills the model process if the system starts swapping or runs low on memory.
"""
import configparser, glob, json, os, random, signal, subprocess, sys, sysconfig, threading, time, urllib.request

URL = "http://127.0.0.1:8100"
PRESET = os.path.expanduser("~/.config/llama-router/models.ini")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "results.jsonl")
# "first" must stay first: it is the very first request after a fresh load (never warmed up).
DEPTHS = {"first": 2000, "shallow": 0, "2k": 2000, "28k": 28000, "100k": 96000}
RUNS, MAX_TOKENS = 4, 256
MIN_AVAIL_GB = float(os.environ.get("MIN_AVAIL_GB", 8))
MAX_SWAP_GROWTH_MB = 64
MAX_TEMP_C = 100


def meminfo():
    d = dict(line.split(":") for line in open("/proc/meminfo"))
    kb = lambda k: int(d[k].split()[0])
    return kb("MemAvailable") / 1048576, (kb("SwapTotal") - kb("SwapFree")) / 1024


def readmax(pattern, scale):
    return max((int(open(p).read()) for p in glob.glob(pattern)), default=0) / scale


gtt = lambda: readmax("/sys/class/drm/card*/device/mem_info_gtt_used", 2**30)
temp = lambda: readmax("/sys/class/drm/card*/device/hwmon/*/temp1_input", 1000)


def children():
    """llama-server model processes spawned by the router."""
    main = subprocess.check_output(["systemctl", "--user", "show", "-p", "MainPID", "--value", "llama-router"], text=True).strip()
    return [int(p) for p in subprocess.run(["pgrep", "-P", main], capture_output=True, text=True).stdout.split()]


class Guard(threading.Thread):
    daemon = True

    def reset(self):
        self.base_swap = meminfo()[1]
        self.tripped, self.min_avail, self.peak_gtt, self.peak_swap, self.peak_temp = None, 999, 0, 0, 0

    def run(self):
        while True:
            avail, swap = meminfo()
            t = temp()
            self.min_avail, self.peak_gtt = min(self.min_avail, avail), max(self.peak_gtt, gtt())
            self.peak_swap, self.peak_temp = max(self.peak_swap, swap - self.base_swap), max(self.peak_temp, t)
            why = (f"swap +{swap - self.base_swap:.0f} MB" if swap - self.base_swap > MAX_SWAP_GROWTH_MB else
                   f"MemAvailable {avail:.1f} GB" if avail < MIN_AVAIL_GB else
                   f"temp {t:.0f} C" if t > MAX_TEMP_C else None)
            if why and not self.tripped:
                self.tripped = why
                print("GUARD:", why, "- killing model process", flush=True)
                for pid in children():
                    os.kill(pid, signal.SIGKILL)
            time.sleep(0.25)


def api(path, body=None, timeout=2400):
    req = urllib.request.Request(URL + path, json.dumps(body).encode() if body else None, {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=timeout))


def status(model):
    return next(m["status"] for m in api("/v1/models")["data"] if m["id"] == model)


def foreign_clients():
    out = subprocess.check_output(["ss", "-tnpH", "state", "established", "( dport = :8100 )"], text=True)
    return [l for l in out.splitlines() if f"pid={os.getpid()}," not in l]


def unload_all():
    for m in api("/v1/models")["data"]:
        if m["status"]["value"] != "unloaded":
            api("/models/unload", {"model": m["id"]})
    for _ in range(120):
        if not children():
            return
        time.sleep(0.5)
    raise RuntimeError("model process did not exit")


def drop_cache():
    """Evict model files from the page cache (no root). With the cache full, loading a model made the kernel swap."""
    for p in glob.glob(os.path.expanduser("~/Models/**/*.gguf"), recursive=True):
        with open(p, "rb") as f:
            os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)


def load(model, guard):
    api("/models/load", {"model": model})
    for _ in range(600):
        time.sleep(1)
        s = status(model)
        if s["value"] == "loaded":
            drop_cache()  # weights are in GTT now; drop the second copy
            return
        if guard.tripped or s.get("failed"):
            break
    raise RuntimeError(f"load failed: {guard.tripped or status(model)}")


# Real code as filler: repeated sentences flatter speculative decoding.
CORPUS = "".join(open(p, errors="ignore").read() for p in sorted(glob.glob(sysconfig.get_path("stdlib") + "/*.py")))


def filler(model, tokens):
    sample = CORPUS[:200_000]
    chars_per_token = len(sample) / len(api("/tokenize", {"model": model, "content": sample})["tokens"])
    chars = int(tokens * chars_per_token)
    start = random.randrange(0, len(CORPUS) - 2 * chars)
    got = len(api("/tokenize", {"model": model, "content": CORPUS[start:start + chars]})["tokens"])
    return CORPUS[start:start + int(chars * tokens / got)]  # one correction: token density varies by file


SHALLOW = ["Write a Python LRU cache class with get, put and TTL expiry, then explain it.",
           "Explain to a new engineer how TCP congestion control works."]
DEEP = ["Summarise what the code above does.", "Write unit tests for the last complete function above.",
        "List the classes above and what each is for.", "Rewrite one function above to be clearer, and explain why."]


def ask(model, content):
    r = api("/v1/chat/completions", {"model": model, "max_tokens": MAX_TOKENS, "messages": [{"role": "user", "content": content}]})
    t = r["timings"]
    t["prompt_tokens"] = r["usage"]["prompt_tokens"]
    return t


def measure(model, depth, tokens):
    nonce = lambda: f"[run {random.getrandbits(64):x}]\n"  # new at the start: no prompt-cache reuse
    fresh = lambda: f"{nonce()}{filler(model, tokens)}\n\n{DEEP[0]}"
    if depth == "first":
        runs = cold = [ask(model, fresh())]
    elif depth == "2k":
        runs = cold = [ask(model, fresh()) for _ in range(RUNS)]
    elif tokens:
        body = nonce() + filler(model, tokens)
        runs = [ask(model, f"{body}\n\n{q}") for q in DEEP[:RUNS]]  # run 1 is cold, rest reuse the prefix
        cold = runs[:1]
    else:
        ask(model, nonce() + "Say hello.")  # warm-up, discarded
        runs = cold = [ask(model, nonce() + SHALLOW[i % 2]) for i in range(RUNS)]
    drafted = sum(r.get("draft_n", 0) for r in runs)
    return {
        "decode": round(sum(r["predicted_per_second"] for r in runs) / len(runs), 1),
        "decode_runs": [round(r["predicted_per_second"], 1) for r in runs],
        "predicted_n": [r["predicted_n"] for r in runs],
        "prefill": round(sum(r["prompt_per_second"] for r in cold) / len(cold), 1) if tokens else None,
        "prompt_s": round(sum(r["prompt_ms"] for r in cold) / len(cold) / 1000, 2),
        "prompt_tokens": cold[0]["prompt_tokens"],
        "cold_cache_n": cold[0].get("cache_n", 0),
        "draft_n": drafted,
        "accept": round(sum(r.get("draft_n_accepted", 0) for r in runs) / drafted, 3) if drafted else None,
    }


def main():
    preset = configparser.ConfigParser(comment_prefixes=(";", "#"), interpolation=None, strict=False)
    preset.read(PRESET)
    done = set()
    if os.path.exists(OUT):
        done = {(r["model"], r["depth"]) for r in map(json.loads, open(OUT)) if "decode" in r}
    guard = Guard()
    guard.reset()
    guard.start()
    trips = 0
    for model in sys.argv[1:] or preset.sections():
        todo = {d: n for d, n in DEPTHS.items() if (model, d) not in done and n + MAX_TOKENS < preset.getint(model, "ctx-size")}
        if not todo:
            continue
        while foreign_clients():
            print("router has another client, waiting 60 s", flush=True)
            time.sleep(60)
        unload_all()
        drop_cache()
        time.sleep(5)
        files = [preset.get(model, k, fallback=None) for k in ("model", "mmproj", "spec-draft-model")]
        size = sum(os.path.getsize(f) for f in glob.glob(files[0].replace("-00001-of-", "-*-of-")) + [f for f in files[1:] if f]) / 2**30
        avail = meminfo()[0]
        base = {"model": model, "files_gb": round(size, 1), "avail_before_gb": round(avail, 1)}
        depth = "load"
        try:
            if avail < size + 25:
                raise RuntimeError(f"skipped: {avail:.0f} GB available, weights {size:.0f} GB + 25 GB headroom needed")
            guard.reset()
            t0 = time.time()
            load(model, guard)
            base["load_s"] = round(time.time() - t0)
            for depth, tokens in todo.items():
                if status(model)["value"] != "loaded":
                    raise RuntimeError("model was swapped out by another client")
                row = {**base, "depth": depth, **measure(model, depth, tokens),
                       "peak_gtt_gb": round(guard.peak_gtt, 1), "min_avail_gb": round(guard.min_avail, 1),
                       "swap_growth_mb": round(guard.peak_swap), "peak_temp_c": round(guard.peak_temp),
                       "foreign_client": bool(foreign_clients())}
                print(json.dumps(row), flush=True)
                print(json.dumps(row), file=open(OUT, "a"), flush=True)
        except Exception as e:
            detail = e.read().decode()[:300] if hasattr(e, "read") else str(e)[:300]
            row = {**base, "depth": depth, "error": guard.tripped or detail}
            print(json.dumps(row), flush=True)
            print(json.dumps(row), file=open(OUT, "a"), flush=True)
            trips += bool(guard.tripped)
            if trips >= 2:
                print("two guard trips, stopping", flush=True)
                break
            time.sleep(20)
    unload_all()
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
