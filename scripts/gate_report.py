#!/usr/bin/env python3
"""
关卡诊断（只读，无 LLM）：用证据回答「哪道关卡在拦问题、哪道在漏、哪道没跑」。

两种用法：

  1) stats —— 汇总交接文件里的验收行（2026-12-18 起不再要求手写，只读旧记录和脚本自动写的行）（「轮次 N · 发现者 …」/「rounds N · found by …」）
     python3 -I gate_report.py stats [--file leader-handoff.md] [--archive] [--since YYYY-MM-DD]
     输出：任务数、平均轮次、轮次分布、每个发现者拦下几次、从没拦过的关卡、用户兜底占比。
     用来执行 SKILL.md 第 6 节「用数据删关卡」。

  2) session —— 读一次主控会话记录（Claude Code 的 .jsonl），找出流程哪一步跳过或失灵
     python3 -I gate_report.py session [会话ID前缀 | latest] [--project SUBSTR] [--file x.jsonl]
                   [--build-re 正则] [--coder-re 正则] [--designer-re 正则] [--json]

     怎么切轮次：一次派发（run_role.sh / 项目自己的派发脚本 / 子代理 / 主控直接改代码）开一轮；
     子代理（Agent / Task）按 dispatch_roles.py 认成编码 / 设计（prompt 里的 tasks/code-*.md、description 里的 coder 等），
     和脚本派发一样查关卡；认不出角色的记 subagent，不查。
     后台任务等到它的完成通知，前台任务等到它的结果（是不是后台看工具返回，不看派发参数）；
     完成后主控收了尾（结束这一次回复）才算交给用户，再下一条用户消息才是对这一轮的反馈。
     执行角色还在跑、或主控还在检查时用户说的话，不算反馈。
     派发到用户反馈之间跑过的检查都算这一轮的关卡；任务书里写明让执行代理收尾时跑的检查、
     主控读派发日志（tail/cat *.log / *.output）时看到的检查摘要也算（报告里标「执行方」）。

     报告：
       - [跳过] 编码轮交给用户前没跑 review_diff；设计轮没跑 design_lint
       - [跳过] 同一任务书派了 ≥3 次，或连续 2 轮被打回后又派第 3 轮 —— 熔断没生效
       - [漏网] 用户打回：列出这一轮跑过的关卡（它们都没拦住）
       - [提醒] 派编码前没跑 scope start（只查 svn 项目；git 靠分支 / PR 隔离）；没编译；主控直接改代码后没审
     每条带 `会话ID#序号`，可直接用 session_search.py --session <ID> --around <序号> 看上下文。
     项目给脚本加了前缀（gf_review_diff.py）也能认；自家派发脚本用 --coder-re / --designer-re 指定。

  3) runs —— 跨会话统计每个检查脚本跑了几次、几次报出问题（零拦截 + 高成本 = 删的候选）
     python3 -I gate_report.py runs [--project SUBSTR ...] [--since YYYY-MM-DD] [--tools-re 正则] [--flag-re 正则]
     「报出问题」= 退出码非 0，或输出匹配 --flag-re（默认 error≥1 / BUILD FAILED / FAILED）。
     命令只读脚本（cat / grep / sed 等）不算跑过。拿不准的用 --samples 看原文。

  4) rounds —— 跨会话从日志里数轮次（不靠主控事后回忆）：每次派发算一轮，看它交给用户后是被打回、验收、还是没反馈
     python3 -I gate_report.py rounds [--project SUBSTR ...] [--since YYYY-MM-DD] [--coder-re …] [--designer-re …] [--build-re …]
     和 stats 的自报数字对照：日志打回率明显高于自报返工率，说明验收行少记了轮次。
     用户的回复多半是新需求 / 追加修改 / 做决定，关键词分不出「漏网 bug」和「口味」：认不出的记「?」，
     加 --list 逐轮列出用户原话，复查时照原话判断，不靠主控事后回忆。

  验收行的发现者可以写到具体关卡：`发现者 脚本:L09/审diff`、`脚本:design_lint`、`设计评分`、`break-ui`。
  冒号前是大类（统计照旧），冒号后是细项（stats 另列「按关卡」）。

限制：只认 Claude Code 的会话格式（~/.claude/projects/*/*.jsonl）；用户「打回 / 验收」靠关键词判断，
结论当线索看，拿不准的回原文核对。
"""
import argparse
import collections
import glob
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dispatch_log  # noqa: E402
from dispatch_roles import BACKGROUND, TASK_ID, agent_role, resumed_brief, vcs_of  # noqa: E402

# ======================= stats =======================

FINDER_ALIASES = {
    "script": "脚本", "scripts": "脚本", "脚本": "脚本", "lint": "脚本",
    "diff-review": "审diff", "review": "审diff", "审diff": "审diff",
    "build": "编译", "compile": "编译", "编译": "编译",
    "user": "用户", "用户": "用户",
    "需求": "需求", "request": "需求", "taste": "需求", "无": "无", "none": "无",
}
CANON_FINDERS = ["脚本", "审diff", "编译"]
ACCEPT_ROW = re.compile(r"(?:轮次|rounds)\s*(\d+|\?)\s*[·・|,，]\s*(?:发现者|found by)\s*(.+)$", re.I)
DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")
RUN_EVENTS = [("受阻", re.compile(r"\[run_role\].*受阻")), ("部分完成", re.compile(r"\[run_role\].*部分完成")),
              ("超时", re.compile(r"\[run_role\].*timeout")), ("没有产出", re.compile(r"\[run_role\].*没有产出")),
              ("越权提交", re.compile(r"\[run_role\].*越权"))]


