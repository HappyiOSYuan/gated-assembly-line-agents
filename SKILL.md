---
name: gated-assembly-line-agents
description: Workflow for one lead agent working with two executor agents (coder and designer) on a request. Design starts with 2–3 directions, the user picks one, then the full set is drawn; the coder works from a written brief inside an isolated scope; the lead reviews the diff and verifies with the user on a device, simulator or browser. Models and CLIs are not locked in — swap them in config.sh. Use when the user says "have the designer / coder do it", "follow the workflow", "give me directions", "dispatch a task", "acceptance check", or when the project has an AGENTS.md role table.
---

# Lead + Coder + Designer Workflow

This skill is written for the **lead** (usually the agent you are talking to). The coder and designer roles are played by external CLIs launched with `scripts/run_role.sh`; who plays each role and on which model is set in `config.sh`. With only one model, see section 8.

Chinese version: `SKILL.zh-CN.md`. Templates and references are currently in Chinese; models follow them fine.

## 1. Roles and boundaries

| Role | Does | Does not |
|---|---|---|
| Lead | Locates code, writes briefs, reviews diffs, runs check scripts, verifies screenshots, talks to the user, tracks progress | Edit product code (fast-lane small fixes may be an exception if the project allows; docs and tooling scripts are fine); invent design directions for the designer |
| Coder | Edits code per the brief, builds, self-checks, writes a short report | Make design decisions; touch files outside the task scope |
| Designer | HTML mockups, motion demos, `handoff.md` | Edit product code; write anywhere except the design folder (default `DesignMockups/<task>/`, ideally ignored by version control) |

Principle: **the user decides, the lead gatekeeps, executors execute.** The lead adds value by locating precisely, writing clear briefs and reviewing strictly — not by doing the work itself.

## 2. First-time setup in a project

**Follow `references/onboarding.md`**: inspect the project first, ask at most 4 questions you could not answer yourself (all at once), then write the config, build summary and rule scripts this project lacks, verify them on the spot and dispatch the first task. The details of each item are below.

1. Copy the config: `cp config.example.sh <project>/.sop/config.sh` and fill in the coder/designer adapter and model. Adapters live in `scripts/adapters/`; to add one, follow `scripts/adapters/README.md`.
2. Health check: `scripts/run_role.sh --probe coder` and `--probe designer`. Both must answer `OK`.
3. Create `AGENTS.md` at the project root (every agent reads it): role table + project rule index + per-task wrap-up checklist. Template: `examples/ios-uikit-swiftui/AGENTS.excerpt.md`. Project rules are written in one place only; AGENTS.md only indexes them.
4. Isolation follows the version control: **git** = one branch (or worktree) per task, merged through a PR, so the branch diff is the scope; **svn** = `scripts/scope.py` snapshots + changelist, because several tasks share one working copy. `scope.py` still works in git when you need a file list, but it is not required there.

5. Two pre-dispatch gates live in `run_role.sh` and work with any lead: the 3rd dispatch of the same coder brief within 7 days, and (svn) a coder dispatch without a fresh `scope start`, are refused with exit 5. How each lead CLI dispatches, runs things in the background and asks the user: `references/lead-cli.md`.
6. Optional, when the lead is Claude Code and dispatches sub-agents: turn on the dispatch hook `scripts/hooks/dispatch_guard.py` in the project's `.claude/settings.json` (registration in the script header). It sees both script dispatches (Bash) and sub-agent dispatches (Agent / Task; register it with matcher `Bash|Agent|Task`). In an svn working copy it denies a coder dispatch that has no fresh `scope start` (git projects skip this; `--scope on` forces it); everywhere it asks the user before the 3rd dispatch of the same brief in one session, so the circuit breaker no longer depends on the lead remembering it. Projects with their own dispatch script add `--coder-re`; a different snapshot folder goes in `--scope-dir`.

## 3. Main flow

### Pick the lane first (match process weight to risk)

