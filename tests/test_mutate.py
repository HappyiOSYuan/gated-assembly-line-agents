#!/usr/bin/env python3
"""改坏抽查脚本的测试。跑法：python3 -I tests/test_mutate.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "mutate.py")
CODE = "def ok(n):\n    return n > 0\n\n\ndef label(n):\n    return str(n)\n"
CHECK = "from code_under_test import ok\nassert ok(1)\nassert not ok(0)\n"


class Case(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        self.root = os.path.join(self.d, "proj")
        os.makedirs(os.path.join(self.root, "src"))
        self.put("src/code_under_test.py", CODE)
        self.put("src/check.py", CHECK)

    def put(self, name, text):
        with open(os.path.join(self.root, name), "w", encoding="utf-8") as f:
            f.write(text)

    def go(self, mutations, *args, **extra):
        data = {"copy": ["src"], "run": [sys.executable, "-B", "src/check.py"], "timeout_secs": 20, "mutations": [
            {"name": n, "file": f, "old": o, "new": w} for n, f, o, w in mutations]}
        data.update(extra)
        manifest = os.path.join(self.d, "m.json")
        with open(manifest, "w", encoding="utf-8") as f:
            json.dump(data, f)
        p = subprocess.run([sys.executable, "-I", SCRIPT, manifest, "--root", self.root, *args],
                           capture_output=True, text=True, encoding="utf-8", cwd=self.d,
                           env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        with open(os.path.join(self.root, "src/code_under_test.py"), encoding="utf-8") as f:
            self.assertEqual(f.read(), CODE)   # 原文件一个字节不动
        return p.returncode, p.stdout + p.stderr

    BOUNDARY = ("边界", "src/code_under_test.py", "n > 0", "n >= 0")
    UNTESTED = ("没人测的", "src/code_under_test.py", "str(n)", "'x'")
    SYNTAX = ("语法错", "src/code_under_test.py", "return n > 0", "return n >")

    def test_caught(self):
        code, out = self.go([self.BOUNDARY])
        self.assertEqual(code, 0, out)
        self.assertIn("抓到 1 处", out)

    def test_missed(self):
        code, out = self.go([self.BOUNDARY, self.UNTESTED])
        self.assertEqual(code, 1, out)
        self.assertIn("抓到 1 处，漏了 1 处", out)
        self.assertIn("漏了：没人测的", out)

    def test_code_that_does_not_build_is_not_caught(self):
        code, out = self.go([self.SYNTAX], broken_output=["SyntaxError"])
        self.assertEqual(code, 1, out)
        self.assertIn("抓到 0 处，漏了 0 处，没跑成 1 处", out)

    def test_timeout_is_not_caught(self):
        code, out = self.go([("死循环", "src/code_under_test.py", "    return n > 0", "    while True: pass")],
                            timeout_secs=2)
        self.assertEqual(code, 1, out)
        self.assertIn("没跑成 1 处", out)

    def test_caught_exit_codes(self):
        code, out = self.go([self.BOUNDARY], caught_exit_codes=[7])
        self.assertEqual(code, 1, out)

    def test_only(self):
        code, out = self.go([self.BOUNDARY, self.UNTESTED], "--only", "边界")
        self.assertEqual(code, 0, out)
        self.assertIn("改坏 1 处", out)

    def test_baseline_must_pass(self):
        self.put("src/check.py", "raise SystemExit(3)\n")
        code, out = self.go([self.BOUNDARY])
        self.assertEqual(code, 2, out)
        self.assertIn("基线没过", out)

    def test_bad_manifests(self):
        f = "src/code_under_test.py"
        for item, why in ((("两次", f, "return", "x"), "恰好出现一次"), (("没有", f, "nope", "x"), "恰好出现一次"),
                          (("没改", f, "n > 0", "n > 0"), "一样"), (("越界", "../m.json", "copy", "x"), "越界")):
            code, out = self.go([item])
            self.assertEqual(code, 2, out)
            self.assertIn(why, out)
        code, out = self.go([self.BOUNDARY], broken_output="SyntaxError")
        self.assertEqual(code, 2, out)


if __name__ == "__main__":
    unittest.main()
