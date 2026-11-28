## Triage & Subagent Routing
- When a prompt is prefixed with `[SYSTEM DIRECTIVE: AUTOMATED TRIAGE ENFORCED]`, pass the evaluation task to `@triage-evaluator`.
- Do not attempt direct file edits until the `triage-evaluator` summary has been output and confirmed.

## Where the project rules live
- Commands, the architecture map, test tiers, CI, golden masters, the architecture diagram, recurring CI failures, file naming and script hygiene are in `documentation/CONTRIBUTING.md`. Read its sections 2 to 4 before changing `src/server/`, plan-file storage, the build subprocess, the frontend nav, tests or golden pins. The maintained design is `documentation/reference/CURRENT_SYSTEM_DESIGN_SPEC.md`; owner procedures are in `documentation/OPERATIONS_RUNBOOK.md`.
- This file holds only rules about how an assistant works. Project rules belong in `CONTRIBUTING.md`, not here.

## Design Specs & Implementation Plans
- For each phase/step/task of an implementation plan:
    - Include recommended model and effort
    - Estimate expected Claude Code usage:
        - approximate tokens needed, 
        - what's driving context size (file sizes, search scope, test-loop iterations), and 
        - whether it's light/moderate/heavy relative to a 5-hour session on my ProPlan.
- Flag any step likely to be disproportionately expensive (broad searches, large file reads, repeated test-fix cycles) and suggest ways to scope it down. 
- Give relative estimates, not fabricated token count. Include a note to check /usage against these estimates as the plan executes.

## Reading large files
A PreToolUse hook (`.claude/hooks/large_file_guard.py`) measures each file at call time and refuses a Read with no
`offset`/`limit` on any file of 1,500 lines or more. Check a size with `wc -l` before opening anything unfamiliar;
locate first with Grep, then Read with `offset`/`limit`. Plan, review and report documents under `documentation/`
can run to hundreds of KB: Grep for the heading, then Read the section.

## Before pushing, and CI
- Run `python tools/fast_gates.py` before every push; a PreToolUse hook (`.claude/hooks/pre_push_fast_gates.py`) blocks `git push` when it fails. The per-failure fixes are in `CONTRIBUTING.md` section 4.
- Docs-only changes never wait on CI: when every changed file is under `documentation/` or is a `.md` file, push and open the PR, then move on. Do not wait for, poll or re-run CI. Merge only when the user asks. If any code, test or tool file also changed, CI applies as normal.

## Writing files from scripts
Prefer the Edit and Write tools over scripts that rewrite files. Shell heredocs and `python -c` have written literal
backspace and NUL bytes where `\b`, `\0` or `\n` were meant, and mixed line endings. The full rules are in
`CONTRIBUTING.md` section 4 ("Script-written files"); the post-edit hygiene hook reports findings, and a finding is
fixed before anything else.