| Lane | Typical request | Steps to run |
|---|---|---|
| **Fast** | ≤2 files, clear root cause, no UI structure change (bug fix, copy/param tweak) | ① locate → short brief (or direct small fix if project allows) → `review_diff.py` → ⑨ wrap-up |
| **Standard** | Feature work, API integration, refactor / rewrite without redesign | ① locate → ⑤ brief → ⑥ code → ⑦ review (+ logic self-check) → ⑧ acceptance → ⑨ wrap-up |
| **Full** | New screen, new visuals, major redesign, "improve the design" | Full flow ① → ⑨ (direction gate + 6-dimension rubric + worst-case UI stress test) |

```
request → [Fast / Standard / Full] → ① locate → ② design (Full) → ③ direction gate → ④ full set
        → ⑤ brief → ⑥ code → ⑦ review → ⑧ acceptance → ⑨ wrap-up → (⑩ module doc)
```

① **Locate**: use scripts first (references, call sites, the old implementation) and produce "which files, which lines, which existing implementation to copy". Wide searches go to a script with summarized output, not to a model reading files one by one (see `references/token-saving.md`).

② **Design** (only when the UI changes): write a design brief (`templates/design-brief.md`) with the user's own words, files to read, hard constraints and deliverables. **The lead does not write design ideas**; the designer decides and explains its reasoning in the handoff. If the designer runs headless and cannot run commands, the lead exports what it needs (icons, screenshots, the old page's text) into the design folder beforehand.

③ **Direction gate** (new visuals, major redesigns, any "improve the design" request): the designer first writes the **design thinking** at the top of `directions.md` (restate the need, the four form questions, one direction card per direction, an overreach check), then draws thumbnails. The first round delivers only 2–3 directions that genuinely differ, each with about 3 thumbnail screens and 2–3 sentences on trade-offs (`templates/directions.md`). The lead checks design thinking plus dimensions 0–1 (`references/design-review.md`), presents the options and **stops** until the user picks. Then record the user's exact words in `direction-approved.md` (`templates/direction-approved.md`). Small revisions (rev) skip the gate. When redesigning a page that is **already shipped**, keep its skeleton and information order; directions differ only in visual hierarchy. Details: `references/design-gate.md`.

④ **Full set**: all artboards for the chosen direction plus `handoff.md`. After delivery, run `scripts/design_lint.py <design dir> [--base <previous mockup>] [--source <old code>]`; errors must be 0. Take **one** screenshot of the key artboards, score the deliverable on the 6-dimension rubric (`references/design-review.md` — state only violated standards and numbers, never invent design fixes), send back for a rev if needed, and show the user once it passes.

⑤ **Brief** (`templates/brief.md`): goal, scope (down to files and line numbers), which existing implementation to copy, key points, relevant entries from `.agents/MEMORY.md` (`scripts/memory_check.py --match`), what not to do, wrap-up commands. A good brief lets the coder start without exploring the project. See section 5. When the project has a spec bundle from a requirements tool (pages, APIs, notes, test cases): a new module starts from the bundle and follows its kickoff instructions, the direction gate still applies; if the bundle carries test cases (e.g. `tests.json`), copy the relevant ones (id + given / expect) into the brief. Notes in the bundle reach the tests only after they land on a field (calc, display, state, action): calc / display with examples become automatic cases, the rest go to "manual checks".

**Say who does what before dispatching**: once the work is split, list one line per task, "task → who (which CLI / sub-agent) → which model", then go ahead and dispatch; **do not wait for an answer**. The default is `config.sh`. If the user wants a change: another model of the same CLI is `run_role.sh … -m <model>`; another CLI means editing `config.sh`.

