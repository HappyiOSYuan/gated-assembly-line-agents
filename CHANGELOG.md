# Changelog

[English](#english) · [中文](#中文)

## English

### 2026-12-29 (4)
- **Case list: one more row, "leaving midway"** (`templates/brief.md`): tapping back or submit while still typing, or going to another page and coming back. In one app module, 3 of the 6 confirmed bugs that reached the user were of this kind, and no row asked about it.

### 2026-12-29 (3)
- **Which test fits which change** (`references/test-methods.md`, Chinese): a table from change type to test method, collected from five projects, with links to working examples. New in the workflow: random-input (property) tests, list-consistency checks, a throw-away real service, tests of the installed app, and a table of past bugs and the tests that guard them. Pick 1–2 per change; nothing is mandatory.
- **Spec review**: with more than 5 findings, a second fresh session tries to refute them before the lead verifies (`templates/spec-review.md`).

### 2026-12-29 (2)
- **One command for a project's checks** (`scripts/checks.py`, `.sop/checks.json`): runs build, tests and a smoke start, keeps going after a failure, and saves logs, the version and a result table to paste into the self-test checklist. A smoke check passes when the program is still running after N seconds and its output has none of the listed error texts. It reports only and blocks nothing. Reason: 24 of 334 coding rounds showed no check at all (not verified one by one).
- `gate_report.py` counts `checks.py` as a build and a test. It cannot see which commands were in the list.

### 2026-12-29
- **Mutation check** (⑦, `scripts/mutate.py`, `references/mutation-check.md`): after tests pass, break 3–5 key decisions in a temporary copy and rerun. In Tursi's own records, 24 of about 396 broken spots were real test gaps while every test was green. Code that fails to build is reported separately, not counted as caught. For bug fixes, one of the spots is the old code.
- **Case list in the brief** (`templates/brief.md`): normal, empty, failure, extreme, old data and the user's real environment, required for logic changes. A user-found bug (opening one folder opened the home directory) was missed because only clean test projects had been tried.
- **Memory entries say who decided** (`references/memory-and-handover.md`): the user's words, a lead's proposal the user approved, or the lead's own choice. A lead had recorded its own addition as a user requirement.
- The note on unit tests without a test target moved from SKILL to the review checklist.

### 2026-12-26 (3)
- **Who does the work is asked once and then only announced**: onboarding explains the choice in plain words (a separate session of the same CLI, or another vendor's CLI; built-in sub-agents are offered only when Claude Code is the lead). After splitting the work, the lead lists "task → who → model" and dispatches without waiting.

### 2026-12-26 (2)
- **Onboarding a new project** (`references/onboarding.md`): the lead inspects the project, asks at most 4 questions it could not answer itself, writes only what the project lacks (config, `AGENTS.md`, build summary, review rules) with the user's own model, and tests every script on both sides before turning it on. Rules are written only for mistakes the user can name.
- **No usable Python 3.8+ stops the dispatch** (exit 7). Before, the circuit breaker and the dispatch log were skipped with only a "command not found" line and the run still exited 0.
- README: one-line install with `npx skills add`.

### 2026-12-26
- From the first real run of the workflow led by agy + Neon (one small OpenSvn requirement, standard lane, no visual change): brief, dispatches, diff review, build, full UI tests and stopping for the user were all done by the lead. The heavy lane with its direction gate is still untested with agy.
- **A missing executor CLI is caught before dispatch**: exit 6 with a hint, not recorded and not counted by the circuit breaker. agy runs commands in a sandbox where `claude` was not found; that failed run used up one of the two dispatches. Adapters declare `ADAPTER_CLI`.
- **Git worktrees use the main checkout's `.sop/config.sh`** when they have none of their own.
- Fixed: `takeover_lead.sh` stopped with `ROOT: unbound variable` on macOS's bash 3.2. The `--start` prompt now asks the lead to dispatch outside the sandbox from the start and to write a handoff line at each step.
- **Design brief spells out the Reduce Motion section** (`templates/design-brief.md`): it only said "accessibility fallback" while `design_lint.py` treats a missing Reduce Motion section as an error, which cost whole revision rounds.

### 2026-12-25 (4)
- **The lead is no longer tied to Claude Code (step 1: portable core)**: the circuit breaker and the svn scope check moved from the Claude hook into `run_role.sh` (`scripts/dispatch_log.py`). The 3rd dispatch of the same coder brief within 7 days is refused with exit 5; after the user agrees, re-run with `--approved "<the user's own words>"`, which is written to the handoff file. Runs that hit a quota, produced nothing or were blocked don't count. No new gates.
- **When upgrading**: projects that never installed the hook now get both gates on `run_role.sh coder`. Tune with `MAX_DISPATCH`, `SCOPE_CHECK`, `SCOPE_DIR` in the config. If the check itself fails, the dispatch goes ahead.
- **Dispatch log** `$SOP_HOME/events.jsonl`: read by `flow.py` and `gate_report.py rounds`, so progress and counts also work with agy or another CLI as lead; dispatches already in Claude Code's logs are not counted twice.
- `takeover_lead.sh --start` opens a lead session with `LEAD_CLI` / `LEAD_MODEL`. Per-lead instructions: `references/lead-cli.md` (Chinese).
- The hook no longer double-gates script dispatches; a command with `--approved` is shown to the user to confirm.
- Fixed: the `codex` and `aider` adapters failed with `unbound variable` on macOS's bash 3.2 and never ran.
- Added `tests/test_dispatch.py` (14 tests, fake executor). Tried once with a real agy + Neon lead: it stopped and asked the user after the 3rd dispatch was refused. A full run of the workflow led by agy is not tested yet.

### 2026-12-25 (3)
- **Progress view** (`scripts/flow.py`): shows every project's running dispatches and background tasks, elapsed time, a rough time left based on that project's last 8 dispatches of the same role, and what just finished. Reads Claude Code session logs only; `--watch` refreshes every 10 seconds.
- Busy or idle comes from the turn markers in the log, not from whether a dispatch exists or how recent the last activity was: a session working without dispatches is no longer listed as idle, and one waiting on a question to you says so. A turn left unfinished with no activity for 15 minutes (`--quiet`) is flagged as possibly dead or waiting for your approval.
- Why not a gate: the plan was a hook that stops the lead from handing over unchecked work. Replaying it over 210 finished coder rounds gave 12 alerts and no confirmed miss; the earlier "17% unchecked" came from counting a round as over when the user sent a message while the executor was still working. In the same sessions the user asked about progress or time left about 15 times.
- Back-test: in the four main projects 75–90% of dispatches finished within the upper estimate (small samples for some roles). Task size varies a lot, so it is a rough guide.
- **`gate_report.py` round counting fixed**: background work is recognized from the tool's result, not the dispatch flag (newer subagents run in the background without it, and were counted as finished on launch); completion notices that carry only a task ID are matched; a user message counts as feedback only after the executor has finished and the lead has ended its turn; `--probe` is not a dispatch; test / typecheck / lint / `gh pr checks` count as checks. Recomputed over all local sessions, coder rounds handed over with no check at all drop from 113/340 (33%) to 24/334 (7%). Discard ratios from the old version. Not covered: rework sent to the same subagent with SendMessage after handover is not counted as a new round.

### 2026-12-25 (2)
- **New checks are tested on both sides** (`templates/rule-enforcers.md`): a new lint, hook or alarm must fire on a real past mistake and must also let a legitimate action from real work through.
- **The "executor committed or pushed" alarm no longer blames the executor for the lead's git actions**: it had fired 3 times, all 3 on the lead's own pull, branch switch or merge while the designer ran in the background. The executor's process now carries recording git hooks (`scripts/githooks/`, passed by environment variable; the repo config is untouched), so only its own commits, branch moves and pushes exit 3. Other changes print a note. svn still compares `svnversion`.
- **A run with no output is a failure** (exit 4, logged to the handoff, counted by `gate_report.py stats`): agy exits 0 after a denied file read without saying anything.
- Tested with a fake executor (16 cases) and real runs: cursor-agent's branch change was caught, an agy run passed. Not confirmed: whether claude passes the variable to its commands (it refused the test commands). If a CLI drops it, you get the note instead of exit 3.
- Source: rebelytics/one-skill-to-rule-them-all (task-observer).

### 2026-12-25
- **Small fixes resume the same session** (⑥): `run_role.sh coder|designer --resume <previous log> -f <fix-notes.md>`. Each run stores its session ID, model and brief in a `.session` file beside the log, and `--resume` accepts only that file: cursor-agent silently opens an empty session when given an unknown ID. A resumed run keeps the previous model and refuses a different role, adapter or folder. It still counts as a round of the original brief in `dispatch_guard.py` and `gate_report.py`. Works with cursor-agent, agy and claude; codex and aider start fresh sessions as before.
- **Brief template**: new "authorized" section (what the user has already agreed to, so the executor doesn't stop halfway) and a verification budget (each check passes once after the last edit; after a fix, rerun only what failed or was affected).
- Source: the lead-engineer role in BytePioneer-AI/codex-host. Not measured yet: whether resuming really saves tokens or rounds. Check it at the next review.
- README and charts updated to match (text only, no new steps): the send-back line after the diff review says small fixes resume the session, the brief card lists the authorized section and the verification budget, and the cost note no longer says every call is a fresh session.

### 2026-12-22 (2)
- **Renamed to `gated-assembly-line-agents`** (was `lead-coder-designer`): repo, skill name, default folder, docs and charts, README animation. The three roles, `run_role.sh` and the `SOP_*` variables are unchanged. Old repo links redirect; old GitHub Pages links do not.
- If you already use it: rename the skill folder, run `git remote set-url origin https://github.com/HappyiOSYuan/gated-assembly-line-agents.git`, and if you use the default `SOP_HOME`, move `~/.cache/lead-coder-designer` to `~/.cache/gated-assembly-line-agents` (briefs, logs and handover live there).
- Chart titles now show the project name instead of "Lead AI × Designer AI × Coder AI Workflow". The four colors stay, and the header says who each color stands for and what they do.

### 2026-12-22
- **Spec review** (⑦, `templates/spec-review.md`): for a new module without a spec bundle, or a change driven by a new API doc version, a fresh read-only session checks the code against the original doc plus the user's rulings, and never sees the brief. Idea from the two-axis review in mattpocock/skills.
- Why: back-tested on the picking module as of 12-14 (Sonnet, read-only). Of 7 known gaps that the doc of that day already covered, two doc-based runs each reported 6 and raised the 7th as a question; one brief-based run reported 1. Extra findings included a wrong-date bug nobody had noticed. 2 of 12 findings per run contradicted the doc but followed a user ruling, so rulings are now part of the input. Limits: one module, three runs, scored by the lead; rules the doc never stated cannot be caught this way.
- Fix: `review_diff.py` did not list deleted files in git projects and added their line counts to the previous file; svn did not mark them. Deleted files are now marked in both. Changed lines starting with `-- ` or `++ ` are no longer skipped.
- Charts (text only, no new steps): spec review and the self-test list are mentioned on their cards, the dispatch hook is marked svn-only, `gate_report.py`'s note matches what it does now, and the cost and limits panels are updated (the user no longer builds; rules nobody wrote down can't be caught).

### 2026-12-21 (2)
- **Self-test checklist at handover** (⑧, `templates/self-test.md`): the lead marks every check as "verified by AI" (with evidence; stub-based rows flagged) or "needs a human" (with the reason). The user looks only at the second group plus 1–2 random verified rows as a calibration sample. A row is verified only when its expected result comes from a source the AI did not write (spec bundle, the user's rulings, the API doc).
- **Testing moves from the user to the AI, step by step** (user goal, 12-21). The user's role shifts to defining what is correct, checking what the AI cannot or should not check (decided by cost and stakes, not only capability), and sampling. Ratchet: every user-found problem the AI could have tested gets a test in the fix round. Measured at review time: AI-testable problems the user found, "needs a human" rows per handover, and the miss rate in the sample. The sample never drops to zero.
- Why: a first-principles review of the goal found three risks in "AI tests, the user gets the rest": self-graded tests without an independent oracle, deciding by capability instead of cost and stakes, and a shrinking human list with no calibration.

### 2026-12-21
- **Unit tests in the install gate** (⑦): the install / handover script runs the tests of every changed module that has them and refuses to build or install when they fail. First applied in the iOS example project (trunk is svn, so it has no CI merge gate; this is its local equivalent).
- Backlog reordered after a first-principles review: unit tests' first real use → executable checks as the main gate → split by "prototype or not" → CI merge gate for git projects.

- **Sub-agent dispatch is a regular method** (A2), not a fallback. `dispatch_guard.py` now also sees Agent / Task calls (register with matcher `Bash|Agent|Task`) and `gate_report.py` counts them as coder / designer rounds. Roles come from the brief named in the prompt (`tasks/code-*.md` / `tasks/design-*.md`) or "coder" / "designer" in the description (`scripts/dispatch_roles.py`); read-only sub-agents (Explore, Plan …) are not dispatches. `rounds` splits each role into sub-agent vs script. Why: on OpenSvn (12-15 → 12-21) 71 coder and 28 designer dispatches were sub-agents, and the report saw only the 7 script dispatches.
- **Isolation follows the version control**: git = task branch / worktree + PR; svn = `scope.py` + changelist. The hook checks `scope start` only inside an svn working copy (`--scope auto`, the default; `on` / `off` to override), and `gate_report session` no longer warns about a missing `scope start` in git sessions. OpenSvn ran `scope.py` once in 45 PRs; the branch was the real isolation.
- Fix: `gate_report.py` missed background-task completion notices, which newer Claude Code logs as queue / attachment records, so background rounds looked unfinished (OpenSvn: 63 of 71 coder rounds "no feedback" → 3).

### 2026-12-20
- **Dispatch hook (`scripts/hooks/dispatch_guard.py`)**, the first gate the harness enforces instead of the lead: a Claude Code PreToolUse hook on Bash. A coder dispatch with no fresh `scope start` since the previous dispatch is denied (a `start` in the same command counts; a snapshot rewritten by `scope.py end` does not); the 3rd dispatch of the same brief in one session asks the user (the circuit breaker). Only calls in command position count, so `grep` / `sed` on the script do not. `--coder-re` for project dispatch scripts, `--scope-dir` for another snapshot folder, `SOP_HOOKS_OFF=1` turns it off, and any hook error lets the command through.
- Why these two: `gate_report.py` over 51 lead sessions since 11-20 found ~14 dispatches with no `scope start` and 3 breaker failures (one brief sent 5 times). `review_diff` was skipped only twice, so it gets no hook for now.
- Workflow charts redrawn: the brief → coder arrow (step 4) carries the hook label in `workflow*.html/.png` and the poster SVGs; the poster's step guide lists the hook under step 4. The README GIF is a high-level overview and stays as is.
- Shared layer (chart page 2, wrap-up + memory card): the breaker line now says the hook asks before the 3rd send of a brief, plus a line for the hook denying a coder dispatch without `scope start`.

### 2026-12-18 (2)
- Unit tests without a test target: pure logic files + tests compiled and run on the command line against the spec's case ids (exit 0 pass / 1 fail / 3 missing tests). UI tests in a standalone project that drives the installed app by bundle id, with stubs injected at launch; login is the user's, once, on a dedicated simulator.
- Simulator builds are signed locally (not with signing disabled): without the keychain entitlement the login token was never stored, so every install asked for a new login.
- Workflow poster: the unit-test and UI-test steps are no longer marked "planned"; they name the tools.

### 2026-12-18
- License changed from MIT to AGPL-3.0 (earlier releases stay MIT).
- Step ⑧: before handing over, the lead boots the simulator / device, installs the fresh build and launches the app itself; "no simulator running" is no longer a reason to stop (ideally the install script boots one).
- The per-task "rounds N · found by" acceptance line is dropped. The 12-18 review found the self-reported lines covered only part of the tasks and were written inconsistently; rounds and leaks now come only from transcripts (`gate_report.py rounds --list`, judged from the user's words) plus `runs`. `stats` still reads old lines and the automatic blocked / timeout lines; `session` no longer warns about a missing acceptance line. Workflow charts not redrawn yet (see the last entry below).
- New compiler warnings: changed files may not carry warnings that are not in the baseline; such a build is not handed over and the install script should refuse it (section 5). Baseline changes only with the user's OK.
- Spec bundles (⑤): a new module starts from the requirements tool's bundle; its test cases go into the brief. Notes reach tests only after landing on a field (calc / display with examples → automatic cases, the rest → manual checks).
- Tests (⑦ / ⑧): with unit tests, pure-logic changes get tests by case id and must pass; with UI automation, the lead runs the module's UI tests before handover. Login stays with the user on a dedicated test device (no credentials touched or stored); write-like APIs without stubs are blocked.
- Workflow charts redrawn: poster gains the warning gate, unit-test and UI-test steps (marked "from the next spec bundle"), lead boots the simulator, acceptance line removed; workflow.html text updated to match.

### 2026-12-09 (5)
- Workflow charts: user screenshots are layout reference only; component values come from the component library (`gf-component-library`, wins over ios26-design), and mismatches go to the user. Shown on the user intake node, the task-brief node, design constraints, and both skill lists. Docs sync only.

### 2026-12-09 (4)
- Workflow charts brought in line with today's changes: breaker tests the premise first, retro checks the rule-enforcer table, acceptance lines name the gate, `gate_report.py` chip lists finders / script runs / rounds from logs, rules 26 → 28 with `model-reformer-folder` always applied, lint L01–L20. Docs sync only.

### 2026-12-09 (3)
- `gate_report.py rounds`: counts rounds from lead transcripts instead of self-reported acceptance lines (many were back-filled days later); `--list` shows each round beside the user's next message so leaks vs taste vs new requests are judged from the user's own words. Reply keywords extended from 50 real replies. Measurement fix only, no new process rule.

### 2026-12-09 (2)
- `gate_report.py runs`: counts, across lead sessions, how often each check script ran and how often it flagged a problem — the missing evidence for pruning gates one by one.
- Acceptance lines can name the exact gate after a colon (`found by script:L09/diff-review`, `design-score`, `break-ui`); `stats` lists them per gate. Old lines count as before.

### 2026-12-09
- Two ideas from pstack (cursor/plugins): **attack the premise** at the circuit breaker (after 2 failed rounds, write down and test the shared premise before re-planning), and a **rule ↔ enforcer table** (`templates/rule-enforcers.md`): on a user correction, a rule enforced only by prose counts as a repeat and gets raised to a lint or script in the same change.
- Pitfalls: rules that stay prose; a sync script overwriting a branch's own changes.

### 2026-12-08 (4)
- Workflow chart restyled ("colored lanes"): color now means only **who** (every node, badge and diamond takes its lane's role color, lane headers are solid), line style means only **where next** (all forward arrows dark solid, send-backs bold red dashed with bold red labels). Phase labels numbered and larger, a one-line legend under the title, small text bumped. Content and layout unchanged.

### 2026-12-08 (3)
- Workflow charts (`docs/workflow*.html/.png`) brought up to date: the coder and lead build (stale "no build by default" since 11-24), step 6 installs the lead's build with `gf_sim_verify.sh install --no-build` so the user only opens the page, coder runs show timeout / "blocked", step 7 logs "rounds · found by", commits blocked at CLI + tripwire, `gate_report.py` replaces the duplicate `design-review.md` chip.

### 2026-12-08 (2)
- `gate_report.py stats`: "found by" now stops at the first note (`；`, `（`, `,`, ` · `…) — free-text notes were being split into dozens of fake finders and hid that the user caught issues in 14 of 35 tasks (shown as 7).
- New finder `request` (需求): the user's taste calls and added requirements are not leaks; counted separately.

### 2026-12-08
- **Bounded executor runs** (from a first-principles pass over common agent patterns: every loop needs a limit, an explicit "unfinished" exit, real-world verification and permissions):
  - `run_role.sh` per-run timeout (`CODER_TIMEOUT_MIN` default 20, `DESIGNER_TIMEOUT_MIN` default 30, 0 = off): kills the process group, exits 124, logs "unfinished · timeout" to `leader-handoff.md`; no automatic rerun.
  - Report status line: done / partial / **blocked**. Briefs gain a "when stuck" section — stop instead of improvising; blocked goes back to ① locate and is not a review round.
  - Commit tripwire: `run_role.sh` compares git HEAD/upstream and `svnversion` before/after a run; a commit or push exits 3 and is logged.
  - CLI-level deny: the Claude adapter blocks `git commit/push`, `svn commit/ci`; the Cursor adapter documents `.cursor/cli.json` `permissions.deny` (tested: prefix match, `git -c k=v commit` slips through, the tripwire covers it).
  - Blocked / partial / timeout / unauthorized-commit runs are logged automatically and counted by `gate_report.py stats` — the evidence for whether briefs need an independent check.
- README trimmed (duplicate Cons and token-saving lists → pointers); changelog moved here.

### 2026-11-25
- **Gate diagnosis (`scripts/gate_report.py`)**, inspired by superpowers' `diagnosing-superpowers` but script-only (no LLM):
  - `stats` reads the `rounds N · found by` acceptance lines: average rounds, first-pass rate, catches per gate, gates that never caught anything, share reaching the user — the data behind "prune gates with data".
  - `session [id]` reads a Claude Code lead transcript, splits it into rounds (dispatch → completion notice → the user's next message) and reports skipped gates, leaks (user rejections plus the gates that ran and missed) and circuit-breaker violations, each with `session#index` for `session_search.py --around`. Recognises prefixed project scripts (`gf_review_diff.py`), project dispatch wrappers (`--coder-re` / `--designer-re`), checks the brief tells the executor to run, and check summaries in dispatch logs.
  - `SKILL.md` §6 and `references/memory-and-handover.md` §5 say when to run it.

### 2026-11-24
- **Always build before handing over**: any code change gets one incremental build of the changed module; a failing build never reaches the user (replaces "small changes skip the build").
- **Circuit breaker covers behaviour classes**: a second bug in the same module and the same kind of behaviour (back / save / refresh / delete) counts as round 2 — write a state table (screen × action → keep / roll back / delete), get the user's OK, then fix every path at once.
- **Prune gates with data**: log `rounds N · found by` on every acceptance; after 1–2 weeks drop gates that never catch anything; no new process rules until the data exists.
- **Keep the workflow small**: AGENTS.md line cap (move details into skills/rules), rules audit after every milestone, and `scripts/handoff_rotate.py` keeps only the last 7 days of `leader-handoff.md`.
- Role table: the lead's "no product code edits" now notes the fast-lane exception; two new pitfalls.
- **Where it fits, and what it costs**: new `SKILL.md` §9 (good/poor fit, costs, limits), a Limitations section here, and a matching band at the bottom of the workflow chart.
- **Pros and cons, saving tokens**: two new README sections; `references/token-saving.md` now says "build on every code change, read only the summary" (was "small changes skip the build").

### 2026-11-23
- **Design review rubric (`references/design-review.md`)**: 6-dimension 1–10 weighted scoring (dim 0 concept veto caps total at 6.0), content-parity hard gate, and "report violations only, no design fixes from lead" boundary.
- **Worst-case UI stress test (`references/ui-stress-test.md`)**: realistic extreme-data stress test checklist (long names, `<null>`, 0/1/full-page+1, large/negative amounts, long filenames, bad image aspect ratios) before acceptance.
- **Persistent memory, transcript search & lead handover (`references/memory-and-handover.md`)**:
  - Single-source `.agents/MEMORY.md` (≤150 lines, `[tag]` bullets, wrap-up retro) + `scripts/memory_check.py` (lint + `--match` injection into briefs + auto-run in `review_diff.py`).
  - `scripts/session_search.py` for no-LLM lookup of past user rulings.
  - `scripts/takeover_lead.sh` + shared `$SOP_HOME/leader-handoff.md` for smooth backup-lead handover when quota runs out; `SOP_FORCE_FALLBACK=1` in `run_role.sh`.
- **First-principles workflow upgrades**:
  - **Fast / Standard / Full routing lanes** at the entry of `SKILL.md` to match process weight to risk.
  - **Lightweight dynamic logic self-check** before asking the user to build (data parsing, param assembly, formatting, pagination boundaries) + error-branch parity checks.
  - **Rule & skill GC (`memory_check.py --audit-rules`)** to flag dead paths, bloated (>300 lines) and stale rule files.
  - **2-round circuit breaker**: stop after 2 consecutive rejected revs or bug-fix rounds to re-investigate root cause instead of blind retries.
- **Workflow charts (`docs/workflow*.html` & `.png`)**: added all new gates/tools, color-coded Commit (amber) and Module Docs (indigo) stages, removed concrete model names, and annotated `≤2 rounds stop` on return edges.

### 2026-11-08
- Added design thinking (restate need, 4 form questions, direction cards, overreach check), keep-skeleton rule for redesigning shipped pages, module doc workflow, and new pitfalls.

### 2026-10-31
- Initial release: model-agnostic lead/coder/designer workflow, CLI adapters, `scope.py` / `review_diff.py` / `design_lint.py`, single-model modes, and bilingual interactive workflow charts.

---

## 中文

### 2026-12-29 (4)
- **情况清单加一行「中途离开」**（`templates/brief.md`）：输到一半点返回或提交、跳走再回来。某个 App 模块里确认漏到用户手上的 6 个 bug，有 3 个是这一类，原来的清单没有一行问到。

### 2026-12-29 (3)
- **该用哪种测试**（`references/test-methods.md`）：从五个项目里整理的「改动类型 → 测试方法」表，附可以直接看的例子。工作流里新增的有：随机输入测试、名单一致检查、临时起一个真服务、装好以后再测、问题对照表。每次挑 1–2 种，不要求全做。
- **需求审查**：问题超过 5 条时，先由另一个新会话反驳一遍，主控再核实（`templates/spec-review.md`）。

### 2026-12-29 (2)
- **一条命令跑完项目的检查**（`scripts/checks.py`、`.sop/checks.json`）：构建、测试、冒烟启动依次跑，一项没过也接着跑完，留下日志、版本和可以贴进自测清单的结果表。冒烟：程序启动后 N 秒内没退出、输出里没有列出的报错文字就算过。只记录，不拦。起因：334 轮编码里有 24 轮没看到跑过任何检查（没有逐条核对）。
- `gate_report.py` 把 `checks.py` 同时算作编译和测试；清单里具体列了哪些命令，它看不出来。

### 2026-12-29
- **改坏抽查**（⑦，`scripts/mutate.py`、`references/mutation-check.md`）：测试全过后，在临时副本里把 3–5 处关键判断改坏再跑。依据是 Tursi 的记录：约 396 处里有 24 处是真的测试缺口，当时测试都是全过的。没编过的单独列出，不算抓到。修 bug 时，其中一处要改回旧写法。
- **任务书加「情况清单」**（`templates/brief.md`）：正常、空、失败、极端、旧数据、用户的真实环境，改逻辑时必填。起因是用户发现「选一个文件夹却打开家目录」，之前只用干净的测试项目试过。
- **记忆写明是谁定的**（`references/memory-and-handover.md`）：分清用户原话、主控建议且用户同意、主控自定。起因是主控把自己加的一句记成了「用户要求」。
- 「没有测试 target 也能写单测」的说明从 SKILL 挪到审查清单。

### 2026-12-26 (3)
- **谁来做只问一次，之后只告知**：接入时用大白话讲清选项（同一家另开会话、换另一家；自带子代理只在 Claude Code 当主控时列出）。任务拆好后，主控列出「任务 → 谁做 → 什么模型」，不等回复，直接派。

### 2026-12-26 (2)
- **接入新项目**（`references/onboarding.md`）：主控先自己查项目，一次问完最多 4 个查不到的问题，再用用户自己的模型只写项目缺的东西（配置、`AGENTS.md`、构建摘要、审查规则），每个脚本两面都测过才启用。只有用户举得出的错误才写成规则。
- **没有能用的 Python 3.8+ 就不派**（退出码 7）。以前熔断和派发记录会被跳过，只多一行「找不到命令」，退出码还是 0。
- README：补上 `npx skills add` 一行安装。

### 2026-12-26
- 来自第一次由 agy + Neon 当主控的真实任务（OpenSvn 一个小需求，标准道，不改视觉）：任务书、派发、审 diff、构建、全套界面测试、停下等用户，主控都做到了。走方向门的重装道，agy 还没试过。
- **派发前先查执行角色的 CLI 在不在**：找不到就不派，退出码 6 并给提示，不记录、不占熔断次数。agy 在沙箱里跑命令，找不到 `claude`，那次失败白占了一次派发。适配器用 `ADAPTER_CLI` 声明命令名。
- **git worktree 里没有 `.sop/config.sh` 时，用主工作区的那份**。
- 修复：`takeover_lead.sh` 在 macOS 的 bash 3.2 下报 `ROOT: unbound variable` 起不来。`--start` 的开场白补了两条：派发一开始就申请出沙箱；每一步在交接文件写一行。
- **设计任务书写明「减弱动态效果」一节**（`templates/design-brief.md`）：原来只写「可访问性回退」，而 `design_lint.py` 缺了这节就报错，因此白白返工过几轮。

### 2026-12-25 (4)
- **主控不再限定 Claude Code（第 1 步：通用核心）**：熔断和 svn 的 scope 检查从 Claude 的 hook 搬进 `run_role.sh`（`scripts/dispatch_log.py`）。同一份编码任务书 7 天内第 3 次派发会被拒绝，退出码 5；用户同意后用 `--approved "<用户原话>"` 再派，原话记进交接文件。额度用完、没有产出、受阻不算次数。没加新关卡。
- **升级要注意**：以前没装 hook 的项目，走 `run_role.sh` 派编码现在也会被这两道关管到。`MAX_DISPATCH`、`SCOPE_CHECK`、`SCOPE_DIR` 可在 config 里调。检查脚本自己出错时照常派发。
- **派发记录** `$SOP_HOME/events.jsonl`：`flow.py` 和 `gate_report.py rounds` 同时读它，主控是 agy 等别家 CLI 时也看得到进度和次数；Claude Code 日志里已有的不重复算。
- `takeover_lead.sh --start` 按 `LEAD_CLI` / `LEAD_MODEL` 开主控会话。各主控的做法对照见 `references/lead-cli.md`。
- hook 不再重复拦脚本派发；命令带 `--approved` 时弹给用户确认。
- 修复：`codex`、`aider` 适配器在 macOS 自带的 bash 3.2 上报 `unbound variable`，一直跑不起来。
- 新增 `tests/test_dispatch.py`（14 项，用假执行程序）。真 agy + Neon 当主控试过 1 次：第 3 次被拦后停下来问用户。整套流程由 agy 从头走到尾还没试。

### 2026-12-25 (3)
- **进度查看**（`scripts/flow.py`）：显示各项目正在跑的派活和后台任务、跑了多久、按该项目同一角色最近 8 次估的剩余时间、刚做完什么。只读 Claude Code 会话日志；`--watch` 每 10 秒刷新。
- 忙还是闲，看日志里这一轮有没有收尾，不看有没有派活、多久没动静：没派活但正在干活的会话不再算空闲；停在向你提问的会话会写明在等你回答。一轮没收尾又超过 15 分钟（`--quiet`）没动静，提示可能断了或在等你批准。
- 为什么不做成拦截：原计划是加一个 hook，不许主控把没检查过的活交给用户。拿 210 轮做完的编码回放，只会提醒 12 次，没有一次能确认是真漏；之前统计的「17% 没检查」，是因为执行角色还在干活时用户发了消息，就被算成一轮结束。同一批会话里，用户大约问了 15 次进度和还要多久。
- 回测：四个主要项目里，75%–90% 的派活在估的上限内做完（部分角色样本少）。任务大小差别大，只当参考。
- **`gate_report.py` 的轮次统计修正**：是不是后台任务改看工具返回，不看派发参数（新版子代理不写参数也在后台跑，旧版把它当成派出即完成）；只带任务号的完成通知也认；执行角色跑完、主控收了尾，用户下一条消息才算反馈；`--probe` 不算派活；test / typecheck / lint / `gh pr checks` 算检查。用本机全部历史会话重算：「交给用户前什么检查都没跑」的编码轮从 113/340（33%）降到 24/334（7%）。旧版算出的比例作废。还没覆盖：已经交给用户之后，用 SendMessage 让同一个子代理返工，不另算一轮。

### 2026-12-25 (2)
- **新检查要测两面**（`templates/rule-enforcers.md`）：新的 lint、hook 或报警，既要在真实犯过的错上报出来，也要放行一条真实工作里的正常操作。
- **「越权提交」报警不再冤枉执行角色**：它响过 3 次，3 次都是设计稿在后台跑时主控自己在拉取、切分支、合并。现在执行角色的进程带着记录用的 git hook（`scripts/githooks/`，用环境变量传，不改仓库配置），只有它自己提交、动分支、推送才退出码 3；别的变化只提示一句。svn 仍靠比对 `svnversion`。
- **没有产出算失败**（退出码 4，记进交接，`gate_report.py stats` 会统计）：agy 被拒读文件后什么都没说，也退出 0。
- 测试：假执行角色 16 种情况；真实运行里 cursor-agent 动分支被抓到，agy 正常通过。没确认的：claude 会不会把变量传给它跑的命令（测试命令被它自己拒了）；哪个 CLI 不传，就只会看到提示，不会退出码 3。
- 来源：rebelytics/one-skill-to-rule-them-all（task-observer）。

### 2026-12-25
- **小返工续接原会话**（⑥）：`run_role.sh coder|designer --resume <上次日志> -f <返工说明.md>`。每次运行把会话 ID、模型、任务书记在日志旁的 `.session` 文件，`--resume` 只认这个文件，因为 cursor-agent 遇到不存在的 ID 不报错，会悄悄开空会话。续接沿用上次的模型；角色、适配器或目录对不上就拒绝。`dispatch_guard.py` 和 `gate_report.py` 仍把它算成原任务书的一轮。支持 cursor-agent、agy、claude；codex 和 aider 照旧每次开新会话。
- **任务书模板**：新增「已授权」（用户已经同意的操作，免得执行角色做到一半停下）和验证预算（最后一次修改后各通过一次就算完成，修复后只重跑失败的和受影响的）。
- 来源：BytePioneer-AI/codex-host 的总控工程师角色。还没测量：续接是否真的省 token、少返工，下次复查时看。
- README 和流程图同步更新（只改文字，没加步骤）：审 diff 后的退回线写明小修续接原会话，任务书卡片写上已授权和验证预算，「代价」里不再说每次调起都是新会话。

### 2026-12-22 (2)
- **改名为 `gated-assembly-line-agents`**（原名 `lead-coder-designer`）：仓库、skill 名、默认目录、文档、流程图和 README 动图都改了。三个角色、`run_role.sh` 和 `SOP_*` 变量不变。旧仓库链接会自动跳转，旧的 GitHub Pages 网址不会。
- 已经在用的：把 skill 文件夹改名，运行 `git remote set-url origin https://github.com/HappyiOSYuan/gated-assembly-line-agents.git`；用默认 `SOP_HOME` 的，把 `~/.cache/lead-coder-designer` 挪到 `~/.cache/gated-assembly-line-agents`（任务书、日志、交接都在里面）。
- 流程图大标题从「大脑AI × 设计AI × 代码AI 协作流程」换成项目名。四种颜色保留，图头写明每种颜色是谁、负责什么。

### 2026-12-22
- **需求审查**（⑦，`templates/spec-review.md`）：没有需求包的新模块，或接口文档换版带来的改动，派一个新的只读会话，拿原始文档 + 用户裁定逐条对代码，不给它任务书。思路来自 mattpocock/skills 的两轴审查。
- 原因：用领料模块 12-14 的代码回测（Sonnet，只读）。当时文档已写明、代码没做到的 7 条里，两次看文档的审查各报出 6 条，第 7 条列为要问人；一次只看任务书的只报出 1 条。多报的条目里有一个之前没人发现的日期拼错 bug。每次 12 条里有 2 条和文档不符、但符合用户裁定，所以把裁定也列为输入。局限：只有一个模块、三次运行、主控自己判分；文档没写的规则，这个办法抓不到。
- 修复：`review_diff.py` 在 git 项目里不列被删的文件，还把它的行数算到上一个文件头上；svn 里没有标出来。现在两种都标「已删除」。以 `-- ` 或 `++ ` 开头的改动行不再漏数。
- 流程图（只改文字，没加步骤）：对应卡片写上需求审查和自测清单；派发 hook 注明只管 svn 项目；`gate_report.py` 的说明改成现在的功能；代价和局限更新（用户不用再编译；没人写下来的规则审查抓不到）。

### 2026-12-21 (2)
- **交付时出自测清单**（⑧，`templates/self-test.md`）：主控把每条检查标成「AI 已验」（附证据，用了假返回的单独标）或「要人看」（写原因）。用户只看第二类，外加随机抽 1–2 条已验的做校准。期望值来自 AI 没写过的来源（需求包、用户裁定、接口文档）才算「AI 已验」。
- **测试一步步从用户转给 AI**（用户 12-21 定的目标）。用户的角色变成三件：定什么是对的、看 AI 测不了或不该测的（按成本和风险定，不只看能力）、抽查。棘轮：用户发现的问题里 AI 本可测的，在修复轮补上测试。复查时衡量：用户发现的 AI 本可测问题数、每次交付「要人看」条数、抽查漏检率。抽查不降到零。
- 原因：用第一性原理审这个目标，发现「AI 测、剩下给用户」有三个风险：没有独立标准答案时 AI 自己给自己打分；按能力分工而不是按成本和风险；人测清单变短却没有校准。

### 2026-12-21
- **单测进装包关卡**（⑦）：装包 / 交付脚本对每个有测试的改动模块自动跑单测，不过就不编译、不装包。先在 iOS 示例项目上用（trunk 是 svn，没有 CI 合并门，这就是它的本地替代）。
- 第一性原理复盘后调整 backlog 顺序：单测首次真用 → 可执行检查当主关卡 → 按有没有原型分流 → git 项目过 CI 才合并。

- **子代理派发升为正式方式**（A2），不再是备选。`dispatch_guard.py` 也管 Agent / Task 调用（注册时 matcher 写 `Bash|Agent|Task`），`gate_report.py` 把它们算成编码 / 设计轮次。角色看 prompt 里的任务书名（`tasks/code-*.md` / `tasks/design-*.md`）或 description 里的 coder / designer（`scripts/dispatch_roles.py`）；只读子代理（Explore、Plan 等）不算派发。`rounds` 每个角色分开列子代理 / 脚本。原因：OpenSvn（12-15 → 12-21）编码 71 次、设计 28 次都是子代理，报告只看到走脚本的 7 次。
- **隔离跟着版本库走**：git = 任务分支 / worktree + PR；svn = `scope.py` + changelist。hook 只在 svn 工作副本里查 `scope start`（默认 `--scope auto`，可用 `on` / `off` 改），`gate_report session` 对 git 会话不再提示没跑 `scope start`。OpenSvn 45 个 PR 只跑过 1 次 `scope.py`，真正的隔离是分支。
- 修复：新版 Claude Code 把后台任务的完成通知记成队列 / 附件记录，`gate_report.py` 没认出来，后台轮次都像没结束（OpenSvn 编码 71 轮里 63 轮「没等到反馈」→ 3 轮）。

### 2026-12-20
- **派发 hook（`scripts/hooks/dispatch_guard.py`）**：第一道由工具强制、不靠主控自觉的关卡，是 Claude Code 的 Bash PreToolUse hook。上次派编码之后没有新的 `scope start` 就拒绝派发（同一条命令里先 `start` 也算；`scope.py end` 重写过的快照不算）；同一会话里同一份任务书第 3 次派发先问用户（熔断）。只认在命令位置调用的派发脚本，`grep` / `sed` 脚本文件不算。项目派发脚本用 `--coder-re`，快照目录不同用 `--scope-dir`，`SOP_HOOKS_OFF=1` 关掉，hook 自己出错一律放行。
- 为什么是这两条：`gate_report.py` 统计 11-20 以来 51 个主控会话，派编码前没 `scope start` 约 14 次，熔断失效 3 次（一份任务书派了 5 次）。`review_diff` 只漏跑 2 次，暂不加 hook。
- 流程图已重画：第 4 步「写任务书 → 改代码」箭头加 hook 标签（`workflow*.html/.png` 和海报 SVG），海报每步说明里第 4 步补上 hook。README 的 GIF 是高层概览，不改。
- 共享层（流程图第 2 页「收尾清单 + 记忆与省 token」卡片）：熔断那行改为写明第 3 次派同一任务书 hook 先问用户，并加一行「派编码前没 scope start，hook 直接拒派」。

### 2026-12-18（2）
- 单元测试不建测试 target：纯逻辑文件和测试用命令行编译直接跑，按需求包的用例 id 对照（退出码 0 全过 / 1 有失败 / 3 缺测试）。UI 测试放独立工程，用 bundle id 驱动已装好的 App，启动时注入假返回；登录由用户在专用模拟器上手动做一次。
- 模拟器包改为本地签名，不再关签名：关签名时包里没有钥匙串权限，登录凭证存不住，每次装包都要重新登录。
- 流程海报：单元测试、UI 测试两步不再标「计划」，写明用的工具。

### 2026-12-18
- 许可证由 MIT 改为 AGPL-3.0（之前发布的版本仍是 MIT）。
- 第 ⑧ 步：交给用户前，主控自己启动模拟器 / 设备、装好刚编的包、把 App 打开；「没有已启动的模拟器」不再是停下来的理由（最好让安装脚本自己启动一台）。
- 不再要求每个任务手写「轮次 N · 发现者」验收行。12-18 复查发现自报的行只覆盖一部分任务、写法不一；轮次和漏网改为只从会话日志统计（`gate_report.py rounds --list`，照用户原话判断）加 `runs`。`stats` 仍能读旧记录和脚本自动写的受阻 / 超时行；`session` 不再提醒「验收后没补验收行」。流程图暂未重画（见下方最后一条）。
- 新增编译警告：改动文件里不在基线里的警告必须为 0，否则不交用户，安装脚本也应拒装（第 5 节）；基线只在用户同意时改。
- 需求包（⑤）：新模块从需求整理工具的需求包开工，包里的测试用例抄进任务书；说明要先落到字段才进测试（计算 / 展示带例子 → 自动用例，其余 → 人工检查）。
- 测试（⑦ / ⑧）：有单元测试时，纯逻辑改动按用例 id 写测试并全过；有 UI 自动化时，交用户前主控跑本模块 UI 测试。登录由用户在专用测试设备上手动做（不碰、不记录凭据）；没准备假返回的写操作接口一律拦下。
- 流程图重画：海报加警告关卡、单元测试和 UI 测试（标「下个新需求包起用」）、主控启动模拟器、删验收行；workflow.html 文字同步。

### 2026-12-09（5）
- 流程图：用户给的截图只当布局参考，组件取值按组件库（`gf-component-library`，优先于 ios26-design），和组件库对不上的列出来问用户。体现在用户给图节点、写任务书节点、设计约束和两处 skill 列表。只同步文档。

### 2026-12-09（4）
- 流程图跟上今天的改动：熔断先验证前提、复盘查对照表、验收行写到关卡、`gate_report.py` 标注改为发现者 / 脚本运行 / 日志轮次、规则 26 → 28 条（总是适用加 `model-reformer-folder`）、lint 到 L20。只同步文档。

### 2026-12-09（3）
- `gate_report.py rounds`：从主控会话日志数轮次，不靠验收行自报（不少是隔几天才补写的）；`--list` 把每一轮和用户下一句原话并排列出，照原话判断漏网 bug / 口味 / 新需求。用户回复关键词按 50 条真实回复补充。只修度量，不加流程规则。

### 2026-12-09（2）
- `gate_report.py runs`：跨主控会话统计每个检查脚本跑了几次、几次报出问题，补上「一道一道删关卡」缺的证据。
- 验收行的发现者可以在冒号后写具体关卡（`发现者 脚本:L09/审diff`、`设计评分`、`break-ui`），`stats` 按关卡列出；旧格式照常统计。

### 2026-12-09
- 借鉴 pstack（cursor/plugins）两条：熔断时先**攻击前提**（连续 2 轮不过，先写下并验证两轮共同依赖的前提，再决定怎么办）；**规则 ↔ 强制手段对照表**（`templates/rule-enforcers.md`）：用户纠正时，只靠文字的规则算重犯，同一次改动里升成 lint / 脚本。
- 踩坑表加两条：规则只写成文字；同步脚本盖掉分支自己的改动。

### 2026-12-08（4）
- 流程图换成「彩色泳道」样式：颜色只表示**谁做**（方框、序号、菱形都用所在泳道的角色色，泳道表头实色）；线型只表示**往哪走**（前进统一深色实线，退回加粗红色虚线、红色粗体标签）。阶段标签加编号并放大，标题下加一行图例，小字调大。内容和布局不变。

### 2026-12-08（3）
- 流程图（`docs/workflow*.html/.png`）同步现状：编码和主控都编译（「默认不编译」自 11-24 起已过时）；第 6 步主控用 `gf_sim_verify.sh install --no-build` 装好包，用户只点页面看；编码节点写明超时终止、对不上报「受阻」；第 7 步补验收行「轮次 · 发现者」；提交由 CLI 禁止 + 事后报警；专项工具里重复的 `design-review.md` 换成 `gate_report.py`。

### 2026-12-08（2）
- `gate_report.py stats`：「发现者」只取到第一个备注符号（`；`、`（`、`，`、` · ` 等）为止——以前备注被切成几十个假发现者，把「35 个任务里用户发现 14 个」掩盖成了 7 个。
- 新增发现者类别「需求」：用户临时定口味、追加需求不算漏网，单独统计。

### 2026-12-08
- **执行角色单次运行有边界**（对照常见 Agent 范式做第一性原理检查：每个循环都要有上限、明确的「未完成」出口、用真实结果验收、事前权限）：
  - `run_role.sh` 单次超时（`CODER_TIMEOUT_MIN` 默认 20、`DESIGNER_TIMEOUT_MIN` 默认 30，0 = 不限）：终止整组进程，退出码 124，交接文件记「未完成 · timeout」，不自动重跑。
  - 报告第一行写状态：完成 / 部分完成 / **受阻**。任务书新增「卡住时」一节：对不上就停，不自己发挥；受阻回①摸底改任务书，不算审查轮次。
  - 提交报警：`run_role.sh` 运行前后比对 git HEAD / 上游分支和 `svnversion`，出现提交或推送退出码 3 并记进交接文件。
  - CLI 层禁提交：Claude 适配器禁 `git commit/push`、`svn commit/ci`；Cursor 适配器写明 `.cursor/cli.json` 的 `permissions.deny`（实测按前缀匹配，`git -c k=v commit` 能绕过，由提交报警兜底）。
  - 受阻 / 部分完成 / 超时 / 越权提交自动记进交接文件，`gate_report.py stats` 统计——用来判断任务书要不要加独立检查。
- README 精简（重复的缺点、省 token 清单改成链接）；更新记录挪到本文件。

### 2026-11-25
- **关卡诊断（`scripts/gate_report.py`）**：借鉴 superpowers 的 `diagnosing-superpowers`，但只用脚本、不调大模型：
  - `stats` 读交接文件里的「轮次 N · 发现者」验收行：平均轮次、一次通过率、每道关卡拦下几次、从没拦过的关卡、漏到用户的占比——「用数据删关卡」的数据来源。
  - `session [会话ID]` 读 Claude Code 主控会话，按「派发 → 完成通知 → 用户下一条消息」切轮次，列出跳过的关卡、漏网问题（用户打回 + 这一轮跑过却没拦住的关卡）和熔断失效，每条带 `会话ID#序号`，可接 `session_search.py --around` 看原文。认得带项目前缀的脚本（`gf_review_diff.py`）、项目自己的派发脚本（`--coder-re` / `--designer-re`）、任务书里交给执行方跑的检查，以及派发日志里的检查摘要。
  - `SKILL.zh-CN.md` 第 6 节与 `references/memory-and-handover.md` 第 5 节写明什么时候跑。

### 2026-11-24
- **改了代码就编译**：任何代码改动都先增量编译改动模块一次，编译失败不交给用户（取代「小改动不编译」）。
- **熔断覆盖同类行为**：同一模块同一类行为（返回 / 保存 / 刷新 / 删除）第二次出 bug 就算第 2 轮——先出状态表（页面 × 操作 → 保留 / 回滚 / 删除），用户确认后一次修全。
- **用数据删关卡**：每次验收记「轮次 N · 发现者」，攒 1–2 周后删掉从不拦截的关卡；攒够数据前不新增流程规则。
- **控制工作流体量**：AGENTS.md 设行数上限（细节挪进 skill / 规则）、每个里程碑后审计规则、`scripts/handoff_rotate.py` 让交接文件只留最近 7 天。
- 分工表注明主控「不改业务代码」的快车道例外；踩坑表新增 2 条。
- **适用边界与代价**：`SKILL.zh-CN.md` 新增 §9（适合/不适合、代价、局限），README 补对应小节，流程图底部加同名区块。
- **优缺点、省 token**：README 新增两部分；`references/token-saving.md` 第 4 条改为「改了代码就编译，只看汇总」（原为「小改动不编译」）。

### 2026-11-23
- **界面设计 6 维打分表（`references/design-review.md`）**：方向稿审设计思路与 0/1 维，完整稿 / rev 按 6 维 1–10 分加权打分（0 维立意 ≤5 封顶 6 分）、内容一致性一票打回，主控只指标准与数值不出设计方案。
- **最坏数据 UI 压测（`references/ui-stress-test.md`）**：验收前用真实极限数据压测列表 / 详情 / 表单（超长名、`<null>`、0/1/满页+1、大额/负数、长文件名、异常图片比例等），默认只读出报告，假数据绝不交付。
- **持久记忆、历史检索与主控热接管（`references/memory-and-handover.md`）**：
  - 唯一项目记忆 `.agents/MEMORY.md`（≤150 行、带 `[标签]`、收尾复盘闭环）+ `scripts/memory_check.py`（体检、`--match` 注入任务书、`review_diff.py` 收尾自动运行）。
  - `scripts/session_search.py` 无 LLM 检索历史会话原话，核对过往用户拍板口径。
  - `scripts/takeover_lead.sh` + 共用 `leader-handoff.md` 支持主控额度耗尽时平滑接管；`run_role.sh` 新增 `SOP_FORCE_FALLBACK=1`。
- **第一性原理流程升级**：
  - **轻 / 中 / 重三级分流**：小修走快车道、重构走标准道、大改版走重装道。
  - **轻量级动态逻辑自检**：涉及数据解析、参数拼接、格式化、分页边界时，喊用户编译前先跑单测或命令行断言，并逐请求核对失败分支。
  - **规则与技能定期清理（`memory_check.py --audit-rules`）**：扫描失效路径、超 300 行偏长文件与久未更新规则，防止工作流熵增。
  - **连续 2 轮熔断机制**：同一阶段连续 2 轮被打回立即停手重查根因、必要时回滚或升级问用户，禁止盲派第 3 轮。
- **中英文流程图更新（`docs/workflow*.html/.png`）**：同步全部新工具与关卡，步骤 7（提交收尾）改暖琥珀色、步骤 8（模块文档）改靛紫色，去除具体模型名，并在退回红线标注「`≤2 轮熔断`」。

### 2026-11-08
- 新增设计思路（重述需求、form 四问、方向卡、过头检查）、已上线页面改版保留骨架约定、模块文档流程及新踩坑条目。

### 2026-10-31
- 首个版本发布：模型不锁死的三角色工作流、CLI 适配器、`scope.py` / `review_diff.py` / `design_lint.py`、单模型用法与中英文交互流程图。
