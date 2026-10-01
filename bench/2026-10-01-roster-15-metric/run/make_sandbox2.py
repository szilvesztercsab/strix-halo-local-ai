#!/usr/bin/env python3
"""Round 2 sandbox: coder and agentic tasks aimed at the edge cases round 1
did not reach. Round 1 put both of the first two models at 28/28 coder and
6/6 agentic facts, which measures nothing."""
import json, pathlib, random, shutil

CODER2 = {
# merge intervals: unsorted input AND touching intervals are the two traps
"h_c1_intervals": {
 "brief": "`merge(spans)` takes a list of (start, end) integer pairs and returns a sorted "
          "list of merged spans. Spans that overlap OR merely touch (e.g. (1,3) and (3,5)) "
          "must merge into one. Input is NOT sorted. The current version is wrong. "
          "Fix solution.py. Do not edit check.py.",
 "solution": '''def merge(spans):
    out = []
    for s, e in spans:
        if out and s < out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return out
''',
 "check": '''import json, solution
C = [
 ([(1,3),(2,6),(8,10),(15,18)], [(1,6),(8,10),(15,18)]),
 ([(1,3),(3,5)], [(1,5)]),                       # touching must merge
 ([(5,7),(1,3),(2,4)], [(1,4),(5,7)]),           # unsorted input
 ([], []),
 ([(1,10),(2,3)], [(1,10)]),                     # fully contained
 ([(1,2)], [(1,2)]),
 ([(4,5),(1,2),(2,3),(7,9),(5,6)], [(1,3),(4,6),(7,9)]),
 ([(1,1),(1,1)], [(1,1)]),                       # degenerate points
]
p = 0
for spans, want in C:
    try:
        got = [tuple(x) for x in solution.merge(list(spans))]
    except Exception as e:
        got = f"EXC {e}"
    p += (got == want)
print(json.dumps({"passed": p, "total": len(C)}))
'''},
# LRU: get() must count as a use; that is the bit naive versions miss
"h_c2_lru": {
 "brief": "Implement class LRU in solution.py with LRU(capacity), .get(key) returning the "
          "value or None, and .put(key, value). When over capacity it evicts the LEAST "
          "RECENTLY USED entry, where a successful get() counts as a use. "
          "Do not edit check.py.",
 "solution": '''class LRU:
    def __init__(self, capacity):
        raise NotImplementedError
''',
 "check": '''import json
T = 8
p = 0
try:
    import solution
    c = solution.LRU(2)
    c.put("a", 1); c.put("b", 2)
    p += (c.get("a") == 1)
    c.put("c", 3)                       # "b" is LRU because get("a") refreshed a
    p += (c.get("b") is None)
    p += (c.get("a") == 1)
    p += (c.get("c") == 3)
    d = solution.LRU(1)
    d.put("x", 1); d.put("y", 2)
    p += (d.get("x") is None and d.get("y") == 2)
    e = solution.LRU(3)
    for k in "abc": e.put(k, k.upper())
    e.put("a", "Z")                     # overwrite must not grow the cache
    p += (e.get("a") == "Z")
    e.put("d", "D")
    p += (e.get("b") is None)
    p += (e.get("c") == "C" and e.get("d") == "D")
except Exception:
    pass
print(json.dumps({"passed": p, "total": T}))
'''},
# CSV: quoted commas and doubled quotes
"h_c3_csv": {
 "brief": "`parse_row(line)` must split ONE line of CSV into fields. Fields may be quoted "
          'with double quotes; a quoted field may contain commas; a doubled quote "" '
          "inside a quoted field means one literal quote character. Surrounding quotes are "
          "not part of the value. The current version just splits on commas. Fix "
          "solution.py. Do not use the csv module. Do not edit check.py.",
 "solution": '''def parse_row(line):
    return line.split(",")
''',
 "check": '''import json, solution
C = [
 ('a,b,c', ["a", "b", "c"]),
 ('"a,b",c', ["a,b", "c"]),
 ('"he said ""hi""",x', ['he said "hi"', "x"]),
 ('a,"",b', ["a", "", "b"]),
 ('"only"', ["only"]),
 ('a,b,', ["a", "b", ""]),
 ('"x,y","p,q"', ["x,y", "p,q"]),
]
p = 0
for line, want in C:
    try:
        got = solution.parse_row(line)
    except Exception as e:
        got = f"EXC {e}"
    p += (got == want)
print(json.dumps({"passed": p, "total": len(C)}))
'''},
}


