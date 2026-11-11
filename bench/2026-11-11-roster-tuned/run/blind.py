#!/usr/bin/env python3
"""De-identify the judged transcripts.

Writes results/blind/<token>.md with no model name anywhere, plus
results/blind-map.json. I do not open the map until results/judged.json is
written. Both are committed, so the ordering is checkable afterwards."""
import hashlib, json, pathlib, random, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
RES = ROOT / "results"; BLIND = RES / "blind"; BLIND.mkdir(parents=True, exist_ok=True)

# what gets judged, and under which rubric
ITEMS = [("help1", "helpful"), ("help2", "helpful"), ("help3", "helpful"),
         ("friend1", "friendly"), ("friend2", "friendly"),
         ("plan1", "planner"), ("plan2", "planner"), ("write1", "writer_prose")]

MODEL_WORDS = re.compile(
    r"\b(qwen[\w.\-]*|gemma[\w.\-]*|mistral[\w.\-]*|laguna[\w.\-]*|muse[\w.\-]*|"
    r"glimmer|tiel[\w.\-]*|gpt-oss|openai|anthropic|claude|google|deepmind|"
    r"alibaba|mixtral)\b", re.I)


# Typography is a fingerprint. On the first two models the blinding was defeated
# 20/20 because one of them emits U+2011 non-breaking hyphens throughout while
# the other never does -- the clusters fell out without reading a word. These
# substitutions flatten the mechanical tells. House style (header depth, bullet
# habits, sign-offs) survives them and is not fully defeatable; the hit rate is
# re-measured per batch and reported.
TYPO = {
    "\u2011": "-", "\u2012": "-", "\u2013": "-", "\u2014": "-", "\u2015": "-",
    "\u2212": "-", "\u00ad": "", "\u202f": " ", "\u00a0": " ", "\u2009": " ",
    "\u200a": " ", "\u2007": " ", "\u2018": "'", "\u2019": "'", "\u201a": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u2026": "...", "\u2022": "-",
    "\u00b7": "-", "\u2043": "-", "\u25cf": "-", "\u25aa": "-", "\u2192": "->",
}


def scrub(t):
    t = MODEL_WORDS.sub("[REDACTED]", t or "")
    for a, b in TYPO.items():
        t = t.replace(a, b)
    t = re.sub(r"[ \t]+$", "", t, flags=re.M)      # trailing-space habits differ
    t = re.sub(r"\n{3,}", "\n\n", t)               # blank-line habits differ
    t = re.sub(r"^\s*[*+]\s", "- ", t, flags=re.M)  # bullet glyph choice
    t = re.sub(r"^(#{1,6})\s*\*\*(.+?)\*\*\s*$", r"\1 \2", t, flags=re.M)  # bold headers
    return t


def main():
    rng = random.Random(777)
    rows = []
    for f in sorted(RES.glob("*.json")):
        if f.name in ("blind-map.json", "judged.json", "summary.json") or f.parent.name == "blind":
            continue
        try:
            rec = json.loads(f.read_text())
        except Exception:
            continue
        if not isinstance(rec, dict):
            continue
        model = rec.get("model")
        if not model:
            continue
        gen = (rec.get("phases") or {}).get("gen") or {}
        for key, rubric in ITEMS:
            cell = gen.get(key) or {}
            txt = cell.get("text")
            if not txt:
                continue
            tok = hashlib.sha256(f"{model}|{key}|777".encode()).hexdigest()[:10]
            rows.append({"token": tok, "model": model, "item": key, "rubric": rubric})
            extra = ""
            if key == "friend2":
                extra = ("\n\n---\n### Turn 1 (the model's first answer, for context)\n\n"
                         + scrub(cell.get("turn1", "")))
            (BLIND / f"{tok}.md").write_text(
                f"# Sample {tok}\n\nrubric: **{rubric}**  ·  item: `{key}`\n\n---\n\n"
                + scrub(txt) + extra + "\n")
        # researcher synthesis
        for rid, cell in ((rec.get("phases") or {}).get("research") or {}).items():
            txt = (cell or {}).get("text")
            if not txt:
                continue
            tok = hashlib.sha256(f"{model}|{rid}|777".encode()).hexdigest()[:10]
            rows.append({"token": tok, "model": model, "item": rid, "rubric": "researcher"})
            (BLIND / f"{tok}.md").write_text(
                f"# Sample {tok}\n\nrubric: **researcher**  ·  item: `{rid}`\n\n---\n\n"
                + scrub(txt) + "\n")
    rng.shuffle(rows)
    (RES / "blind-map.json").write_text(json.dumps(rows, indent=1))
    by_rubric = {}
    for r in rows:
        by_rubric.setdefault(r["rubric"], []).append(r["token"])
    (BLIND / "_INDEX.md").write_text(
        "# Blind judging queue\n\nScore each into results/judged.json as\n"
        "`{\"<token>\": {\"score\": n, \"suspected_id\": \"...|null\", \"note\": \"...\"}}`\n\n"
        + "\n".join(f"## {k} ({len(v)})\n" + "\n".join(f"- [ ] {t}" for t in sorted(v))
                    for k, v in sorted(by_rubric.items())) + "\n")
    print(f"blinded {len(rows)} samples -> {BLIND}")
    for k, v in sorted(by_rubric.items()):
        print(f"  {k:<14} {len(v)}")


if __name__ == "__main__":
    main()
