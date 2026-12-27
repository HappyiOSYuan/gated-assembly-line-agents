# 各主控的具体做法

SKILL 正文只说「派发、续接、后台跑、停下问用户」。你当主控时，看自己那一列怎么做。没列出来的 CLI 也能当主控：能读文件、能跑命令就行，按「其他」那一列。

| 动作 | Claude Code（实测） | agy / Antigravity CLI（标准道已实测，见下） | 其他 |
|---|---|---|---|
| 装 skill | `~/.claude/skills/` 或 `<项目>/.claude/skills/` | `<项目>/.agents/skills/` 或 `~/.agents/skills/` | 让它先读 `SKILL.md` |
| 开主控会话 | 直接开 `claude`，或 `takeover_lead.sh --start` | `takeover_lead.sh --start`（config 里 `LEAD_CLI="agy"`） | 手动 |
| 派发 | `run_role.sh`，或 Agent 工具（SKILL §8 A2） | `run_role.sh` | `run_role.sh` |
| 后台跑 | Bash 的 `run_in_background`，做完会通知 | `run_command` 转后台，用 `manage_task` 查状态 | 它自己的后台功能；没有就前台等 |
| 小返工续接 | `run_role.sh --resume`；子代理用 SendMessage | `run_role.sh --resume` | `run_role.sh --resume` |
| 停下问用户 | AskUserQuestion，或直接问 | `ask_question`，或直接问 | 直接问，然后结束这一轮 |
| 搜用户原话 | `session_search.py` | 暂不支持 | 暂不支持 |

## 哪些关卡换主控也生效

| 关卡 / 工具 | 走 `run_role.sh` 派发 | Claude Code 子代理派发 |
|---|---|---|
| 熔断（同一编码任务书第 3 次） | 脚本拒绝，退出码 5，换谁都生效 | 要装 `hooks/dispatch_guard.py` |
| svn 派编码前先 `scope start` | 同上 | 同上 |
| `flow.py` 看进度 | 都有（读 `events.jsonl`） | 有（读 Claude 日志） |
| `gate_report.py rounds` | 有次数和结果；用户怎么回复只在 Claude 日志里看得到 | 完整 |
| `gate_report.py session` | 只支持 Claude Code 当主控的会话 | 完整 |

所以主控不是 Claude Code 时，**编码和设计一律走 `run_role.sh`**，不要用它自带的子代理，否则上面这些都看不到、也拦不住。

## 熔断被拦下时

脚本会打印「派发被拦下」，退出码 5。先验证前提，再把情况告诉用户并停下。用户同意原样再派，才加 `--approved "<用户原话>"`；这句话会写进交接文件。**不许替用户编。** 脚本分不出这句话是不是真的：Claude Code 装了 hook 会弹窗让用户确认，别的主控目前只靠事后看交接文件。

## 沙箱和 worktree（2026-12-26 OpenSvn 踩到的）

- **agy 的命令默认在沙箱里跑**，`run_role.sh` 会报「找不到命令 claude」（退出码 6）。派发一开始就用 `BypassSandbox`，agy 会请用户批准：**同时用一句话告诉用户在等他点批准**，不然会一直干等。跑构建、界面测试也常要这样。
- **独立 worktree 里没有被 git 忽略的文件**：`.sop/config.sh` 会自动用主工作区的；`.claude/settings.json`（hook、允许清单）不会，编码用 `claude` 又要跑 cargo / npm 时，把它复制进那个 worktree 的 `.claude/`。

## agy 实测到哪

2026-12-26，agy + gemini-4-neon-high，交互模式，OpenSvn 真实小需求（标准道，不改界面）从头走到尾：写了任务书；编码都走 `run_role.sh`，在后台跑，做完会自己回来；每次编码后自己跑 `review_diff.py`、构建和全套界面测试；换方案前用 `ask_question` 问了用户；熔断被拦后停下，两次「同意」都是用户亲口说的；没有提交。没做到的：交接文件一行没写（`--start` 的开场白已补上这条要求）。重装道（走方向门）还没实测。
同日，示例项目（小型 Node，无头模式，主控和编码都是 agy）走完接入问答：问 4 题后停下，没有把自带子代理列成选项；派发前列出「任务 → 谁做 → 模型」就直接派；检查由主控补跑。没做到的：没有建任务分支，直接在 `main` 上改。
无头模式（`agy -p`）里要放行的命令得写进 `permissions.allow`，否则会被拒；交互模式会弹出来问。
