# gated-assembly-line-agents 配置。复制到 <项目根>/.sop/config.sh 后修改。
# run_role.sh 查找顺序：$SOP_CONFIG → <项目根>/.sop/config.sh → 本 skill 目录下的 config.sh
# 项目根 = 执行命令时所在 git/svn 工作区的根（找不到就用当前目录）。

# ---- 编码角色 ----
# 可选适配器：cursor-agent | codex | claude | agy | aider（见 scripts/adapters/）
CODER_ADAPTER="cursor-agent"
CODER_MODEL=""                      # 留空 = 该 CLI 的默认模型
CODER_FALLBACK=""                   # 空格分隔；额度用完时依次尝试，如 "claude-opus-5-5-medium auto"
                                    # 临时跳过主模型直奔备用：SOP_FORCE_FALLBACK=1 run_role.sh coder …
CODER_TIMEOUT_MIN=20                # 单次运行上限（分钟），超时终止并记「未完成 · timeout」；0 = 不限

# ---- 设计角色 ----
DESIGNER_ADAPTER="agy"
DESIGNER_MODEL=""                   # 如 "gemini-4-neon-high"
DESIGNER_FALLBACK=""                # 留空 = 不自动降级，额度用完停下问用户
DESIGNER_TIMEOUT_MIN=30            # 单次运行上限（分钟），超时终止并记「未完成 · timeout」；0 = 不限
DESIGN_DIR="DesignMockups"          # 设计稿根目录（相对项目根），建议加入版本库忽略

# ---- 主控 ----
LEAD_CLI="claude"                   # 平时的主控：claude | agy；scripts/takeover_lead.sh --start 用它开主控会话
LEAD_MODEL=""                       # 留空 = 该 CLI 的默认模型

# ---- 派发前的关卡（换哪个主控都生效）----
MAX_DISPATCH=2                      # 同一份编码任务书 7 天内最多直接派几次，再派要用户同意（--approved "<用户原话>"）
SCOPE_CHECK="auto"                  # auto = 只在 svn 里要求派编码前跑过 scope start | on | off

# ---- 备选主控（主控额度不足时，scripts/takeover_lead.sh 使用）----
LEAD_BACKUP_CLI="agy"               # 可选：agy | claude
LEAD_BACKUP_MODEL=""                # 如 "gemini-4-neon-high"

# ---- 运行目录 ----
SOP_HOME="${SOP_HOME:-${HOME}/.cache/gated-assembly-line-agents}"   # 任务书、日志、快照、leader-handoff.md 放这里，不进工程目录

# ---- 交给设计角色的固定前言（每次自动加在任务书前面）----
DESIGNER_PREAMBLE="重要：只用读文件 / 写文件 / 列目录工具，绝对不要调用任何 shell 命令（包括 ls、cat、find、grep），否则会被拒绝导致任务失败。你是 AGENTS.md 里的设计角色：只做设计。只读写当前目录（及附加目录）里的文件；不改工程代码。"

# ---- 交给编码角色的固定前言 ----
CODER_PREAMBLE="你是 AGENTS.md 里的编码角色：先读项目根 AGENTS.md，按任务书改代码，只改任务范围内的文件，按收尾清单自检后用简短报告结束，报告第一行写状态：完成 / 部分完成 / 受阻。任务书和代码对不上（行号变了、样板套不上、要求互相矛盾）就停下报「受阻」，写清卡在哪、缺什么，不要自己发挥。不要提交版本库。"
