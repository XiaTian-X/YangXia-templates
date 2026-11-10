"""生成可打印的《动作图解手册》PDF：dist/动作图解手册.pdf

先运行 tpl.py build（生成 dist/img 和各份模板），再运行本脚本。
需要 Python 包 playwright 和 Chromium（只有生成 PDF 才需要，build.py 不依赖它）：
    pip install playwright && python3 -m playwright install chromium
用法：python3 tpl.py manual [--html]  或  python3 tools/make_manual.py [--html 只输出 HTML]
"""
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True   # 不在 tools/ 下留 __pycache__

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
IMG = DIST / "img"
sys.path.insert(0, str(ROOT / "tools"))

import make_figures  # noqa: E402
from build import load_products  # noqa: E402

VERSION_FALLBACK = ""   # products.md 里读不到版本号时，从 CHANGELOG 第一条读

CHAPTERS = [
    ("热身与拉伸（成人版）", "18–39 岁、40–64 岁三个场地版本的热身、专项热身和各训练日拉伸。",
     lambda fid, mod: mod in ("warmup_adult.py", "warmup_teen.py") and "a13" not in fid),
    ("下肢与核心", "居家版、纯徒手版、13–17 岁版共用；健身房版的平板支撑、死虫式也用这里的图。",
     lambda fid, mod: mod == "lower.py"),
    ("上肢推与拉", "居家版、纯徒手版、13–17 岁版共用；健身房版的侧平举、单臂哑铃划船、哑铃弯举也用这里的图。",
     lambda fid, mod: mod in ("upper_push.py", "upper_pull.py")),
    ("健身房器械与哑铃", "健身房版（18–39 岁、40–64 岁）的 A–D 日动作。",
     lambda fid, mod: mod in ("gym_ab.py", "gym_cd.py")),
    ("D 日：有氧与全身循环", "居家版的动感单车调车、纯徒手版的低冲击有氧，以及两个版本的全身循环。",
     lambda fid, mod: mod == "teen.py" and fid.startswith("d-")),
    ("13–17 岁专项", "13–17 岁版专有的动作，以及这一版的热身与拉伸。",
     lambda fid, mod: (mod == "teen.py" and fid.startswith("a13-")) or (mod in ("warmup_adult.py", "warmup_teen.py") and "a13" in fid)),
    ("65 岁以上（椅子辅助）", "全部扶着做。热身、整理也在这一章。",
     lambda fid, mod: mod == "senior.py"),
]


def usage_map():
    """图号 → 用到它的成品文件名列表（按 products.md 顺序）"""
    use = {}
    for p in load_products():
        f = DIST / f"{p['文件名']}.md"
        if not f.exists():
            continue
        for fid in dict.fromkeys(re.findall(r"\(img/([a-z0-9-]+)\.svg\)", f.read_text(encoding="utf-8"))):
            use.setdefault(fid, []).append(p["文件名"])
    return use


def fmt_usage(names):
    adult = {}
    other = []
    for n in names:
        m = re.match(r"(18-39|40-64)岁-(.+)", n)
        if m:
            adult.setdefault(m.group(2), []).append(m.group(1).replace("-", "–"))
        else:
            other.append(n.replace("-", "–", 1).split("岁")[0] + " 岁版")
    parts = [f"{v}（{'、'.join(a)} 岁）" for v, a in adult.items()]
    return "、".join(parts + other)


