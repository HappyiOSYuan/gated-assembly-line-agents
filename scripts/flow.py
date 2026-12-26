#!/usr/bin/env python3
"""
现在做到哪了：各项目的主控会话里，哪些派活 / 后台任务还在跑、跑了多久、按以往大概还要多久、刚做完什么。

只读两处：Claude Code 的会话日志（~/.claude/projects），和 run_role.sh 自己写的派发记录（$SOP_HOME/events.jsonl，
主控不是 Claude Code 时靠它；只看得到走脚本的派发，看不到主控自己在做什么）。不调大模型，不改任何文件，不用主控记账。
在另一个终端标签里开着看，不用打断主控：

  python3 -I flow.py                     # 最近 12 小时有动静的所有项目
  python3 -I flow.py --project OpenSvn   # 只看一个项目
  python3 -I flow.py --watch             # 每 10 秒刷新，Ctrl-C 退出
  python3 -I flow.py --backtest          # 用历史派活检验「大概还要多久」准不准

「大概还要」来自同一项目、同一角色以往派活的耗时：给最近 8 次里中位数到九成的范围，样本不到 5 次就不估。
任务大小差别很大，只当参考。「没看到检查」是提醒去看一眼，不是说一定漏了。
--coder-re / --designer-re：项目自己的派发脚本名正则（默认已认 run_role.sh、gf_cursor、gf_gemini）。
"""
import argparse
import datetime
import glob
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dispatch_log  # noqa: E402
from dispatch_roles import BACKGROUND, TASK_ID, agent_role  # noqa: E402

BASE = os.path.expanduser("~/.claude/projects")
POS = r"(?:^|[;&|(\n])\s*(?:[A-Za-z_]\w*=\S*\s+)*(?:(?:bash|sh|zsh|env)\s+)?"
NOTICE = re.compile(r"<task-notification>.*?</task-notification>", re.S)
CHECK = re.compile(
    r"\b(?:npm|pnpm|yarn)\b[^|;&\n]*\b(?:test|typecheck|build|ui-test|visual|check|lint)|\bnpx [^|;&\n]*(?:vitest|tsc|playwright)"
    r"|\b(?:vue-tsc|vitest|pytest|xcodebuild)\b|\bcargo (?:build|test|clippy|check)|\bswift (?:build|test)|\bgh (?:pr checks|run watch)"
    r"|review_diff\.py|design_lint\.py|gf_(?:build_summary|sim_verify|logic_test|uitest|design_lint)")
HEREDOC = re.compile(r"<<-?\s*([\"']?)(\w+)\1[^\n]*\n.*?(?:\n\s*\2(?=\s|$)|\Z)", re.S)   # 写文件的正文不是命令
ENDED = {"blocked": "受阻", "timeout": "超时", "quota": "额度用完", "empty": "没有产出", "overstep": "越权提交"}
ROLE = {"coder": "编码", "designer": "设计", "bg": "后台"}


def ts(s):
    return datetime.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def texts(c):
    if isinstance(c, str):
        return c
    return "\n".join(b.get("text", "") for b in c or [] if isinstance(b, dict) and b.get("type") == "text")


def mins(sec):
    m = int(round(sec / 60))
    return "不到 1 分钟" if m < 1 else f"{m} 分钟" if m < 60 else f"{m // 60} 小时 {m % 60} 分"


