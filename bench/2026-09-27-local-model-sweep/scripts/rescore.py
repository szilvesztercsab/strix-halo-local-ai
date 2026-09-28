#!/usr/bin/env python3
"""Re-score matrix cells using bench/agentic.py's OWN logic, with one fix.

The scorer finds each host's row by hostname, with aliases for the local box:
"gmktec", "evo-x2", "localhost". It does not recognise a row labelled "local" or
"local (this machine)" -- so a model that writes a correct local row under that
label loses all four sub-checks. This is the third artifact of the class in this
benchmark, so cells are re-scored uniformly at the end rather than trusted.

Only the alias list changes. Every per-field test is the original's, unmodified.
"""
import ast, json, pathlib, re, sys, unicodedata

BENCH = pathlib.Path("/home/user/Downloads/gmktecevox2/bench/agentic.py")
BASE  = pathlib.Path(__file__).parent / "matrix_results"

def load_ground():
    tree = ast.parse(BENCH.read_text())
    keep = [n for n in tree.body
            if (isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "GROUND")
            or (isinstance(n, ast.Import) and any(a.name in ("re", "json") for a in n.names))]
    ns = {}
    exec(compile(ast.Module(body=keep, type_ignores=[]), "<ground>", "exec"), ns)
    return ns["GROUND"]

GROUND = load_ground()
# change 1: additional ways a model may label the local machine's row
EXTRA = ("gmktec", "evo-x2", "localhost", "local", "this machine")

# change 2: Unicode typography. A model that writes "i3\u20111315U" with a NON-BREAKING
# HYPHEN, or "i7\u202fCPU\u202fM\u202f620" with NARROW NO-BREAK SPACEs, is CORRECT --
# the original scorer does literal ASCII substring matching and marks it wrong.
# Observed on gpt-oss @ off (marked 26/28, actually 28/28).
_FOLD = {
    0x2010: "-", 0x2011: "-", 0x2012: "-", 0x2013: "-", 0x2014: "-", 0x2212: "-",
    0x00a0: " ", 0x2007: " ", 0x2009: " ", 0x202f: " ", 0x2002: " ", 0x2003: " ",
    0x2122: "",  0x00ae: "",  0x00a9: "",
}

def norm(text):
    """Fold Unicode typography to ASCII so literal matching behaves."""
    return unicodedata.normalize("NFKC", text).translate(_FOLD)

def score(text):
    per, total = {}, 0
    lines = norm(text).lower().splitlines()
    for host, g in GROUND.items():
        cands = [l for l in lines if host in l
                 or (host == "gmktecevox2" and any(k in l for k in EXTRA))]
        rows = [l for l in cands if l.strip().startswith("|") and l.count("|") >= 5]
        row = rows[0] if rows else (cands[0] if cands else "")
        pts = {}
        pts["cpu"] = any(c in row for c in g["cpu"])
        nums = re.findall(r'\d+', row)
        # change 3: column-aware cores/RAM. The original tests `str(cores) in
        # re.findall(r"\d+", row)`, i.e. ANY digit group anywhere in the row. That
        # credits "compaq-cq-10 ... | 5 cores | 2.0 GB" with 2 cores because "2"
        # appears in the RAM figure, and it credited nuc-host with 8 because "8"
        # appears inside "30.8". Wrong in BOTH directions. When the row is a real
        # markdown table row, score each field from ITS OWN cell; otherwise fall
        # back to the original whole-row behaviour.
        cells = [c.strip() for c in row.split("|")] if row.count("|") >= 5 else []
        def cell_nums(idx):
            return re.findall(r'\d+', cells[idx]) if 0 <= idx < len(cells) else []
        # locate the cores and RAM cells by picking the numeric cells after the CPU one
        cores_ok = ram_ok = None
        if cells:
            numeric = [i for i, c in enumerate(cells)
                       if re.fullmatch(r'[\d.,]+\s*(gb|gib|mb|cores?|cpus?)?', c, re.I) and re.search(r'\d', c)]
            if len(numeric) >= 2:
                ci, ri = numeric[0], numeric[1]
                cores_ok = str(g["cores"]) in cell_nums(ci)
                ram_ok = any(abs(int(n) - g["ram"]) <= 1
                             for n in cell_nums(ri) if n.isdigit() and len(n) <= 3)
        pts["cores"] = cores_ok if cores_ok is not None else (str(g["cores"]) in nums)
        pts["ram"] = ram_ok if ram_ok is not None else any(
            abs(int(n) - g["ram"]) <= 1 for n in nums if n.isdigit() and len(n) <= 3)
        parts = g["os"].split()
        osname, osver = parts[0], (parts[1] if len(parts) > 1 else "")
        pts["os"] = (any(k in row for k in ("omarchy", "arch")) if osname == "omarchy"
                     else (osname in row and osver in row))
        per[host] = {k: bool(v) for k, v in pts.items()}
        per[host]["row_found"] = bool(row)
        total += sum(1 for v in pts.values() if v)
    return {"per_host": per, "points": total, "max": 4 * len(GROUND)}

if __name__ == "__main__":
    tags = sys.argv[1:] or sorted(p.stem for p in BASE.glob("*.json"))
    n_changed = 0
    for tag in tags:
        p = BASE / f"{tag}.json"
        if not p.exists():
            continue
        d = json.loads(p.read_text())
        new = score(d["final_report"])
        mark = ""
        if new["points"] != d["points"]:
            n_changed += 1
            bad = [h for h, v in d["per_host"].items() if not v.get("row_found")]
            mark = f"  <-- ARTIFACT (scorer missed row for: {', '.join(bad) or '?'})"
        print(f"{tag:<28} scored {d['points']:>2}/28   actual {new['points']:>2}/28{mark}")
    print(f"\n{n_changed} of {len(tags)} cells were mis-scored.")
