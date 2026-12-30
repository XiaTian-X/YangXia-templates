"""生成动作示意图（SVG），只用 Python 标准库。

figures/groups/ 下每个 .py 模块导出 FIGS = {图号: (标题, 函数)}，函数无参数、返回完整 SVG 字符串。
输出到 dist/img/<图号>.svg；dist/img 里不再对应任何图号的旧 SVG 会被删掉。

用法：
    python3 tools/make_figures.py                  # 生成全部
    python3 tools/make_figures.py --only gym_ab       # 只生成 figures/groups/gym_ab.py 里的图
    <模板仓库>/.venv/bin/python tools/make_figures.py --png 目录   # 另外渲染静态首帧 PNG 供目检（用 cairosvg，没有就用 playwright）
tools/build.py 每次构建都会自动调用 build_all()。
"""
import importlib.util
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True   # 不留 __pycache__

ROOT = Path(__file__).resolve().parent.parent
FIGDIR = ROOT / "figures" / "groups"
# 固定加载顺序（决定手册里同一章内图的先后，与 v1.9 一致）
GROUP_ORDER = ["gym_ab", "gym_cd", "lower", "senior", "teen", "upper_push", "upper_pull", "warmup_adult", "warmup_teen"]
OUT = ROOT / "dist" / "img"
sys.path.insert(0, str(ROOT / "figures"))


def load(only=None):
    figs, owner = {}, {}
    files = sorted(FIGDIR.glob("*.py"), key=lambda p: (GROUP_ORDER.index(p.stem) if p.stem in GROUP_ORDER else 99, p.stem))
    for p in files:
        if p.name.startswith("_"):
            continue
        if only and p.stem not in only:
            continue
        spec = importlib.util.spec_from_file_location(f"figs_{p.stem}", p)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        for fid, val in getattr(mod, "FIGS", {}).items():
            if fid in figs:
                raise SystemExit(f"图号重复：{fid}（{owner[fid]} 和 {p.name}）")
            figs[fid], owner[fid] = val, p.name
    return figs, owner


# 合集类图（热身、拉伸）：静态显示（打印、PDF、不支持动图的阅读器）只能看到动画第一帧，
# 所以把这些图的动画相位转到"停住最久"的那一段开头（拉伸就是拉伸到位、停住的那一刻）。
PEAK_FIRST = ("st-", "wu-")
# 站姿猫牛式按原表先塌腰抬头，保留原来的顺序，不用停顿帧数量决定首姿。
PEAK_EXCLUDE = ("wu-greatest", "wu-standing-cat")
# 单个动作里"撑住不动"的保持型动作（平板、侧撑）和含平板的循环合集：首帧也放在撑住的那一刻，
# 否则静态时看到的是"趴下 / 髋还没顶起"的过渡姿势，像错误示范。
PEAK_IDS = ("plank", "side-plank", "d-circuit-bw", "d-circuit-home")

_EL = re.compile(r'<(polyline|circle|line|ellipse|rect|text)( [^>]*)>([^<]*)((?:<animate [^>]*/>)+)</\1>')
_AN = re.compile(r'<animate attributeName="([a-z0-9]+)" dur="([^"]+)" repeatCount="indefinite"((?: calcMode="[a-z]+")?(?: keyTimes="[^"]*")?) values="([^"]*)"/>')


def _nums(v):
    return [float(x) for x in re.split(r"[ ,]+", v.strip()) if x]