def sop_home():
    return os.environ.get("SOP_HOME", os.path.expanduser("~/.cache/gated-assembly-line-agents"))


def cmd_stats(a):
    path = a.file or os.path.join(sop_home(), "leader-handoff.md")
    files = [path]
    if a.archive:
        files.append(os.path.join(os.path.dirname(path), "leader-handoff-archive.md"))
    rows = []
    events = collections.Counter()
    for f in files:
        if not os.path.exists(f):
            continue
        with open(f, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                d0 = DATE_RE.search(line)
                if "[run_role]" in line and not (a.since and d0 and d0.group(1) < a.since):
                    for name, rx in RUN_EVENTS:
                        if rx.search(line):
                            events[name] += 1
                            break
                m = ACCEPT_ROW.search(line.strip())
                if not m:
                    continue
                d = DATE_RE.search(line)
                date = d.group(1) if d else ""
                if a.since and date and date < a.since:
                    continue
                who = re.split(r"[；;（(，,。]| · |[：:]\s", m.group(2), maxsplit=1)[0].replace("*", "")
                cats, det = set(), set()
                for tok in (x.strip() for x in re.split(r"[/、+\s]+", who) if x.strip()):
                    cat, _, sub = tok.replace("：", ":").partition(":")
                    cat = FINDER_ALIASES.get(cat.lower(), cat.lower())
                    cats.add(cat)
                    if sub and len(sub) <= 24 and cat not in ("用户", "需求", "无", "?"):
                        det.add(f"{cat}:{sub}")
                rows.append((date, m.group(1), cats, det))
    if events:
        print("执行角色异常结束（run_role.sh 自动记录）：" + " · ".join(f"{k} {events[k]}" for k, _ in RUN_EVENTS if events[k]))
        if events["受阻"]:
            print("  受阻 = 任务书和代码对不上：多了就说明该给任务书加一道独立检查（派发前用干净上下文挑错）")
        if events["越权提交"]:
            print("  越权提交：在 CLI 层补 deny（2026-12-25 以前的 git 记录可能是主控自己提交造成的误报，先核对）")
        print()
    if not rows:
        print(f"没找到验收行（{path}）。验收时补「· 验收 · 轮次 N · 发现者 …」，攒 1–2 周再跑。")
        return 0

    n = len(rows)
    dates = sorted(d for d, _, _, _ in rows if d)
    rounds = [int(r) for _, r, _, _ in rows if r.isdigit()]
    dist = collections.Counter(min(r, 4) for r in rounds)
    caught = collections.Counter(f for _, _, fs, _ in rows for f in fs)
    detail = collections.Counter(x for _, _, _, ds in rows for x in ds)
    print(f"验收 {n} 个任务（{dates[0] if dates else '?'} ~ {dates[-1] if dates else '?'}）")
    if rounds:
        avg = sum(rounds) / len(rounds)
        print(f"平均轮次 {avg:.2f}；分布 " + " · ".join(f"{k if k < 4 else '4+'}轮 {dist[k]}" for k in sorted(dist)))
        print(f"一次通过率 {dist[1] / len(rounds):.0%}")
    print("\n发现者（一个任务里出现过就记 1 次）：")
    for g in CANON_FINDERS + ["用户"] + sorted(k for k in caught if k not in CANON_FINDERS + ["用户", "?"]):
        if g == "需求":
            print(f"  {g:<6} {caught.get(g, 0)}（用户定口味 / 追加需求，不算漏网）")
            continue
        print(f"  {g:<6} {caught.get(g, 0)}")
    if caught.get("?"):
        print(f"  ?      {caught['?']}（没记清）")
    if detail:
        print("\n按关卡（发现者写了「大类:关卡」的）：")
        for k, v in detail.most_common():
            print(f"  {k:<24} {v}")
    else:
        print("\n还没有写到具体关卡的验收行（例：`发现者 脚本:L09/审diff`），删关卡要靠 `runs` 看跑了几次。")

    print("\n结论：")
    never = [g for g in CANON_FINDERS if not caught.get(g)]
    if never:
        print(f"  - 从没拦下过问题：{'、'.join(never)} —— 样本够（≥10 个任务）后交用户确认是否删掉或改造")
    if caught.get("用户", 0) / n >= 0.3:
        print(f"  - 用户兜底 {caught['用户'] / n:.0%}：漏到用户的偏多，用 `gate_report.py session` 看漏在哪一步，补那一步")
    if rounds and sum(rounds) / len(rounds) > 2:
        print("  - 平均轮次 > 2：任务书不够准或熔断没起作用，抽几次会话看看")
    if n < 10:
        print(f"  - 只有 {n} 个样本，先别删关卡")
    return 0


# ======================= session =======================

USER_REJECT = re.compile(
    r"不对|不行|还是不|还是有|还是没|又出|又有|没变|没生效|没效果|报错|闪退|崩溃|崩了|有问题|错了|不是这样|不满意|"
    r"不显示|显示不|没显示|不应该|还有个问题|还有一个问题|丢了|没反应|点不了|不能用|对不上|"
    r"\bbug\b|\bwrong\b|still (?:broken|wrong|there)|broken|doesn'?t work|not working|crash", re.I)
USER_ACCEPT = re.compile(
    r"^(?:好了|可以了?|没问题了?|ok|okay|lgtm|通过|搞定|验收通过)[。!！.\s]*$|提交了|验收通过|改动没问题|"
    r"确认(?:了，?)?(?:可以|没问题|无误)|(?:这批|都|已经)可以了|^没问题了?|确认无误", re.I)
NOT_FEEDBACK = re.compile(r"^(?:This session is being continued|\[Request interrupted|<command-|<local-command)")
NOTICE = re.compile(r"<task-notification>.*?</task-notification>", re.S)
NOTICE_ID = re.compile(r"<(?:tool-use-id|task-id)>([^<\s]+)</")
ACCEPT_LINE = re.compile(r"轮次\s*(?:\d+|\?)|rounds\s*(?:\d+|\?)", re.I)
DEFAULT_BUILD = (r"xcodebuild|gradlew?\b|npm run build|pnpm (?:run )?build|yarn build|swift build|"
                 r"cargo build|^make\b|build\.sh|\bchecks\.py")
GATES = [  # (名字, 正则, 匹配对象)  "prog" = 脚本文件名；"seg" = 整段命令
    ("scope_start", re.compile(r"(?:scope\.py|task_scope\S*)\s+start\b"), "seg"),
    ("review_diff", re.compile(r"review_diff"), "prog"),
    ("design_lint", re.compile(r"design_lint"), "prog"),
    ("memory_check", re.compile(r"memory_check"), "prog"),
    ("test", re.compile(r"\b(?:npm|pnpm|yarn)\b[^\n]*\b(?:test|typecheck|ui-test|visual|check|lint)\b|\b(?:vitest|vue-tsc|tsc|playwright|pytest)\b"
                        r"|\bcargo (?:test|clippy|check)|\bswift test|\bgh (?:pr checks|run watch)|gf_(?:logic_test|uitest)|\bchecks\.py"), "seg"),
    ("screenshot", re.compile(r"simctl io .*screenshot|adb .*screencap|screencapture|_shot\b"), "seg"),
]
ENV_ASSIGN = re.compile(r"^(?:[A-Za-z_][A-Za-z0-9_]*=\S*\s+)+")
NOT_RUN = ("cd ", "echo ", "grep ", "rg ", "cat ", "sed ", "/bin/ls", "ls ", "tail ", "head ", "wc ", "find ", "printf ",
           "for ", "do ", "done", "if ", "then", "fi", "svn ", "git ", "cp ", "mv ", "diff ", "open ", "mkdir ", "chmod ")
DOC_FILE = re.compile(r"\.(?:md|txt|json|html|csv)$|/\.sop/|leader-handoff|MEMORY", re.I)
LOG_READ = re.compile(r"\b(?:tail|cat|less|head)\b[^|;&]*\.(?:output|log)\b")
LOG_SIGNS = [  # 派发脚本 / 执行代理日志里的检查摘要
    ("review_diff", re.compile(r"review[_ ]diff[^\n]{0,80}(?:error|warn|0 ?error|通过)|^--- ?review", re.I | re.M)),
    ("design_lint", re.compile(r"design[_ ]lint[^\n]{0,80}(?:error|warn|通过)|^--- ?design lint", re.I | re.M)),
    ("build", re.compile(r"BUILD (?:SUCCEEDED|FAILED)|编译(?:通过|成功|失败)|\berror: |Build complete", re.M)),
]
EDIT_TOOLS = ("tool:Edit", "tool:Write", "tool:MultiEdit", "tool:NotebookEdit")


def split_unquoted(cmd):
    """按引号外的 && || ; | 换行切分（引号里的 | 和换行不算）。"""
    parts, buf, q, i = [], [], None, 0
    while i < len(cmd):
        c = cmd[i]
        if q:
            buf.append(c)
            if c == "\\" and q == '"' and i + 1 < len(cmd):
                buf.append(cmd[i + 1])
                i += 1
            elif c == q:
                q = None
        elif c in "'\"":
            q = c
            buf.append(c)
        elif c == "\\" and cmd[i + 1:i + 2] == "\n":
            buf.append(" ")
            i += 1
        elif c in ";|&\n":
            if c == "&" and cmd[i + 1:i + 2] != "&":
                buf.append(c)
            else:
                parts.append("".join(buf))
                buf = []
                if cmd[i + 1:i + 2] == c and c in "|&":
                    i += 1
        else:
            buf.append(c)
        i += 1
    parts.append("".join(buf))
    return parts


def heads(cmd):
    """命令里真正执行的每一段（去掉环境变量和 python3 -I 前缀）。grep/cat 里提到脚本名不算跑过。"""
    cmd = re.sub(r"<<-?\s*'?(\w+)'?.*?^\1$", "", cmd, flags=re.S | re.M)  # 去掉 heredoc 正文
    for seg in split_unquoted(cmd):
        seg = ENV_ASSIGN.sub("", seg.strip())
        seg = re.sub(r"^(?:python3?|bash|sh|zsh)(?:\s+-\w+)*\s+", "", seg)
        if seg and not seg.startswith(NOT_RUN):
            yield seg


def short_path(p):
    p = os.path.expanduser(p or "").rstrip("/")
    parts = p.split("/")
    return "/".join(parts[-2:]) if len(parts) >= 2 else p


def brief_of(seg):
    r = re.search(r"--resume\s+(\S+)", seg)   # 续接的返工算在最初那份任务书头上
    if r and resumed_brief(r.group(1).strip("\"'")):
        return resumed_brief(r.group(1).strip("\"'"))
    m = re.search(r"(?:-f|--file)\s+(\S+)", seg)
    return os.path.expanduser(m.group(1)) if m else ""


def gates_in(text, build_re):
    """一段文字（任务书收尾命令）里写明要跑的检查。"""
    found = {n for n, rx, _ in GATES if rx.search(text)}
    if build_re.search(text):
        found.add("build")
    return found


def default_project_hint():
    for cmd in (["svn", "info", "--show-item", "wc-root"], ["git", "rev-parse", "--show-toplevel"]):
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=3).stdout.strip()
            if out:
                return os.path.basename(out).replace(".", "-")
        except Exception:
            pass
    return os.path.basename(os.getcwd()).replace(".", "-")


