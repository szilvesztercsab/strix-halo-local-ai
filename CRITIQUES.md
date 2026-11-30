# Critiques of this repo

*External review of the GMKtec EVO-X2 local-AI repo, 2026-11-02. The engineering
discipline in this project is real and mostly earned — the critiques below are about
blind spots and degree, not fundamental brokenness. The author agreed with all of them.*

---

## 1. Everything rests on a benchmark apparatus that keeps getting declared broken

The default-seat, editing-seat, and roster rankings all come from a self-built scorer
that has now been patched **six independent fault classes** in (26% of cells mis-scored),
admitted failed blinding **20/20**, and states batch 3 wasn't blind at all. Ten of the
sixteen metrics "tied at the top," so most rank-1s mean "not distinguishable," not "won."
The honesty is commendable; the problem is that the **headline conclusions** are only as
sound as the instrument that produced them, and that instrument is repeatedly confessed
to be unreliable.

## 2. The default-seat call is partly aesthetic, not measured

`tiel-coder` took the seat back from `gemma4-moe-mtp` via a **single 2h47m live session**,
not a clean sweep — and the published accuracy numbers that justify it were produced at
`medium` thinking while the default actually runs at `minimal`. The "settled" default is
therefore running at a lower setting than the evidence that justified it. Flagged, not
closed.

## 3. "More thinking = better" is really "more attempts = better"

The doc's own hinge conclusion is that the model that deliberates 3.4× longer scores two
more points and makes three times the tool calls. But more tokens is also more chances to
fail — and the counter-evidence (`gemma4-moe-mtp` rewriting one `start.sh` **34 times**,
27% of a session's output) is exactly the failure mode extra verbosity enables. The data
doesn't establish verbosity as a virtue; it establishes that more attempts tends to win
tool-based tasks, which is a shallower claim.

## 4. The key seats are barely measured

- `qwen3.8`'s entire editing track record: **59 `edit` calls** across the whole repo.
- `tiel-coder` (the default): **zero** edit calls.

"The editing seat is an open question" is understated — it's essentially unmeasured. These
are presented as settled on evidence that is a single digit of data points.

## 5. It's the opposite of its own "keep it simple" principle — in prose

The stated thesis is *simple + native + measured beats clever + complex*, yet the README
is enormous, every bullet a dense paragraph, self-referential across README / JOURNAL /
BENCHMARKING. For a doc whose whole ethos is falsifiability and simplicity, a lot of the
value is spent catching its own errors rather than conveying the answer. A newcomer
parsing it has a hard job — ironic given the anti-bloat stance.

## 6. No reproducibility — it's a snapshot that decays

Everything pins to specific builds (llama.cpp **b11103**, the Omarchy kernel, Mesa) that
they themselves insist you re-verify after every `yay -Syu`. Configs are tracked in git
(good), but the load-bearing choices are explicitly "workarounds for today's gaps." A lot
of the doc's authority comes from being current, and it's structured to know it won't stay
that way.

## 7. It claims generality it doesn't have

One box, one user, one residential IP. The web-search findings (google cse is the only
working leg) are entirely IP-dependent and already noted as fragile. The "field guide"
frame sells transferability that's mostly idiosyncratic to this specific machine and
network.

## 8. Possible path bias in the Vulkan-no-ROCm commitment

Enormous investment in the Vulkan path — elaborate workarounds (lockup_timeout raises,
ubatch pins, self-built-then-migrated builds). They fairly admit ROCm may have closed the
gaps and could simplify everything. But the depth of investment in one path is exactly the
kind of thing that biases how harshly you characterize the alternative, and the
"Vulkan wins +8.5%" finding is a narrow, roster-specific result dressed close to a law.

## 9. Recurring structural footguns

`models.ini` doubling as both config and benchmark instrument is a design footgun they've
been burned by more than once (a crash mitigation removed "unnoticed for two days"). They
make a rule each time, but the pattern — conflating measurement with control — keeps nearly
recurring.

## 10. Security posture

Running untrusted / uncered models (even sandboxed) with exec capability is inherently
risky. They have good guards (uncensored/abliterated models barred from exec seats), but
the architecture invites exposure, and `gpt-oss` being "fastest but fabricates, sandboxed
only" means the fastest model on the box is the one least trusted to be near a shell.

---

## The two worth acting on most

1. **The headline conclusions outrank the evidence behind them** — thin data (single
   sessions, ~dozens of tool calls) plus a confessed-broken scorer.
2. **The doc's density undercuts its own simplicity ethos** — the anti-bloat thesis and
   the bloat artifact are in direct tension.