class Session:
    def __init__(self, path, coder_re, designer_re):
        self.path, self.jobs, self.by_task = path, {}, {}
        self.cwd = self.user = ""
        self.user_at = self.last = self.checked = 0
        self.working, self.asking = False, ""   # 这一轮还没收尾；停在向用户提问的工具上（记它的 id）
        self.script = re.compile(POS + r"(\S*(?:run_role\.sh\s+(?:--probe\s+)?(coder|designer)\b|(" + coder_re + r")|(" + designer_re + r"))\S*)([^;&|\n]*)")
        self.read()

    def read(self):
        seen = set()
        with open(self.path, encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(d, dict) or d.get("isSidechain") or not d.get("timestamp"):
                    continue
                if d.get("uuid"):
                    if d["uuid"] in seen:   # 续接的会话会把旧记录抄一遍
                        continue
                    seen.add(d["uuid"])
                self.feed(d, line)

    def feed(self, d, line):
        t = ts(d["timestamp"])
        self.last = max(self.last, t)
        self.cwd = self.cwd or d.get("cwd") or ""
        kind, c = d.get("type"), (d.get("message") or {}).get("content")
        self.turn(d, kind, c)
        if kind == "assistant":
            for b in c if isinstance(c, list) else []:
                if b.get("type") == "tool_use":
                    self.tool(b, t)
            return
        if "<task-notification>" in line:
            for n in NOTICE.findall(self.notice_text(d)):
                self.notice(n, t)
        if kind != "user":
            att = d.get("attachment") or {}
            if att.get("type") == "queued_command":
                self.said(texts(att.get("prompt")), t)
            return
        for b in c if isinstance(c, list) else []:
            if b.get("type") == "tool_result":
                self.result(b, t)
        if not d.get("isMeta"):
            self.said(texts(c), t)

    def turn(self, d, kind, c):
        """主控这一轮是还在干，还是已经收尾：看日志里的收尾标志，不看多久没动静。"""
        blocks = [b for b in c if isinstance(b, dict)] if isinstance(c, list) else []
        if kind == "assistant":
            uses = [b for b in blocks if b.get("type") == "tool_use"]
            self.working = bool(uses) or (d["message"].get("stop_reason") in (None, "tool_use") and not d.get("isApiErrorMessage"))
            for b in uses:
                if b.get("name") in ("AskUserQuestion", "ExitPlanMode"):
                    self.asking = b.get("id")
        elif kind == "system" and d.get("subtype") == "turn_duration":
            self.working, self.asking = False, ""
        elif kind == "user" and not d.get("isCompactSummary"):
            done = [b.get("tool_use_id") for b in blocks if b.get("type") == "tool_result"]
            text = texts(c).lstrip()
            if self.asking in done or not done:
                self.asking = ""
            if text.startswith("[Request interrupted"):
                self.working = False
            elif done or not re.match(r"<(?:command-|local-command|bash-)|Caveat:", text):   # /clear 这类本地命令不算开工
                self.working = True

    @staticmethod
    def notice_text(d):
        """通知可能在用户消息、排队记录或附件里，把所有字符串拼起来找。"""
        out, todo = [], [d]
        while todo:
            x = todo.pop()
            if isinstance(x, str):
                out.append(x)
            elif isinstance(x, dict):
                todo.extend(v for k, v in x.items() if k != "toolUseResult")
            elif isinstance(x, list):
                # 工具输出里引用的通知文字不算
                todo.extend(v for v in x if not (isinstance(v, dict) and v.get("type") == "tool_result"))
        return "\n".join(out)

    def said(self, text, t):
        text = re.sub(r"<(system-reminder|task-notification)[^>]*>.*?</\1[^>]*>", "", text or "", flags=re.S).strip()
        if text and not re.match(r"<|\[(?:Image|Request|SYSTEM)|Another Claude session|This session is being continued|Caveat:", text):
            self.user, self.user_at = " ".join(text.split()), t

    def tool(self, b, t):
        i, name = b.get("input") or {}, b.get("name")
        role = title = None
        if name in ("Agent", "Task"):
            role, brief = agent_role(i, self.cwd)
            title = i.get("description") or os.path.basename(brief or "")
            role = role or "bg"
        elif name == "Bash":
            cmd = HEREDOC.sub("<<", i.get("command") or "")
            if CHECK.search(cmd):
                self.checked = t
            m = self.script.search(cmd)
            if m and "--probe" not in m.group(0):
                role = m.group(2) or ("coder" if m.group(3) else "designer")
                f = re.search(r"-f\s+[\"']?([^\s\"']+)", m.group(5) or "")
                title = os.path.basename(f.group(1)) if f and "$" not in f.group(1) else i.get("description")
            else:
                role, title = "bg", i.get("description") or " ".join(cmd.split())[:50]
        elif name == "TaskStop":
            j = self.by_task.get(str(i.get("task_id") or i.get("shell_id") or ""))
            if j:
                j.update(end=t, stopped=True)
        elif name == "SendMessage":
            j = self.by_task.get(str(i.get("to") or ""))
            if j and j["end"]:       # 续接：同一个子代理又干一轮
                j.update(start=t, end=0, stopped=False, failed=False, resumed=True)
        if role:
            self.jobs[b.get("id")] = dict(role=role, title=title or "?", start=t, end=0, stopped=False,
                                          async_=False, resumed=False, failed=False, task="", via=name)

    def result(self, b, t):
        j = self.jobs.get(b.get("tool_use_id"))
        if not j or j["end"]:
            return
        s = texts(b.get("content"))
        head = s[:600]
        if BACKGROUND.match(head):
            j["async_"] = True
            m = TASK_ID.search(head)
            if m:
                j["task"] = m.group(1)
                self.by_task[m.group(1)] = j
        elif not j["async_"]:
            j["end"] = t

    def notice(self, n, t):
        st = re.search(r"<status>(\w+)</status>", n)
        if not st:       # 只是进度事件，不是结束
            return
        m = re.search(r"<tool-use-id>([^<]+)<", n)
        k = re.search(r"<task-id>([^<]+)<", n)
        j = self.jobs.get(m.group(1)) if m else None
        j = j or (self.by_task.get(k.group(1)) if k else None)
        if j and not j["end"] and t >= j["start"]:
            j.update(end=t, stopped=st.group(1) in ("killed", "stopped"), failed=st.group(1) == "failed")

    def alive(self, j):
        """这个任务最后一次有动静的时间：子代理看它自己的日志，其余看整个会话。"""
        p = os.path.join(self.path[:-6], "subagents", f"agent-{j['task']}.jsonl")
        return os.path.getmtime(p) if j["task"] and os.path.exists(p) else self.last


class Recorded:
    """派发记录拼成的会话（主控不是 Claude Code，或它的日志已经不在）。字段和 Session 一样，给 show 用。"""
    working, asking, user, user_at = False, "", "", 0
    checked = float("inf")    # 看不到主控跑没跑检查，不提醒

    def __init__(self, lead, sid, events):
        self.lead, self.path, self.cwd, self.jobs = lead, (sid or lead) + ".events", events[0]["root"], {}
        for e in events:
            limit = (e.get("timeout") or 240) * 60 + 600
            gone = not e["end"] and (time.time() - e["t"] > limit or not dispatch_log.pid_alive(e.get("pid")))
            self.jobs[e["id"]] = dict(
                role=e["role"], title=os.path.basename(e.get("brief") or "") or e.get("title") or "?", start=e["t"],
                end=e["end"] or (e["t"] if gone else 0), stopped=False, failed=gone or e["result"] not in ("", "ok", "partial"),
                gone=gone, async_=True, resumed=(e.get("turn") or 1) > 1, task="", via="Bash", result=e["result"])
        self.last = max(max(j["start"], j["end"]) for j in self.jobs.values())

    def alive(self, j):
        return time.time()    # 进程还在就算有动静；执行角色的日志多半跑完才写


def recorded(a):
    """-> {项目目录名: [Recorded]}；Claude Code 日志里已经有的派发不重复算。"""
    by = {}
    for e in dispatch_log.read(time.time() - a.history * 86400):
        slug = re.sub(r"[^A-Za-z0-9]", "-", e["root"])
        if e["lead"] == "claude" and e.get("session") and glob.glob(os.path.join(BASE, "*", e["session"] + ".jsonl")):
            continue
        by.setdefault((slug, e["lead"], e.get("session") or ""), []).append(e)
    out = {}
    for (slug, lead, sid), es in by.items():
        out.setdefault(os.path.join(BASE, slug), []).append(Recorded(lead, sid, es))
    return out


def quant(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(q * len(xs)))]