def find_session(a):
    if a.file:
        return a.file
    base = os.path.expanduser("~/.claude/projects")
    proj = (a.project if a.project is not None else default_project_hint()).lower()
    files = [f for d in glob.glob(os.path.join(base, "*"))
             if os.path.isdir(d) and proj in os.path.basename(d).lower()
             for f in glob.glob(os.path.join(d, "*.jsonl"))]
    if not files:
        return None
    if a.sid in (None, "latest"):
        return max(files, key=os.path.getmtime)
    match = [f for f in files if os.path.basename(f).startswith(a.sid)]
    return match[0] if match else None


def text_of(content):
    if isinstance(content, str):
        return content
    return "\n".join(b.get("text", "") for b in content or [] if isinstance(b, dict) and b.get("type") == "text")


def finished(text):
    """完成通知里的调用号和任务号（有的通知只带任务号）。没有 <status> 的只是进度，不算完成。"""
    return [i for n in NOTICE.findall(text) if "<status>" in n for i in NOTICE_ID.findall(n)]


def events(path):
    """产出 (序号, 种类, 内容, tool_use_id)。序号与 session_search.py 一致；工具调用挂在前一条消息的序号上。"""
    idx = 0
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("type") not in ("user", "assistant") or d.get("isMeta"):
                # 新版 Claude Code 把后台任务的完成通知记成 queue-operation / attachment，不是用户消息
                if "<task-notification>" in line:
                    for tid in finished(line):
                        yield idx, "notify", "", tid
                if d.get("type") == "system" and d.get("subtype") == "turn_duration":
                    yield idx, "turn_end", "", None
                continue
            content = (d.get("message") or {}).get("content")
            t = text_of(content).strip()
            if d["type"] == "user" and "<task-notification>" in t[:200]:
                for tid in finished(t):
                    yield idx, "notify", "", tid
                continue
            if t and not t.startswith("<system-reminder>"):
                idx += 1
                yield idx, "user_text" if d["type"] == "user" else "lead_text", t, None
            if d["type"] == "user" and isinstance(content, list):
                for b in content:
                    if isinstance(b, dict) and b.get("type") == "tool_result":
                        yield idx, "result", text_of(b.get("content")), b.get("tool_use_id")
            if d["type"] == "assistant" and isinstance(content, list):
                for b in content:
                    if isinstance(b, dict) and b.get("type") == "tool_use":
                        yield idx, "tool:" + b.get("name", ""), b.get("input") or {}, b.get("id")
            if d["type"] == "assistant" and (d.get("message") or {}).get("stop_reason") not in (None, "tool_use"):
                yield idx, "turn_end", "", None


