#!/usr/bin/env python3
"""
派编码前的硬拦截（Claude Code PreToolUse hook，看 Bash 命令和 Agent / Task 子代理派发，不调大模型）。

两条规则，都来自 SKILL.md，以前只能靠主控自觉、事后用 gate_report.py 查：
  1. 派编码前必须 scope start（只在 svn 工作副本里查）：上次派编码之后没有新的 scope 快照 → 拒绝（deny），
     让主控先跑 scope start。同一条命令里先 scope start 再派发也算。
     git 项目靠分支 / PR 隔离，不查 scope（--scope on 可强制打开）。
  2. 熔断：同一会话里同一份任务书第 3 次派发 → 停下问用户（ask），用户点同意才放行。
     先按 SKILL.md「熔断止损」攻击前提，再换任务书或请用户拍板。
     run_role.sh 自己会数脚本派发的次数并拒绝第 3 次（dispatch_log.py，换主控也生效），这里不重复拦；
     但命令带 --approved "<用户原话>" 时，这里让用户亲自确认那句话，主控不能替用户编。

只认「在命令位置调用」的派发脚本（行首或 ; && || | ( 之后），grep / sed / cat 脚本文件不算。
默认认 `run_role.sh coder`；项目自己的派发脚本用 --coder-re 补上脚本名正则。
任务书路径取派发命令里的 `-f <路径>`；续接（--resume <日志>）算最初那份任务书，返工说明换文件名也照样计数；
路径里有 $变量 时没法确定是哪份，不计入熔断。
子代理派发（Agent / Task）：角色和任务书按 scripts/dispatch_roles.py 认（prompt 里的 tasks/code-*.md，
或 description 里的 coder / 编码）；只管编码角色，设计和只读子代理放行。
hook 自己出错一律放行（exit 0），不因为 hook 坏了卡住工作。

在项目的 .claude/settings.json 里注册（路径换成本 skill 的实际位置）：
  {"hooks": {"PreToolUse": [{"matcher": "Bash|Agent|Task", "hooks": [{"type": "command",
     "command": "python3 -I /path/to/gated-assembly-line-agents/scripts/hooks/dispatch_guard.py"}]}]}}

参数：
  --coder-re 正则     项目自己的编码派发脚本名，如 'gf_cursor\\.sh'（可多次）
  --scope-dir 目录    scope 快照目录（默认 $SOP_HOME/scope，即 scope.py 写的位置）
  --scope-re 正则     认作 scope start 的命令（默认 scope.py / *task_scope* 后跟 start）
  --max-dispatch N    同一任务书在一个会话里最多直接派几次（默认 2，第 N+1 次问用户）
  --fresh-min N       快照要在最近 N 分钟内（默认 120），且晚于本会话上一次派编码
  --scope auto|on|off  scope 规则：auto（默认）= 只在 svn 工作副本里查；on = 总是查；off = 不查
  --no-scope / --no-breaker   只开其中一条（--no-scope 等于 --scope off）
环境变量 SOP_HOOKS_OFF=1 时整体不生效。
状态文件：$SOP_HOME/hooks/<会话ID>.json（每次派发的时间和任务书）。
"""
import argparse
import glob
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dispatch_roles import agent_role, resumed_brief, vcs_of  # noqa: E402

SOP_HOME = os.environ.get("SOP_HOME", os.path.expanduser("~/.cache/gated-assembly-line-agents"))
CMD_POS = r"(?:^|[;&|(\n])\s*(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)*(?:(?:bash|sh|zsh|env|exec|nohup|time)\s+)*"
DEFAULT_CODER = r"\S*run_role\.sh\s+coder\b"
DEFAULT_SCOPE = r"(?:scope\.py|task_scope\S*)\s+start\b"


def args_parse(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--coder-re", action="append", default=[])
    ap.add_argument("--scope-dir", default=os.path.join(SOP_HOME, "scope"))
    ap.add_argument("--scope-re", default=DEFAULT_SCOPE)
    ap.add_argument("--max-dispatch", type=int, default=2)
    ap.add_argument("--fresh-min", type=int, default=120)
    ap.add_argument("--scope", choices=("auto", "on", "off"), default="auto")
    ap.add_argument("--no-scope", action="store_true")
    ap.add_argument("--no-breaker", action="store_true")
    return ap.parse_args(argv)


def find_dispatch(cmd, coder_res):
    """-> (match end index, matched text) of the first coder dispatch in command position, or None."""
    pats = [DEFAULT_CODER] + [r"\S*(?:%s)" % r for r in coder_res]
    best = None
    for p in pats:
        m = re.search(CMD_POS + "(" + p + ")", cmd)
        if m and (best is None or m.start(1) < best[0]):
            best = (m.start(1), m.end(1), m.group(1))
    return best


def brief_of(cmd, start, cwd):
    log = path_arg("--resume", cmd, start, cwd)
    return (log and resumed_brief(log)) or path_arg("-f", cmd, start, cwd)


def path_arg(flag, cmd, start, cwd):
    seg = re.split(r"[;&|\n]", cmd[start:], maxsplit=1)[0]
    m = re.search(r"(?:^|\s)" + flag + r"\s+(\"[^\"]+\"|'[^']+'|\S+)", seg)
    if not m:
        return None
    p = m.group(1).strip("\"'")
    # Resolve simple `VAR=value` assignments made earlier in the same command (O=x.md; … -f "$O").
    env = {k: v.strip("\"'") for k, v in
           re.findall(r"(?:^|[;&|\s])([A-Za-z_][A-Za-z0-9_]*)=(\"[^\"]*\"|'[^']*'|[^\s;&|]+)", cmd[:start])}
    p = re.sub(r"\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?", lambda v: env.get(v.group(1), v.group(0)), p)
    if "$" in p or "`" in p:
        return None
    p = os.path.expanduser(p)
    return os.path.normpath(p if os.path.isabs(p) else os.path.join(cwd or ".", p))


def load_state(session):
    d = os.path.join(SOP_HOME, "hooks")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, re.sub(r"[^A-Za-z0-9_.-]", "_", session or "nosession") + ".json")
    try:
        with open(path) as f:
            return path, json.load(f)
    except (OSError, ValueError):
        return path, {"dispatches": []}


