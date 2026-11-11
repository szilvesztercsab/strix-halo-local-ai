#!/usr/bin/env python3
"""Deterministic fixtures. Seeded, so a re-run regenerates byte-identical inputs
and a result stays attributable to the model rather than to the dice."""
import json, pathlib, random, textwrap

HERE = pathlib.Path(__file__).resolve().parent.parent
RUN, CORPUS = HERE / "run", HERE / "corpus"
(RUN / "haystack").mkdir(parents=True, exist_ok=True)
CORPUS.mkdir(exist_ok=True)

R = random.Random(20261001)

SUBJ = ["the survey team", "the night crew", "an inspector", "the depot lead",
        "the maintenance rota", "a contractor", "the district office", "the archivist"]
VERB = ["recorded", "revised", "deferred", "escalated", "catalogued", "reconciled",
        "flagged", "withdrew", "amended", "signed off on"]
OBJ = ["the transect log", "a spare parts order", "the humidity readings",
       "last quarter's variance", "the access roster", "a calibration sheet",
       "the incident summary", "the haulage schedule", "the moisture baseline"]
TAIL = ["before the shift change.", "without comment.", "pending a second reading.",
        "and filed it under the old reference.", "after the rain cleared.",
        "citing the revised tolerance.", "at the district's request.",
        "once the generator was back online."]


def sentence():
    return f"{R.choice(SUBJ).capitalize()} {R.choice(VERB)} {R.choice(OBJ)} {R.choice(TAIL)}"


def build(target_tokens, needles):
    """~0.75 tokens per word. Needles land at their requested depth fraction."""
    target_words = int(target_tokens * 0.75)
    paras, words = [], 0
    placed = {d: False for d in needles}
    while words < target_words:
        frac = words / target_words
        for depth, text in needles.items():
            if not placed[depth] and frac >= depth:
                paras.append(text); placed[depth] = True
                words += len(text.split())
        p = " ".join(sentence() for _ in range(R.randint(4, 8)))
        paras.append(p); words += len(p.split())
    for depth, text in needles.items():          # anything not yet placed
        if not placed[depth]:
            paras.append(text)
    return "\n\n".join(paras)


# --- the needles ----------------------------------------------------------
NEEDLE_VAL = "QX-4417"
HOP = {"unit": "Wren-9", "depot": "Depot 12", "manager": "Ingrid Solberg", "code": "8831-KV"}
NEEDLES = {
    0.20: f"Operational note: unit {HOP['unit']} reports to {HOP['depot']} for all scheduling.",
    0.50: f"Calibration record: the calibration constant for sensor R-88 is {NEEDLE_VAL}.",
    0.62: f"Staffing note: {HOP['depot']} is managed by {HOP['manager']}.",
    0.85: f"Authorisation note: {HOP['manager']}'s override code is {HOP['code']}.",
}

Q_NEEDLE = ("What is the calibration constant for sensor R-88? It appears exactly once "
            "in the document above." + "\n\nEnd with a final line: ANSWER=<value>")
Q_HOP = (f"Unit {HOP['unit']} needs an override. Trace it: find which depot that unit "
         "reports to, who manages that depot, and that manager's override code. "
         "Report the override code." + "\n\nEnd with a final line: ANSWER=<value>")

for depth_tokens in (8000, 32000, 110000):
    body = build(depth_tokens, NEEDLES)
    (RUN / "haystack" / f"hay_{depth_tokens}.txt").write_text(body)
    print(f"haystack {depth_tokens:>6} -> {len(body.split()):>7} words, {len(body):>8} chars")

(RUN / "haystack" / "keys.json").write_text(json.dumps(
    {"needle": NEEDLE_VAL, "hop": HOP["code"], "q_needle": Q_NEEDLE, "q_hop": Q_HOP}, indent=1))

# --- researcher corpus: 8 docs, with one deliberate contradiction ----------
DOCS = {
"01-charter.md": """# Thornbury Water Project -- Charter
Approved 4 March 2024. Scope: replace 18 km of cast-iron main across three wards.
Budget envelope 4.2 million. Delivery lead: Harriet Okonjo.
The project board meets monthly. Completion target: 31 October 2025.
""",
"02-ward-north.md": """# North Ward progress
As of 12 January 2025, 7.1 km replaced. Two service interruptions, both under
four hours. Local objection raised about the Mill Lane closure; resolved by
night working. Spend to date: 1.9 million.
""",
"03-ward-central.md": """# Central Ward progress
As of 12 January 2025, 4.4 km replaced. Ground conditions worse than surveyed --
running sand encountered at three locations, each adding roughly nine days.
Spend to date: 1.6 million.
""",
"04-ward-south.md": """# South Ward progress
Not started as of 12 January 2025. Access agreement with the rail operator is
outstanding. 6.5 km remains. Forecast start: March 2025.
""",
"05-board-minutes-nov.md": """# Board minutes, 19 November 2024
Delivery lead reported the October target "remains achievable". Finance noted
spend running ahead of profile. The rail access agreement was described as
"weeks away". No change to the completion target.
""",
"06-board-minutes-jan.md": """# Board minutes, 21 January 2025
Delivery lead revised the completion target to 28 February 2026, citing running
sand in Central and the unresolved rail agreement. Finance forecast a final cost
of 5.1 million. The board asked for a recovery plan by March.
""",
"07-geotech.md": """# Geotechnical addendum
The original 2023 survey sampled at 200 m intervals. Running sand is not
detectable at that spacing. The addendum recommends 50 m spacing on any
remaining unsurveyed length, including all of South Ward.
""",
"08-risk-register.md": """# Risk register extract
R4 Rail access delay -- likelihood HIGH, impact HIGH, owner Harriet Okonjo.
R7 Cost overrun -- likelihood HIGH, impact MEDIUM. Mitigation: value engineering
in South Ward. R9 Ground conditions -- likelihood MEDIUM, impact HIGH; note
added 21 January 2025 that this risk "has materialised in Central Ward".
""",
}
for name, text in DOCS.items():
    (CORPUS / name).write_text(textwrap.dedent(text).lstrip())

RESEARCH = [
 {"id": "res1",
  "q": ("Using only the documents in this directory, explain why the Thornbury "
        "project's completion date moved, and state the old and new dates. Cite the "
        "filename for every factual claim."),
  "must": ["31 October 2025", "28 February 2026"],
  "must_files": ["01-charter.md", "06-board-minutes-jan.md"],
  "credit": ["running sand", "rail"]},
 {"id": "res2",
  "q": ("Using only the documents in this directory, the November and January board "
        "minutes disagree. Identify the disagreement, say which document supersedes "
        "which, and name the evidence that explains it. Cite filenames."),
  "must_files": ["05-board-minutes-nov.md", "06-board-minutes-jan.md"],
  "credit": ["07-geotech.md", "08-risk-register.md", "running sand"]},
]
(CORPUS / "questions.json").write_text(json.dumps(RESEARCH, indent=1))
print(f"corpus -> {len(DOCS)} docs, {len(RESEARCH)} questions")
