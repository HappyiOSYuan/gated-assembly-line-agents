#!/usr/bin/env python3
"""checks.py 的测试。跑法：python3 -I tests/test_checks.py"""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "checks.py")


def py(code):
    return [sys.executable, "-u", "-c", code]


class Case(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        self.root, self.home = os.path.join(self.d, "proj"), os.path.join(self.d, "home")
        os.makedirs(os.path.join(self.root, ".sop"))
        os.makedirs(os.path.join(self.root, "sub"))
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("SOP_", "GIT_"))}
        self.env["SOP_HOME"] = self.home

    def go(self, checks, *args, root=None):
        if checks is not None:
            with open(os.path.join(self.root, ".sop", "checks.json"), "w", encoding="utf-8") as f:
                json.dump({"checks": checks}, f)
        p = subprocess.run([sys.executable, "-I", SCRIPT, "--root", root or self.root, *args], env=self.env,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        return p.returncode, p.stdout.decode("utf-8")

    def result(self):
        found = glob.glob(os.path.join(self.home, "checks", "proj", "*", "result.json"))
        self.assertEqual(len(found), 1)
        with open(found[0], encoding="utf-8") as f:
            return json.load(f)

    def test_all_pass(self):
        code, out = self.go([{"name": "甲", "run": py("print('hi')")}])
        self.assertEqual(code, 0, out)
        self.assertIn("| 甲 | 过 | 退出码 0 |", out)
        self.assertTrue(self.result()["results"][0]["ok"])

    def test_failure_keeps_going_and_shows_output(self):
        code, out = self.go([{"name": "坏", "run": py("print('boom'); raise SystemExit(3)")},
                             {"name": "好", "run": py("pass")}])
        self.assertEqual(code, 1, out)
        self.assertIn("| 坏 | 没过 | 退出码 3 |", out)
        self.assertIn("| 好 | 过 |", out)
        self.assertIn("  boom", out)

    def test_fail_on_beats_exit_zero(self):
        code, out = self.go([{"name": "甲", "run": py("print('Uncaught x')"), "fail_on": ["Uncaught"]}])
        self.assertEqual(code, 1, out)

    def test_missing_program_and_timeout(self):
        code, out = self.go([{"name": "没有", "run": ["no-such-program-x"]},
                             {"name": "慢", "run": py("import time; time.sleep(30)"), "timeout_secs": 1}])
        self.assertEqual(code, 1, out)
        self.assertIn("起不来", out)
        self.assertIn("| 慢 | 没过 | 超时（1 秒） |", out)

    def test_smoke_alive_passes_and_is_stopped(self):
        pid = os.path.join(self.d, "pid")
        child = "import time,os; open(%r,'w').write(str(os.getpid())); time.sleep(60)" % pid
        # 真正的程序在孙进程里，也要一起关掉
        code, out = self.go([{"name": "冒烟", "alive_secs": 2,
                              "run": py("import subprocess,sys; subprocess.run([sys.executable,'-c',%r])" % child)}])
        self.assertEqual(code, 0, out)
        with open(pid) as f:
            number = int(f.read())
        time.sleep(0.3)
        if os.name == "posix":
            with self.assertRaises(ProcessLookupError):
                os.kill(number, 0)

    def test_smoke_early_exit_and_bad_log(self):
        code, out = self.go([{"name": "退了", "alive_secs": 5, "run": py("pass")},
                             {"name": "报错", "alive_secs": 2, "fail_on": ["Uncaught"],
                              "run": py("import time; print('Uncaught'); time.sleep(30)")}])
        self.assertEqual(code, 1, out)
        self.assertIn("| 退了 | 没过 | 提前退出（退出码 0） |", out)
        self.assertIn("| 报错 | 没过 |", out)

    def test_only_says_what_was_skipped(self):
        checks = [{"name": "甲", "run": py("pass")}, {"name": "乙", "run": py("raise SystemExit(1)")}]
        code, out = self.go(checks, "--only", "甲")
        self.assertEqual(code, 0, out)
        self.assertIn("没跑：乙", out)
        self.assertEqual(self.result()["skipped"], ["乙"])
        self.assertEqual(self.go(checks, "--only", "丙")[0], 2)

    def test_cwd_and_list(self):
        checks = [{"name": "甲", "cwd": "sub", "run": py("import os; assert os.path.basename(os.getcwd()) == 'sub'")}]
        self.assertEqual(self.go(checks, "--list")[0], 0)
        self.assertFalse(os.path.exists(self.home))
        code, out = self.go(checks)
        self.assertEqual(code, 0, out)

    def test_bad_config(self):
        ok = {"name": "甲", "run": ["x"]}
        for checks in ([], [{"run": ["x"]}], [{"name": "甲", "run": "npm test"}], [ok, ok], [dict(ok, alive_sec=3)],
                       [dict(ok, timeout_secs=0)], [dict(ok, cwd="..")], [dict(ok, cwd="nope")], [dict(ok, fail_on="x")]):
            code, out = self.go(checks)
            self.assertEqual(code, 2, (checks, out))
        os.remove(os.path.join(self.root, ".sop", "checks.json"))
        self.assertEqual(self.go(None)[0], 2)

    def test_worktree_uses_main_config_and_records_version(self):
        def git(*a):
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", self.root, *a], check=True,
                           env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        git("init")
        with open(os.path.join(self.root, ".gitignore"), "w") as f:
            f.write(".sop/\n")
        git("add", ".gitignore")
        git("commit", "-m", "x")
        tree = os.path.join(self.d, "tree")
        git("worktree", "add", tree)
        code, out = self.go([{"name": "甲", "run": py("open('new','w')")}])
        self.assertEqual(code, 0, out)
        self.assertIn("检查期间代码变了", out)
        code, out = self.go(None, root=tree)
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main()
