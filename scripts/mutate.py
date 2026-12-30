#!/usr/bin/env python3
"""逐处改坏代码，看测试抓不抓得到。只用标准库。

用法：python3 -I <skill>/scripts/mutate.py <清单.json> [--root 项目根] [--only 名字]
清单是临时文件，放 $SOP_HOME，不进项目。什么时候查、查几处：references/mutation-check.md

清单：
  copy              要复制到临时目录的目录和文件（相对项目根）
  run               在临时目录里跑的命令（数组，不经 shell）
  caught_exit_codes 命令以哪些退出码结束算「抓到」；不写 = 任何非 0
  broken_output     输出里出现这些文字之一，说明没编过或没跑起来，不算「抓到」
  timeout_secs      每次最多跑多久（默认 600）
  mutations         [{name, file, old, new}]，old 在文件里必须恰好出现一次

先不改坏跑一遍，基线不过就停。改坏只发生在自己建的临时目录里，工作树一个字节不动。
退出码：全抓到 0，漏了或有没跑成的 1，清单或基线有问题 2。
"""

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath


class Wrong(Exception):
    pass


def inside(root, relative):
    """清单里的路径：相对、不带 ..，解析链接后还在项目里。"""
    if not isinstance(relative, str) or not relative:
        raise Wrong("路径要写成非空文字")
    path = PurePosixPath(relative.replace("\\", "/"))
    if path.is_absolute() or ".." in path.parts or not path.parts or ":" in path.parts[0]:
        raise Wrong(f"路径越界：{relative}")
    full = (root / path).resolve()
    if full == root or root not in full.parents:
        raise Wrong(f"路径越界：{relative}")
    return path


def load(root, manifest):
    try:
        data = json.loads(Path(manifest).read_text(encoding="utf-8"))
        copy = [inside(root, p) for p in data["copy"]]
        command = data["run"]
        mutations = data["mutations"]
        codes = data.get("caught_exit_codes")
        broken = data.get("broken_output", [])
        timeout = data.get("timeout_secs", 600)
        if not command or not all(isinstance(a, str) for a in command):
            raise Wrong("run 要写成非空的字符串数组")
        if not isinstance(broken, list) or not all(isinstance(b, str) and b for b in broken):
            raise Wrong("broken_output 要写成字符串数组")
        if not copy or not mutations:
            raise Wrong("copy 和 mutations 不能是空的")
        if not isinstance(timeout, (int, float)) or timeout <= 0:
            raise Wrong("timeout_secs 要是正数")
        for item in mutations:
            path = inside(root, item["file"])
            if not any(path == c or c in path.parents for c in copy):
                raise Wrong(f"{item['name']}：{item['file']} 不在 copy 里")
            found = (root / path).read_text(encoding="utf-8").count(item["old"])
            if found != 1:
                raise Wrong(f"{item['name']}：old 要恰好出现一次，现在 {found} 次")
            if item["old"] == item["new"]:
                raise Wrong(f"{item['name']}：new 和 old 一样")
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise Wrong(f"清单读不了：{error!r}") from error
    return copy, command, mutations, codes, broken, timeout


def run(command, cwd, timeout):
    """返回 (退出码, 输出)；超时的退出码是 None。超时连子进程一起结束。"""
    group = {"start_new_session": True} if os.name == "posix" else {}
    with tempfile.TemporaryFile() as output:
        child = subprocess.Popen(
            command, cwd=cwd, stdin=subprocess.DEVNULL, stdout=output, stderr=output, **group
        )
        code = None
        try:
            code = child.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            pass
        finally:
            if os.name == "posix":
                # 只杀自己起的这一组
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass
            elif child.poll() is None:
                child.kill()
            child.wait()
        output.seek(0)
        return code, output.read().decode("utf-8", "replace")


def fresh(root, scratch, copy):
    work = Path(scratch) / "work"
    shutil.rmtree(work, ignore_errors=True)
    for path in copy:
        source, target = root / path, work / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.is_dir():
            # 链接按内容复制，改坏时不会顺着写回原处
            # 不保留修改时间：增量编译靠它认出还原过的文件
            shutil.copytree(
                source, target, copy_function=shutil.copy, dirs_exist_ok=True,
                ignore_dangling_symlinks=True,
            )
        else:
            shutil.copy(source, target)
    return work


def last_line(output):
    lines = [line for line in output.splitlines() if line.strip()]
    return lines[-1][:200] if lines else ""


def main():
    parser = argparse.ArgumentParser(description="逐处改坏代码，看测试抓不抓得到")
    parser.add_argument("manifest")
    parser.add_argument("--only", help="只跑名字里带这几个字的")
    parser.add_argument("--root", default=".", help="项目根，默认当前目录")
    args = parser.parse_args()

    # 被结束时也走一遍收尾：测试命令另起了一组，不收就会留下来
    def stopped(number, _frame):
        raise SystemExit(128 + number)

    for name in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), stopped)
    root = Path(args.root).resolve()
    try:
        copy, command, mutations, codes, broken, timeout = load(root, args.manifest)
        chosen = [m for m in mutations if not args.only or args.only in m["name"]]
        if not chosen:
            raise Wrong("没有要跑的")
        with tempfile.TemporaryDirectory(prefix="mutate-") as scratch:
            code, output = run(command, fresh(root, scratch, copy), timeout)
            if code != 0:
                print(output[-4000:])
                raise Wrong(f"基线没过（退出码 {code}），先修好再改坏")
            missed, failed = [], []
            for item in chosen:
                work = fresh(root, scratch, copy)
                target = (work / item["file"]).resolve()
                if Path(scratch).resolve() not in target.parents:
                    raise Wrong(f"{item['name']}：要改的文件跑到临时目录外面了")
                text = target.read_text(encoding="utf-8")
                target.write_text(text.replace(item["old"], item["new"]), encoding="utf-8")
                code, output = run(command, work, timeout)
                if code is None:
                    mark = "超时"
                elif any(b in output for b in broken):
                    mark = "没跑成"
                elif code in codes if codes else code != 0:
                    mark = "抓到"
                else:
                    mark = "漏了"
                print(f"{mark} | {item['name']} | {last_line(output)}", flush=True)
                if mark == "漏了":
                    missed.append(item["name"])
                elif mark != "抓到":
                    failed.append(item["name"])
    except Wrong as error:
        print(error, file=sys.stderr)
        return 2
    caught = len(chosen) - len(missed) - len(failed)
    print(f"改坏 {len(chosen)} 处，抓到 {caught} 处，漏了 {len(missed)} 处，没跑成 {len(failed)} 处")
    for name in missed:
        print(f"  漏了：{name}")
    for name in failed:
        print(f"  没跑成（换个改法重来）：{name}")
    return 1 if missed or failed else 0


if __name__ == "__main__":
    sys.exit(main())