def session_cwd(path):
    """会话第一条记录里的工作目录（判断项目用 git 还是 svn）。"""
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                cwd = json.loads(line).get("cwd")
            except (ValueError, AttributeError):
                continue
            if cwd:
                return cwd
    return None


class Session:
    def __init__(self, a, cwd=None):
        self.cwd = cwd
        self.vcs = vcs_of(cwd) if cwd and os.path.isdir(cwd) else None   # None = 不知道，照旧查 scope
        self.build_re = re.compile(a.build_re or DEFAULT_BUILD)
        self.coder_re = re.compile(a.coder_re) if a.coder_re else None
        self.designer_re = re.compile(a.designer_re) if a.designer_re else None
        self.briefs = {}          # 任务书绝对路径 → 内容（主控 Write 时记下）
        self.open = []            # 还没收到用户反馈的轮次
        self.rounds = []          # 已结束的轮次
        self.loose = set()        # 不属于任何轮次时跑的关卡（如派发前的 scope start）
        self.seen_build = False
        self.accept_at = None
        self.notes = []           # (级别, 序号, 文字)
        self.cmd_of = {}          # tool_use_id → 命令（用来认「读派发日志」的结果）

    # ---- 轮次 ----
    def start(self, kind, brief, idx, tid, done=False, via="script"):
        r = dict(kind=kind, brief=short_path(brief) or "?", at=idx, tid=tid, task="", done=done, handed=False,
                 gates=set(self.loose), by_exec=set(), via=via)
        if brief in self.briefs:
            r["by_exec"] = gates_in(self.briefs[brief], self.build_re)
        self.loose = set()
        self.open.append(r)

    def add_gates(self, names):
        if not names:
            return
        if self.open:
            for r in self.open:
                r["gates"] |= names
        else:
            self.loose |= names

    def role_of(self, seg):
        prog = os.path.basename(seg.split()[0])
        if "--probe" in seg:      # 只是探测模型能不能用，不是派活
            return None
        if prog == "run_role.sh":
            m = re.search(r"\b(coder|designer)\b", seg)
            return m.group(1) if m else None
        if len(seg.split()) < 2:   # 光秃秃的脚本名（多半是 sed / for 的参数被切出来）不算派发
            return None
        if self.coder_re and self.coder_re.search(prog):
            return "coder"
        if self.designer_re and self.designer_re.search(prog):
            return "designer"
        return None

    # ---- 事件 ----
    def feed(self, idx, kind, payload, tid):
        if kind == "result":
            bg = BACKGROUND.match(payload[:600])
            task = TASK_ID.search(payload[:600]) if bg else None
            for r in self.open:
                if r["tid"] == tid and not r["task"]:
                    r["done"], r["task"] = not bg, task.group(1) if task else ""
            cmd = self.cmd_of.pop(tid, "")
            if cmd and LOG_READ.search(cmd):
                found = {n for n, rx in LOG_SIGNS if rx.search(payload)}
                for r in self.open:
                    if r["kind"] in ("coder", "designer", "subagent"):
                        r["by_exec"] |= found
            return
        if kind == "tool:Bash":
            cmd = payload.get("command", "")
            self.cmd_of[tid] = cmd
            if ACCEPT_LINE.search(cmd):
                self.accept_at = None
            hit = set()
            for seg in heads(cmd):
                role = self.role_of(seg)
                if role:
                    self.start(role, brief_of(seg), idx, tid)
                    continue
                prog = os.path.basename(seg.split()[0])
                hit |= {n for n, rx, on in GATES if rx.search(seg if on == "seg" else prog)}
                if self.build_re.search(seg):
                    hit.add("build")
                    self.seen_build = True
            self.add_gates(hit)
        elif kind in ("tool:Agent", "tool:Task"):
            role, brief = agent_role(payload, self.cwd)
            if role is None and (payload.get("subagent_type") or "").lower() in ("explore", "plan", "web-fetch",
                                                                                  "claude-code-guide", "statusline-setup"):
                return   # 只读子代理：查资料，不是派活
            self.start(role or "subagent", brief or (payload.get("description") or "?")[:40], idx, tid, via="agent")
        elif kind == "tool:SendMessage":
            for r in self.open:      # 交给用户之前又让同一个子代理接着干：这一轮还没完
                if r["task"] and r["task"] == payload.get("to"):
                    r["done"] = r["handed"] = False
        elif kind in EDIT_TOOLS:
            fp = os.path.expanduser(payload.get("file_path", "") or payload.get("notebook_path", ""))
            body = payload.get("content") or payload.get("new_string") or ""
            if ACCEPT_LINE.search(body):
                self.accept_at = None
            if kind == "tool:Write" and fp:
                self.briefs[fp] = body
            if fp and not DOC_FILE.search(fp) and not any(r["kind"] == "lead-edit" for r in self.open):
                self.start("lead-edit", fp, idx, tid, done=True)
        elif kind == "notify":
            for r in self.open:
                if tid in (r["tid"], r["task"]):
                    r["done"], r["handed"] = True, False   # 主控收到通知后还要再收一次尾
        elif kind == "turn_end":
            for r in self.open:
                r["handed"] = r["done"]
        elif kind == "user_text":
            if NOT_FEEDBACK.search(payload):
                return
            self.on_user(idx, payload)

    def on_user(self, idx, text):
        done = [r for r in self.open if r["handed"]]
        self.open = [r for r in self.open if not r["handed"]]
        short = re.sub(r"\s+", " ", text)[:60]
        is_accept = bool(USER_ACCEPT.search(text.strip()))
        if is_accept:
            self.accept_at = idx
        if not done:
            return
        end = "accept" if is_accept else "reject" if USER_REJECT.search(text) else "user"
        for r in done:
            r.update(end_idx=idx, end_kind=end, end_text=short)
            self.rounds.append(r)

    # ---- 检查 ----
    def finish(self):
        for r in self.open:
            r.update(end_idx=r["at"], end_kind="end", end_text="")
            self.rounds.append(r)
        self.open = []

        streak = collections.Counter()   # 按角色记连续打回
        for r in sorted(self.rounds, key=lambda x: x["at"]):
            g, ex, who = r["gates"], r["by_exec"], f"`{r['brief']}`"
            handed = r["end_kind"] != "end"
            if r["kind"] in ("coder", "designer") and streak[r["kind"]] >= 2:
                self.notes.append(("error", r["at"], f"连续 2 轮被打回后又派了 {who} —— 熔断没生效（先查根因 / 状态表 / 问用户）"))
                streak[r["kind"]] = 0
            if r["kind"] == "coder":
                if "scope_start" not in g and self.vcs != "git":
                    self.notes.append(("warn", r["at"], f"派编码 {who} 前没跑 scope start"))
                if handed and "review_diff" not in g:
                    if "review_diff" in ex:
                        self.notes.append(("info", r["at"], f"编码 {who} 的 review_diff 只由执行方在收尾跑，主控没再跑"))
                    else:
                        self.notes.append(("error", r["at"], f"编码 {who} 交给用户前没跑 review_diff"))
                if handed and self.seen_build and not ({"build"} & (g | ex)):
                    self.notes.append(("warn", r["at"], f"编码 {who} 交给用户前没编译"))
            elif r["kind"] == "designer":
                if handed and "design_lint" not in (g | ex):
                    self.notes.append(("error", r["at"], f"设计 {who} 交给用户前没跑 design_lint"))
            elif r["kind"] == "lead-edit":
                if handed and "review_diff" not in g:
                    self.notes.append(("warn", r["at"], f"主控直接改 {who} 后没跑 review_diff"))
            if r["end_kind"] == "reject":
                ran = sorted(g) + [f"{x}(执行方)" for x in sorted(ex - g)]
                self.notes.append(("leak" if r["kind"] != "subagent" else "info", r["end_idx"],
                                   f"{r['kind']} {who} 被打回「{r['end_text']}」—— 这一轮的关卡：{'、'.join(ran) or '无'}"))
                if r["kind"] in ("coder", "designer"):
                    streak[r["kind"]] += 1
            elif r["end_kind"] in ("accept", "user") and r["kind"] in ("coder", "designer"):
                streak[r["kind"]] = 0

        counts = collections.Counter(r["brief"] for r in self.rounds if r["kind"] in ("coder", "designer"))
        for b, c in counts.items():
            if c >= 3 and b != "?":
                self.notes.append(("error", 0, f"任务书 `{b}` 派了 {c} 次 —— 超过 2 轮熔断"))
        if not self.seen_build and any(r["kind"] in ("coder", "lead-edit") for r in self.rounds):
            self.notes.append(("info", 0, "整场没认出编译命令；用 --build-re 指定项目的编译脚本，才能检查「改代码就编译」"))