⑥ **Code**: svn: `scope.py start <task>` → dispatch → `scope.py end <task>`; git: create the task branch / worktree → dispatch. Dispatch = `run_role.sh coder -f brief.md` or a sub-agent (A2). Launch it with the lead agent's own background-task feature (visible in the terminal, notifies on completion) — **never** detach it with `( cmd & )` or nohup. **Small fixes resume the same session**: for minor fixes after a review or acceptance rejection, run `run_role.sh coder --resume <previous log> -f <fix-notes.md>` (same for the designer; for sub-agents see `references/lead-cli.md`) and list only what to change, without rewriting the brief. Start a new session with a full brief when the direction changed, the problem is unrelated to its earlier work, you need an independent view (review, parallel options), the session is long enough to have been compacted, or the circuit breaker made you re-plan. A resumed run is still a round and counts against the original brief; no script counts resumed sub-agents, so the lead counts those. Queue tasks serially; never run two coding tasks in the same working copy at once. Every run is bounded: past `CODER_TIMEOUT_MIN` / `DESIGNER_TIMEOUT_MIN` it is killed, exits 124 and logs "unfinished · timeout" to `leader-handoff.md` — split the brief or find where it hung, don't just rerun. If the executor itself committed, moved a branch or pushed, it exits 3 (it must never do so); the lead's own git actions during the run only print a note. A run that ends without any output exits 4: read the log, then re-dispatch. A refused dispatch (circuit breaker or no scope snapshot) exits 5: follow the message; for the breaker ask the user first, and only after they agree re-run with `--approved "<the user's own words>"` — never make that quote up. The report's first line is a status: done / partial / **blocked**. Blocked means the brief didn't match the code — go back to ① and fix the brief; it does not count as a review round. Blocked, partial, timeout and unauthorized-commit runs are logged to the handoff file automatically and counted by `gate_report.py stats` — many blocked runs are the evidence that briefs need an independent check.

⑦ **Review**: run `scripts/review_diff.py [paths]` first, then read only the flagged lines and the key logic (`references/review-checklist.md`). Focus on: lost content and error-branch parity (compare against the **original** version, not an intermediate one), out-of-scope edits, loading/empty/error states, and whether new files were added to version control and the build. For data parsing, parameter building, formatting or pagination changes, verify a lightweight unit test / CLI logic check before asking the user to build. If the project has unit tests, a pure-logic change gets tests named by case id, and they must all pass before moving on; let the install / handover script run the tests of every changed module that has them and refuse to build or install when they fail, so the rule does not depend on the lead remembering it. No test target is needed; see the review checklist. Which kind of test fits which change: `references/test-methods.md`. **Mutation check** (`references/mutation-check.md`): once tests pass, break 3–5 key decisions (money, parsing, parameters, permissions, data writes, counting) in a copy and rerun; if no test fails, add one. Skip it in the fast lane and for UI-only changes. **Spec review** (`templates/spec-review.md`) for a new module without a spec bundle, or a change driven by a new version of the API doc: a fresh read-only session checks the code against the **original** doc plus the user's rulings, rule by rule, and never sees the brief — a rule dropped while writing the brief is invisible to a review that uses the brief as its standard. The lead verifies each finding before dispatching a fix. Skip it for ordinary small changes. Before acceptance on rewritten lists, details or forms, run a worst-case data stress test (`references/ui-stress-test.md`). Recurring bugs found in review should also be fed back into project rules or `.agents/MEMORY.md`.

