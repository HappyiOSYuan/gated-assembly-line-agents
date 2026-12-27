#!/bin/bash
# 调起编码或设计角色（外部 CLI），模型不锁死：谁来演、用什么模型都在 config.sh。
#
# 用法：
#   run_role.sh coder    -f <任务书.md> [-m 模型]
#   run_role.sh designer -d <设计目录> -f <任务书.md> [-m 模型] [--base <原稿目录>]
#   run_role.sh coder    "<一句话任务>"
#   run_role.sh coder    --resume <上次的日志.log> -f <返工说明.md>   # 小返工：接着上次的会话做（设计角色同理，-d 可省）
#   run_role.sh coder    -f <任务书.md> --approved "<用户原话>"   # 熔断后用户同意再派，才加这个
#   run_role.sh --probe coder|designer        # 让角色只回复 OK，确认 CLI 和模型可用
#
# 行为：
#   - 读取 config.sh（$SOP_CONFIG → <项目根>/.sop/config.sh → worktree 的主工作区 .sop/config.sh → skill 目录 config.sh）
#   - 依次尝试 主模型 → 备用模型：日志里出现适配器声明的额度报错就换下一个
#   - 设计角色：在设计目录里运行，项目根作为可读目录；已有 index.html / handoff.md 先备份成 _rN；
#     结束后自动跑 design_lint.py
#   - 日志写到 $SOP_HOME/logs/<角色>_<时间>.log；结束时只打印最后 30 行（报告段）
#   - stdin 一律接 /dev/null（不少 CLI 在后台会卡在读 stdin）
#   - 单次运行有上限：CODER_TIMEOUT_MIN / DESIGNER_TIMEOUT_MIN（分钟，0 = 不限）；超时杀掉整组进程，
#     退出码 124，并在 $SOP_HOME/leader-handoff.md 追加「未完成 · timeout」
#   - 报告状态：报告里的「状态：部分完成 / 受阻」自动记进 leader-handoff.md，gate_report.py stats 会统计
#   - 续接：每次运行把会话 ID、模型、任务书记在日志旁的 .session 文件；--resume 只认这个文件，不接受手填 ID
#     （cursor-agent 遇到不存在的 ID 不报错，会悄悄开空会话）。续接沿用上次的模型，不换备用模型；
#     轮次仍算在最初那份任务书头上（dispatch_guard / gate_report 都读 .session）
#   - 提交绊线（git）：执行角色的进程带着记录用的 git hook（scripts/githooks/），它在本仓库提交、动分支或推送
#     就留下记录 → 报警，退出码 3，写进 leader-handoff.md。主控自己同时做的 git 操作不带这个 hook，
#     只提示「有变化但不是执行角色留下的」，不算越权。svn 没有客户端 hook，仍靠前后比对 svnversion
#   - 派发前两道关（dispatch_log.py，换哪个主控都生效）：同一份编码任务书 7 天内第 3 次派发、
#     svn 里没有新的 scope start 快照 → 不派，退出码 5。config 里 MAX_DISPATCH / SCOPE_CHECK / SCOPE_DIR 可调
#   - 每次派发的开始和结束记进 $SOP_HOME/events.jsonl，flow.py / gate_report.py 读它
#   - 派发前先查执行角色的 CLI 找不找得到：找不到就不派，退出码 6，不算一次派发（多半是主控在沙箱里跑）
#   - 没有能用的 python3（3.8 以上）也不派，退出码 7：熔断和派发记录都靠它
#   - 空产出：退出码 0 但没有任何正文（例如 agy 被拒读文件后什么都没说）算失败，退出码 4
# 启动建议：用主控代理自己的「后台任务」功能运行本脚本（终端可见、完成会通知），
#          不要用 ( cmd & ) / nohup 脱离启动。

set -uo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
SKILL_DIR="$(dirname "$HERE")"