def version():
    for p in load_products():
        v = p.get("版本")
        if v:
            return v if v.startswith("v") else "v" + v
    m = re.search(r"^## (v[\d.]+)", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
    return m.group(1) if m else VERSION_FALLBACK


CSS = """
@page { size: A4; margin: 14mm 13mm 16mm 13mm; }
* { box-sizing: border-box; }
body { font-family: "Noto Sans CJK SC", "PingFang SC", "Microsoft YaHei", sans-serif; color: #1f2937;
       font-size: 10.5pt; line-height: 1.6; margin: 0; }
h1 { font-size: 26pt; margin: 0 0 6mm; }
h2 { font-size: 17pt; margin: 0 0 2mm; padding-bottom: 2mm; border-bottom: 2px solid #059669; }
.cover { height: 255mm; display: flex; flex-direction: column; justify-content: center; }
.cover .sub { font-size: 13pt; color: #4b5563; margin-bottom: 14mm; }
.legend { border: 1px solid #e5e7eb; border-radius: 3mm; padding: 4mm 6mm; background: #f9fafb; }
.legend li { margin: 1mm 0; }
.dot { display: inline-block; width: 4.2mm; height: 4.2mm; border-radius: 50%; color: #fff; font-size: 7.5pt;
       text-align: center; line-height: 4.2mm; font-weight: bold; vertical-align: middle; }
.g { background: #059669; } .r { background: #e11d48; }
.note { color: #6b7280; font-size: 9pt; margin-top: 8mm; }
.toc { page-break-before: always; }
.toc h3 { font-size: 12pt; margin: 4mm 0 1mm; }
.toc ol { margin: 0; padding-left: 0; list-style: none; columns: 2; column-gap: 8mm; font-size: 9.5pt; }
.toc li { break-inside: avoid; }
.chapter { page-break-before: always; }
.chapter .intro { color: #4b5563; margin-bottom: 4mm; }
.fig { break-inside: avoid; page-break-inside: avoid; margin: 0 0 7mm; }
.fig .cap { font-size: 9pt; color: #4b5563; margin: 1mm 0 1.5mm; }
.fig .cap b { color: #1f2937; font-size: 10.5pt; }
.fig svg { width: 100%; height: auto; display: block; border: 1px solid #f3f4f6; }
.fig svg .badge { display: none; }   /* "▶动图"角标不印到纸上 */
"""


def build_html():
    figs, owner = make_figures.load()
    use = usage_map()
    ver = version()
    used = set(use)
    unused = sorted(set(figs) - used)
    if unused:
        raise SystemExit(f"这些图已定义但没有被任何成品引用（请插进模板或删掉）：{unused}")
    chapters, n = [], 0
    for title, intro, pred in CHAPTERS:
        items = [fid for fid in figs if pred(fid, owner[fid]) and fid in used]
        unused = [fid for fid in figs if pred(fid, owner[fid]) and fid not in used]
        if unused:
            raise SystemExit(f"这些图已定义但没有插进任何成品（先在正文里用 ![](img/图号.svg) 引用，再构建）：{unused}")
        out = []
        for fid in items:
            n += 1
            out.append((n, fid))
        chapters.append((title, intro, out))
    missing = [fid for fid in figs if fid in used and not any(fid == f for _, _, it in chapters for _, f in it)]
    if missing:
        raise SystemExit(f"这些图没有归到任何一章：{missing}")
    h = [f"<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><title>动作图解手册</title><style>{CSS}</style></head><body>"]
    h.append("<section class='cover'><h1>动作图解手册</h1>"
             f"<div class='sub'>养夏计划模板 {ver} 配套　｜　共 {n} 张示意图</div>"
             "<div class='legend'><b>怎么看图</b><ul>"
             "<li>每个动作上排是<b>两个视角</b>（侧面 + 最能看清要点的正面、斜前方、背面或俯视）。"
             "在电脑、手机上打开模板 md 文件或 SVG 图片时，上排是<b>循环动图</b>；本手册是印刷版，只印出动作的起始姿势（拉伸印的是拉伸到位的姿势）。</li>"
             "<li>下排是关键帧：最关键的姿势和常见错误。侧面图里人一般面朝右，<b>深色</b>是靠近你的一侧手脚，<b>浅灰</b>是另一侧；"
             "脚下的浅色椭圆表示这只脚踩在地上。</li>"
             "<li>半透明的人是起始位置，<span style='color:#e11d48'>红色箭头</span>是运动方向，绿色虚线是对齐线（如膝盖对脚尖）。</li>"
             "<li><span class='dot g'>1</span> 绿色编号是要点，对应图下方同号的文字；"
             "<span class='dot r'>5</span> 红色编号和红叉是常见错误。</li>"
             "<li>图下方按「准备 → 做法 → 要点 → 常见错误 → 呼吸节奏」写全了要点：发力时呼气、还原时吸气，停住时自然呼吸，全程不憋气。动图左上角的「吸气 / 呼气 / 自然呼吸」提示跟着动作同步切换（本手册印的是第一帧的提示）。图里不写组数、次数和重量——这些以你那份模板的正文为准。</li>"
             "</ul></div>"
             "<p class='note'>本手册由养夏计划模板生成，未经专业审核，不是医学建议。示意图只帮助理解动作姿势，不能替代医生或专业教练的当面指导。"
             "练的时候出现疼痛、头晕、胸闷，按模板里\"疼了怎么办\"和安全章节处理。"
             "6–12 岁版是游戏，不配动作图。</p></section>")
    h.append("<section class='toc'><h2>目录</h2>")
    for ci, (title, _, items) in enumerate(chapters, 1):
        h.append(f"<h3>第 {ci} 章　{title}</h3><ol>")
        for k, fid in items:
            h.append(f"<li>图 {k}　{figs[fid][0]}</li>")
        h.append("</ol>")
    h.append("</section>")
    for ci, (title, intro, items) in enumerate(chapters, 1):
        h.append(f"<section class='chapter'><h2>第 {ci} 章　{title}</h2><div class='intro'>{intro}</div>")
        for k, fid in items:
            svg = (IMG / f"{fid}.svg").read_text(encoding="utf-8")
            svg = re.sub(r'<g transform="translate\([^)]*\)"><rect x="0" y="-12" width="46" height="18" rx="9"[^>]*/>.*?</g>', "", svg)
            m = re.search(r'<svg[^>]*? width="(\d+)" height="\d+"', svg)
            pct = min(100, round(int(m.group(1)) / 840 * 100, 1)) if m else 100
            svg = re.sub(r'(<svg[^>]*?) width="\d+" height="\d+"', rf'\1 style="width:{pct}%;max-height:248mm"', svg, count=1)
            h.append(f"<div class='fig'><div class='cap'><b>图 {k}　{figs[fid][0]}</b>"
                     f"　用在：{fmt_usage(use[fid])}</div>{svg}</div>")
        h.append("</section>")
    h.append("</body></html>")
    return "\n".join(h), ver, n


def main(argv):
    html, ver, n = build_html()
    if "--html" in argv:
        out_html = ROOT / "dist" / "manual.html"
        out_html.write_text(html, encoding="utf-8")
        print(f"HTML：{out_html}（看完请删除，不要打包）")
        return 0
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("没有安装 playwright，跳过 PDF。需要时先运行：pip install playwright && python3 -m playwright install chromium")
        return 1
    pdf = DIST / "动作图解手册.pdf"
    footer = ("<div style='width:100%;font-size:8px;color:#9ca3af;text-align:center;"
              "font-family:Noto Sans CJK SC,PingFang SC,sans-serif'>"
              f"动作图解手册 · 养夏计划模板 {ver}　—　第 <span class='pageNumber'></span> / <span class='totalPages'></span> 页</div>")
    with sync_playwright() as p:
        kw = {}
        exe = Path("/opt/pw-browsers/chromium")
        if exe.exists() and exe.is_file():
            kw["executable_path"] = str(exe)
        b = p.chromium.launch(**kw)
        pg = b.new_page()
        pg.set_content(html, wait_until="load")
        # 动图暂停在第 0 秒（印刷版显示起始姿势）
        pg.evaluate("document.querySelectorAll('svg').forEach(function(s){try{s.pauseAnimations();s.setCurrentTime(0);}catch(e){}})")
        pg.pdf(path=str(pdf), format="A4", print_background=True, display_header_footer=True,
               header_template="<div></div>", footer_template=footer,
               margin=dict(top="14mm", bottom="16mm", left="13mm", right="13mm"))
        b.close()
    print(f"完成  {pdf.name}（{n} 张图）")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