def durations(sessions, role):
    return [(j["start"], j["end"] - j["start"]) for s in sessions for j in s.jobs.values()
            if j["role"] == role and j["end"] and not (j["stopped"] or j["failed"] or j["resumed"]) and j["end"] - j["start"] > 20]


RECENT, HIGH = 8, .9   # 只看最近几次、上限取九成：各项目回测 85%–96% 落在上限内（2026-12-25）


def left(past, used):
    """按「已经跑了 used 秒还没完」的以往任务估剩余；没有可比的返回 None。"""
    if len(past) < 5:
        return ""
    longer = [d for d in past if d > used]
    if len(longer) < 3:
        return "比以往大多数都久，去看一眼"
    a, b = quant(longer, .5) - used, quant(longer, HIGH) - used
    if mins(a) == mins(b):
        return f"大概还要 {mins(a)}"
    return f"大概还要 {round(a / 60)}–{round(b / 60)} 分钟" if 60 <= a and b < 3600 else f"大概还要 {mins(a)}到{mins(b)}"


def load(a, all_history=False):
    groups = {}
    for d in glob.glob(os.path.join(BASE, "*")):
        if a.project and not any(p.lower() in os.path.basename(d).lower() for p in a.project):
            continue
        files = glob.glob(os.path.join(d, "*.jsonl"))
        now = time.time()
        if not all_history and not any(now - os.path.getmtime(f) < a.hours * 3600 for f in files):
            continue
        ss = [cached(f, a) for f in files if now - os.path.getmtime(f) < a.history * 86400]
        if ss:
            groups[d] = ss
    for d, ss in recorded(a).items():
        if a.project and not any(p.lower() in os.path.basename(d).lower() for p in a.project):
            continue
        groups[d] = groups.get(d, []) + ss
    return groups


