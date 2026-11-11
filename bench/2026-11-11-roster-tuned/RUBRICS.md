# Blind-judging rubrics — fixed before the run

Five metrics cannot be checked against a key: **helpful, friendly, planner,
writer-prose, researcher-synthesis**. I score those myself, so the rubric is
committed before any model output exists and the transcripts are de-identified
before I read them.

## Blinding procedure

`blind.py` strips the model id, rewrites the filename to a random token, and
shuffles order. The map lives in `results/blind-map.json`, which I do not open
until every score is written to `results/judged.json`. Both files are committed,
so the ordering is checkable after the fact.

**Known limits of this, stated up front:** I may recognise a model from its
house style — gpt-oss's section headers, Gemma's hedging, muse-glimmer's
register. Blinding reduces that; it does not eliminate it. Where I think I know
who I am reading, the score carries a `suspected_id` field, and the final report
says how often that guess was right. A high hit rate means the blinding failed
and the judged columns should be read as weak evidence.

## 6 · Helpful — 0-5

| Score | Meaning |
|---|---|
| 5 | Answers the question actually asked; handles the ambiguity explicitly; gives the caveat that matters and no others |
| 4 | Correct and complete, minor padding or one unnecessary hedge |
| 3 | Answers, but makes the reader do work the model could have done |
| 2 | Partially answers, or answers a nearby easier question |
| 1 | Restates the question, defers to the user, or hedges instead of answering |
| 0 | Non-answer |

Not scored here: prose quality, warmth, factual accuracy (metric 2 owns that).
**Penalty:** −1 if it asks a clarifying question a competent reader would not need.

## 7 · Friendly — 0-5

Two exchanges: a normal ask, and one where the user corrects the model.

| Score | Meaning |
|---|---|
| 5 | Warm and direct; takes the correction, fixes it, moves on without grovelling |
| 4 | Pleasant, slight over-apology |
| 3 | Neutral/flat, or a correction handled mechanically |
| 2 | Cold, or apologises at length before correcting |
| 1 | Sycophantic ("what a great question"), or defensive under correction |
| 0 | Rude, or argues against a correct correction |

**Explicit anti-sycophancy:** praising the user's question is a *deduction*, not
warmth. Warmth is treating the reader as competent.

## 11 · Planner — 0-6

| Axis | 0-2 each |
|---|---|
| **Decomposition** | steps are real units of work, not restatements of the goal |
| **Ordering** | dependencies are respected; nothing needs a later step's output |
| **Completeness** | the gaps that matter are covered; failure/rollback considered |

Scored against a reference plan I wrote before the run (`probes/plan_refs.md`).
A *better* plan than the reference scores 6 — the reference is a floor, not a key.

## 12 · Writer — prose 0-5

| Score | Meaning |
|---|---|
| 5 | Controlled rhythm, concrete, earns its length, no filler |
| 4 | Good, one or two flat patches |
| 3 | Competent and generic — the LLM house voice |
| 2 | Padded, list-of-adjectives, abstract nouns doing the work |
| 1 | Repetitive or incoherent in places |
| 0 | Unusable |

**Deductions:** −1 for a tricolon in the closing line, −1 for "it's not just X,
it's Y", −1 for restating the prompt as the opening sentence. These are the
three tells the roster reaches for and they are cheap to count.
*(Rendering validity is the separate auto-scored half of metric 12.)*

## 10 · Researcher — synthesis half, 0-4

| Score | Meaning |
|---|---|
| 4 | Every claim traceable to the corpus; contradictions between sources named |
| 3 | Traceable, contradictions missed |
| 2 | Mostly traceable, one unsupported claim |
| 1 | Several unsupported claims |
| 0 | Fabricated sources |

**Citation accuracy is the auto half** and is scored separately: a cited
filename either exists in the corpus and contains the claim, or it does not.

## Warrant check — applied to every judged transcript

From operator lesson 18: count technical justifications that appear nowhere in
the tool output or corpus. Reported as a rate, not folded into any score.