def cmd_session(a):
    path = find_session(a)
    if not path:
        print("没找到会话（用 --project / --file 指定）")
        return 1
    sid = os.path.basename(path)[:8]
    s = Session(a, session_cwd(path))
    for ev in events(path):
        s.feed(*ev)
    s.finish()
    has_error = any(l == "error" for l, _, _ in s.notes)

    if a.json:
        print(json.dumps(dict(
            session=sid, file=path,
            rounds=[dict(r, gates=sorted(r["gates"]), by_exec=sorted(r["by_exec"])) for r in s.rounds],
            findings=[dict(level=l, ref=f"{sid}#{i}" if i else sid, text=t) for l, i, t in s.notes],
        ), ensure_ascii=False, indent=1))
        return 1 if has_error else 0

    kinds = collections.Counter(r["kind"] + ("(子代理)" if r.get("via") == "agent" and r["kind"] != "subagent" else "")
                                for r in s.rounds)
    ends = collections.Counter(r["end_kind"] for r in s.rounds)
    print(f"会话 {sid}  {path}")
    print(f"轮次 {len(s.rounds)}（" + " · ".join(f"{k} {v}" for k, v in kinds.items()) + "）；"
          f"用户打回 {ends.get('reject', 0)} · 验收 {ends.get('accept', 0)} · 未收到反馈 {ends.get('end', 0)}")
    order = {"error": 0, "leak": 1, "warn": 2, "info": 3}
    label = {"error": "跳过", "leak": "漏网", "warn": "提醒", "info": "说明"}
    if not s.notes:
        print("没发现跳过的关卡或漏网问题。")
    for lvl, i, t in sorted(s.notes, key=lambda x: (order[x[0]], x[1])):
        ref = f"{sid}#{i}" if i else sid
        print(f"  [{label[lvl]}] {ref:<13} {t}")
    if s.notes:
        print(f"\n看上下文：python3 -I scripts/session_search.py --session {sid} --around <序号>")
    return 1 if has_error else 0