_cache = {}


def cached(f, a):
    key = (os.path.getmtime(f), os.path.getsize(f))
    if _cache.get(f, (None,))[0] != key:
        _cache[f] = (key, Session(f, a.coder_re, a.designer_re))
    return _cache[f][1]


def clock(t, now):
    return time.strftime("%H:%M" if now - t < 43200 else "%m-%d %H:%M", time.localtime(t))


def show(a, now=None):
    now, busy, idle = now or time.time(), [], []
    for d, ss in load(a).items():
        past = {r: [x for _, x in sorted(durations(ss, r))[-RECENT:]] for r in ("coder", "designer")}
        for s in ss:
            lead = getattr(s, "lead", "")
            if now - s.last > a.hours * 3600 and not (lead and any(not j["end"] for j in s.jobs.values())):
                continue
            if not (s.user or lead) or re.search(r"/(?:private/)?(?:tmp|var/folders)/", s.cwd):
                continue
            name = (os.path.basename(s.cwd) or os.path.basename(d)) + (f" · 主控 {lead}" if lead else "")
            run = [j for j in s.jobs.values() if not j["end"] and (j["async_"] or now - s.last < 900)
                   and (j["role"] != "bg" or now - j["start"] > 30)]
            fin = [j for j in s.jobs.values() if j["end"] and j["role"] != "bg" and (j["end"] > s.user_at or now - j["end"] < 3600)]
            said = s.user[:60] + ("…" if len(s.user) > 60 else "")
            stale = s.working and not s.asking and now - s.last > a.quiet * 60   # 没收尾又很久没动静：关掉了，或在等批准
            active = s.working and not stale
            if lead and not run and not fin:
                continue
            if not run and not active and (not fin or now - s.last > 7200):
                idle.append((s.last, f"  {name}（{os.path.basename(s.path)[:4]}）· {mins(now - s.last)}前"
                             + (" · 上一轮没收尾，可能断了或在等你批准" if stale else "") + (f" · 你最后说：{said}" if said else "")))
                continue
            out = [f"■ {name}（{os.path.basename(s.path)[:4]}）· 最后动静 {mins(now - s.last)}前"]
            if said:
                out.append(f"  你最后说（{clock(s.user_at, now)}）：{said}")
            for j in sorted(run, key=lambda j: j["start"]):
                used, quiet = now - j["start"], now - s.alive(j)
                note = "" if j["role"] == "bg" else left(past[j["role"]], used)
                if quiet > a.quiet * 60:
                    note = f"{mins(quiet)}没动静，可能已经断了"
                out.append(f"  ▶ 在跑 [{ROLE[j['role']]}] {j['title'][:60]} · 已 {mins(used)}" + (f" · {note}" if note else ""))
            for j in sorted(fin, key=lambda j: j["end"])[-5:]:
                ok = j["stopped"] or j["failed"] or s.checked > j["end"] or (j["role"] == "designer" and j["via"] == "Bash")
                out.append(f"  {'✗' if j['stopped'] or j['failed'] else '✓'} {'停掉' if j['stopped'] else ENDED.get(j.get('result'), '断了' if j.get('gone') else '失败') if j['failed'] else '做完'} [{ROLE[j['role']]}] {j['title'][:60]} · {clock(j['end'], now)}，"
                           f"用了 {mins(j['end'] - j['start'])}{'' if ok else ' · 之后没看到检查'}")
            if not run:
                out.append("  没有在跑的任务" if lead else "  没有在跑的任务" + ("，在等你回答它的提问" if s.asking else "，主控正在忙" if active
                                        else "，上一轮没收尾，可能断了或在等你批准" if stale else "，在等你回话或已经结束"))
            busy.append((bool(run), s.last, "\n".join(out)))
    parts = [x[2] for x in sorted(busy, reverse=True)]
    if idle:
        parts.append("空闲的会话：\n" + "\n".join(x[1] for x in sorted(idle, reverse=True)))
    return "\n\n".join(parts) or f"最近 {a.hours:g} 小时没有活动的会话。"


