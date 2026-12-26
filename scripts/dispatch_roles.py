#!/usr/bin/env python3
"""
认「子代理派发」和「项目用哪种版本库」（dispatch_guard.py、gate_report.py 共用，不调大模型）。

子代理派发 = Claude Code 的 Agent / Task 工具调用。按下面顺序判断角色：
  1. prompt 里第一个 `…/tasks/<名字>.md` 是任务书；文件名以 code- / coder- 开头 → coder，design- 开头 → designer
  2. 否则看 description，再看 prompt 开头 300 字：coder / 编码 → coder；designer / 设计角色 / 设计师 → designer
  3. 只读类子代理（Explore、Plan、web-fetch 等）不算派发
认不出角色的返回 None：gate_report 记成 subagent，dispatch_guard 不管。

版本库：从目录往上找 .git / .svn，取最近的一层（家目录本身是 git 仓库、里面套 svn 工作副本时也认得对）。
"""
import os
import re

READ_ONLY_AGENTS = {"explore", "plan", "web-fetch", "claude-code-guide", "statusline-setup"}
BRIEF_IN_PROMPT = re.compile(r"((?:~|\.{1,2})?/?[^\s'\"`()（）,，。；;:：、]*tasks/[^\s'\"`()（）,，。；;:：、]+\.md)")
CODER_WORD = re.compile(r"\bcoder\b|编码", re.I)
DESIGNER_WORD = re.compile(r"\bdesigner\b|设计角色|设计师", re.I)

# 工具结果说「已转到后台」：派发参数里没写 run_in_background 也可能在后台跑（新版子代理默认如此）
BACKGROUND = re.compile(r'\s*(?:\{"resultType":\s*"task"|Async agent launched|Command running in background|Command was moved to the background)')
TASK_ID = re.compile(r"(?:agentId:\s*|background with ID:\s*|background \(ID:\s*)([A-Za-z0-9]+)")


def brief_in_prompt(prompt, cwd=None):
    """Absolute path of the first tasks/*.md the prompt names, or ''."""
    m = BRIEF_IN_PROMPT.search(prompt or "")
    if not m:
        return ""
    p = os.path.expanduser(m.group(1))
    if not os.path.isabs(p):
        p = os.path.join(cwd or os.getcwd(), p)
    return os.path.normpath(p)


def _word_role(text):
    c, d = CODER_WORD.search(text), DESIGNER_WORD.search(text)
    if c and d:
        return "coder" if c.start() < d.start() else "designer"
    return "coder" if c else "designer" if d else None


def agent_role(tool_input, cwd=None):
    """-> (role or None, brief path or '') for an Agent / Task tool input."""
    ti = tool_input or {}
    if (ti.get("subagent_type") or "").lower() in READ_ONLY_AGENTS:
        return None, ""
    prompt = ti.get("prompt") or ""
    brief = brief_in_prompt(prompt, cwd)
    name = os.path.basename(brief).lower()
    if name.startswith(("code-", "coder-", "code_")):
        return "coder", brief
    if name.startswith(("design-", "designer-", "design_")):
        return "designer", brief
    role = _word_role(ti.get("description") or "") or _word_role(prompt[:300])
    return role, brief


def resumed_brief(log):
    """Brief of the first round for `run_role.sh --resume <log>` (from the .session file beside the log), or ''."""
    try:
        with open(re.sub(r"\.log$", "", os.path.expanduser(log)) + ".session", encoding="utf-8") as f:
            return next((l[6:].strip() for l in f if l.startswith("brief=")), "")
    except OSError:
        return ""


def vcs_of(path):
    """'git' / 'svn' / None for the innermost working copy containing path."""
    p = os.path.realpath(os.path.expanduser(path or "."))
    while True:
        if os.path.isdir(os.path.join(p, ".svn")):
            return "svn"
        if os.path.exists(os.path.join(p, ".git")):   # a worktree has a .git file
            return "git"
        parent = os.path.dirname(p)
        if parent == p:
            return None
        p = parent