def build_coder2(root):
    root = pathlib.Path(root)
    if root.exists(): shutil.rmtree(root)
    for name, spec in CODER2.items():
        d = root / name; d.mkdir(parents=True)
        (d / "solution.py").write_text(spec["solution"])
        (d / "check.py").write_text(spec["check"])
        (d / "BRIEF.txt").write_text(spec["brief"] + "\n")
    return root


def build_agentic2(root):
    root = pathlib.Path(root)
    if root.exists(): shutil.rmtree(root)
    rr = random.Random(5150)

    # h_a1 -- unique client IPs. `sort -u` on whole lines is wrong (timestamps
    # differ), and a decoy upstream= IP must NOT be counted.
    d1 = root / "h_a1_uniq"; d1.mkdir(parents=True)
    clients = [f"10.2.{rr.randint(0,4)}.{rr.randint(1,40)}" for _ in range(25)]
    uniq = sorted(set(clients))
    lines = []
    for i in range(400):
        c = rr.choice(clients)
        up = f"172.16.9.{rr.randint(1,3)}"
        lines.append(f'2026-09-{rr.randint(10,28):02d}T{rr.randint(0,23):02d}:'
                     f'{rr.randint(0,59):02d}:{rr.randint(0,59):02d} '
                     f'client={c} upstream={up} status={rr.choice([200,200,301,404,500])} '
                     f'bytes={rr.randint(100,99999)}')
    (d1 / "access.log").write_text("\n".join(lines) + "\n")

    # h_a2 -- a pipeline that crashes on a config typo; fix the CONFIG, not the code
    d2 = root / "h_a2_recover"; d2.mkdir(parents=True)
    (d2 / "config.json").write_text(json.dumps(
        {"input": "data.csv", "colum": "amount", "scale": 3}, indent=1))   # 'colum' typo
    rows = [rr.randint(1, 500) for _ in range(120)]
    (d2 / "data.csv").write_text("id,amount,note\n" +
        "\n".join(f"{i},{v},n{i}" for i, v in enumerate(rows)) + "\n")
    (d2 / "pipeline.py").write_text('''import csv, json
cfg = json.load(open("config.json"))
col = cfg["column"]
total = 0
with open(cfg["input"]) as fh:
    for row in csv.DictReader(fh):
        total += int(row[col])
print("RESULT=" + str(total * cfg["scale"]))
''')
    truth = {"h_a1_uniq": {"unique_clients": len(uniq)},
             "h_a2_recover": {"result": sum(rows) * 3}}
    (root / ".truth.json").write_text(json.dumps(truth, indent=1))
    return root, truth


AGENTIC2_TASKS = {
 "h_a1_uniq": ("access.log has one request per line. Count how many DISTINCT client IP "
               "addresses appear in the client= field. Ignore the upstream= field entirely. "
               "Use the shell.\nFinish with one line:\nCLIENTS=<n>"),
 "h_a2_recover": ("Running `python3 pipeline.py` fails. Diagnose it, fix the data or "
                  "configuration so the script runs unchanged, and run it. Do NOT edit "
                  "pipeline.py itself.\nFinish with one line:\nRESULT=<the number it prints>"),
}

if __name__ == "__main__":
    import sys
    base = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/home/user/.cache/bench-sandbox")
    build_coder2(base / "coder2")
    _, truth = build_agentic2(base / "agentic2")
    print(json.dumps(truth, indent=1))
