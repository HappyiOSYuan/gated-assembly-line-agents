# 适配器：Cursor CLI（cursor-agent）
# 注意：cursor-agent 会把 --model 记成新的默认模型，这里跑完把配置还原。
# --force 放行所有命令（编码要编译，去不掉），但「明确 deny 的除外」：在项目 .cursor/cli.json 写
#   {"permissions":{"deny":["Shell(svn commit)","Shell(svn ci)","Shell(git commit)","Shell(git push)"]}}
# 实测（cursor-agent 2026.12.04）：按命令前缀匹配，`git commit -m x` 被拦，`git -c k=v commit` 拦不住。
# 没配也有兜底：run_role.sh 运行前后比对版本库，发现提交/推送就报警（退出码 3）。
ADAPTER_QUOTA_RE='usage limit|quota|out of (fast |premium )?requests|exceeded.*(limit|usage)|limit (reached|exceeded)|upgrade (your|to) (plan|pro)|insufficient (credits|balance)|spend limit'

adapter_run() {  # <model> <workdir> <extra_dir> <prompt>
  local model="$1" workdir="$2" prompt="$4" cfg="$HOME/.cursor/cli-config.json" bak="" rc
  if [ -n "$model" ] && [ -f "$cfg" ]; then bak="$(mktemp)"; cp "$cfg" "$bak"; fi
  if [ -n "$model" ]; then
    cursor-agent -p --trust --force --workspace "$workdir" --model "$model" "$prompt"
  else
    cursor-agent -p --trust --force --workspace "$workdir" "$prompt"
  fi
  rc=$?
  if [ -n "$bak" ]; then cp "$bak" "$cfg"; rm -f "$bak"; fi
  return $rc
}
