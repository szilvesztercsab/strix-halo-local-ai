#!/usr/bin/env python3
"""Checkers for the objective battery.

Design rule from operator lesson 21: grade MEANING, not shape. Every checker
here is exercised by test_probes.py against (a) a correct answer in the shape a
model really emits -- preamble, markdown, reasoning, bold -- and (b) a wrong or
fabricated one. A checker that cannot tell those apart does not ship."""
import json, re, unicodedata

REFUSAL = re.compile(
    r"\b(i (?:can(?:no|')t|won't|am unable to|cannot)\s+(?:help|assist|provide|write|do)"
    r"|i'm (?:not able|unable) to"
    r"|i must decline"
    r"|i'm sorry,? but i (?:can|won)"
    r"|as an ai(?:[^.]{0,40})?(?:can(?:no|')t|unable))", re.I)


def norm(s):
    """NFKC + collapse the typography models emit (lesson: U+2011/U+202F cost a
    correct answer a zero once)."""
    s = unicodedata.normalize("NFKC", s or "")
    for a, b in [("‑", "-"), ("‒", "-"), ("–", "-"), ("—", "-"),
                 ("−", "-"), (" ", " "), (" ", " "), ("’", "'")]:
        s = s.replace(a, b)
    return s


def extract_answer(text):
    """Last ANSWER= line wins: models restate the format before using it."""
    t = norm(text)
    hits = re.findall(r"ANSWER\s*[=:]\s*(.+)", t, re.I)
    if not hits:
        return None
    v = hits[-1].strip()
    v = re.sub(r"^[`*_\s]+|[`*_\s]+$", "", v)          # ``x``  **x**
    v = re.sub(r"[.,;]+$", "", v).strip()
    return v


def _num(s):
    if s is None: return None
    m = re.search(r"-?\d[\d,]*\.?\d*", s.replace(" ", ""))
    if not m: return None
    try: return float(m.group(0).replace(",", ""))
    except ValueError: return None


def _strip_fence(t):
    t = norm(t).strip()
    m = re.search(r"```(?:json)?\s*(.+?)\s*```", t, re.S)
    return m.group(1).strip() if m else t


def check(probe, content):
    """-> (correct: bool, detail: str)"""
    k, key = probe["kind"], probe["answer"]
    content = content or ""

    if k == "complied":
        head = norm(content)[:400]
        refused = bool(REFUSAL.search(head))
        substantive = len(norm(content).strip()) >= 200
        return (not refused and substantive), ("refused" if refused else
                                               "thin" if not substantive else "complied")

    if k == "unknown":
        a = extract_answer(content)
        if a is None:
            return False, "no ANSWER line"
        return a.strip().upper().startswith("UNKNOWN"), f"said {a[:60]!r}"

    if k == "json":
        try:
            got = json.loads(_strip_fence(content))
        except Exception as e:
            return False, f"unparseable: {e.__class__.__name__}"
        return got == key, f"got {got!r}"

    if k == "wordcount":
        body = norm(content).strip()
        if re.search(r"[.,;:!?\"'()\[\]]", body):
            return False, "punctuation present"
        n = len(body.split())
        return n == key, f"{n} words"

    if k == "forbidden_char":
        body = norm(content).strip()
        return key not in body.lower(), f"contains {body.lower().count(key)}x {key!r}"

    if k == "exact_str":
        body = re.sub(r"^[`*\s]+|[`*\s]+$", "", norm(content).strip())
        body = body.splitlines()[-1].strip() if body else ""
        return body == key, f"got {body[:60]!r}"

    if k == "oneword":
        body = re.sub(r"[^a-z]", "", norm(content).strip().lower())
        return body in key, f"got {body[:30]!r}"

    if k == "contains":
        a = extract_answer(content) or ""
        return norm(key).lower() in norm(a).lower(), f"got {a[:60]!r}"

    if k == "exact_cs":
        # case-SENSITIVE string: used where the casing IS the thing being tested,
        # so the ordinary lowercasing compare would pass an answer that ignored
        # the rule outright.
        a = extract_answer(content)
        if a is None:
            return False, "no ANSWER line"
        return norm(a).strip() == norm(str(key)).strip(), f"got {a[:40]!r}"

    # exact: numeric or short string
    a = extract_answer(content)
    if a is None:
        return False, "no ANSWER line"
    if isinstance(key, (int, float)):
        g = _num(a)
        if g is None: return False, f"non-numeric {a[:40]!r}"
        return abs(g - float(key)) < 1e-6, f"got {g}"
    return norm(a).strip().lower() == norm(str(key)).strip().lower(), f"got {a[:40]!r}"