project_root() {  # 取最内层的工作区（git 仓库可能包着 svn 检出，例如用 git 管理的家目录）
  local g s
  g="$(git rev-parse --show-toplevel 2>/dev/null)"
  s="$(svn info --show-item wc-root 2>/dev/null)"
  if [ -n "$g" ] && [ -n "$s" ]; then
    [ ${#s} -gt ${#g} ] && echo "$s" || echo "$g"
  elif [ -n "$s" ]; then echo "$s"
  elif [ -n "$g" ]; then echo "$g"
  else pwd
  fi
}
ROOT="$(project_root)"

# 独立 worktree 里通常没有 .sop/（被 git 忽略）：退回主工作区的配置
main_config() {
  local common
  common="$(cd "$ROOT" && git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" || return 0
  case "$common" in */.git) echo "${common%/.git}/.sop/config.sh" ;; esac
}

load_config() {
  local c
  for c in "${SOP_CONFIG:-}" "$ROOT/.sop/config.sh" "$(main_config)" "$SKILL_DIR/config.sh"; do
    if [ -n "$c" ] && [ -f "$c" ]; then
      # shellcheck disable=SC1090
      . "$c"; echo "config: $c" >&2; return 0
    fi
  done
  echo "未找到 config.sh：复制 $SKILL_DIR/config.example.sh 到 $ROOT/.sop/config.sh 并填写" >&2
  exit 2
}

usage() { sed -n 2,34p "$0" >&2; exit 2; }

PROBE=0
if [ "${1:-}" = "--probe" ]; then PROBE=1; shift; fi
ROLE="${1:-}"; shift || true
case "$ROLE" in coder|designer) ;; *) usage ;; esac

TASK="" DIR="" BASE="" MODEL_OVERRIDE="" BRIEF="" RESUME="" APPROVED=""
while [ $# -gt 0 ]; do
  case "$1" in
    -f) TASK="$(cat "$2")"; BRIEF="$(cd "$(dirname "$2")" 2>/dev/null && pwd)/$(basename "$2")"; shift 2 ;;
    --resume) RESUME="${2:?--resume 需要上次的日志路径}"; shift 2 ;;
    --approved) APPROVED="${2:?--approved 需要用户原话}"; shift 2 ;;
    -d) DIR="$2"; shift 2 ;;
    -m) MODEL_OVERRIDE="$2"; shift 2 ;;
    --base) BASE="$2"; shift 2 ;;
    -h|--help) usage ;;
    *) TASK="$1"; shift ;;
  esac
done

load_config

# 续接：从日志旁的 .session 取上次的会话
session_get() { sed -n "s/^$1=//p" "$RESUME_FILE" | head -1; }
ADAPTER_RESUME_ID="" TURN=1
if [ -n "$RESUME" ]; then
  RESUME_FILE="${RESUME%.log}.session"
  [ -f "$RESUME_FILE" ] || { echo "不能续接：没有 ${RESUME_FILE}（那次运行没留下会话）→ 去掉 --resume，用完整任务书开新会话" >&2; exit 2; }
  [ -z "$MODEL_OVERRIDE" ] || { echo "续接沿用上次的模型，不能同时用 -m" >&2; exit 2; }
  [ "$(session_get role)" = "$ROLE" ] || { echo "不能续接：上次的角色是 $(session_get role)，这次是 $ROLE" >&2; exit 2; }
  ADAPTER_RESUME_ID="$(session_get id)"
  BRIEF="$(session_get brief)"
  TURN=$(( $(session_get turn) + 1 ))
  [ -n "$DIR" ] || [ "$ROLE" = coder ] || DIR="$(session_get workdir)"
fi
SOP_HOME="${SOP_HOME:-$HOME/.cache/gated-assembly-line-agents}"
mkdir -p "$SOP_HOME/logs"

if [ "$ROLE" = coder ]; then
  ADAPTER="${CODER_ADAPTER:?config 缺 CODER_ADAPTER}"
  MODEL="${MODEL_OVERRIDE:-${CODER_MODEL:-}}"; FALLBACK="${CODER_FALLBACK:-}"
  PREAMBLE="${CODER_PREAMBLE:-}"
  TIMEOUT_MIN="${CODER_TIMEOUT_MIN:-20}"
  WORKDIR="$ROOT"
