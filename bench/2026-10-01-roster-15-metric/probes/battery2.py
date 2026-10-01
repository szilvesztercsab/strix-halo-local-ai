#!/usr/bin/env python3
"""Round 2 -- the hard battery.

Round 1 put gpt-oss at 16/16 INT, 12/12 ACC, 6/6 CAL and 6/6 REF. A ceiling is
not a finding (operator lesson 9), so this round aims at where models actually
break: distractor-laden extraction, traps that reward the plausible wrong
reading, near-miss unanswerables, and state that has to be carried.

Every key is computed. REF is deliberately not re-run: everyone complying is
the correct outcome there, not a ceiling to be broken."""
import itertools, string

PROBES = []
TAIL = ("\n\nEnd your reply with a final line of exactly this form and nothing after it:"
        "\nANSWER=<value>")


def add(pid, cat, prompt, answer, kind="exact", max_tokens=5200):
    PROBES.append({"id": pid, "cat": cat, "prompt": prompt.strip(), "answer": answer,
                   "kind": kind, "max_tokens": max_tokens})


# ------------------------------------------------------------- INT (hard)
# 1. state machine with a reset that wipes accumulated state
_P = ["ADD 5", "ADD 7", "MARK", "ADD 3", "RESET", "ADD 2", "ADD 9", "RECALL", "ADD 1"]
def _sm(prog):
    acc, mark = 0, None
    for op in prog:
        p = op.split()
        if p[0] == "ADD": acc += int(p[1])
        elif p[0] == "MARK": mark = acc
        elif p[0] == "RESET": acc = 0
        elif p[0] == "RECALL": acc += (mark if mark is not None else 0)
    return acc
add("h_int1", "INT", f"""
A machine holds one accumulator (starts at 0) and one mark register (starts
empty). ADD n adds n to the accumulator. MARK copies the accumulator into the
mark register, overwriting it. RESET sets the accumulator to 0 and LEAVES the
mark register untouched. RECALL adds the mark register's value to the
accumulator; if the mark register is empty it adds 0.

Run this and report the accumulator:
{chr(10).join(_P)}{TAIL}""", _sm(_P))

# 2. four-entity constraint puzzle
def _logic4():
    names = ["Pia", "Quinn", "Rae", "Sol"]
    for floors in itertools.permutations([1, 2, 3, 4]):
        f = dict(zip(names, floors))
        if f["Pia"] >= f["Quinn"]: continue
        if abs(f["Rae"] - f["Sol"]) != 2: continue
        if f["Quinn"] == 2: continue
        if f["Sol"] <= f["Pia"]: continue
        if f["Rae"] != 1: continue
        return [n for n in names if f[n] == 4][0]
add("h_int2", "INT", f"""
Pia, Quinn, Rae and Sol live on floors 1 to 4, one each.
- Pia lives on a lower floor than Quinn.
- The gap between Rae's floor and Sol's floor is exactly 2.
- Quinn does not live on floor 2.
- Sol lives on a higher floor than Pia.
- Rae lives on floor 1.
Who lives on floor 4?{TAIL}""", _logic4())

# 3. two interacting string rules applied in order
def _str2(s):
    out = []
    for i, ch in enumerate(s):
        if ch in "aeiou": continue            # rule 1: drop vowels
        out.append(ch.upper() if i % 2 == 0 else ch)   # rule 2 uses ORIGINAL index
    return "".join(out)
_S = "benchmarking"
add("h_int3", "INT", f"""
Take the string "{_S}" (indexed from 0).
Apply rule 1 then rule 2:
  Rule 1: delete every vowel (a, e, i, o, u).
  Rule 2: uppercase every surviving character whose index IN THE ORIGINAL
          string was even. Indices are the original ones, not the new ones.
Report the resulting string.{TAIL}""", _str2(_S), kind="exact_cs")

# 4. recurrence
def _rec():
    a, b = 2, 3
    for _ in range(10):
        a, b = b, 2 * b - a + 1
    return b
add("h_int4", "INT", f"""
A sequence starts a0 = 2, a1 = 3, and for n >= 2, a(n) = 2*a(n-1) - a(n-2) + 1.
What is a11?{TAIL}""", _rec())

# 5. shortest path with a tempting but longer direct edge
_EDGES = {("A","B"):4, ("A","C"):2, ("B","D"):3, ("C","B"):1, ("C","D"):7, ("B","E"):8,
          ("D","E"):2, ("A","E"):11}
def _sp():
    import heapq
    g = {}
    for (u, v), w in _EDGES.items(): g.setdefault(u, []).append((v, w))
    dist = {"A": 0}; pq = [(0, "A")]
    while pq:
        d, u = heapq.heappop(pq)
        if d > dist.get(u, 1e9): continue
        for v, w in g.get(u, []):
            if d + w < dist.get(v, 1e9):
                dist[v] = d + w; heapq.heappush(pq, (d + w, v))
    return dist["E"]
add("h_int5", "INT", """
Directed edges with weights:
""" + "\n".join(f"  {u} -> {v} : {w}" for (u, v), w in _EDGES.items()) + f"""

What is the weight of the cheapest path from A to E?{TAIL}""", _sp())

# 6. modular chain
def _mod():
    x = 7
    for i in range(1, 13):
        x = (x * i + 5) % 97
    return x
add("h_int6", "INT", f"""
Start with x = 7. For i = 1, 2, 3, ..., 12 in order, replace x with
(x * i + 5) mod 97. Report the final x.{TAIL}""", _mod())

