# gated-assembly-line-agents

<p align="center"><img src="docs/workflow.gif" width="720" alt="gated-assembly-line-agents workflow"></p>

A model-agnostic workflow skill for running a **lead** agent with two executor agents — a **coder** and a **designer** — on real product work. The lead locates code, writes briefs, reviews diffs, builds, runs the tests and installs the app on the simulator / device; the coder edits code; the designer produces HTML mockups. The user approves design directions and checks the running page.

Which CLI and model plays each role lives in one config file, so you can swap Cursor ↔ Codex ↔ Claude Code ↔ Gemini (agy) ↔ aider without touching the docs. It also works with **a single model** (see "One model only").

[中文说明见下方](#中文)

## Workflow chart

![gated-assembly-line-agents workflow](docs/sop-poster-en.svg)

Page 2: special-purpose tools, shared layer, fit and limits

![Tools, shared layer, fit and limits](docs/sop-poster-tools-en.svg)

Web page: [English](https://happyiosyuan.github.io/gated-assembly-line-agents/sop-poster-en.html) · [中文 (with step-by-step details)](https://happyiosyuan.github.io/gated-assembly-line-agents/sop-poster.html) · older chart with toggleable tool labels: [English](https://happyiosyuan.github.io/gated-assembly-line-agents/workflow-en.html)

The chart is the author's real iOS setup. Labels such as `scope.py`, `review_diff.py`, `design_lint.py` and `run_role.sh` are in this repo; the remaining `gf_*` labels are that project's own helper scripts, shown as examples of what to build for your project.

## What's inside

| Path | Purpose |
|---|---|
| `SKILL.md` | The workflow the lead agent follows (English); Chinese: `SKILL.zh-CN.md` |
| `config.example.sh` | Role → adapter / model / fallback models |
| `scripts/run_role.sh` | Run the coder or designer; auto-falls back to the next model when quota runs out; per-run timeout; `--resume <previous log>` continues the executor's session for small fixes (cursor-agent, agy, claude); flags commits/pushes made during the run; `--probe` health check |
| `scripts/adapters/` | One small file per CLI: `cursor-agent`, `codex`, `claude`, `agy`, `aider` |
| `scripts/scope.py` | Snapshot before/after a task and collect only *this* task's changes (git file list or svn changelist) |
| `scripts/review_diff.py` | Diff pre-review: changed files, untracked files, out-of-scope files, debug leftovers, pluggable project rules, automatic memory check |
| `scripts/checks.py` | Run the project's own checks (build, tests, smoke start) from `.sop/checks.json` in one go; keeps logs, version and a result table as evidence; reports only, never blocks |
| `scripts/design_lint.py` | Mockup lint: anti-template decoration, external assets, ease-in, content parity vs. old mockup / old source strings |
| `scripts/mutate.py` | Mutation check: break key decisions one by one in a temporary copy and see whether the tests notice |
| `scripts/memory_check.py` | Check `.agents/MEMORY.md` (line cap, `[tag]`, near-duplicates, dead paths) and `--match` relevant entries into briefs |
| `scripts/session_search.py` | Search past local session transcripts without an LLM to verify previous user rulings |
| `scripts/gate_report.py` | Gate diagnosis without an LLM: `stats` over handoff records (old acceptance lines, blocked / timeout); `rounds` counts rounds and rejections from transcripts, with `--list` showing the user's own words; `runs` counts how often each check script ran vs flagged a problem across sessions; `session` lists skipped gates, leaks and breaker violations in a lead transcript with `session#index` evidence |
| `scripts/hooks/dispatch_guard.py` | Optional Claude Code hook on script and sub-agent dispatches: in svn, no coder dispatch without a fresh `scope start`; the 3rd dispatch of the same brief in a session asks the user first |
| `scripts/dispatch_log.py` | Dispatch log plus the two pre-dispatch gates (3rd dispatch of a brief, svn scope snapshot); called by `run_role.sh`, any lead |
| `scripts/takeover_lead.sh` | `--start` opens a lead session with `LEAD_CLI`; otherwise hand over the lead role to a backup CLI via shared `leader-handoff.md` when quota runs out |
| `scripts/handoff_rotate.py` | Keep only the last 7 days in `leader-handoff.md`, archive the rest (auto-run by `takeover_lead.sh`) |
| `templates/` | Coder brief, design brief, directions (with design thinking), direction approval, report, spec review, self-test checklist, module doc, rule ↔ enforcer table |
| `references/` | Design gate, 6-dimension design review rubric, review checklist, which test fits which change, mutation check, worst-case UI stress test, runtime verification, memory & lead handover, token saving, pitfalls, module doc |
| `examples/ios-uikit-swiftui/` | A real (redacted) iOS project setup |

## Requirements

- bash, Python 3.8+, git or svn (tested on macOS only; `run_role.sh` refuses to dispatch without Python)
- The CLIs you configure (any subset): `cursor-agent`, `codex`, `claude`, `agy`, `aider`
- For screenshots: whatever your platform uses (`xcrun simctl`, `adb`, headless Chrome, `screencapture` …); see `references/runtime-verify.md`

## Install

```bash
npx skills add HappyiOSYuan/gated-assembly-line-agents
```

Then open your project in the agent and say **"onboard this project with gated-assembly-line-agents"**. It inspects the project, asks you at most 4 questions, writes the config, `AGENTS.md` and the few project scripts you need with the model you are already using, tests them, and dispatches the first task (`references/onboarding.md`).

<details><summary>Manual install and setup</summary>

Copy (or clone) the folder where your lead agent discovers skills:

| Lead agent | Location |
|---|---|
| Claude Code | `~/.claude/skills/gated-assembly-line-agents/` (all projects) or `<project>/.claude/skills/` |
| Cursor | `<project>/.cursor/skills/gated-assembly-line-agents/` |
| Antigravity CLI (agy) | `<project>/.agents/skills/gated-assembly-line-agents/` or `~/.agents/skills/` |
| Codex / Gemini | `<project>/.agents/skills/gated-assembly-line-agents/` |
| Anything else | Point the agent at `SKILL.md` |

```bash
git clone https://github.com/HappyiOSYuan/gated-assembly-line-agents ~/.claude/skills/gated-assembly-line-agents
cd <your project>
mkdir -p .sop && cp ~/.claude/skills/gated-assembly-line-agents/config.example.sh .sop/config.sh   # edit it
~/.claude/skills/gated-assembly-line-agents/scripts/run_role.sh --probe coder
~/.claude/skills/gated-assembly-line-agents/scripts/run_role.sh --probe designer
```

**Which lead?** Claude Code is the most used one. Antigravity CLI (Gemini) is partly tested as lead; `references/lead-cli.md` lists what works with each. The circuit breaker, the svn scope check and `flow.py` progress work with any lead that dispatches through `run_role.sh`.

Then create an `AGENTS.md` at your project root (roles, rule index, per-task checklist). `examples/ios-uikit-swiftui/AGENTS.excerpt.md` is a starting point.

</details>

## The flow

Route by risk first (**Fast**: ≤2 files / clear fix → locate, edit, `review_diff`; **Standard**: features / refactors → skip design; **Full**: new visuals / redesigns → full flow below):

```
request (spec bundle, if any) → locate → design (Full) → direction gate (user picks) → full mockup
        → coder brief (+ the bundle's test cases) → coder (isolated scope)
        → lead review (+ logic self-check, unit tests) → build: no new warnings in changed files
        ↺ rejected: small fixes resume the coder's session (--resume); 2 rejected rounds trip the breaker
        → module UI tests → lead boots the simulator, installs, launches → user checks the page
        → wrap-up & retro → (module doc, on request)
```

Unit and UI tests apply when the project has them. With UI tests, login stays with the user (once, on a dedicated test device); the AI never touches credentials, and write-like APIs without a stub are blocked.

The user commits; the lead never does. Periodically prune stale rules/skills with `scripts/memory_check.py --audit-rules`.

## One model only

The three roles are a division of labour, not three models.

- **Same model, separate sessions (recommended):** set coder and designer to the same CLI/model. Each new task starts a fresh session that sees only the brief (`--resume` continues the executor's own session, never the lead's), so the review stays independent of the author's context.
- **Same model, sub-agents (no CLI needed):** if the lead's agent can spawn sub-agents (e.g. Claude Code's Agent tool, Cursor background agents), hand the brief to a sub-agent instead of `run_role.sh`. It starts with a clean context and sees only the brief, so you keep the author/reviewer separation without any extra CLI or `config.sh`. Don't use a mode that inherits the lead's context.
- **Single session, all three roles (no CLI needed):** no `run_role.sh`, no `config.sh`. The lead plays every role in order but keeps every gate: stop after design directions, write the brief before coding, run `review_diff.py` / `design_lint.py` and the review checklist before handing over. Self-review is weaker, so don't skip the scripts or the user's acceptance.

Without a CLI, what you get depends on where the lead runs:

| Lead runs in | Without a CLI |
|---|---|
| A coding agent that can read/write files and run commands (Claude Code, Cursor, Codex …) | Everything works; the scripts only need Python and git/svn |
| Web chat with no file access | Process only (direction gate, brief template, review checklist); checks are done by hand |

## Pros

**Pros**
- **Author and reviewer stay separate**: the coder starts each task in a fresh session that sees only the brief; the lead reviews the diff without the coder's context, and an unclear brief shows up at once.
- **The user picks the direction first**: new visuals and redesigns start with 2–3 directions; the full mockup comes only after the user chooses.
- **Fast / Standard / Full lanes**: small fixes skip the ceremony, refactors skip design, only redesigns take the full flow.
- **No model lock-in**: roles live in `config.sh`; swap a model in one line, add a CLI with a ~20-line adapter; quota errors fall back automatically, and `takeover_lead.sh` hands the lead role to another agent.
- **Scripts as a safety net**: `scope.py`, `review_diff.py` and `design_lint.py` catch out-of-scope edits, debug leftovers, unversioned files and mockup rule breaks; a build with new warnings in the changed files is never handed over.
- **Tests from the spec**: when a requirements tool produces a spec bundle, its test cases go into the brief, become unit tests by case id, and its manual checks feed the module's UI tests, so the user checks less by hand.
- **Bounded failure**: two rejected rounds on the same problem trip the circuit breaker (first write down and test the premise both fixes shared, then re-plan or ask the user).
- **Lessons stick**: pitfalls go into `.agents/MEMORY.md` and project rules, and the relevant ones are copied into the next brief.
- **Fewer mid-task stops**: the brief lists what the user has already authorized and sets a verification budget (each check passes once after the last edit).
- **Works with one model**: separate sessions, sub-agents, or one session playing all roles, gates kept.

## Limitations and costs

- **Not for everything**: skip it for one-off scripts, quick investigations, prototypes, folders without git/svn, or when nobody can build and accept on a device.
- **Slower and more tokens** than one agent editing directly: the full lane waits on the user twice, and each new task is a fresh session that re-reads the brief and code (small fixes can resume the previous one).
- **Setup and upkeep**: CLIs to install, log in and probe; `config.sh`, `AGENTS.md` and adapters to maintain.
- **The user stays in the loop**: directions, checking the running page, logging in for UI tests and commits are theirs.
- **Checks cover only what is written down**: scripts, screenshots and tests prove only the cases someone wrote; business logic outside them is still on the brief and the review. Single-session mode B reviews its own work.
- **Rules pile up**: every pitfall wants a new rule; prune with `memory_check.py --audit-rules` and gate data.

Details: `SKILL.md` §9.

## Saving tokens

Locate to `file:line` before dispatching, let scripts summarize big searches, name only 1–3 rules, read only the tail of logs and build output, one screenshot per check, cap design variants, one request per session, keep `AGENTS.md` small. Details: `references/token-saving.md`.

## Adding a CLI

Write `scripts/adapters/<name>.sh` with `ADAPTER_QUOTA_RE` and an `adapter_run <model> <workdir> <extra_dir> <prompt>` function (~20 lines; see `scripts/adapters/README.md`), set `CODER_ADAPTER=<name>`, run `--probe`.

## Changelog

[CHANGELOG.md](CHANGELOG.md) (English + 中文).

## License

[AGPL-3.0](LICENSE) (GNU Affero General Public License v3.0). Releases before 2026-12-18 were MIT.

---

## 中文

一套**模型不锁死**的多代理协作工作流：一个主控代理带编码、设计两个执行代理做真实需求。主控定位代码、写任务书、审 diff、编译、跑测试、启动模拟器装好 App；编码改代码；设计出 HTML 设计稿；用户选设计方向、看运行中的页面做最终验收。

- 谁来演哪个角色、用什么模型，都在 `config.sh` 一个文件里；换模型改一行，换 CLI 加一个约 20 行的适配器。主控额度耗尽时也可用 `scripts/takeover_lead.sh` + 共用 `leader-handoff.md` 平滑接管。
- 内置**轻/中/重三级分流**（小修直走快车道、重构跳过设计、大改版走完整方向门）、设计稿 6 维打分表（`references/design-review.md`）、动态逻辑自检与最坏数据 UI 压测（`references/ui-stress-test.md`），以及 `.agents/MEMORY.md` 唯一项目记忆体检、规则清理审计（`--audit-rules`）与历史会话检索（`scripts/memory_check.py`、`scripts/session_search.py`），以及无 LLM 关卡诊断（`scripts/gate_report.py`：哪道关卡在拦、哪道在漏、哪道没跑），以及可选的 Claude Code 派发 hook（`scripts/hooks/dispatch_guard.py`：脚本和子代理派发都管；svn 项目派编码前没 `scope start` 就拒绝，同一任务书第 3 次派发先问用户）。
- **流程**：需求（有需求包就从需求包开工）→ 摸底 → 设计（重装道）→ 方向门 → 完整稿 → 任务书（抄入需求包的相关测试用例）→ 编码 → 审 diff（含逻辑自检、单元测试）→ 编译：改动文件不许有新增警告 → 本模块 UI 测试 → 主控启动模拟器、装好、打开 App → 用户看页面 → 收尾复盘 →（模块文档）。打回的小修用 `run_role.sh --resume <上次日志>` 续接原会话（支持 cursor-agent、agy、claude），换方向或要独立视角时开新会话；连续 2 轮打回就熔断。单元测试和 UI 测试在项目有时才跑；UI 测试的登录由用户在专用测试设备上手动做一次，AI 不碰账号密码，没准备假返回的写操作接口一律拦下。
- **单个模型也能用**，三种方式：
  - 编码和设计填同一个 CLI/模型，分开会话（推荐）；
  - 主控代理能起子代理时（如 Claude Code 的 Agent 工具），把任务书交给子代理，**不需要 CLI 和 config.sh**，上下文同样是分开的；
  - 单个会话里主控按顺序扮演三个角色，**不需要 CLI 和 config.sh**，但方向门、任务书、脚本检查、用户验收一道都不能省。
  - 在能读写文件、跑命令的编码代理里，脚本照常可用；只有网页聊天时只能用流程和清单，检查靠人工。
- 安装：`npx skills add HappyiOSYuan/gated-assembly-line-agents`，然后在项目里对主控说「用 gated-assembly-line-agents 接入这个项目」。它会先自己查项目，最多问你 4 个问题，再用你正在用的模型写好配置、`AGENTS.md` 和项目需要的脚本，验证后派第一个活（`references/onboarding.md`）。需要 Python 3.8+，目前只在 macOS 上测过。想手动装，见上面折叠的表。
- 流程图（中文版）：

  ![gated-assembly-line-agents 流程图](docs/sop-poster.svg)

  第 2 页：专项工具 / 共享层 / 适用边界

  ![专项工具与适用边界](docs/sop-poster-tools.svg)

  网页版（连线流动 + 每一步的详细说明）https://happyiosyuan.github.io/gated-assembly-line-agents/sop-poster.html ；旧版可切换工具标注的图 https://happyiosyuan.github.io/gated-assembly-line-agents/workflow.html 。图里 `gf_*` 开头的是作者 iOS 项目自己的辅助脚本，仅作示例。
- **优点**：
  - 写的和审的分开：编码角色每个新任务都是只看任务书的新会话，主控审 diff 不带编码上下文，任务书不清楚会立刻暴露；
  - 方向先由用户定：新视觉、大改版先出 2–3 个方向，用户选完才出完整稿；
  - 快 / 标准 / 重装三条车道，小修不走全套，只有大改版走完整流程；
  - 模型不锁死：换模型改 `config.sh` 一行，换 CLI 加约 20 行适配器；额度用完自动换备用模型，主控可用 `takeover_lead.sh` 交接；
  - 脚本兜底：`scope.py`、`review_diff.py`、`design_lint.py` 查越界改动、调试残留、新文件未入库、设计稿违规；改动文件有新增编译警告就不交给用户；
  - 测试从需求来：有需求包时，测试用例抄进任务书、按用例编号写单元测试，「人工检查」里能自动化的交给 UI 测试，减少人工测试；
  - 出错有上限：同一问题连续 2 轮被打回就熔断，先写下并验证两轮共同依赖的前提，再重查根因或问用户；
  - 经验能沉淀：踩坑写进 `.agents/MEMORY.md` 和项目规则，派任务时抄相关几条；
  - 少在半路停下：任务书写明用户已授权的操作和验证预算（最后一次修改后各检查通过一次就算完成）；
  - 一个模型也能用（分开会话 / 子代理 / 单会话三角色），关卡都保留。
- **边界与代价**（详见 `SKILL.zh-CN.md` §9）：
  - 不适合一次性脚本、临时排查、原型验证、没有 git/svn 的目录，以及没人能编译、上设备验收的场景；
  - 比单代理直接改更慢、更费 token：重装道要等用户两次，每个新任务都是新会话，要重读任务书和代码（小修可以续接上次的会话）；
  - 有接入和维护成本：装 CLI、登录、探活，维护 `config.sh`、`AGENTS.md` 和适配器；
  - 用户要全程参与：选方向、看页面验收、UI 测试时手动登录、提交都在用户手里；
  - 脚本、截图和测试只覆盖写下来的用例，用例外的业务逻辑仍靠任务书和审查；结果上限取决于任务书和审查质量。
- **省 token**：派发前定位到文件:行号、大搜索交给脚本出摘要、规则只点 1–3 条、日志和编译只看结尾、一次一张截图、控制设计变体数量、一个需求一个会话、AGENTS.md 保持短小。详见 `references/token-saving.md`。
- `SKILL.md` 是英文版，`SKILL.zh-CN.md` 是中文版（想让代理读中文，把它改名为 `SKILL.md`）；模板和参考文档目前是中文；`examples/ios-uikit-swiftui/` 是一个真实 iOS 项目（已脱敏）的接入示例。

更新记录见 [CHANGELOG.md](CHANGELOG.md)。

许可证：[AGPL-3.0](LICENSE)（2026-12-18 之前发布的版本是 MIT）。
