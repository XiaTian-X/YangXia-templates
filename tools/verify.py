"""回归比对：把 dist/ 和一份参照成品目录逐字节比较（成品 .md 和 img/*.svg）。

用法：
    python3 tpl.py verify <参照 dist 目录> [--ignore-version] [--svg-tol 0.1]

- 参照目录一般是上一版的 dist/（比如 v1.9 的 living/dist），或者改动前先复制一份的 dist。
- --ignore-version：比较前把两边的版本号（如 v1.9 / v2.0）和发布日期统一掉，
  只看正文有没有变——用于"只改结构、不改内容"的升级。
- --svg-tol N：SVG 里只有数字不同、且每处相差不超过 N 时算一致（换 Python 版本或系统数学库后，
  个别坐标会在四舍五入边界上差 0.1）。成品 .md 仍然逐字节比较。
- 参照目录里有、dist 里没有的文件，也算不一致。PDF 手册和 manifest.json 不比（PDF 每次生成都带时间戳）。
返回 0 表示全部一致。
"""
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"

_VER = re.compile(r"v\d+\.\d+(?:\.\d+)?")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def files(base):
    out = {p.name for p in base.glob("*.md")}
    out |= {f"img/{p.name}" for p in (base / "img").glob("*.svg")}
    return out


def norm(b, ignore_version):
    if not ignore_version:
        return b
    t = b.decode("utf-8")
    return _DATE.sub("YYYY-MM-DD", _VER.sub("vX", t)).encode("utf-8")


_NUM = re.compile(rb"-?\d+(?:\.\d+)?")


def svg_close(a, b, tol):
    """两张 SVG 除数字外完全相同，且对应数字相差不超过 tol（留 1e-9 浮点余量：78.2 - 78.1 = 0.10000000000000853）。"""
    if _NUM.sub(b"#", a) != _NUM.sub(b"#", b):
        return False
    na, nb = _NUM.findall(a), _NUM.findall(b)
    return len(na) == len(nb) and all(abs(float(x) - float(y)) <= tol + 1e-9 for x, y in zip(na, nb))


def main(argv):
    tol = None
    if "--svg-tol" in argv:
        i = argv.index("--svg-tol")
        tol = float(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
    args = [a for a in argv if not a.startswith("--")]
    if not args:
        print(__doc__)
        return 2
    ref = Path(args[0]).expanduser().resolve()
    ignore = "--ignore-version" in argv
    if not ref.is_dir():
        print(f"参照目录不存在：{ref}")
        return 2
    mine, theirs = files(DIST), files(ref)
    bad = []
    for name in sorted(theirs - mine):
        bad.append(f"缺少：{name}")
    for name in sorted(mine - theirs):
        bad.append(f"多出：{name}")
    same = 0
    near = []
    for name in sorted(mine & theirs):
        a, b = norm((DIST / name).read_bytes(), ignore), norm((ref / name).read_bytes(), ignore)
        if a == b:
            same += 1
        elif tol is not None and name.endswith(".svg") and svg_close(a, b, tol):
            same += 1
            near.append(name)
        else:
            bad.append(f"不一致：{name}")
    md = sum(1 for n in mine & theirs if n.endswith(".md"))
    svg = len(mine & theirs) - md
    for line in bad:
        print(line)
    for name in near:
        print(f"数字差在 {tol} 以内：{name}")
    print(f"\n比对 {md} 份文档、{svg} 张图：{same} 个一致，{len(bad)} 处不一致" + ("（已忽略版本号和日期）" if ignore else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