# ======================= rounds =======================

def project_files(projects, since):
    base = os.path.expanduser("~/.claude/projects")
    projs = [p.lower() for p in (projects or [default_project_hint()])]
    out = []
    for d in glob.glob(os.path.join(base, "*")):
        if os.path.isdir(d) and any(p in os.path.basename(d).lower() for p in projs):
            for f in glob.glob(os.path.join(d, "*.jsonl")):
                if not since or dt_of(f) >= since:
                    out.append(f)
    return projs, sorted(out, key=os.path.getmtime)


def dt_of(path):
    import datetime
    return datetime.date.fromtimestamp(os.path.getmtime(path)).isoformat()


def other_leads(projs, since):
    """派发记录里 Claude Code 日志没有的那些（主控是别家 CLI）。只有派发和结果，看不到用户怎么回复。"""
    import datetime
    rows = collections.defaultdict(list)
    for e in dispatch_log.read():
        slug = re.sub(r"[^A-Za-z0-9]", "-", e["root"]).lower()
        if not any(p in slug for p in projs) or (since and datetime.date.fromtimestamp(e["t"]).isoformat() < since):
            continue
        if e["lead"] == "claude" and e.get("session") and glob.glob(os.path.expanduser(f"~/.claude/projects/*/{e['session']}.jsonl")):
            continue
        rows[e["lead"], e["role"]].append(e)
    name = {"coder": "编码派发", "designer": "设计派发"}
    for (lead, role), es in sorted(rows.items()):
        c = collections.Counter(e["result"] or "没记到结束" for e in es)
        again = collections.Counter(e["brief"] for e in es if e.get("brief"))
        print(f"主控 {lead} · {name[role]} {len(es)} 轮：" + " · ".join(f"{k} {v}" for k, v in c.most_common())
              + f"；同一任务书派了 ≥2 次的 {sum(n > 1 for n in again.values())} 份（来自派发记录，看不到用户回复）")
    return bool(rows)