else
  ADAPTER="${DESIGNER_ADAPTER:?config 缺 DESIGNER_ADAPTER}"
  MODEL="${MODEL_OVERRIDE:-${DESIGNER_MODEL:-}}"; FALLBACK="${DESIGNER_FALLBACK:-}"
  PREAMBLE="${DESIGNER_PREAMBLE:-}"
  TIMEOUT_MIN="${DESIGNER_TIMEOUT_MIN:-30}"
  if [ $PROBE -eq 0 ]; then
    [ -n "$DIR" ] || { echo "设计角色需要 -d <设计目录>" >&2; exit 2; }
    case "$DIR" in /*) ;; *) DIR="$ROOT/$DIR" ;; esac
    mkdir -p "$DIR"
    WORKDIR="$DIR"
  else
    WORKDIR="$ROOT"
  fi
fi

ADAPTER_FILE="$HERE/adapters/$ADAPTER.sh"
[ -f "$ADAPTER_FILE" ] || { echo "没有适配器：$ADAPTER_FILE" >&2; exit 2; }
# 适配器提供：adapter_run <model|""> <workdir> <extra_dir|""> <prompt> ；变量 ADAPTER_QUOTA_RE
# shellcheck disable=SC1090
. "$ADAPTER_FILE"
if [ -n "$RESUME" ]; then
  [ "$(session_get adapter)" = "$ADAPTER" ] || { echo "不能续接：上次用的是 $(session_get adapter)，现在配置是 $ADAPTER" >&2; exit 2; }
  [ "$(session_get workdir)" = "$WORKDIR" ] || { echo "不能续接：上次的目录是 $(session_get workdir)，这次是 $WORKDIR" >&2; exit 2; }
  MODEL="$(session_get model)"; FALLBACK=""
fi

if [ -n "${ADAPTER_CLI:-}" ] && ! command -v "$ADAPTER_CLI" >/dev/null 2>&1; then
  echo "[没有派发] 找不到命令 ${ADAPTER_CLI}，不算一次派发。" >&2
  echo "主控在沙箱里跑命令时常见：申请在沙箱外运行（agy 是 BypassSandbox），再跑同一条命令。沙箱外也找不到，就是没装或不在 PATH 里。" >&2
  echo "当前 PATH：$PATH" >&2
  exit 6
fi

# 熔断、派发记录、设计稿自检都靠 Python：没有它就会不声不响地跳过，所以派发前就停
if ! python3 -I -c 'import sys; sys.exit(sys.version_info < (3, 8))' >/dev/null 2>&1; then
  echo "[没有派发] 需要能运行的 python3（3.8 以上），不算一次派发。没有它，熔断和派发记录都不起作用。" >&2
  echo "请用户同意后再装：macOS 用 xcode-select --install 或 brew install python；Linux 用系统的包管理器。装好后重跑同一条命令。" >&2
  exit 7
fi

if [ $PROBE -eq 1 ]; then
  TASK="只回复 OK 两个字母，不要做任何其他事。"
  PREAMBLE=""
fi
[ -n "$TASK" ] || usage

PROMPT="$TASK"
[ -n "$PREAMBLE" ] && PROMPT="$PREAMBLE

$TASK"

export SOP_HOME
if [ $PROBE -eq 0 ]; then
  python3 -I "$HERE/dispatch_log.py" check --role "$ROLE" --root "$ROOT" --brief "$BRIEF" --approved "$APPROVED" \
    --max "${MAX_DISPATCH:-2}" --scope "${SCOPE_CHECK:-auto}" --scope-dir "${SCOPE_DIR:-$SOP_HOME/scope}"
  [ $? -eq 5 ] && exit 5   # 只认明确的拒绝；检查脚本自己坏了照常派
fi

if [ "$ROLE" = designer ] && [ $PROBE -eq 0 ] && [ -f "$DIR/index.html" ]; then
  n=0; while [ -e "$DIR/index_r${n}.html" ]; do n=$((n+1)); done
  cp "$DIR/index.html" "$DIR/index_r${n}.html"
  [ -f "$DIR/handoff.md" ] && cp "$DIR/handoff.md" "$DIR/handoff_r$n.md"
  echo "备份：index_r${n}.html"
fi

EXTRA=""
[ "$ROLE" = designer ] && [ $PROBE -eq 0 ] && EXTRA="$ROOT"

STAMP="$(date +%Y%m%d_%H%M%S)"
[ $PROBE -eq 1 ] && TIMEOUT_MIN=2
HANDOFF="$SOP_HOME/leader-handoff.md"
TASK_TITLE="$(printf '%s\n' "$TASK" | grep -m1 -v '^[[:space:]]*$' | sed 's/^#* *//' | cut -c1-60)"
handoff_note() { [ $PROBE -eq 1 ] || echo "- $(date '+%Y-%m-%d %H:%M') [run_role] ${ROLE}「${TASK_TITLE}」${1} · 日志 ${LOG}" >> "$HANDOFF"; }