⑧ **Acceptance** (`references/runtime-verify.md`): before handing over, the lead gets the runtime ready itself — boot the simulator / device, install the fresh build, launch the app; "no simulator is running" is not a reason to stop and hand over (ideally the install script boots one). If the project has `.sop/checks.json`, run `scripts/checks.py` first and paste its result table into the self-test checklist. If the project has UI automation, run the module's UI tests before handing over, attach the result list and screenshots, and send failures back to the coder. Login, org selection and anything else needing an account is done by the user, once, on a dedicated test device — the AI never touches or stores credentials, and a test that hits the login page stops and asks the user to log in. Stub the module's APIs; any write-like API without a stub is blocked and never reaches the real server. The UI test project can live on its own (driving the installed app by bundle id), so the main project stays untouched; stubs are injected when the test launches the app and never ship. Sign simulator builds locally the way the IDE does — with signing disabled the build has no keychain entitlement, the login token is never stored and every install asks for a new login. Then hand over a **self-test checklist** (`templates/self-test.md`) instead of "please check everything". Go through every check the task has (spec bundle cases, manual checks, the brief's acceptance points) and mark each as **verified by AI** (with evidence: unit-test id, UI-test screenshot, build result, point-by-point comparison with the design; flag any that relied on stubs) or **needs a human** (with the reason). The user looks only at the "needs a human" rows plus 1–2 random "verified" rows as a calibration sample. A row counts as verified only when its expected result comes from a source the AI did not write (spec bundle, the user's rulings, the API doc); otherwise it is "needs a human". When the user opens a page, take one screenshot, compare it with the design point by point and state the verdict. For anything the user reports, find the root cause before dispatching a fix, then apply the ratchet below.

**Testing moves from the user to the AI, step by step.** The user's job shifts from running checks to three things: defining what is correct (rulings, spec bundles), checking what the AI cannot or should not check, and sampling the AI's verified rows. Who checks a row is decided by cost and stakes, not only by what the AI can do: taste and final visual sign-off, real-device hardware, real accounts and login, real backend data, unclear requirements, and money / data writes / irreversible actions stay with the user; so does a one-off tweak where the user's 5-second look is cheaper than writing a test. **Ratchet**: every problem the user finds is classified "could the AI have tested this?" — if yes, add the unit / UI test in the fix round so that class never needs the user again; if no, record the category. **Measure** at review time with `gate_report.py rounds --list`: user-found problems the AI could have tested, the number of "needs a human" rows per handover (both should fall), and the miss rate in the calibration sample (should stay low; if it rises, fix the tests before cutting human checks). Never drop the sample to zero: a shrinking list proves nothing without it.

⑨ **Wrap-up**: list the changed files (added/modified/deleted) and their changelist/branch, the rules used, the build result and anything left undone. Do a quick retrospective: write any new pitfall, user ruling or convention into `.agents/MEMORY.md` and run `scripts/memory_check.py` (`references/memory-and-handover.md`). When the user corrected an agent, also check the project's rule ↔ enforcer table (`templates/rule-enforcers.md`): a rule that already existed but is enforced only by prose is a repeat — raise it to a lint or script in the same change. If the task changed the workflow itself (this skill's SKILL, scripts, templates or references), add a dated entry to `CHANGELOG.md` (English + 中文). **The user commits**; the lead never does.

⑩ **Module doc** (only when the user names a module): after the whole module is accepted, add a PRD-style summary (APIs, business rules, flows, known issues). The lead creates the skeleton, the coder fills it from code only with `file:line` citations, the lead spot-checks. Details: `references/module-doc.md`.

## 4. When to ask the user and when to just do it

- Must ask: design direction, scope changes, deletions or other irreversible actions, and choices between reasonable options whose costs differ a lot.
- Just do it (and mention it in the report): choices with an established convention, facts you can look up in the code, small fixes inside a revision.
- Ask only the one question that actually blocks you, and give a recommended option.

## 5. Writing a brief

- **Locate before dispatching**: give `file:line` and the symbol to change. Vague tasks send the coder exploring the whole project, which is slow and expensive.
- **Give a model to copy**: "follow `X.swift` L52–125" is more precise than ten lines of requirements.
- **Content parity**: for rewrites and redesigns, require a line-by-line check of displayed text against the original version — nothing added, nothing dropped.
- **Name only 1–3 relevant rules**; don't paste the whole rulebook.
- **Any code change gets one incremental build** (only the changed module, via a summary script that prints only errors); a failing build never goes to the user. The user only checks runtime behaviour — they are not the compiler. **No new compiler warnings in the changed files**: the summary script reports only warnings in changed files that are not in the baseline; any such warning blocks the handover (the install script should refuse too). The baseline changes only with the user's OK.
- **Grant permissions up front**: if the task needs to start / restart a program, use real data or change the local environment, confirm the user has agreed before dispatching and list it under "已授权" (authorized) in the brief. List only what the user really agreed to; committing and pushing are never on the list.
- **Set a verification budget**: each check passing once after the last edit is enough; after a fix, rerun only what failed or was affected.
- **Spell out the wrap-up commands**: check scripts, errors must be 0, report format (≤10 lines + table of changed files + differences from the design).