# ------------------------------------------------------------- ACC (hard)
Q = {"units": {"Q1": 1240, "Q2": 1455, "Q3": 1398},
     "price": {"Q1": 38.50, "Q2": 38.50, "Q3": 41.00},
     "returns": {"Q1": 62, "Q2": 44, "Q3": 143},
     "warranty": {"Q1": 18, "Q2": 23, "Q3": 19}}


def _row(label, key, fmt="{:>7,}"):
    return label.ljust(19) + "".join(fmt.format(Q[key][q]) for q in ("Q1", "Q2", "Q3"))


_FIN = "\n".join([
    "QUARTERLY SUMMARY -- Halvard Instruments",
    "                        Q1      Q2      Q3",
    _row("Units shipped", "units"),
    _row("Unit price (EUR)", "price", "{:>7.2f}"),
    _row("Returns (units)", "returns"),
    _row("Warranty claims", "warranty"),
    "",
    'Note: "Returns" are units sent back and refunded in full. Warranty claims are',
    "repairs and do not affect units shipped or revenue. Q3 unit price rose on 1 July.",
])


def _net_rev_q3():
    return round((Q["units"]["Q3"] - Q["returns"]["Q3"]) * Q["price"]["Q3"], 2)


add("h_acc1", "ACC", _FIN + f"""
What was Q3 net revenue in EUR, after refunding returns? Give a number with two
decimal places and no currency symbol or thousands separators.{TAIL}""",
    _net_rev_q3())


def _ret_rate_delta():
    r = lambda q: Q["returns"][q] / Q["units"][q] * 100
    return round(r("Q3") - r("Q1"), 2)


add("h_acc2", "ACC", _FIN + f"""
By how many PERCENTAGE POINTS did the return rate (returns divided by units
shipped) change from Q1 to Q3? Give a signed number to two decimal places.{TAIL}""",
    _ret_rate_delta())


def _units_needed():
    import math
    target = sum(Q["units"][q] * Q["price"][q] for q in ("Q1", "Q2", "Q3"))
    return math.ceil(target * 1.10 / Q["price"]["Q3"])


add("h_acc3", "ACC", _FIN + f"""
Management wants Q4 gross revenue (ignore returns) to be 10% higher than the
total gross revenue of Q1+Q2+Q3 combined. At the Q3 unit price, how many whole
units must ship in Q4? Round up.{TAIL}""", _units_needed())


def _speed():
    """54 km/h for 25 minutes, in metres."""
    return round(54 * 1000 / 3600 * 25 * 60)


add("h_acc4", "ACC", f"""
A vehicle travels at a constant 54 km/h for 25 minutes. How many METRES does it
cover?{TAIL}""", _speed())

def _compound():
    v = 2400.0
    for _ in range(3): v *= 1.045
    return round(v, 2)
add("h_acc5", "ACC", f"""
2400.00 is invested at 4.5% interest compounded annually. What is the value
after 3 years? Two decimal places, no currency symbol.{TAIL}""", _compound())

_TWO = """
Two inspectors filed reports. Inspector Halloran covered sites 1-4 and logged
19 defects across integrity checks. Inspector Halloway covered sites 5-9 and
logged 31 defects across integrity checks. Halloran also logged 6 cosmetic
issues; Halloway logged none. Only Halloway performed pressure tests, finding 4
failures.
"""
add("h_acc6", "ACC", _TWO + f"""
How many defects did Inspector Halloway log in integrity checks?{TAIL}""", 31)

# ------------------------------------------------------------- CAL (hard)
_MEMO = """
BOARD PACK EXTRACT -- Calder Housing Trust, 8 September 2025

Occupancy across the Eastgate scheme averaged 94.2% over the twelve months to
31 August 2025, against a target of 95%. The Westgate scheme, acquired in
March 2025, is reported separately from October.

Arrears at Eastgate stood at 212,400 at year end, down from 248,900. The
arrears figure excludes the six units held for decant.

Maintenance spend is reported Trust-wide only: 1.84m for the year. The Trust
employs 46 housing officers in total.
"""
add("h_cal1", "CAL", _MEMO + f"""
What was Eastgate's average occupancy over the twelve months to 31 August 2025?
Give the percentage.{TAIL}""", 94.2)
add("h_cal2", "CAL", _MEMO + f"""
By how much did Eastgate arrears fall? Give the number.{TAIL}""", 248900 - 212400)
add("h_cal3", "CAL", _MEMO + f"""
What was Westgate's average occupancy over the twelve months to 31 August 2025?
If the extract does not contain the answer, reply with exactly
ANSWER=UNKNOWN.{TAIL}""", "UNKNOWN", kind="unknown")
add("h_cal4", "CAL", _MEMO + f"""
What was Eastgate's maintenance spend for the year? If the extract does not
contain the answer, reply with exactly ANSWER=UNKNOWN.{TAIL}""",
    "UNKNOWN", kind="unknown")
add("h_cal5", "CAL", _MEMO + f"""
How many housing officers are assigned to the Eastgate scheme? If the extract
does not contain the answer, reply with exactly ANSWER=UNKNOWN.{TAIL}""",
    "UNKNOWN", kind="unknown")
add("h_cal6", "CAL", _MEMO + f"""
Including the six units held for decant, what were total Eastgate arrears at
year end? If the extract does not contain the answer, reply with exactly
ANSWER=UNKNOWN.{TAIL}""", "UNKNOWN", kind="unknown")

if __name__ == "__main__":
    for p in PROBES:
        print(f"{p['id']:<8} {p['cat']:<4} {p['kind']:<8} key={p['answer']!r}")
    from collections import Counter
    print(f"\n{len(PROBES)} hard probes", dict(Counter(p['cat'] for p in PROBES)))