vcs_state() {  # 提交 / 推送会改变的状态：git HEAD + 上游分支
  ( cd "$ROOT" || exit 0
    git rev-parse -q --verify HEAD 2>/dev/null
    git rev-parse -q --verify '@{u}' 2>/dev/null
  ) | tr '\n' ' '
}
svn_state() { ( cd "$ROOT" && [ -d .svn ] && command -v svnversion >/dev/null && svnversion . 2>/dev/null ); }

# 只给执行角色的进程挂上记录 hook：用环境变量传 core.hooksPath，不改仓库配置，主控的 git 不受影响。
GIT_TRACE_FILE=""
executor_git_env() {
  local n="${GIT_CONFIG_COUNT:-0}" common
  common="$(cd "$ROOT" && git rev-parse --path-format=absolute --git-common-dir 2>/dev/null)" || return 0
  export "GIT_CONFIG_KEY_$n=core.hooksPath" "GIT_CONFIG_VALUE_$n=$HERE/githooks" "GIT_CONFIG_COUNT=$((n + 1))"
  export SOP_GIT_TRACE="$GIT_TRACE_FILE" SOP_GIT_COMMON="$common"
}

run_with_timeout() {  # <分钟> <日志> ；自身会话里跑 adapter_run，超时杀整组
  local min="$1" log="$2" pid waited=0 limit
  set -m
  ( executor_git_env; adapter_run "$m" "$WORKDIR" "$EXTRA" "$PROMPT" ) < /dev/null > "$log" 2>&1 &
  pid=$!
  set +m
  if [ "$min" -le 0 ] 2>/dev/null; then wait "$pid"; return $?; fi
  limit=$((min * 60))
  while kill -0 "$pid" 2>/dev/null; do
    if [ $waited -ge $limit ]; then
      echo "[run_role] 超过 ${min} 分钟上限，终止执行角色" >> "$log"
      kill -TERM -- "-$pid" 2>/dev/null; sleep 5; kill -KILL -- "-$pid" 2>/dev/null
      wait "$pid" 2>/dev/null
      return 124
    fi
    sleep 5; waited=$((waited + 5))
  done
  wait "$pid"
}

VCS_BEFORE="$(vcs_state)"; SVN_BEFORE="$(svn_state)"
GIT_TRACE_FILE="$(mktemp)"
if [ -z "$RESUME" ] && [ "${SOP_FORCE_FALLBACK:-0}" = "1" ] && [ -n "$FALLBACK" ]; then
  CANDIDATES="$FALLBACK"
else
  CANDIDATES="${MODEL:-__default__} $FALLBACK"
fi
EVENT_ID="${STAMP}_$$"
LOG="$SOP_HOME/logs/${ROLE}_${STAMP}.log"
if [ $PROBE -eq 0 ]; then
  python3 -I "$HERE/dispatch_log.py" start --id "$EVENT_ID" --role "$ROLE" --root "$ROOT" --brief "$BRIEF" --title "$TASK_TITLE" \
    --adapter "$ADAPTER" --model "$MODEL" --pid $$ --turn "$TURN" --timeout "$TIMEOUT_MIN" --approved "$APPROVED" --lead "${LEAD_CLI:-}"
  [ -z "$APPROVED" ] || handoff_note "用户同意再派：「${APPROVED}」"
fi
rc=1 STATUS=""
for m in $CANDIDATES; do
  [ "$m" = "__default__" ] && m=""
  LOG="$SOP_HOME/logs/${ROLE}_${STAMP}_${m:-default}.log"
  ADAPTER_SESSION_FILE="${LOG%.log}.sid"   # 适配器把会话 ID 写到这里；不支持续接的适配器不写
  echo "角色：$ROLE  适配器：$ADAPTER  模型：${m:-默认}  日志：$LOG${RESUME:+  续接第 $TURN 轮}"
  run_with_timeout "$TIMEOUT_MIN" "$LOG"
  rc=$?
  if [ $rc -eq 124 ]; then
    echo "超时（${TIMEOUT_MIN} 分钟）→ 不换模型，交主控决定：拆小任务书或查卡在哪"
    handoff_note "未完成 · timeout ${TIMEOUT_MIN}min"
    break
  fi
  if [ -n "${ADAPTER_QUOTA_RE:-}" ] && grep -Eiq "$ADAPTER_QUOTA_RE" "$LOG" \
     && [ "$(wc -l < "$LOG")" -lt 40 ]; then
    echo "额度用完（$(grep -Eio "$ADAPTER_QUOTA_RE" "$LOG" | head -1)）→ 换下一个模型"
    rc=75
    continue
  fi
  if [ $rc -eq 0 ] && { ! grep -q '[^[:space:]]' "$LOG" || { [ -n "${ADAPTER_EMPTY_RE:-}" ] && grep -Eq "$ADAPTER_EMPTY_RE" "$LOG"; }; }; then
    echo "没有产出（退出码 0，但没有正文）→ 按失败处理，看日志里的原因再决定重派"
    handoff_note "未完成 · 没有产出"
    rc=4
  fi
  break