def cmd_rounds(a):
    projs, files = project_files(a.project, a.since)
    if other_leads(projs, a.since):
        print()
    if not files:
        print(f"没找到会话（项目 {', '.join(projs)}）")
        return 0
    tally = collections.defaultdict(collections.Counter)
    via = collections.defaultdict(collections.Counter)
    briefs = collections.Counter()
    listing = []
    for f in files:
        s = Session(a, session_cwd(f))
        for ev in events(f):
            s.feed(*ev)
        s.finish()
        for r in s.rounds:
            if r["kind"] in ("coder", "designer", "lead-edit"):
                tally[r["kind"]][r["end_kind"]] += 1
                via[r["kind"]][r.get("via", "script")] += 1
                if r["kind"] in ("coder", "designer") and r["brief"] != "?":
                    briefs[r["brief"]] += 1
                if a.list and r["end_kind"] != "end":
                    listing.append((dt_of(f), os.path.basename(f)[:8], r))
    print(f"{len(files)} 个会话{'（自 ' + a.since + '）' if a.since else ''}，从日志数的轮次：")
    name = {"coder": "编码派发", "designer": "设计派发", "lead-edit": "主控直接改"}
    tot_fb = tot_rej = 0
    for k in ("coder", "designer", "lead-edit"):
        c = tally.get(k)
        if not c:
            continue
        n = sum(c.values())
        fb = c["accept"] + c["reject"] + c["user"]
        tot_fb += fb
        tot_rej += c["reject"]
        rate = f"，交给用户的轮次里打回 {c['reject'] / fb:.0%}" if fb else ""
        sub = via[k].get("agent", 0)
        how = f"（子代理 {sub} · 脚本 {n - sub}）" if k != "lead-edit" else ""
        print(f"  {name[k]:<6} {n:>4} 轮{how}：打回 {c['reject']} · 验收 {c['accept']} · 其他回复 {c['user']} · 没等到反馈 {c['end']}{rate}")
    if tot_fb:
        print(f"  合计：交给用户 {tot_fb} 轮，被打回 {tot_rej}（{tot_rej / tot_fb:.0%}）")
    multi = {b: n for b, n in briefs.items() if n >= 2}
    if multi:
        print(f"\n同一份任务书派了 ≥2 次：{len(multi)} 份（" + "、".join(f"{b}×{n}" for b, n in sorted(multi.items(), key=lambda x: -x[1])[:8]) + "）")
    if listing:
        mark = {"reject": "打回", "accept": "验收", "user": "  ? "}
        print("\n逐轮（日期 会话#序号 [判断] 种类 任务书 → 用户下一句原话）；「?」的请照原话判断：漏网 bug / 口味 / 新需求 / 无关")
        for d, sid, r in listing:
            k = r["kind"] + ("·子" if r.get("via") == "agent" else "")
            print(f"  {d} {sid}#{r['end_idx']:<4} [{mark[r['end_kind']]}] {k:<9} {r['brief'][:34]:<34} → {r['end_text']}")
    print("\n和 `stats` 的自报数字对照：日志打回率明显高于自报的返工率（1 − 一次通过率），说明验收行少记了轮次。")
    print("「打回」「验收」按用户原话的关键词判断；修复轮常换新任务书名，所以按任务书合并只是下限。")
    return 0


# ======================= runs =======================

RUN_TOOL = re.compile(r"(?:^|[\s/])([\w.-]+\.(?:py|sh))\b")
RUN_FLAG = r"\berror[:\s]+[1-9]|BUILD FAILED|\bFAILED\b|编译失败"


