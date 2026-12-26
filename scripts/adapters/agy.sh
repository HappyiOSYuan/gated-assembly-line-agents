# 适配器：Antigravity CLI（agy，Gemini 模型）
# 无头模式会自动拒绝 shell 命令：任务书里写明「不运行任何命令」，素材由主控提前准备好。
# --print-timeout 必须为 0（非 0 时只打印帮助）。
# 会话 ID 只有 JSON 输出里有：用 --output-format json 跑，再把正文还原到日志；解析不了就原样输出。
ADAPTER_CLI=agy
ADAPTER_QUOTA_RE='RESOURCE_EXHAUSTED|quota reached'
# 工具被拒、什么都没说时 agy 仍然退出 0，只留这一行：run_role.sh 据此按失败处理
ADAPTER_EMPTY_RE='^agy: no output produced'

adapter_run() {  # <model> <workdir> <extra_dir> <prompt>
  local model="$1" workdir="$2" extra="$3" prompt="$4" raw rc
  local args=(--mode accept-edits --print-timeout 0 --output-format json)
  [ -n "$model" ] && args+=(--model "$model")
  [ -n "$extra" ] && args+=(--add-dir "$extra")
  [ -n "${ADAPTER_RESUME_ID:-}" ] && args+=(--conversation "$ADAPTER_RESUME_ID")
  raw="$(mktemp)"
  (cd "$workdir" && agy "${args[@]}" -p "$prompt") > "$raw"
  rc=$?
  python3 -I - "$raw" "${ADAPTER_SESSION_FILE:-}" <<'PY'
import json, sys
text = open(sys.argv[1], encoding="utf-8", errors="replace").read()
try:
    d = json.loads(text)
    ok = d.get("status") == "SUCCESS" and isinstance(d.get("response"), str)
except (ValueError, AttributeError):
    d, ok = {}, False
print(d["response"] if ok else text)
if isinstance(d, dict) and d.get("conversation_id") and sys.argv[2]:
    open(sys.argv[2], "w").write(d["conversation_id"] + "\n")
PY
  rm -f "$raw"
  return $rc
}
