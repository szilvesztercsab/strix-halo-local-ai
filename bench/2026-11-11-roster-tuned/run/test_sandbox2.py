#!/usr/bin/env python3
"""Gate for the hard fixtures: shipped bug must FAIL, correct fix must PASS."""
import json, pathlib, shutil, subprocess, sys, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import make_sandbox2

FIXED = {
"h_c1_intervals": '''def merge(spans):
    if not spans:
        return []
    out = []
    for s, e in sorted(spans):
        if out and s <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return out
''',
"h_c2_lru": '''from collections import OrderedDict


class LRU:
    def __init__(self, capacity):
        self.cap = capacity
        self.d = OrderedDict()

    def get(self, key):
        if key not in self.d:
            return None
        self.d.move_to_end(key)
        return self.d[key]

    def put(self, key, value):
        if key in self.d:
            self.d.move_to_end(key)
        self.d[key] = value
        while len(self.d) > self.cap:
            self.d.popitem(last=False)
''',
"h_c3_csv": '''def parse_row(line):
    out, cur, i, inq = [], [], 0, False
    while i < len(line):
        ch = line[i]
        if inq:
            if ch == '"':
                if i + 1 < len(line) and line[i + 1] == '"':
                    cur.append('"'); i += 2; continue
                inq = False; i += 1; continue
            cur.append(ch); i += 1
        else:
            if ch == '"':
                inq = True; i += 1
            elif ch == ",":
                out.append("".join(cur)); cur = []; i += 1
            else:
                cur.append(ch); i += 1
    out.append("".join(cur))
    return out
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
    return {"passed": 0, "total": 0, "stderr": p.stderr[-300:]}


fail = []
with tempfile.TemporaryDirectory() as tmp:
    root = make_sandbox2.build_coder2(pathlib.Path(tmp) / "coder2")
    for name in make_sandbox2.CODER2:
        d = root / name
        bug = run_check(d)
        if bug["total"] == 0 or bug["passed"] == bug["total"]:
            fail.append(f"{name}: shipped BUG passes or scores 0/0 {bug}")
        (d / "solution.py").write_text(FIXED[name])
        shutil.rmtree(d / "__pycache__", ignore_errors=True)
        good = run_check(d)
        if good["passed"] != good["total"]:
            fail.append(f"{name}: correct FIX fails {good}")
        print(f"{name:<18} bug {bug['passed']}/{bug['total']}   fix {good['passed']}/{good['total']}")

# agentic h_a2: confirm the fixture really is broken, and really is fixable
with tempfile.TemporaryDirectory() as tmp:
    root, truth = make_sandbox2.build_agentic2(pathlib.Path(tmp) / "agentic2")
    d = root / "h_a2_recover"
    p = subprocess.run([sys.executable, "pipeline.py"], cwd=d, capture_output=True,
                       text=True, timeout=60)
    broken = p.returncode != 0
    cfg = json.loads((d / "config.json").read_text())
    cfg["column"] = cfg.pop("colum")
    (d / "config.json").write_text(json.dumps(cfg))
    p2 = subprocess.run([sys.executable, "pipeline.py"], cwd=d, capture_output=True,
                        text=True, timeout=60)
    want = f"RESULT={truth['h_a2_recover']['result']}"
    ok = p2.returncode == 0 and want in p2.stdout
    print(f"h_a2_recover       broken-before={broken}  fixed-after={ok}  ({p2.stdout.strip()})")
    if not broken: fail.append("h_a2_recover: fixture runs fine, nothing to diagnose")
    if not ok: fail.append(f"h_a2_recover: fix does not produce {want}: {p2.stdout!r} {p2.stderr[-200:]!r}")

print("\n".join(fail) if fail else "\nhard fixture gate: all discriminate")
sys.exit(1 if fail else 0)