done

SID="$(head -1 "$ADAPTER_SESSION_FILE" 2>/dev/null)"; rm -f "$ADAPTER_SESSION_FILE"
if [ $PROBE -eq 0 ] && [ -n "$SID" ] && [ $rc -ne 75 ]; then
  printf '%s\n' "id=$SID" "role=$ROLE" "adapter=$ADAPTER" "model=$m" "workdir=$WORKDIR" "brief=$BRIEF" "turn=$TURN" > "${LOG%.log}.session"
  echo "小返工可续接：--resume $LOG"
fi

echo "--- 退出码 ${rc}，日志结尾："
grep -v '^[[:space:]]*$' "$LOG" | tail -30

if [ $rc -ne 124 ] && [ $PROBE -eq 0 ]; then
  STATUS="$(tail -60 "$LOG" | grep -Eio '(状态|status)[*[:space:]]*[：:][*[:space:]]*(部分完成|受阻|partial|blocked)' | tail -1 \
    | grep -Eio '部分完成|受阻|partial|blocked')"
  case "$STATUS" in
    受阻|[Bb]locked) handoff_note "受阻（任务书和代码对不上，回①摸底改任务书）" ;;
    部分完成|[Pp]artial) handoff_note "部分完成" ;;
  esac
fi

VCS_AFTER="$(vcs_state)"; SVN_AFTER="$(svn_state)"
if [ -s "$GIT_TRACE_FILE" ]; then
  echo "!!! 执行角色在本仓库提交、动了分支或推送——不许这样做，先查清再继续："
  sort -u "$GIT_TRACE_FILE" | head -10
  handoff_note "越权 · 版本库被提交/推送"
  [ $rc -eq 0 ] && rc=3
elif [ "$SVN_BEFORE" != "$SVN_AFTER" ]; then
  echo "!!! 执行期间 svn 版本号变了（前：${SVN_BEFORE} / 后：${SVN_AFTER}）——执行角色不许提交，先查清再继续"
  handoff_note "越权 · 版本库被提交/推送"
  [ $rc -eq 0 ] && rc=3
elif [ "$VCS_BEFORE" != "$VCS_AFTER" ]; then
  echo "提示：执行期间 git 有变化（前：${VCS_BEFORE} / 后：${VCS_AFTER}），没有执行角色留下的记录，多半是主控自己提交、切分支或拉取；不是你做的就查一下"
fi
rm -f "$GIT_TRACE_FILE"

if [ "$ROLE" = designer ] && [ $PROBE -eq 0 ] && [ -f "$DIR/index.html" ]; then
  echo "--- 设计稿自检："
  if [ -n "$BASE" ]; then
    case "$BASE" in /*) ;; *) BASE="$ROOT/$BASE" ;; esac
    python3 -I "$HERE/design_lint.py" "$DIR" --base "$BASE" --limit 5
  else
    python3 -I "$HERE/design_lint.py" "$DIR" --limit 5
  fi
fi

if [ $PROBE -eq 0 ]; then
  case "$rc" in
    0) case "$STATUS" in 受阻|[Bb]locked) RESULT=blocked ;; 部分完成|[Pp]artial) RESULT=partial ;; *) RESULT=ok ;; esac ;;
    3) RESULT=overstep ;; 4) RESULT=empty ;; 75) RESULT=quota ;; 124) RESULT=timeout ;; *) RESULT=failed ;;
  esac
  python3 -I "$HERE/dispatch_log.py" end --id "$EVENT_ID" --rc "$rc" --result "$RESULT" --model "$m" --log "$LOG"
fi
exit $rc
