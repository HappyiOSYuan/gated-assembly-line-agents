#!/usr/bin/env python3
"""
派发记录和派发前的两道关（run_role.sh 调用，不挑主控、不调大模型）。

记录：每次派发往 $SOP_HOME/events.jsonl 追加两行（start / end）。flow.py 和 gate_report.py 读它，
      所以主控不是 Claude Code 时也看得到进度和轮次。

关卡（只管编码角色，规则和 hooks/dispatch_guard.py 一样，放在这里是为了换主控也生效）：
  1. 熔断：同一份任务书 7 天内已派满 MAX_DISPATCH 次（默认 2）→ 拒绝，退出码 5。先问用户，
     用户同意后带上 --approved "<用户原话>" 再派；原话会记进记录和交接文件。
     没真正干活的不算次数：额度用完、没有产出、受阻（任务书和代码对不上）。
  2. svn 工作副本里派编码前没有新的 scope start 快照 → 拒绝，退出码 5。git 不查。
本脚本自己出错一律放行，不因为它坏了卡住工作。

用法（run_role.sh 内部）：
  dispatch_log.py check --role coder --root DIR [--brief F] [--approved 原话] [--max 2] [--scope auto|on|off] [--scope-dir DIR]
  dispatch_log.py start --id ID --role R --root DIR [--brief F] [--title T] [--adapter A] [--model M] [--pid P] ...
  dispatch_log.py end   --id ID --rc N --result ok|partial|blocked|timeout|quota|empty|overstep|failed [--model M] [--log F]
"""
import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "hooks"))
from dispatch_roles import vcs_of  # noqa: E402

NOT_A_ROUND = {"quota", "empty", "blocked"}
WINDOW_DAYS = 7
FRESH_MIN = 120


def sop_home():
    return os.environ.get("SOP_HOME") or os.path.expanduser("~/.cache/gated-assembly-line-agents")


def events_file():
    return os.path.join(sop_home(), "events.jsonl")


LEADS = {"claude": ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID"),
         "agy": ("ANTIGRAVITY_CONVERSATION_ID", "ANTIGRAVITY_CONVERSATION_ID")}   # 主控 → (环境标记, 会话 ID)


def nearest_cli():
    """往上找最近的主控进程：从 Claude 里再开 agy 时，环境标记两个都在，只有进程关系分得清。"""
    out = subprocess.run(["ps", "-axo", "pid=,ppid=,comm="], capture_output=True, text=True, timeout=5).stdout
    tree = {f[0]: (f[1], os.path.basename(f[2])) for f in (x.split(None, 2) for x in out.splitlines()) if len(f) == 3}
    pid = str(os.getppid())
    for _ in range(40):
        if pid not in tree:
            return ""
        pid, name = tree[pid]
        if name in LEADS:
            return name
    return ""


def who_leads(default=""):
    """-> (主控, 会话 ID)。环境里只有一家的标记就认它；两家都有看进程；都没有用 config 里的 LEAD_CLI。"""
    e = os.environ
    found = [k for k, (mark, _) in LEADS.items() if e.get(mark)]
    if len(found) > 1:
        try:
            found = [nearest_cli() or found[0]]
        except (OSError, subprocess.SubprocessError):
            pass
    return (found[0], e.get(LEADS[found[0]][1], "")) if found else (default or "?", "")


def append(rec):
    os.makedirs(sop_home(), exist_ok=True)
    with open(events_file(), "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def pid_alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except PermissionError:
        return True
    except (OSError, ValueError, TypeError):
        return False


def read(since=0):
    """-> 按开始时间排好的派发列表：start 的字段 + end / rc / result；还没结束的 end = 0。"""
    jobs = {}
    try:
        with open(events_file(), encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    d = json.loads(line)
                    if d["event"] == "start" and d["t"] >= since:
                        jobs[d["id"]] = dict(d, end=0, rc=None, result="")
                    elif d["event"] == "end" and d["id"] in jobs:
                        jobs[d["id"]].update({k: v for k, v in d.items() if k not in ("event", "t") and v != ""}, end=d["t"])
                except (ValueError, KeyError, TypeError):
                    continue
    except OSError:
        pass
    return sorted(jobs.values(), key=lambda j: j["t"])


def real(p):
    return os.path.realpath(os.path.expanduser(p)) if p else ""


def refuse(text):
    print("[派发被拦下] " + text)
    sys.exit(5)


def check(a):
    if a.role != "coder":
        return
    now = time.time()
    past = [j for j in read(now - WINDOW_DAYS * 86400) if j.get("role") == "coder"]
    brief = real(a.brief)
    same = [j for j in past if brief and real(j.get("brief")) == brief and j["result"] not in NOT_A_ROUND]
    if len(same) >= a.max and not a.approved.strip():
        refuse(f"熔断：任务书 {os.path.basename(brief)} 最近 {WINDOW_DAYS} 天已派 {len(same)} 次，这是第 {len(same) + 1} 次。\n"
               "先停下：写出前几轮共同依赖的那句前提并验证，再决定换思路、改任务书，还是请用户拍板。\n"
               "要原样再派必须先问用户；用户同意后，在命令里加 --approved \"<用户原话>\"。不要替用户编这句话。")
    if a.scope == "on" or (a.scope == "auto" and vcs_of(a.root) == "svn"):
        from dispatch_guard import newest_snapshot
        last = max((j["t"] for j in past if real(j.get("root")) == real(a.root)), default=0)
        if not newest_snapshot(os.path.expanduser(a.scope_dir), max(last, now - FRESH_MIN * 60), {}):
            refuse(f"派编码前没跑 scope start。先跑 scope.py start <任务>（快照目录 {a.scope_dir}），再派发；结束后 scope.py end <任务>。\n"
                   "每次派编码都要新拍一次快照。")


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="mode", required=True)
    c = sub.add_parser("check")
    c.add_argument("--max", type=int, default=2)
    c.add_argument("--scope", default="auto")
    c.add_argument("--scope-dir", default=os.path.join(sop_home(), "scope"))
    s = sub.add_parser("start")
    for k in ("id", "title", "adapter", "model", "log", "lead"):
        s.add_argument("--" + k, default="")
    for k in ("pid", "turn", "timeout"):
        s.add_argument("--" + k, type=int, default=0)
    for p in (c, s):
        p.add_argument("--role", required=True)
        p.add_argument("--root", required=True)
        p.add_argument("--brief", default="")
        p.add_argument("--approved", default="")
    e = sub.add_parser("end")
    e.add_argument("--rc", type=int, default=0)
    for k in ("id", "result", "model", "log"):
        e.add_argument("--" + k, default="")
    a = ap.parse_args(argv)
    if a.mode == "check":
        return check(a)
    rec = {k: v for k, v in vars(a).items() if k not in ("mode", "lead")}
    if a.mode == "start":
        rec["lead"], rec["session"] = who_leads(a.lead)
    append(dict(event=a.mode, t=time.time(), **rec))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except SystemExit:
        raise
    except Exception as ex:  # 记录坏了不能卡住派活
        print(f"[dispatch_log] 跳过：{ex}", file=sys.stderr)
        sys.exit(0)
