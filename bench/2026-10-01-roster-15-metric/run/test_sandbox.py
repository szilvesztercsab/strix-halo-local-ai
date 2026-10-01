#!/usr/bin/env python3
"""Fixture gate: the shipped buggy solution must FAIL and a known-correct one
must PASS. A coder task whose check passes the bug is measuring nothing; one
whose check fails a correct fix penalises the models that did the work."""
import json, pathlib, shutil, subprocess, sys, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import make_sandbox

FIXED = {
"c1_binsearch": '''def lower_bound(xs, target):
    lo, hi = 0, len(xs)
    while lo < hi:
        mid = (lo + hi) // 2
        if xs[mid] < target:
            lo = mid + 1
        else:
            hi = mid
    return lo
''',
"c2_parsecfg": '''def parse(text):
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip()
        if v.lower() in ("true", "false"):
            out[k] = v.lower() == "true"
        elif v.isdigit():
            out[k] = int(v)
        else:
            out[k] = v
    return out
''',
"c3_accumulate": '''def collect(item, into=None):
    if into is None:
        into = []
    into.append(item)
    return into
''',
"c4_paths": '''def count_paths(n, m, blocked):
    from functools import lru_cache
    b = set(blocked)
    @lru_cache(None)
    def walk(r, c):
        if r >= n or c >= m or (r, c) in b:
            return 0
        if (r, c) == (n - 1, m - 1):
            return 1
        return walk(r + 1, c) + walk(r, c + 1)
    return walk(0, 0)
''',
}


def run_check(d):
    p = subprocess.run([sys.executable, "check.py"], cwd=d, capture_output=True,
                       text=True, timeout=60)
    for line in reversed(p.stdout.strip().splitlines()):
        try:
            return json.loads(line)
        except Exception:
            continue
    return {"passed": 0, "total": 0, "stderr": p.stderr[-200:]}


fail = []
with tempfile.TemporaryDirectory() as tmp:
    root = make_sandbox.build_coder(pathlib.Path(tmp) / "coder")
    for name in make_sandbox.CODER:
        d = root / name
        buggy = run_check(d)
        if buggy["total"] == 0 or buggy["passed"] == buggy["total"]:
            fail.append(f"{name}: shipped BUG passes {buggy} -- task measures nothing")
        (d / "solution.py").write_text(FIXED[name])
        for pyc in (d / "__pycache__",):
            shutil.rmtree(pyc, ignore_errors=True)
        good = run_check(d)
        if good["passed"] != good["total"]:
            fail.append(f"{name}: correct FIX fails {good} -- checker is wrong")
        print(f"{name:<16} bug {buggy['passed']}/{buggy['total']}   fix {good['passed']}/{good['total']}")

print("\n".join(fail) if fail else "\nfixture gate: all coder tasks discriminate")
sys.exit(1 if fail else 0)