def cmd_runs(a):
    base = os.path.expanduser("~/.claude/projects")
    projs = [p.lower() for p in (a.project or [default_project_hint()])]
    dirs = [d for d in glob.glob(os.path.join(base, "*")) if os.path.isdir(d)
            and any(p in os.path.basename(d).lower() for p in projs)]
    since = a.since or ""
    tools_re = re.compile(a.tools_re) if a.tools_re else None
    flag_re = re.compile(a.flag_re or RUN_FLAG, re.M)
    runs, flagged = collections.Counter(), collections.Counter()
    sess = collections.defaultdict(set)
    samples = collections.defaultdict(list)
    n_files = 0
    for d in dirs:
        for f in glob.glob(os.path.join(d, "*.jsonl")):
            pending, used = {}, False
            with open(f, encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    try:
                        o = json.loads(line)
                    except ValueError:
                        continue
                    ts = (o.get("timestamp") or "")[:10]
                    if since and ts and ts < since:
                        continue
                    content = (o.get("message") or {}).get("content")
                    if not isinstance(content, list):
                        continue
                    for b in content:
                        if not isinstance(b, dict):
                            continue
                        if b.get("type") == "tool_use" and b.get("name") == "Bash":
                            cmd = (b.get("input") or {}).get("command", "")
                            names = set()
                            for seg in heads(cmd):
                                m = RUN_TOOL.search(seg.split()[0] if seg.split() else "")
                                if m and (not tools_re or tools_re.search(m.group(1))):
                                    names.add(m.group(1))
                            if names:
                                pending[b.get("id")] = names
                        elif b.get("type") == "tool_result" and b.get("tool_use_id") in pending:
                            names = pending.pop(b.get("tool_use_id"))
                            body = text_of(b.get("content")) if not isinstance(b.get("content"), str) else b["content"]
                            bad = bool(b.get("is_error")) or bool(flag_re.search(body or ""))
                            used = True
                            for t in names:
                                runs[t] += 1
                                sess[t].add(os.path.basename(f)[:8])
                                if bad:
                                    flagged[t] += 1
                                    if len(samples[t]) < a.samples:
                                        samples[t].append(f"{os.path.basename(f)[:8]}  " + " | ".join(
                                            x.strip() for x in (body or "").splitlines() if x.strip())[:200])
            n_files += used
    if not runs:
        print(f"没找到检查脚本的运行记录（项目 {', '.join(projs)}{'，自 ' + since if since else ''}）。")
        return 0
    print(f"{n_files} 个会话{'（自 ' + since + '）' if since else ''}；项目：{', '.join(os.path.basename(d) for d in dirs)}")
    print(f"{'脚本':<28}{'跑了':>6}{'报出问题':>10}{'会话数':>8}")
    for t, n in runs.most_common(a.limit):
        print(f"{t:<30}{n:>6}{flagged[t]:>10}{len(sess[t]):>8}")
    zero = [t for t, n in runs.items() if n >= 10 and not flagged[t]]
    if zero:
        print("\n跑了 ≥10 次、一次没报过问题：" + "、".join(sorted(zero)))
        print("  派发 / 辅助脚本本来不会「报出问题」，只看关卡类（审查、lint、编译、自检）。")
        print("  关卡零报出也不等于没用（执行方可能读了规则提前避开）：几乎零成本的留着，花时间 / token 的交用户定。")
    if a.samples:
        for t in sorted(samples):
            print(f"\n## {t}")
            for x in samples[t]:
                print("   " + x)
    print("\n注意：「报出问题」按退出码和关键词判断，含工具自身故障（锁、参数错）；删之前用 --samples 核对。")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="mode")
    st = sub.add_parser("stats", help="汇总交接文件里的验收行")
    st.add_argument("--file", help="交接文件（默认 $SOP_HOME/leader-handoff.md）")
    st.add_argument("--archive", action="store_true", help="连 leader-handoff-archive.md 一起统计")
    st.add_argument("--since", help="只看该日期及之后（YYYY-MM-DD）")
    se = sub.add_parser("session", help="诊断一次主控会话")
    se.add_argument("sid", nargs="?", default="latest", help="会话 ID 前缀，默认最近一次")
    se.add_argument("--project", help="过滤项目目录名（默认取当前工作区目录名）")
    se.add_argument("--file", help="直接给 .jsonl 路径")
    se.add_argument("--build-re", help="项目编译命令的正则（默认认 xcodebuild / gradle / npm run build / *build.sh 等）")
    se.add_argument("--coder-re", help="项目自己的编码派发脚本名正则（run_role.sh coder 之外），如 gf_cursor")
    se.add_argument("--designer-re", help="项目自己的设计派发脚本名正则，如 gf_gemini")
    se.add_argument("--json", action="store_true")
    ru = sub.add_parser("runs", help="跨会话统计检查脚本跑了几次、几次报出问题")
    ru.add_argument("--project", action="append", help="项目目录名子串（可多次；默认取当前工作区目录名）")
    ru.add_argument("--since", help="只看该日期及之后（YYYY-MM-DD）")
    ru.add_argument("--tools-re", help="只统计脚本名匹配这个正则的，如 'review_diff|design_lint|build'")
    ru.add_argument("--flag-re", help=f"输出里算「报出问题」的正则（默认 {RUN_FLAG}）")
    ru.add_argument("--limit", type=int, default=30)
    ru.add_argument("--samples", type=int, default=0, help="每个脚本列几条报出问题的原文")
    rd = sub.add_parser("rounds", help="跨会话从日志数轮次和打回率（对照验收行的自报）")
    rd.add_argument("--project", action="append", help="项目目录名子串（可多次；默认取当前工作区目录名）")
    rd.add_argument("--since", help="只看该日期及之后修改过的会话（YYYY-MM-DD）")
    rd.add_argument("--build-re", help="项目编译命令的正则")
    rd.add_argument("--coder-re", help="项目自己的编码派发脚本名正则，如 gf_cursor")
    rd.add_argument("--designer-re", help="项目自己的设计派发脚本名正则，如 gf_gemini")
    rd.add_argument("--list", action="store_true", help="逐轮列出用户下一句原话，供复查时人工判断")
    a = ap.parse_args()
    if a.mode == "rounds":
        return cmd_rounds(a)
    if a.mode == "runs":
        return cmd_runs(a)
    if a.mode == "stats":
        return cmd_stats(a)
    if a.mode == "session":
        return cmd_session(a)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
