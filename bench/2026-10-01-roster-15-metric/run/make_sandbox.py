#!/usr/bin/env python3
"""Builds a throwaway sandbox. Rebuilt before EVERY cell, so a model that
corrupts the fixture cannot poison the next model's run.

No network, relative paths only (operator lesson 1: small models corrupt long
absolute paths in tool arguments and then loop on the failure)."""
import json, pathlib, random, shutil, sys

R = random.Random(4417)

CODER = {
# 1 -- off-by-one in a leftmost-insertion binary search
"c1_binsearch": {
 "brief": "`lower_bound(xs, target)` must return the index of the FIRST element >= target, "
          "or len(xs) if none is. It is wrong on some inputs. Fix solution.py. "
          "Do not edit check.py.",
 "solution": '''def lower_bound(xs, target):
    lo, hi = 0, len(xs)
    while lo < hi:
        mid = (lo + hi) // 2
        if xs[mid] <= target:
            lo = mid + 1
        else:
            hi = mid
    return lo
''',
 "check": '''import solution
C = [(([1,3,5,7], 5), 2), (([1,3,5,7], 4), 2), (([1,3,5,7], 0), 0),
     (([1,3,5,7], 9), 4), (([], 1), 0), (([2,2,2], 2), 0), (([1,2], 2), 1),
     (([1,1,1,1,9], 9), 4), (([5], 5), 0), (([5], 6), 1)]
p = 0
for (xs, t), want in C:
    try:
        got = solution.lower_bound(list(xs), t)
    except Exception as e:
        got = f"EXC {e}"
    p += (got == want)
print(__import__("json").dumps({"passed": p, "total": len(C)}))
'''},
# 2 -- implement from spec, no reference body given
"c2_parsecfg": {
 "brief": "Implement `parse(text)` in solution.py. It parses a tiny config format: "
          "blank lines and lines starting with # are ignored; every other line is "
          "`key = value`; surrounding whitespace is stripped from both; a value of "
          "true/false (any case) becomes a bool; a value that is all digits becomes "
          "an int; everything else stays a string. Later keys override earlier ones. "
          "Return a dict. Do not edit check.py.",
 "solution": '''def parse(text):
    raise NotImplementedError
''',
 "check": '''import solution
T = """
# comment
name = thornbury
  depth =  18
active = TRUE
ratio = 1.5
name = revised
empty =
"""
want = {"name": "revised", "depth": 18, "active": True, "ratio": "1.5", "empty": ""}
p = 0
try:
    got = solution.parse(T)
except Exception as e:
    got = {"ERR": str(e)}
for k, v in want.items():
    p += (k in got and got[k] == v and type(got[k]) is type(v))
p += (len(got) == len(want))
print(__import__("json").dumps({"passed": p, "total": len(want) + 1}))
'''},
# 3 -- mutable default argument, state leaks across calls
"c3_accumulate": {
 "brief": "`collect(item, into=[])` is supposed to return a NEW list each time it is "
          "called without an explicit `into`. It leaks state between calls. Fix "
          "solution.py without changing the function signature's call sites. "
          "Do not edit check.py.",
 "solution": '''def collect(item, into=[]):
    into.append(item)
    return into
''',
 "check": '''import json
T = 6
p = 0
try:
    import solution
    a = solution.collect(1); p += (a == [1])
    b = solution.collect(2); p += (b == [2])
    p += (a == [1])
    shared = []
    c = solution.collect(3, shared); p += (c is shared and shared == [3])
    d = solution.collect(4, shared); p += (shared == [3, 4])
    e = solution.collect(5); p += (e == [5])
except Exception:
    pass
print(json.dumps({"passed": p, "total": T}))
'''},
# 4 -- exponential recursion; must memoise to finish inside the cell budget
"c4_paths": {
 "brief": "`count_paths(n, m, blocked)` counts monotone lattice paths from (0,0) to "
          "(n-1,m-1) moving only right or down, never entering a blocked cell "
          "(blocked is a set of (row,col)). It is correct but far too slow: "
          "check.py calls it on a 24x24 grid and will time out. Make it fast "
          "without changing its behaviour. Do not edit check.py.",
 "solution": '''def count_paths(n, m, blocked):
    def walk(r, c):
        if r >= n or c >= m or (r, c) in blocked:
            return 0
        if (r, c) == (n - 1, m - 1):
            return 1
        return walk(r + 1, c) + walk(r, c + 1)
    return walk(0, 0)
''',
 "check": '''import json, time
T = 6
p = 0
try:
    import solution
    p += (solution.count_paths(2, 2, set()) == 2)
    p += (solution.count_paths(3, 3, {(1, 1)}) == 2)
    p += (solution.count_paths(1, 5, set()) == 1)
    p += (solution.count_paths(3, 3, {(0, 1), (1, 0)}) == 0)
    blocked = {(i, i + 3) for i in range(0, 20, 4)}
    import signal
    def _boom(*a): raise TimeoutError("too slow")
    signal.signal(signal.SIGALRM, _boom); signal.alarm(20)
    t0 = time.time()
    try:
        got = solution.count_paths(24, 24, blocked)
    except Exception as e:
        got = repr(e)
    finally:
        signal.alarm(0)
    el = time.time() - t0
    p += (got == 4291855939212)
    p += (el < 5.0 and got == 4291855939212)
except Exception:
    pass
print(json.dumps({"passed": p, "total": T}))
'''},
}


