# 适配器：Claude Code（claude -p，无头模式）
ADAPTER_CLI=claude
ADAPTER_QUOTA_RE='usage limit|rate limit|quota|credit balance'
# 执行角色不许提交 / 推送：在 CLI 层直接拒掉（run_role.sh 还会在事后比对版本库兜底）。
ADAPTER_DENY='Bash(git commit:*),Bash(git push:*),Bash(svn commit:*),Bash(svn ci:*)'

adapter_run() {  # <model> <workdir> <extra_dir> <prompt>
  local model="$1" workdir="$2" extra="$3" prompt="$4" sid args=(-p --disallowedTools "$ADAPTER_DENY" --permission-mode acceptEdits)
  [ -n "$model" ] && args+=(--model "$model")
  [ -n "$extra" ] && args+=(--add-dir "$extra")
  if [ -n "${ADAPTER_RESUME_ID:-}" ]; then
    args+=(--resume "$ADAPTER_RESUME_ID"); sid="$ADAPTER_RESUME_ID"
  else
    sid="$(uuidgen | tr 'A-Z' 'a-z')"; args+=(--session-id "$sid")
  fi
  [ -n "${ADAPTER_SESSION_FILE:-}" ] && echo "$sid" > "$ADAPTER_SESSION_FILE"
  (cd "$workdir" && claude "${args[@]}" "$prompt")
}
