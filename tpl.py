#!/usr/bin/env python3
"""「养夏计划模板」唯一的命令入口。只用 Python 标准库（3.9 起）；manual 需要 playwright。

    python3 tpl.py all              生成示意图 → 构建成品 → 校验（日常用这一条）
    python3 tpl.py build [成品名…]  生成示意图并构建成品（dist/）
    python3 tpl.py check            校验 dist/ 成品
    python3 tpl.py figures [--only 分组,…] [--png 目录]   只生成示意图
    python3 tpl.py manual [--html]  生成 PDF 动作图解手册
    python3 tpl.py meal             全家餐饮采购量核算
    python3 tpl.py verify <参照 dist 目录> [--ignore-version] [--svg-tol 0.1]   和参照成品比对
    python3 tpl.py setup            启用提交前检查（每个克隆做一次）
"""
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    cmd, rest = argv[0], argv[1:]
    if cmd == "build":
        import build
        return build.main(["build"] + rest)
    if cmd == "check":
        import check
        return check.main()
    if cmd == "all":
        import build
        import check
        rc = build.main(["build"])
        if rc:
            return rc
        print()
        return check.main()
    if cmd == "figures":
        import make_figures
        only = png = None
        if "--only" in rest:
            only = rest[rest.index("--only") + 1].split(",")
        if "--png" in rest:
            png = rest[rest.index("--png") + 1]
        make_figures.build_all(only, png)
        return 0
    if cmd == "manual":
        import make_manual
        return make_manual.main(rest) or 0
    if cmd == "meal":
        import runpy
        runpy.run_path(str(Path(__file__).resolve().parent / "tools" / "meal_calc.py"), run_name="__main__")
        return 0
    if cmd == "verify":
        import verify
        return verify.main(rest)
    if cmd == "setup":
        import subprocess
        root = Path(__file__).resolve().parent
        hook = root / ".githooks" / "pre-commit"
        hook.chmod(0o755)
        subprocess.run(["git", "config", "core.hooksPath", ".githooks"], cwd=root, check=True)
        print("已启用提交前检查（core.hooksPath = .githooks）。")
        return 0
    print(f"不认识的命令：{cmd}\n{__doc__}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
