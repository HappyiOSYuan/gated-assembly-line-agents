#!/usr/bin/env python3
"""派发、关卡和派发记录的测试：假的执行程序，不联网、不花额度。跑法：python3 -I tests/test_dispatch.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

S = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts")
FAKE = """#!/bin/bash
case "$FAKE" in
  blocked) echo "状态：受阻"; echo "行号对不上" ;;
  empty) ;;
  quota) echo "rate limit" ; exit 1 ;;
  slow) sleep 8; echo "状态：完成" ;;
  fail) echo "boom"; exit 9 ;;
  *) echo "状态：完成" ;;
esac
"""


class Case(unittest.TestCase):
    def setUp(self):
        base = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".tmp")   # flow.py 不看系统临时目录
        os.makedirs(base, exist_ok=True)
        self.d = os.path.realpath(tempfile.mkdtemp(dir=base))
        self.addCleanup(shutil.rmtree, self.d, True)
        self.root, self.home, b = (os.path.join(self.d, x) for x in ("proj", "sop", "bin"))
        for x in (self.root, self.home, b):
            os.makedirs(x)
        with open(os.path.join(b, "codex"), "w") as f:
            f.write(FAKE)
        os.chmod(os.path.join(b, "codex"), 0o755)
        self.cfg = os.path.join(self.d, "config.sh")
        self.config()
        self.brief = self.write("code-a.md", "# 任务 A\n")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "ANTIGRAVITY", "SOP_", "GIT_"))}
        self.env.update(PATH=b + ":" + self.env["PATH"], SOP_HOME=self.home, SOP_CONFIG=self.cfg, HOME=self.d)
        subprocess.run(["git", "init", "-q", self.root], check=True, env=self.env)

    def config(self, extra=""):
        with open(self.cfg, "w") as f:
            f.write('CODER_ADAPTER=codex\nDESIGNER_ADAPTER=codex\nLEAD_CLI=agy\nCODER_TIMEOUT_MIN=0\nDESIGNER_TIMEOUT_MIN=0\n' + extra)

    def write(self, name, text):
        p = os.path.join(self.d, name)
        with open(p, "w") as f:
            f.write(text)
        return p

    def role(self, *args, fake="", cwd=None, **env):
        return subprocess.run(["bash", os.path.join(S, "run_role.sh"), *args], cwd=cwd or self.root, text=True,
                              capture_output=True, env=dict(self.env, FAKE=fake, **env))

    def code(self, *extra, **kw):
        return self.role("coder", "-f", self.brief, *extra, **kw).returncode

    def events(self):
        try:
            with open(os.path.join(self.home, "events.jsonl")) as f:
                return [json.loads(x) for x in f]
        except OSError:
            return []

    def tool(self, name, *args, **env):
        r = subprocess.run([sys.executable, "-I", os.path.join(S, name), *args], cwd=self.root, text=True,
                           capture_output=True, env=dict(self.env, **env))
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    # ---- 没有 Python 就不派 ----
    def test_no_usable_python_refused(self):
        fake = os.path.join(self.d, "nopy")
        os.makedirs(fake)
        for body in ("exit 127", "exit 1"):      # 没装 / 版本太旧（macOS 没装开发工具时的占位程序也是非 0）
            with open(os.path.join(fake, "python3"), "w") as f:
                f.write("#!/bin/bash\n" + body + "\n")
            os.chmod(os.path.join(fake, "python3"), 0o755)
            for args in (("coder", "-f", self.brief), ("--probe", "coder")):
                r = self.role(*args, PATH=fake + ":" + self.env["PATH"])
                self.assertEqual(r.returncode, 7, r.stderr)
                self.assertIn("python3", r.stderr)
        self.assertEqual(self.events(), [])
        self.assertEqual(self.code(), 0)         # 正常的 Python 照常派

    # ---- 熔断 ----
    def test_third_dispatch_refused_then_approved(self):
        self.assertEqual([self.code(), self.code(), self.code()], [0, 0, 5])
        self.assertEqual(sum(e["event"] == "start" for e in self.events()), 2)
        self.assertEqual(self.code("--approved", "再派一次吧"), 0)
        self.assertEqual(self.events()[-2]["approved"], "再派一次吧")
        with open(os.path.join(self.home, "leader-handoff.md")) as f:
            self.assertIn("再派一次吧", f.read())
        self.assertEqual(self.code(), 5)

    def test_same_brief_by_relative_path_counts(self):
        shutil.copy(self.brief, os.path.join(self.root, "code-r.md"))
        r = [self.role("coder", "-f", p).returncode for p in ("code-r.md", "./code-r.md", os.path.join(self.root, "code-r.md"))]
        self.assertEqual(r, [0, 0, 5])

    def test_not_counted(self):
        for fake, rc in (("blocked", 0), ("empty", 4), ("quota", 75)):
            self.assertEqual(self.code(fake=fake), rc, fake)
        self.assertEqual([self.code(), self.code(), self.code()], [0, 0, 5])

    def test_failed_run_counts(self):
        self.assertEqual([self.code(fake="fail"), self.code(fake="fail"), self.code()], [9, 9, 5])

    def test_missing_cli_is_not_a_dispatch(self):
        for _ in range(3):   # 沙箱里 PATH 不全：不派、说清楚、不占熔断次数
            r = self.role("coder", "-f", self.brief, PATH="/usr/bin:/bin")
            self.assertEqual(r.returncode, 6, r.stderr)
            self.assertIn("找不到命令 codex", r.stderr)
        self.assertEqual(self.events(), [])
        self.assertEqual([self.code(), self.code(), self.code()], [0, 0, 5])

    def test_worktree_uses_main_config(self):
        env = dict(self.env, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        wt = os.path.join(self.d, "wt")
        subprocess.run(["git", "-C", self.root, "commit", "-q", "--allow-empty", "-m", "i"], check=True, env=env)
        subprocess.run(["git", "-C", self.root, "worktree", "add", "-q", wt], check=True, env=env, capture_output=True)
        os.makedirs(os.path.join(self.root, ".sop"))
        shutil.copy(self.cfg, os.path.join(self.root, ".sop", "config.sh"))
        r = self.role("coder", "-f", self.brief, cwd=wt, SOP_CONFIG="")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("config: " + os.path.join(self.root, ".sop", "config.sh"), r.stderr)

    def test_takeover_start_opens_lead(self):
        with open(os.path.join(self.d, "bin", "agy"), "w") as f:
            f.write('#!/bin/bash\nprintf "%s\\n" "$@"\n')
        os.chmod(os.path.join(self.d, "bin", "agy"), 0o755)
        for args in (["--start"], []):
            r = subprocess.run(["/bin/bash", os.path.join(S, "takeover_lead.sh"), *args], cwd=self.root, text=True, capture_output=True, env=self.env)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn(self.root + "）", r.stdout)
            self.assertIn("leader-handoff.md 末尾追加一行", r.stdout)

    def test_others_not_blocked(self):
        for _ in range(2):
            self.code()
        self.assertEqual(self.role("coder", "-f", self.write("code-b.md", "# B\n")).returncode, 0)   # 别的任务书
        for _ in range(3):
            self.assertEqual(self.role("coder", "改一行").returncode, 0)                              # 没有任务书
            self.assertEqual(self.role("designer", "-d", "D", "-f", self.brief).returncode, 0)        # 设计不管
        self.assertEqual(self.role("--probe", "coder").returncode, 0)

    def test_old_dispatches_expire_and_limit_configurable(self):
        for i in range(3):
            with open(os.path.join(self.home, "events.jsonl"), "a") as f:
                f.write(json.dumps(dict(event="start", t=time.time() - 8 * 86400, id=str(i), role="coder", root=self.root,
                                        brief=self.brief, lead="agy")) + "\n")
        self.assertEqual(self.code(), 0)
        self.config("MAX_DISPATCH=1\n")
        self.assertEqual(self.code(), 5)

    def test_broken_record_never_blocks(self):
        with open(os.path.join(self.home, "events.jsonl"), "w") as f:
            f.write('garbage\n[1]\n{"event":"start"}\n{"event":"end","id":"zz","t":1}\n')
        self.assertEqual(self.code(), 0)
        os.remove(os.path.join(self.home, "events.jsonl"))
        os.mkdir(os.path.join(self.home, "events.jsonl"))
        self.assertEqual(self.code(), 0)

    # ---- svn scope ----
    @unittest.skipUnless(shutil.which("svnadmin"), "没有 svn")
    def test_svn_needs_fresh_scope(self):
        repo, wc = os.path.join(self.d, "repo"), os.path.join(self.d, "wc")
        subprocess.run(["svnadmin", "create", repo], check=True)
        subprocess.run(["svn", "co", "-q", "file://" + repo, wc], check=True, env=self.env)

        def scope(cmd):
            subprocess.run([sys.executable, "-I", os.path.join(S, "scope.py"), cmd, "t"], cwd=wc, check=True,
                           capture_output=True, env=self.env)

        self.assertEqual(self.code(cwd=wc), 5)
        scope("start")
        self.assertEqual(self.code(cwd=wc), 0)
        scope("end")
        self.assertEqual(self.code(cwd=wc), 5)      # 旧快照不能再用
        self.config("SCOPE_CHECK=off\n")
        self.assertEqual(self.code(cwd=wc), 0)

    # ---- 记录和进度 ----
    def test_results_recorded(self):
        for fake in ("", "blocked", "empty", "quota", "fail"):
            self.code(fake=fake)
        self.assertEqual([e["result"] for e in self.events() if e["event"] == "end"], ["ok", "blocked", "empty", "quota", "failed"])

    def test_lead_detected(self):
        self.code()
        self.code(ANTIGRAVITY_CONVERSATION_ID="c1")
        self.role("coder", "x", CLAUDECODE="1", CLAUDE_CODE_SESSION_ID="s1")
        self.assertEqual([(e["lead"], e["session"]) for e in self.events() if e["event"] == "start"],
                         [("agy", ""), ("agy", "c1"), ("claude", "s1")])

    def test_flow_shows_running_done_and_dead(self):
        p = subprocess.Popen(["bash", os.path.join(S, "run_role.sh"), "coder", "-f", self.brief], cwd=self.root,
                             stdout=subprocess.DEVNULL, env=dict(self.env, FAKE="slow"))
        time.sleep(3)
        out = self.tool("flow.py")
        self.assertIn("主控 agy", out)
        self.assertIn("在跑 [编码] code-a.md", out)
        p.wait()
        self.assertIn("做完 [编码] code-a.md", self.tool("flow.py"))
        with open(os.path.join(self.home, "events.jsonl"), "a") as f:
            f.write(json.dumps(dict(event="start", t=time.time(), id="d", role="coder", root=self.root, brief="/x/code-dead.md",
                                    lead="agy", session="", pid=99999999)) + "\n")
        self.assertIn("断了 [编码] code-dead.md", self.tool("flow.py"))
        self.assertIn("主控 agy · 编码派发 2 轮", self.tool("gate_report.py", "rounds", "--project", "proj"))

    def test_claude_session_not_counted_twice(self):
        logs = os.path.join(self.d, ".claude", "projects", "x")
        os.makedirs(logs)
        self.role("coder", "-f", self.brief, CLAUDECODE="1", CLAUDE_CODE_SESSION_ID="s1")
        self.assertIn("主控 claude", self.tool("flow.py"))
        open(os.path.join(logs, "s1.jsonl"), "w").close()
        self.assertNotIn("主控 claude", self.tool("flow.py"))

    # ---- Claude Code 的 hook ----
    def hook(self, tool, **ti):
        r = subprocess.run([sys.executable, "-I", os.path.join(S, "hooks", "dispatch_guard.py")], text=True, capture_output=True, env=self.env,
                           input=json.dumps(dict(session_id="h", cwd=self.root, tool_name=tool, tool_input=ti)))
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"] if r.stdout.strip() else "pass"

    def test_hook_leaves_script_count_to_script(self):
        cmd = f"bash run_role.sh coder -f {self.brief}"
        self.assertEqual([self.hook("Bash", command=cmd) for _ in range(4)], ["pass"] * 4)
        self.assertEqual(self.hook("Bash", command=cmd + ' --approved "可以，再派"'), "ask")

    def test_hook_still_guards_subagents(self):
        ti = dict(description="coder", prompt="做 tasks/code-z.md")
        self.assertEqual([self.hook("Agent", **ti) for _ in range(3)], ["pass", "pass", "ask"])
        self.assertEqual(self.hook("Bash", command="bash run_role.sh coder -f tasks/code-z.md"), "ask")   # 混着派也算


if __name__ == "__main__":
    unittest.main()