def save_state(path, state):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def newest_snapshot(scope_dir, after, consumed):
    """Newest mtime of a snapshot written by `start` after `after`. scope.py `end` rewrites the
    file with a "mine" key, so an ended snapshot is not a fresh start. `consumed` holds tasks
    started inline with an earlier dispatch: that start's snapshot is written after the hook ran,
    so its first write (within 10 min) is bound here as used; a later `start` counts again."""
    best = 0
    for p in glob.glob(os.path.join(scope_dir, "*.json")):
        t = os.path.getmtime(p)
        if t <= after:
            continue
        c = consumed.get(os.path.basename(p)[:-5])
        if c:
            if "mtime" not in c and t <= c["since"] + 600:
                c["mtime"] = t
            if t <= c.get("mtime", 0):
                continue
        try:
            with open(p) as f:
                if "mine" in json.load(f):
                    continue
        except (OSError, ValueError):
            pass
        best = max(best, t)
    return best


def decide(kind, reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": kind,
        "permissionDecisionReason": reason,
    }}, ensure_ascii=False))
    sys.exit(0)


def main():
    if os.environ.get("SOP_HOOKS_OFF") == "1":
        return
    opt = args_parse(sys.argv[1:])
    data = json.load(sys.stdin)
    tool = data.get("tool_name")
    ti = data.get("tool_input") or {}
    cwd = data.get("cwd") or os.getcwd()
    if tool == "Bash":
        cmd = ti.get("command") or ""
        hit = find_dispatch(cmd, opt.coder_re)
        if not hit:
            return
        start, _end, who = hit
        brief = brief_of(cmd, start, cwd)
        by_script = bool(re.search(DEFAULT_CODER, who))
        quote = re.search(r"\s--approved[=\s]+(\"[^\"]*\"|'[^']*'|\S+)", re.split(r"[\n]", cmd[start:], maxsplit=1)[0]) if by_script else None
    elif tool in ("Agent", "Task"):
        role, brief = agent_role(ti, cwd)
        if role != "coder":
            return
        cmd, start, by_script, quote = "", 0, False, None
        who = "子代理「%s」" % (ti.get("description") or "?")
        brief = brief or None
    else:
        return
    scope_on = not opt.no_scope and (opt.scope == "on" or (opt.scope == "auto" and vcs_of(cwd) == "svn"))
    path, state = load_state(data.get("session_id"))
    last = max((d["t"] for d in state["dispatches"]), default=0)
    now = time.time()

    scoped_inline = re.search(opt.scope_re, cmd[:start])
    consumed = state.setdefault("consumed", {})
    if scope_on:
        if not scoped_inline and not newest_snapshot(os.path.expanduser(opt.scope_dir), max(last, now - opt.fresh_min * 60), consumed):
            save_state(path, state)
            decide("deny", (
                f"[dispatch_guard] 派编码前没跑 scope start（{who}）。"
                f"先跑 scope start <任务>（快照目录 {opt.scope_dir}），再派发；结束后 scope end <任务>。"
                "每次派编码都要新拍一次快照。"))

    entry = {"t": now, "brief": brief, "script": by_script}
    if scoped_inline:
        # An inline `scope start` writes its snapshot after this hook runs; mark that task's
        # snapshot as used so it does not also clear the next dispatch.
        m = re.search(opt.scope_re + r"\s+['\"]?([^\s'\";&|]+)", cmd[:start])
        if m:
            consumed[m.group(1)] = {"since": now}
    if quote and not opt.no_breaker:
        state["dispatches"].append(entry)
        save_state(path, state)
        decide("ask", f"[dispatch_guard] 熔断后再派。主控说你同意了，原话是 {quote.group(1)}。是你说的、也确实要再派，就点同意。")
    if brief and not opt.no_breaker:
        same = [d for d in state["dispatches"] if d.get("brief") == brief]
        n = len(same)
        if n >= opt.max_dispatch and not (by_script and all(d.get("script") for d in same)):
            state["dispatches"].append(entry)
            save_state(path, state)
            decide("ask", (
                f"[dispatch_guard] 熔断：任务书 {os.path.basename(brief)} 本会话已派 {n} 次，这是第 {n + 1} 次。"
                "按 SKILL.md「熔断止损」先攻击前提（写下两轮共同依赖的前提并验证），再改任务书或由用户拍板。"
                "确认要原样再派就点同意。"))

    state["dispatches"].append(entry)
    save_state(path, state)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # never block work because the hook broke
        print(f"[dispatch_guard] skipped: {e}", file=sys.stderr)
        sys.exit(0)
