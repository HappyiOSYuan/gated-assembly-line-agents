# 各主控的具体做法

SKILL 正文只说「派发、续接、后台跑、停下问用户」。你当主控时，看自己那一列怎么做。没列出来的 CLI 也能当主控：能读文件、能跑命令就行，按「其他」那一列。

| 动作 | Claude Code（实测） | agy / Antigravity CLI（部分实测，见下） | 其他 |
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

## agy 实测到哪

2026-12-25，agy 1.6.4 + gemini-4-neon-high，无头模式：能调 `run_role.sh`；第 3 次被拦后停下来验证前提、请用户拍板，没有编造同意（只试了 1 次）。整套流程从头走到尾、后台派发、`ask_question` 还没实测，表里是按官方文档写的。
无头模式（`agy -p`）里要放行的命令得写进 `permissions.allow`，否则会被拒；交互模式会弹出来问。
