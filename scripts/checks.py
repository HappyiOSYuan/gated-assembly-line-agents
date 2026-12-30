#!/usr/bin/env python3
"""把项目的检查命令一次跑完，记下证据。只用标准库，只记录，不拦任何事。

用法：python3 -I checks.py [--root 项目根] [--config 文件] [--only 名字] [--list]

配置 <项目根>/.sop/checks.json（git worktree 里没有就用主工作区的）：
  {"checks": [
    {"name": "单元测试", "run": ["npm", "test"]},
    {"name": "冒烟", "run": ["npm", "start"], "alive_secs": 8, "fail_on": ["Uncaught"]}
  ]}
  run           命令数组，不经 shell
  cwd           在哪个子目录跑（相对项目根，默认项目根）
  timeout_secs  最多跑多久，超时算没过（默认 900）
  alive_secs    冒烟：启动后这么多秒内不退出算过，然后由脚本关掉它
  fail_on       输出里出现这些文字之一就算没过，退出码是 0 也一样

一项没过也会接着跑完剩下的。日志和 result.json 在 $SOP_HOME/checks/<项目>/<时间>/，不进项目。
表格可以直接贴进自测清单。退出码：全过 0，有没过的 1，配置有问题 2。
"""
import argparse
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

FIELDS = {"name", "run", "cwd", "timeout_secs", "alive_secs", "fail_on"}


class Wrong(Exception):
    pass