def backtest(a):
    """每次派活只用它之前的历史来估，看实际耗时有没有超过当时给的上限。"""
    for d, ss in load(a, all_history=True).items():
        for role in ("coder", "designer"):
            xs = sorted(durations(ss, role))
            n = under = 0
            errs = []
            for i, (start, dur) in enumerate(xs):
                past = [p for s0, p in xs[:i] if s0 + p < start][-RECENT:]
                if len(past) < 5:
                    continue
                n += 1
                under += dur <= quant(past, HIGH)
                errs.append(max(dur, quant(past, .5)) / max(1, min(dur, quant(past, .5))))
            if n:
                v = [x for _, x in xs]
                print(f"{os.path.basename(d)[-34:]:<36}{ROLE[role]} 样本 {len(xs):>3} · 中位 {mins(quant(v, .5))} · 80% 在 {mins(quant(v, .8))}内"
                      f" · 回测 {n} 次：{under / n:.0%} 没超过当时给的上限，与中位数典型相差 {quant(errs, .5):.1f} 倍")
    return 0


def main():
    ap = argparse.ArgumentParser(formatter_class=argparse.RawDescriptionHelpFormatter, description=__doc__)
    ap.add_argument("--project", action="append", default=[], help="项目目录名的一部分，可多次")
    ap.add_argument("--hours", type=float, default=12, help="只看最近几小时有动静的会话（默认 12）")
    ap.add_argument("--history", type=float, default=30, help="用最近几天的派活估时间（默认 30）")
    ap.add_argument("--quiet", type=float, default=15, help="几分钟没动静就提示可能断了（默认 15）")
    ap.add_argument("--watch", action="store_true")
    ap.add_argument("--backtest", action="store_true")
    ap.add_argument("--coder-re", default=r"gf_cursor\.sh")
    ap.add_argument("--designer-re", default=r"gf_gemini\.sh")
    a = ap.parse_args()
    if a.backtest:
        return backtest(a)
    if not a.watch:
        print(show(a))
        return 0
    try:
        while True:
            s = show(a)
            print("\033[2J\033[H" + time.strftime("%H:%M:%S") + "  每 10 秒刷新，Ctrl-C 退出\n\n" + s, flush=True)
            time.sleep(10)
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
