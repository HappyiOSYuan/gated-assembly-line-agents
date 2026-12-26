# 适配器

每个适配器是一个被 `run_role.sh` source 的 bash 片段，只需提供两样东西：

```bash
ADAPTER_CLI='可选：命令名。派发前先查找不找得到，找不到就不派（退出码 6）'
ADAPTER_QUOTA_RE='额度用完时日志里会出现的文字（扩展正则，不区分大小写）'
ADAPTER_EMPTY_RE='可选：退出码是 0、其实什么都没产出时日志里的那句话（扩展正则）；日志全空不用配，会自动算失败'

adapter_run() {  # <model> <workdir> <extra_dir> <prompt>
  # model     空 = 用 CLI 默认模型
  # workdir   在这个目录里运行（编码=项目根，设计=设计目录）
  # extra_dir 额外允许读写的目录（设计角色时 = 项目根），可能为空
  # prompt    完整任务文本
  # 要求：非交互、跑完退出、退出码反映成败；输出直接打到 stdout/stderr
}
```

**续接（可选）**：想支持 `run_role.sh --resume`，适配器再做两件事：把会话 ID 写进 `$ADAPTER_SESSION_FILE`；`$ADAPTER_RESUME_ID` 非空时接着那个会话跑。不写 ID 的适配器照常能用，只是不能续接。

新增一个 CLI：复制最像的一个改参数，然后 `run_role.sh --probe coder` 验证（config 里把 `CODER_ADAPTER` 改成新文件名）。

| 适配器 | 实测 | 续接 | 备注 |
|---|---|---|---|
| cursor-agent | 是 | 是 | 跑完还原被 `--model` 改掉的默认模型；会话 ID 不存在时不报错，会开空会话，所以 ID 只从 `.session` 文件取 |
| agy | 是 | 是 | 无头不能跑命令；`--print-timeout 0` |
| codex | 是（--probe） | 未做 | 沙箱 workspace-write |
| claude | 是（--probe） | 是 | `--permission-mode acceptEdits` |
| aider | 否 | 未做 | 按文档参数写，欢迎修正 |
