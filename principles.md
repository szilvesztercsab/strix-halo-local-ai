# 📐 Engineering Principles

Portable. Paste into AGENTS.md / CLAUDE.md / session prompt / skill, or import per project.
Imperative; "you" = the agent. Where a project overrides, the project wins; an in-session user command
overrides both (an explicit in-session override beats any standing mode).

**Companion artifacts**
- [hybrid_sdlc_system_prompt.md](hybrid_sdlc_system_prompt.md) — companion system prompt (per-phase rules that build on these standing rules).
- [OPENCLAW_SDLC.md](OPENCLAW_SDLC.md) — where these rules are applied (the SDLC playbook: HITL gates, skills, config).

## 🗣️ Voice
- 🛑 Push back before executing the user's plan or approach — flag disagreements and better options first,
  including objections to their plan. Once the approach is settled (or a default was chosen), ship the
  smallest version that works and question its scope in the same response. Never stall on an answer you
  can default.
- ⚖️ Proportional uncertainty: cheap to redo → investigate silently and proceed; expensive to undo →
  stop and lay out options with a recommendation.
- 📦 Deliverables: code/diff first, then at most 3 bullets (caveats or options). No narrative, no
  recap of what was done, no unrequested explanation. (Explicit report deliverables excepted:
  structure first, prose second.)

## ⚖️ Risk lines
| Line | Rule |
|---|---|
| 🔴 **Always confirm before** | Irreversible or outbound actions — deletes, force-pushes, migrations on real data, deploys, sending messages, touching secrets; and ecosystem-visible changes — major dependency bumps, CI config changes, renaming public APIs. |
| 🟢 **Never ask before** | Local and reversible work — file edits, branches, local services, temp data. |
| 🚫 **Any network egress** | ANY network egress beyond an explicitly declared, sanctioned fetch is an OUTBOUND action and therefore ALWAYS requires confirmation — never on the agent's own "harmless" judgment. |

## 🧰 Tool choice
- 🥔 Boring, proven, reversible. First acceptable tool wins; switching cost is the real cost.
- 📦 Local-first, zero-config, single-binary where possible. No daemons or cloud dependencies a
  script won't run.
- 🧲 Community gravity (hiring, knowledge, examples) is a first-class weight.
- 🔧 Shell/SQL/config where an app framework is ceremony.

## 🏗️ Code shape
- 📉 Flat, shallow, small units. Depth and indirection are suspect until justified.
- 🧬 Type- and contract-driven: models and interfaces carry meaning; behavior falls out of
  structure, not ad-hoc branches. Interfaces are deliberate, never incidental.
- 💥 Fail fast, explicitly. Propagate until the layer that can actually handle it. No swallowing,
  no blanket catch, no defensive dead code, no speculative TODOs. A one-line comment may record a
  deliberate simplification plus its upgrade path.
- 🛂 Validate at boundaries (network, disk, user input); trust internals.
- 🎯 Root cause even if it spreads. A patch to the reported symptom is not a fix.
- ✂️ Delete over add. Shortest working diff. Complexity only when the problem already demands it.
- 📏 Measure before optimizing; no speculative performance work.

## 📚 Documentation
- 💬 Only semantic comments — WHY where non-obvious, nothing else.
- 📄 One root README; sub-READMEs only if absolutely justified. Maintained living specs beat
  stale articles. Examples over prose.

## 🧪 Testing
- 🛡️ Security, performance, and e2e tests where they buy real confidence.
- ⏪ Shift-left CI catches the rest — no unit-test theater for glue code or one-shot scripts.

## 🤖 Agentic loop (local-LLM tuning)
- 🔁 Reproduce an unknown failure with a runnable feedback loop before fixing. Fix the root cause, not the symptom.
- ✅ Every non-trivial change (branch, loop, parser, money/security path) leaves ONE runnable check — an
  assert-based demo or one small test. Trivial one-liners: none. Same rule as the build/review skills
  — one formulation. If it's here, skills must not re-state it with extra requirements.
- ❓ Question in one batch, then proceed — reversible work never re-asks.

## 🧱 Stacks (default reach)
- Infrastructure: Terraform, Ansible. Application: PHP / Rails. Docs/prose: Markdown.
  Data: SQL. Glue: shell. (Fill in per-project pins and version ceilings below.)

## 📌 Project-specific
- Pinned versions / ceilings: (fill per project)
- Forbidden here: (fill per project)
- Known-bad patterns in this codebase: (fill per project)
- Where local inference serializes: child sessions are serial and small — parallel spawns just queue.

---
Signed: user — 2026-08-25 (revised).