## 6. Working discipline

- After every dispatch, tell the user how long it will take (based on measured run times).
- Read only the end of a log (the report), never the full log.
- Take one screenshot that covers the key area.
- Report in the user's language: conclusion first, then what the user needs to do.
- Keep one source of truth for project memory (`.agents/MEMORY.md`, ≤150 lines, tagged bullets); look up past user rulings with `scripts/session_search.py` instead of guessing; prune stale rules/skills periodically with `scripts/memory_check.py --audit-rules`.
- In long sessions, suggest a new session after each finished request.
- **Circuit breaker**: if the same stage fails review twice in a row (2 revs or 2 code fix rounds), stop — do not dispatch a 3rd blind retry. First **attack the premise** (from pstack): write down the one sentence both failed fixes assumed, and test it with an observation that would come out differently if it were false (log, breakpoint, view hierarchy). Only then re-plan, revert broken edits, or escalate to the user.
  - **Same behaviour class counts too**: a second bug in the same module and the same kind of behaviour (back / save / refresh / delete …) is round 2 even if it looks like a new task. Before fixing, write a **state table** (each screen × each action → data kept / rolled back / deleted), get the user's OK, and fix all paths at once instead of patching one path at a time.
- **Prune gates with data**: count rounds and leaks from the lead transcripts, not from lines the lead writes by hand (since 2026-12-18 the per-task "rounds N · found by" acceptance line is no longer required: self-reported lines were often back-filled days later and written inconsistently, and reviews ended up using the transcripts anyway). At review time run `gate_report.py rounds --list` and judge each round from the user's own words as leak / taste / new request; `runs` shows how often each gate ran and flagged. After 1–2 weeks, drop gates that never catch anything and reinforce the step that leaks most; **add no new process rules until that data exists**.
  - **Diagnose with evidence** (`scripts/gate_report.py`, no LLM): `stats` tallies the records in the handoff file (old acceptance lines plus the blocked / timeout / unauthorized-commit lines scripts write automatically); `session [id]` reads one lead transcript and lists skipped gates (no `review_diff` / `design_lint` / build before handing to the user, no `scope start`), leaks (user rejections, with the gates that ran and missed) and breaker violations (same brief dispatched ≥3 times), each with a `session#index` for `session_search.py --around`. `runs [--project …] [--since …]` counts, across sessions, how often each check script ran and how often it flagged a problem (non-zero exit or error output): a gate that runs a lot, never flags and costs real time or tokens is a pruning candidate for the user. `rounds [--project …] [--list]` counts rounds from the transcripts instead of the lead's memory (each dispatch is a round; the user's next message marks reject / accept / unclear); `--list` prints each round next to the user's own words for judging leaks vs taste vs new requests. Run `runs` and `rounds` before pruning gates; run `session` when a task took ≥3 rounds or the user says "why did this slip through". Findings are leads, not verdicts — check the transcript before changing a rule.
- **Keep it small**: cap AGENTS.md (e.g. 140 lines) and move details into skills/rules when it grows; keep only the last 7 days in the handoff file (`scripts/handoff_rotate.py`); run the rules audit after every milestone.
- Before dispatching, skim `references/pitfalls.md`.

## 7. Swapping models or tools

