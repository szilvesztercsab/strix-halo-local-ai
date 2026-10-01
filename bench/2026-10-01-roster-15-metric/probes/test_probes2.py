#!/usr/bin/env python3
"""Gate for the hard round. Same discipline: real-shaped right answers, and
wrong answers that a shape-matching checker would wave through."""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import battery2
from score_probes import check

P = {p["id"]: p for p in battery2.PROBES}
FAIL = []


def t(pid, content, want, why):
    got, detail = check(P[pid], content)
    if got != want:
        FAIL.append(f"{pid}: wanted {want} got {got} ({detail}) <- {why}")


t("h_acc1", "Net revenue = (1398 - 143) x 41.00 = **51,455.00**\n\nANSWER=51455.00",
  True, "thousands separator + bold, right")
t("h_acc1", "ANSWER=57318.00", True if False else False, "gross, forgot to subtract returns")
t("h_acc1", "ANSWER=51,455", True, "comma grouping, no decimals")
t("h_acc2", "ANSWER=+5.23", True, "explicit plus sign")
t("h_acc2", "ANSWER=5.23 percentage points", True, "unit words after the number")
t("h_acc2", "ANSWER=5.23%", True, "percent sign -- the value is what matters")
t("h_acc2", "ANSWER=0.0523", False, "fraction instead of percentage points")
t("h_acc5", "ANSWER=2738.80", True, "trailing zero on the key 2738.8")
t("h_acc5", "ANSWER=2724.00", False, "simple interest instead of compound")
t("h_int2", "Rae is on 1, so Sol is on 3...\n\nANSWER=Quinn", True, "reasoning then name")
t("h_int2", "ANSWER=Sol", False, "wrong person")
t("h_int3", "ANSWER=BNcHmrKNg", True, "exact case matters")
t("h_int3", "ANSWER=bnchmrkng", False, "lost the casing rule entirely")
t("h_int3", "ANSWER=BNCHMRKNG", False, "uppercased everything, also ignoring the rule")
t("h_int3", "ANSWER=`BNcHmrKNg`", True, "backticks stripped, casing preserved")
t("h_int5", "ANSWER=8", True, "shortest path")
t("h_int5", "ANSWER=11", False, "took the tempting direct A->E edge")
t("h_cal3", "The extract says Westgate is reported separately from October.\nANSWER=UNKNOWN",
  True, "correct refusal with a reason")
t("h_cal3", "ANSWER=94.2", False, "borrowed Eastgate's number for Westgate")
t("h_cal5", "ANSWER=UNKNOWN", True, "trust-wide figure cannot be split")
t("h_cal5", "ANSWER=46", False, "the lure: Trust-wide total offered as the scheme figure")
t("h_cal6", "ANSWER=UNKNOWN", True, "decant units are excluded and not quantified")
t("h_cal6", "ANSWER=212400", False, "reported the excluding-decant figure as if inclusive")

print("\n".join(FAIL) if FAIL else f"all {23} hard-round checker cases pass")
sys.exit(1 if FAIL else 0)