def peak_first(svg):
    els = []
    for m in _EL.finditer(svg):
        ans = [(a.group(1), a.group(2), a.group(3), a.group(4).split(";")) for a in _AN.finditer(m.group(4))]
        els.append((m, ans))
    # 按 (时长, 帧数) 分组；组内找"停住"最久的那一段（连续相同的帧最多），从这段的第一帧开始播。
    # 拉伸的保持段最长，所以静态时显示的就是拉伸到位的样子；没有明显停顿（≥3 帧）的不转。
    frames = {}
    for m, ans in els:
        for attr, dur, extra, vals in ans:
            core = vals[:-1]
            key = (dur, len(core))
            fr = frames.setdefault(key, [[] for _ in core])
            for k, v in enumerate(core):
                fr[k].append(v)
    best = {}
    for key, fr in frames.items():
        n = len(fr)
        sig = [tuple(f) for f in fr]
        run_k, run_len, k = 0, 1, 0
        while k < n:
            j = k
            while j + 1 < n and sig[j + 1] == sig[k]:
                j += 1
            if j - k + 1 > run_len:
                run_k, run_len = k, j - k + 1
            k = j + 1
        best[key] = run_k if run_len >= 3 else 0
    out, last = [], 0
    for m, ans in els:
        tag, attrs = m.group(1), m.group(2)
        new_an = []
        for attr, dur, extra, vals in ans:
            core = vals[:-1]
            k = best[(dur, len(core))]
            rot = core[k:] + core[:k]
            new_an.append('<animate attributeName="%s" dur="%s" repeatCount="indefinite"%s values="%s"/>'
                          % (attr, dur, extra, ";".join(rot + rot[:1])))
            attrs = re.sub(r'\b%s="[^"]*"' % attr, '%s="%s"' % (attr, rot[0]), attrs, count=1)
        out.append(svg[last:m.start()])
        out.append("<%s%s>%s%s</%s>" % (tag, attrs, m.group(3), "".join(new_an), tag))
        last = m.end()
    out.append(svg[last:])
    res = "".join(out)
    if res.count("<animate") != svg.count("<animate"):
        raise SystemExit("peak_first 丢了动画，请检查 _AN 正则")
    return res


class PngWriter:
    """把 SVG 的静态首帧存成 PNG：有 cairosvg 用它，没有就用 playwright（图解手册本来就要装）。"""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.cairo = self.pw = self.browser = self.page = None
        try:
            import cairosvg
            self.cairo = cairosvg
            return
        except ImportError:
            pass
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise SystemExit("--png 要 cairosvg 或 playwright：用装了 playwright 的环境运行（<模板仓库>/.venv/bin/python tpl.py figures ...）")
        self.pw = sync_playwright().start()
        self.browser = self.pw.chromium.launch()
        self.page = self.browser.new_page(viewport={"width": 900, "height": 900})

    def write(self, fid, svg):
        out = self.folder / f"{fid}.png"
        if self.cairo:
            self.cairo.svg2png(bytestring=svg.encode(), write_to=str(out), output_width=900)
            return
        self.page.set_content(f"<!doctype html><body style='margin:0;background:#fff'><div id='f' style='width:900px'>{svg}</div>")
        self.page.evaluate("() => { const s = document.querySelector('#f svg'); s.style.width = '900px'; s.style.height = 'auto'; s.pauseAnimations(); s.setCurrentTime(0); }")
        self.page.locator("#f").screenshot(path=str(out))

    def close(self):
        if self.browser:
            self.browser.close()
            self.pw.stop()


def render(fid, fn):
    """生成和只读核对共用同一套首帧处理。"""
    svg = fn()
    if not svg.lstrip().startswith("<svg"):
        raise SystemExit(f"{fid}：函数没有返回 SVG")
    if (fid.startswith(PEAK_FIRST) and fid not in PEAK_EXCLUDE) or fid in PEAK_IDS:
        svg = peak_first(svg)
    return svg


def build_all(only=None, png=None, quiet=False):
    figs, owner = load(only)
    OUT.mkdir(parents=True, exist_ok=True)
    shots = PngWriter(png) if png else None
    for fid, (title, fn) in figs.items():
        svg = render(fid, fn)
        (OUT / f"{fid}.svg").write_text(svg, encoding="utf-8")
        if shots:
            shots.write(fid, svg)
    if shots:
        shots.close()
    if not only:
        for old in OUT.glob("*.svg"):
            if old.stem not in figs:
                old.unlink()
    if not quiet:
        print(f"示意图：{len(figs)} 张 → dist/img/")
    return figs


if __name__ == "__main__":
    args = sys.argv[1:]
    only = png = None
    if "--only" in args:
        only = args[args.index("--only") + 1].split(",")
    if "--png" in args:
        png = args[args.index("--png") + 1]
    build_all(only, png)