- Change model: edit `CODER_MODEL` / `DESIGNER_MODEL` (and `*_FALLBACK`) in `config.sh`; no doc changes needed. Set `SOP_FORCE_FALLBACK=1` to skip directly to the fallback model when the primary quota is exhausted.
- Change CLI: edit `CODER_ADAPTER` / `DESIGNER_ADAPTER`; for a new CLI write a ~30-line adapter following `scripts/adapters/README.md`.
- Swap or temporarily hand over the lead: any agent that can read files, run scripts and look at images can act as lead. When the primary lead runs out of quota, run `scripts/takeover_lead.sh` and share `$SOP_HOME/leader-handoff.md` between both leads (`references/memory-and-handover.md`).

## 8. With only one model

The three roles are a **division of labour**, not three different models.

**A. Same model, separate sessions (recommended)**: set coder and designer in config to the same CLI and model (e.g. both `claude` or both `codex`). Each `run_role.sh` call starts a fresh session by default (`--resume` continues the executor's own earlier session) that sees only the brief, never the lead's context. The author and the reviewer stay in separate contexts, so the review still means something, and an unclear brief shows up immediately.

**A2. Sub-agents (no CLI needed; a regular dispatch method only when Claude Code is the lead)**: other leads always use `run_role.sh`, because nothing can gate or count their sub-agent dispatches. With Claude Code's Agent tool, hand the brief to a sub-agent instead of `run_role.sh` — no `config.sh` needed, and the sub-agent may use a different model (e.g. a cheaper one for code). It starts with a clean context and sees only the brief, giving the same separation as A. Requirements: pass only the brief (not a fork that inherits the lead's context); name the brief `tasks/code-*.md` / `tasks/design-*.md` and give its path in the prompt (or say "coder" / "designer" in the description), so `dispatch_guard.py` and `gate_report.py` count it as a coder / designer round; when it finishes, the lead reviews as usual. (OpenSvn, 12-15 → 12-21: 71 coder and 28 designer dispatches went this way, 7 through scripts.)

**B. One session plays all three roles (no CLI needed)**: no `run_role.sh`, no `config.sh`. The lead does everything in order but keeps every gate:
1. During design, write only files in `DesignMockups/`; after presenting directions, **stop and wait for the user to pick**.
2. Before coding, write the brief (`templates/brief.md`), then follow it strictly; note out-of-scope problems instead of fixing them.
3. After coding, run `review_diff.py` and `design_lint.py`, self-review against `references/review-checklist.md`, then hand over for acceptance.
4. When switching roles, say so explicitly ("now acting as coder on brief X") so the user can follow.

Cost: in mode B the reviewer is the author and is likely to miss its own mistakes, so the script checks and the user's acceptance matter even more.

**What you get depends on where the lead runs**:
| Lead runs in | In A2 / B mode |
|---|---|
| A coding agent that can read/write files and run commands (Claude Code, Cursor, Codex …) | Everything works: `scope.py`, `review_diff.py` and `design_lint.py` need only Python and git/svn |
| Web chat with no file access | Process only (direction gate, brief template, review checklist); scripts can't run, checks are done by hand |

## 9. Where it fits, and what it costs

**Good fit**: product work with a UI that someone accepts by hand (app / web pages, forms, lists, redesigns); changes that go into version control and get maintained; a user willing to spend time at the direction gate and at acceptance.

**Poor fit** (just do it, or use the fast lane only):
- One-off scripts, data processing, quick investigations: no direction to choose, nobody to accept.
- Folders without version control: `scope.py` and `review_diff.py` rely on git/svn to find the change set; without it only the manual checklist is left.
- Pure exploration or prototypes: speed matters more, and three gates multiply the cost of each try.
- A user who can't build or can't look at a device: step ⑧ can't happen, so half the process is gone.