def git(root, *args):
    try:
        p = subprocess.run(["git", "-C", str(root), *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return p.stdout.decode("utf-8", "replace").strip() if p.returncode == 0 else None


def find_config(root):
    here = root / ".sop" / "checks.json"
    if here.is_file():
        return here
    common = git(root, "rev-parse", "--git-common-dir")
    if common:
        main = (root / common).resolve().parent / ".sop" / "checks.json"
        if main.is_file():
            return main
    raise Wrong(f"没有配置：{here}。写法见 checks.py 开头")


def seconds(item, key):
    value = item.get(key)
    if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0):
        raise Wrong(f"{item['name']}：{key} 要是正数")
    return value


def load(config, root):
    try:
        items = json.loads(Path(config).read_text(encoding="utf-8"))["checks"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise Wrong(f"配置读不了：{config}：{error!r}") from error
    if not isinstance(items, list) or not items:
        raise Wrong("checks 不能是空的")
    names = set()
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not item["name"].strip():
            raise Wrong("每一项都要有 name")
        name = item["name"]
        if name in names:
            raise Wrong(f"{name}：名字重复")
        names.add(name)
        unknown = set(item) - FIELDS
        if unknown:   # 写错字段名不能悄悄当没写
            raise Wrong(f"{name}：不认识的字段 {'、'.join(sorted(unknown))}")
        run = item.get("run")
        if not isinstance(run, list) or not run or not all(isinstance(a, str) and a for a in run):
            raise Wrong(f"{name}：run 要写成非空的字符串数组")
        texts = item.get("fail_on", [])
        if not isinstance(texts, list) or not all(isinstance(t, str) and t for t in texts):
            raise Wrong(f"{name}：fail_on 要写成字符串数组")
        seconds(item, "timeout_secs")
        seconds(item, "alive_secs")
        cwd = item.get("cwd", ".")
        if not isinstance(cwd, str):
            raise Wrong(f"{name}：cwd 要写成文字")
        full = (root / cwd).resolve()
        if full != root and root not in full.parents:
            raise Wrong(f"{name}：cwd 在项目外面")
        if not full.is_dir():
            raise Wrong(f"{name}：没有这个目录 {cwd}")
    return items


def stop(child):
    """只关自己起的这一组。先请它退出，5 秒不走再强关。"""
    if os.name == "posix":
        for number in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(child.pid, number)
            except (ProcessLookupError, PermissionError):
                break
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
    elif child.poll() is None:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(child.pid)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    child.wait()


def run_one(item, root, log):
    """返回 (过没过, 说明)。"""
    alive = item.get("alive_secs")
    limit = alive or item.get("timeout_secs") or 900
    group = {"start_new_session": True} if os.name == "posix" else {}
    with open(log, "wb") as output:
        try:
            child = subprocess.Popen(item["run"], cwd=str(root / item.get("cwd", ".")), stdin=subprocess.DEVNULL,
                                     stdout=output, stderr=subprocess.STDOUT, **group)
        except OSError as error:
            output.write(str(error).encode("utf-8"))
            return False, f"起不来：{error.strerror or error}"
        code = None
        try:
            code = child.wait(timeout=limit)
        except subprocess.TimeoutExpired:
            pass
        finally:
            stop(child)
    if alive:
        ok, why = (True, f"{alive:g} 秒内没退出") if code is None else (False, f"提前退出（退出码 {code}）")
    elif code is None:
        ok, why = False, f"超时（{limit:g} 秒）"
    else:
        ok, why = code == 0, f"退出码 {code}"
    text = Path(log).read_text(encoding="utf-8", errors="replace")
    found = [t for t in item.get("fail_on", []) if t in text]
    if found:
        return False, f"{why}；输出里有「{found[0]}」"
    return ok, why


def version(root):
    head = git(root, "rev-parse", "--short", "HEAD")
    if not head:
        return "不是 git 仓库，没记版本"
    changed = git(root, "status", "--porcelain")
    return head + (f" + {len(changed.splitlines())} 处没提交的改动" if changed else "")


def tail(log, lines=15):
    text = Path(log).read_text(encoding="utf-8", errors="replace")
    return [line[:300] for line in text.splitlines() if line.strip()][-lines:]


def cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="把项目的检查命令一次跑完，记下证据")
    parser.add_argument("--root", help="项目根，默认当前目录所在的 git 仓库根，不是 git 就用当前目录")
    parser.add_argument("--config", help="默认 <项目根>/.sop/checks.json")
    parser.add_argument("--only", help="只跑名字里带这几个字的")
    parser.add_argument("--list", action="store_true", help="只列出来，不跑")
    args = parser.parse_args()

    def stopped(number, _frame):   # 被结束时也要关掉起来的程序
        raise SystemExit(128 + number)

    for name in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), stopped)
    try:
        root = Path(args.root or git(Path.cwd(), "rev-parse", "--show-toplevel") or ".").resolve()
        if not root.is_dir():
            raise Wrong(f"没有这个目录：{root}")
        items = load(args.config or find_config(root), root)
        chosen = [i for i in items if not args.only or args.only in i["name"]]
        if not chosen:
            raise Wrong(f"没有名字带「{args.only}」的检查")
    except Wrong as error:
        print(error, file=sys.stderr)
        return 2
    if args.list:
        for item in chosen:
            print(f"{item['name']}：{' '.join(item['run'])}")
        return 0

    home = Path(os.environ.get("SOP_HOME") or os.path.expanduser("~/.cache/gated-assembly-line-agents"))
    base = home / "checks" / (re.sub(r"[^\w.-]+", "-", root.name) or "root")
    base.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S-"), dir=str(base)))
    before, results = version(root), []
    for number, item in enumerate(chosen, 1):
        log, start = out / f"{number:02d}.log", time.time()
        print(f"[{number}/{len(chosen)}] {item['name']} …", flush=True)
        ok, why = run_one(item, root, log)
        results.append({"name": item["name"], "run": item["run"], "ok": ok, "why": why,
                        "secs": round(time.time() - start, 1), "log": str(log)})
    after = version(root)
    failed = [r for r in results if not r["ok"]]
    skipped = [i["name"] for i in items if i not in chosen]
    (out / "result.json").write_text(json.dumps(
        {"root": str(root), "version": before, "version_after": after, "skipped": skipped, "results": results},
        ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n版本：{before}")
    if after != before:
        print(f"注意：检查期间代码变了，现在是 {after}")
    print("\n| 检查 | 结果 | 说明 | 用时 |\n|---|---|---|---|")
    for r in results:
        print(f"| {cell(r['name'])} | {'过' if r['ok'] else '没过'} | {cell(r['why'])} | {r['secs']} 秒 |")
    for r in failed:
        print(f"\n没过：{r['name']}（{r['log']}）")
        for line in tail(r["log"]):
            print("  " + line)
    print(f"\n{len(results)} 项，过 {len(results) - len(failed)}，没过 {len(failed)}"
          + (f"；没跑：{'、'.join(skipped)}" if skipped else "") + f"。记录：{out}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