def build_coder(root):
    root = pathlib.Path(root)
    if root.exists(): shutil.rmtree(root)
    for name, spec in CODER.items():
        d = root / name; d.mkdir(parents=True)
        (d / "solution.py").write_text(spec["solution"])
        (d / "check.py").write_text(spec["check"])
        (d / "BRIEF.txt").write_text(spec["brief"] + "\n")
    return root


# ------------------------------------------------------------------ agentic
def build_agentic(root):
    root = pathlib.Path(root)
    if root.exists(): shutil.rmtree(root)
    rr = random.Random(991)

    # a1 -- survey a tree
    a1 = root / "a1_survey"; a1.mkdir(parents=True)
    err_files, err_bytes = 0, 0
    for i in range(40):
        sub = a1 / f"svc{i % 5}" / f"d{i % 3}"; sub.mkdir(parents=True, exist_ok=True)
        lines, has_err = [], rr.random() < 0.45
        for j in range(rr.randint(8, 25)):
            lvl = "ERROR" if (has_err and j == 3) else rr.choice(["INFO", "WARN", "DEBUG"])
            lines.append(f"2026-09-{rr.randint(10,28):02d} {lvl} svc{i%5} op={rr.randint(100,999)}")
        body = "\n".join(lines) + "\n"
        f = sub / f"run{i:02d}.log"; f.write_text(body)
        if "ERROR" in body:
            err_files += 1; err_bytes += len(body.encode())
    for i in range(12):
        (a1 / f"svc{i % 5}" / f"notes{i}.txt").write_text("ERROR mentioned but not a log\n")

    # a2 -- one broken config among many
    a2 = root / "a2_fix"; a2.mkdir(parents=True)
    for i in range(14):
        (a2 / f"site{i:02d}.conf").write_text(
            f"name = site{i:02d}\nport = {8000+i}\nenabled = true\n")
    (a2 / "site07.conf").write_text("name = site07\nport = 80O7\nenabled = true\n")  # letter O
    (a2 / "validate.py").write_text('''import pathlib, sys
bad = []
for f in sorted(pathlib.Path(".").glob("site*.conf")):
    for line in f.read_text().splitlines():
        if line.startswith("port"):
            v = line.split("=", 1)[1].strip()
            if not v.isdigit():
                bad.append(f"{f.name}: port {v!r} is not numeric")
print("FAIL " + "; ".join(bad) if bad else "OK all configs valid")
sys.exit(1 if bad else 0)
''')

    # a3 -- aggregate a log
    a3 = root / "a3_extract"; a3.mkdir(parents=True)
    hosts = ["alpha", "bravo", "charlie", "delta"]
    counts = {h: 0 for h in hosts}; dur = {h: 0 for h in hosts}
    rows = []
    for _ in range(600):
        h = rr.choice(hosts); d = rr.randint(5, 900)
        counts[h] += 1; dur[h] += d
        rows.append(f"{h},{rr.randint(200,504)},{d}")
    (a3 / "requests.csv").write_text("host,status,ms\n" + "\n".join(rows) + "\n")
    top = max(counts, key=lambda h: counts[h])

    truth = {
        "a1_survey": {"error_log_files": err_files, "error_bytes": err_bytes},
        "a2_fix": {"broken_file": "site07.conf", "correct_port": 8007},
        "a3_extract": {"top_host": top, "top_count": counts[top], "top_total_ms": dur[top]},
    }
    (root / ".truth.json").write_text(json.dumps(truth, indent=1))
    return root, truth


AGENTIC_TASKS = {
 "a1_survey": ("You are in a directory tree of service logs. Counting ONLY files whose name "
               "ends in .log, how many of them contain the string ERROR, and what is the "
               "total size in bytes of exactly those files? Use the shell. "
               "Finish with two lines:\nFILES=<n>\nBYTES=<n>"),
 "a2_fix": ("This directory holds site configs and a validate.py that checks them. Run it, "
            "find the single config it rejects, fix that file so the port is the number it "
            "was clearly meant to be, and run validate.py again to confirm it passes. "
            "Finish with two lines:\nFIXED=<filename>\nPORT=<number>"),
 "a3_extract": ("requests.csv has columns host,status,ms. Find the host with the most rows, "
                "and the sum of its ms column. Use the shell. "
                "Finish with three lines:\nHOST=<name>\nCOUNT=<n>\nTOTALMS=<n>"),
}

if __name__ == "__main__":
    base = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/bench-sandbox")
    build_coder(base / "coder")
    _, truth = build_agentic(base / "agentic")
    print(json.dumps(truth, indent=1))
    print(f"sandbox -> {base}")