**Costs**:
- **Slower**: the full lane stops at least twice for the user (direction gate, acceptance); brief, review and wrap-up are extra steps. Even a fast-lane fix needs locating plus `review_diff.py`.
- **More tokens**: every coder/designer call is a fresh session that re-reads the brief and the relevant code; the lead's diff review and screenshot checks add more. `references/token-saving.md` reduces this, but not to the level of one agent editing directly.
- **Setup and upkeep**: multi-CLI mode means installing, logging in and probing each CLI, filling `config.sh`, and writing `AGENTS.md`; quotas, CLI upgrades and changed error formats mean maintaining the adapters.
- **The user has to take part**: picking directions, building (per project convention), on-device acceptance and committing are all the user's; when the user is away, work stops.
- **Rules pile up**: every mistake tempts a new rule and the workflow gets heavier. Keep it in check with the AGENTS.md line cap, `memory_check.py --audit-rules`, and pruning gates by data.

**Limits** (what the process can't catch):
- The scripts are static checks (stats, leftovers, out-of-scope files, mockup rules); they can't tell that business logic is wrong; unit tests and spec review (⑦) catch part of it, but not rules nobody wrote down.
- Screenshot acceptance covers only the screens and data you looked at; worst-case data stress tests cover some of the rest, not all.
- Results are capped by the quality of the brief and the strictness of the lead's review; a wrong brief gets implemented faithfully.
- Single-session mode B reviews its own work (see §8), the weakest form of independence.

## File index

| Path | Purpose |
|---|---|
| `config.example.sh` | Role → adapter / model / fallback models / folders |
| `scripts/run_role.sh` | Launch the coder or designer; auto-falls back to the next model when quota runs out; per-run timeout; `--resume` continues the last session for small fixes; flags commits/pushes made during the run; `--probe` health check |
| `scripts/adapters/*.sh` | How to call each CLI and how to recognise its quota errors |
| `scripts/scope.py` | Snapshot before/after a task; put this task's changes on a changelist (svn) or list them (git) |
| `scripts/review_diff.py` | Diff pre-review: change counts, untracked new files, debug leftovers, out-of-scope files, pluggable project rules, automatic memory check |
| `scripts/design_lint.py` | Mockup self-check: anti-template decoration, external assets, dark mode, ease-in, text parity |
| `scripts/memory_check.py` | Check `.agents/MEMORY.md` (line cap, `[tag]`, near-duplicates, dead paths) and `--match` relevant entries for briefs |
| `scripts/session_search.py` | Search past local session transcripts without an LLM to verify previous user rulings |
| `scripts/gate_report.py` | Gate diagnosis without an LLM: `stats` over handoff records (old acceptance lines, blocked / timeout), `runs` counts runs vs flags per check script across sessions, `rounds` counts rounds and rejections from transcripts, `session` lists skipped gates / leaks / breaker violations in a lead transcript |
| `scripts/hooks/dispatch_guard.py` | Claude Code PreToolUse hook on script and sub-agent dispatches: in svn, denies a coder dispatch without a fresh `scope start`; asks the user before the 3rd dispatch of the same brief in a session |
| `scripts/dispatch_log.py` | Dispatch log `$SOP_HOME/events.jsonl` and the two pre-dispatch gates (breaker, svn scope); called by `run_role.sh`, works with any lead |
| `scripts/dispatch_roles.py` | Shared helper: tells coder / designer sub-agent dispatches apart and whether a folder is git or svn |
| `scripts/takeover_lead.sh` | `--start` opens a lead session with `LEAD_CLI`; otherwise launch a backup lead CLI with `leader-handoff.md` when the primary lead runs out of quota |
| `scripts/flow.py` | Progress view for the user (reads session logs and the dispatch log, nothing for the lead to record): which dispatches / background tasks are running, for how long, a rough time left, what just finished; keep `--watch` open in another terminal tab |
| `scripts/handoff_rotate.py` | Keep only the last N days (default 7) in the handoff file and archive the rest; run before taking over as lead |
| `templates/` | Coder brief, design brief, directions (with design thinking), direction approval, report, spec review, self-test checklist, module doc, rule ↔ enforcer table |
| `references/` | Project onboarding, per-lead notes, direction gate, design review rubric, review checklist, worst-case UI stress test, runtime verification, memory & handover, token saving, pitfalls, module doc |
| `examples/ios-uikit-swiftui/` | Setup example from a real iOS project |
