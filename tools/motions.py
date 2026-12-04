"""动作示意动图（v4 阶段 7）：把示意图 SVG 的动图面板转成 Lottie，生成 dist/data/motions.json。

- 规则在 content/rules/动作示意.md：哪些共用图的级、条件变体能显示，没有呼吸标签的动作的节拍段。
- 只转"进跟练"的动作：训练单标了可导出的动作和难度级，减去规则表"不生成"的。
- 不认识的 SVG 元素、属性、动画一律报错，不静默丢掉。转完逐帧和 SVG 核对坐标。
- 只用 Python 标准库。判断"这一节课显示哪段动图"的逻辑写在主仓库课程核心库，这里只放数据。
"""
import json
import re
import xml.etree.ElementTree as ET

from build import CONTENT, DIST, BuildError, md_tables
import equipment

RULES_FILE = CONTENT / "rules" / "动作示意.md"
FORMAT = "yangxia.motions/1"
SVG = "{http://www.w3.org/2000/svg}"
W, H = 420, 270
EPS = 0.2                 # 简化关键帧的容差（像素）
TOLERANCE = 0.25          # Lottie 和 SVG 每一帧允许的差（简化 0.2 + 保留一位小数 0.05）
SAME = 0.05               # 两帧算"没动"的差
MIN_HOLD = 3              # 计时动作的撑住段至少几帧
LADDER = {"pushup-ladder": {"ground": 200.0, "scale": 1.5}}     # 俯卧撑阶梯：每个面板左半是这一级的侧面（老画法）
SIDE_CLASS = "side"       # 新的分级小图（figures/levels.py）：侧面包在 <g class="side" data-ground data-scale> 里
HALF = 210                # 分级面板左右两半的分界：侧面组以外动起来的东西必须整个在右半

LEVEL_COLS = ["家族", "阶梯", "级", "级名", "片段", "依据"]
VARIANT_COLS = ["家族", "动作", "条件", "值", "依据"]
BEAT_COLS = ["动作", "面板", "发力", "下放", "依据"]
TIMED_COLS = ["动作", "处理", "依据"]
SKIP_COLS = ["动作", "原因"]
HIDE_COLS = ["家族", "动作", "依据"]
RANGE = re.compile(r"^(\d+)–(\d+)$")

STYLE = {"fill", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin", "stroke-dasharray"}
GEOMETRY = {"line": {"x1", "y1", "x2", "y2"}, "polyline": {"points"}, "polygon": {"points"},
            "circle": {"cx", "cy", "r"}, "ellipse": {"cx", "cy", "rx", "ry"},
            "rect": {"x", "y", "width", "height", "rx"}}
ANIMATED = {"line": {"x1", "y1", "x2", "y2"}, "polyline": {"points"}, "polygon": {"points"},
            "circle": {"cx", "cy"}, "ellipse": {"cx", "cy", "rx"}, "rect": set()}


class MotionError(Exception):
    """这张图转不了：写清楚哪张图、哪个元素。"""


def _tag(el):
    return el.tag.replace(SVG, "")


def _nums(text):
    return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", text)]


def _split(text):
    return [x.strip() for x in text.split("、") if x.strip()]


# ---------- 规则表 ----------

def load_rules(path=None):
    """content/rules/动作示意.md → {levels, variants, beats, loops, skip, hide}，逐格检查写法。"""
    path = path or RULES_FILE
    out = {"levels": [], "variants": [], "beats": {}, "loops": [], "skip": {}, "hide": []}
    seen = set()
    for head, rows in md_tables(path):
        if head == LEVEL_COLS:
            seen.add("levels")
            for i, r in enumerate(rows, 1):
                where = f"动作示意.md 共用图第 {i} 行"
                if not r["级"].isdigit():
                    raise BuildError(f"{where}：级要写数字")
                if not r["依据"]:
                    raise BuildError(f"{where}：依据不能空")
                for fam in _split(r["家族"]):
                    out["levels"].append({"family": fam, "ladder": r["阶梯"], "level": int(r["级"]), "name": r["级名"], "clip": r["片段"]})
        elif head == VARIANT_COLS:
            seen.add("variants")
            for i, r in enumerate(rows, 1):
                where = f"动作示意.md 条件变体第 {i} 行"
                if r["值"] not in ("是", "否"):
                    raise BuildError(f"{where}：值写 是 或 否")
                if not r["依据"]:
                    raise BuildError(f"{where}：依据不能空")
                for fam in _split(r["家族"]):
                    out["variants"].append({"family": fam, "exercise": r["动作"], "condition": r["条件"], "value": r["值"] == "是"})
        elif head == BEAT_COLS:
            seen.add("beats")
            for i, r in enumerate(rows, 1):
                where = f"动作示意.md 节拍段第 {i} 行"
                up, down = RANGE.match(r["发力"]), RANGE.match(r["下放"])
                if not up or not down:
                    raise BuildError(f"{where}：发力、下放写成 起–止 帧")
                if r["面板"] and not r["面板"].isdigit():
                    raise BuildError(f"{where}：面板写数字，用第 1 个动图面板就留空")
                if not r["依据"]:
                    raise BuildError(f"{where}：依据不能空")
                out["beats"][r["动作"]] = {"panel": int(r["面板"] or 1), "up": [int(up.group(1)), int(up.group(2))],
                                         "down": [int(down.group(1)), int(down.group(2))]}
        elif head == TIMED_COLS:
            seen.add("timed")
            for i, r in enumerate(rows, 1):
                if r["处理"] != "循环":
                    raise BuildError(f"动作示意.md 计时动作第 {i} 行：处理只能写 循环（撑住的动作不用登记）")
                out["loops"].append(r["动作"])
        elif head == HIDE_COLS:
            seen.add("hide")
            for i, r in enumerate(rows, 1):
                if not r["依据"]:
                    raise BuildError(f"动作示意.md 不显示第 {i} 行：依据不能空")
                out["hide"] += [{"family": fam, "exercise": r["动作"]} for fam in _split(r["家族"])]
        elif head == SKIP_COLS:
            seen.add("skip")
            for r in rows:
                out["skip"][r["动作"]] = r["原因"]
    missing = {"levels", "variants", "beats", "timed", "skip", "hide"} - seen
    if missing:
        raise BuildError(f"动作示意.md 缺表（表头要写对）：{'、'.join(sorted(missing))}")
    return out


def rules_data(rules=None):
    """放进 rules.json 的 motion：导出课程时决定写不写 figure 用。"""
    r = rules or load_rules()
    return {"motion": {"levels": r["levels"], "variants": r["variants"], "skip": sorted(r["skip"]), "hide": r["hide"]}}


# ---------- 哪些动作进跟练 ----------

def needed(plans):
    """训练单标了可导出的动作，加上这些行能用到的难度级对应的动作。"""
    out = set()
    for p in plans["products"].values():
        out.update(equipment.extra_moves(p["code"]))
        ladders = p.get("ladders", {})
        for r in p["rows"]:
            if not r["export"].get("ok"):
                continue
            for m in r["moves"]:
                if m.startswith("（"):
                    continue
                ladder = ladders.get(m) if r.get("levels") else None
                if ladder is None:
                    out.add(m)
                    continue
                for lv in ladder:
                    if lv["export"].get("ok") and (lv.get("usable") or lv.get("later")):
                        out.add(lv["exercise"])
    return out


# ---------- 读 SVG ----------

def _panels(root):
    return [g for g in root if _tag(g) == "g" and any(_tag(c) == "g" and c.attrib.get("class") == "badge" for c in g)]


def _translate(el, where):
    t = el.attrib.get("transform")
    if not t:
        return 0.0, 0.0
    m = re.fullmatch(r"translate\((-?[\d.]+),\s*(-?[\d.]+)\)", t)
    if not m:
        raise MotionError(f"{where}：不支持的变换 {t}")
    return float(m.group(1)), float(m.group(2))


def _walk(el, inherited, dx, dy, opacity, out, where):
    tag = _tag(el)
    if tag == "text" or tag == "animate":
        return
    attrs = {**inherited, **{k: v for k, v in el.attrib.items() if k in STYLE}}
    own = float(el.attrib.get("opacity", 1))
    if tag == "g":
        if el.attrib.get("class") == "badge":
            return
        if any(_tag(c) == "animate" for c in el):
            raise MotionError(f"{where}：整组动画不支持")
        ox, oy = _translate(el, where)
        for c in el:
            _walk(c, attrs, dx + ox, dy + oy, opacity * own, out, where)
        return
    if tag not in GEOMETRY:
        raise MotionError(f"{where}：不支持的元素 <{tag}>")
    anim = {}
    for a in el:
        if _tag(a) != "animate":
            raise MotionError(f"{where}：<{tag}> 里有不支持的子元素 <{_tag(a)}>")
        name = a.attrib["attributeName"]
        if name == "opacity":
            if tag == "rect":        # 呼吸标签的底色
                return
            raise MotionError(f"{where}：<{tag}> 的透明度动画不支持")
        if name not in ANIMATED[tag]:
            raise MotionError(f"{where}：<{tag}> 的 {name} 动画不支持")
        if "calcMode" in a.attrib or "keyTimes" in a.attrib:
            raise MotionError(f"{where}：<{tag}> 的 {name} 动画不是逐帧线性的")
        anim[name] = a.attrib["values"].split(";")
    extra = set(el.attrib) - STYLE - GEOMETRY[tag] - {"opacity"}
    if extra:
        raise MotionError(f"{where}：<{tag}> 有不支持的属性 {'、'.join(sorted(extra))}")
    if tag == "polygon" and anim and any(len(_nums(v)) != len(_nums(el.attrib["points"])) for v in anim["points"]):
        raise MotionError(f"{where}：<polygon> 各帧点数不一致")
    out.append({"tag": tag, "attrs": attrs, "a": dict(el.attrib), "dx": dx, "dy": dy, "anim": anim, "opacity": opacity * own})


def _vec(item, k):
    """第 k 帧这个元素的数值（已加平移）。"""
    t, a, an, dx, dy = item["tag"], item["a"], item["anim"], item["dx"], item["dy"]
    k = k if an else 0
    g = lambda n: float(an[n][k]) if n in an else float(a.get(n, 0))
    if t in ("polyline", "polygon"):
        p = _nums(an["points"][k] if "points" in an else a["points"])
        return [v + (dx if i % 2 == 0 else dy) for i, v in enumerate(p)]
    if t == "line":
        return [g("x1") + dx, g("y1") + dy, g("x2") + dx, g("y2") + dy]
    if t == "circle":
        return [g("cx") + dx, g("cy") + dy, g("r")]
    if t == "ellipse":
        return [g("cx") + dx, g("cy") + dy, g("rx"), float(a.get("ry", a.get("rx", 0)))]
    return [float(a["x"]) + dx, float(a["y"]) + dy, float(a["width"]), float(a["height"]), float(a.get("rx", 0))]


def _breath(panel, n):
    """每帧的呼吸标签（来自文字的离散透明度）；没有就是 None。"""
    names = {}
    for t in panel.iter(SVG + "text"):
        an = [a for a in t if _tag(a) == "animate" and a.attrib["attributeName"] == "opacity"]
        m = re.search(r"(吸气|呼气|自然呼吸|把气呼完)", t.text or "") if an else None
        if not m:
            continue
        vals = an[0].attrib["values"].split(";")
        times = [float(x) for x in an[0].attrib["keyTimes"].split(";")] if "keyTimes" in an[0].attrib else [i / (len(vals) - 1) for i in range(len(vals))]
        names[m.group(1)] = (times, vals)
    if not names:
        return None
    out = []
    for k in range(n):
        at = (k + 0.5) / n          # 取帧中间：keyTimes 是四舍五入的，取帧起点会落到上一帧
        hit = None
        for name, (times, vals) in names.items():
            i = max(j for j, x in enumerate(times) if x <= at)
            if vals[i] == "1":
                hit = name
        out.append(hit)
    return out


def source_of(clip_id, rules):
    """片段号 → (图号, 第几个动图面板, 是否只取侧面)。"""
    if "#" in clip_id:
        fig, n = clip_id.split("#", 1)
        if not n.isdigit():
            raise MotionError(f"{clip_id}：分级片段的写法不对")
        return fig, int(n), True
    return clip_id, rules["beats"].get(clip_id, {}).get("panel", 1), False


def _side_group(panel):
    hits = [c for c in panel if _tag(c) == "g" and c.attrib.get("class") == SIDE_CLASS]
    if len(hits) > 1:
        raise MotionError("一个分级面板里只能有一个侧面组")
    return hits[0] if hits else None


def _xs(item, k):
    """第 k 帧这个元素占的横坐标。"""
    v = _vec(item, k)
    t = item["tag"]
    if t in ("polyline", "polygon", "line"):
        return v[0::2]
    if t in ("circle", "ellipse"):
        return [v[0] - v[2], v[0] + v[2]]
    return [v[0], v[0] + v[2]]


def ladder_cfg(clip_id, rules, read_svg):
    """分级片段的地面高度和放大倍数：新画法从侧面组读，俯卧撑阶梯用写死的；不是分级片段返回 None。"""
    if "#" not in clip_id:
        return None
    fig, n, _ = source_of(clip_id, rules)
    panel = _panels(ET.fromstring(read_svg(fig)))[n - 1]
    group = _side_group(panel)
    if group is None:
        return LADDER.get(fig)
    try:
        return {"ground": float(group.attrib["data-ground"]), "scale": float(group.attrib["data-scale"])}
    except (KeyError, ValueError) as e:
        raise MotionError(f"{clip_id}：侧面组要写 data-ground、data-scale") from e


def read_panel(clip_id, rules, read_svg):
    """取出片段要用的元素：(元素列表, 总帧数, 秒数, 面板)。"""
    fig, n, side = source_of(clip_id, rules)
    try:
        root = ET.fromstring(read_svg(fig))
    except (OSError, ET.ParseError) as e:
        raise MotionError(f"{clip_id}：读不了示意图 {fig}（{e}）") from e
    panels = _panels(root)
    if n < 1 or n > len(panels):
        raise MotionError(f"{clip_id}：{fig} 没有第 {n} 个动图面板")
    panel = panels[n - 1]
    items = []
    group = _side_group(panel) if side else None
    if group is not None:
        # 分级小图：只取侧面组；组外动起来的东西（漏放的哑铃、背包）必须整个在右半
        _walk(group, {}, 0, 0, 1, items, clip_id)
        others = []
        for c in panel:
            if c is not group:
                _walk(c, {}, 0, 0, 1, others, clip_id)
        for it in others:
            if not it["anim"]:
                continue
            m = max(len(v) for v in it["anim"].values())
            xs = [v for k in range(m) for v in _xs(it, k)]
            if min(xs) < HALF - 0.5:
                raise MotionError(f"{clip_id}：有动起来的 <{it['tag']}> 在侧面组外、又伸到了左半（跟着人动的道具要放进 <g class=\"side\">）")
    elif side:
        if fig not in LADDER:
            raise MotionError(f"{clip_id}：分级片段要用 figures/levels.py 画（侧面包在 <g class=\"side\">）")
        # 俯卧撑阶梯（老画法）：地面线、器材、人都排在第一个呼吸标签之前，后面是俯视
        kids = []
        for c in panel:
            if any(_tag(a) == "animate" and a.attrib["attributeName"] == "opacity" for a in c):
                break
            if _tag(c) in ("line", "g"):
                kids.append(c)
        if len(kids) < 2 or _tag(kids[0]) != "line":
            raise MotionError(f"{clip_id}：分级面板的结构不对")
        for c in kids:
            _walk(c, {}, 0, 0, 1, items, clip_id)
    else:
        for c in panel:
            _walk(c, {}, 0, 0, 1, items, clip_id)
    lens = {len(v) for it in items for v in it["anim"].values()}
    if len(lens) != 1:
        raise MotionError(f"{clip_id}：动画帧数不一致或没有动画（{sorted(lens)}）")
    durs = {a.attrib["dur"] for a in panel.iter(SVG + "animate") if a.attrib["attributeName"] != "opacity"}
    if len(durs) != 1:
        raise MotionError(f"{clip_id}：动画时长不一致（{sorted(durs)}）")
    return items, lens.pop() - 1, float(durs.pop().rstrip("s")), panel


# ---------- 节拍 ----------

def _poses(items, n):
    moving = [it for it in items if it["anim"]]
    return [[v for it in moving for v in _vec(it, k)] for k in range(n + 1)]


def _same(a, b, tol=SAME):
    return all(abs(x - y) <= tol for x, y in zip(a, b))


def _static_run(poses, n, start, length):
    return all(_same(poses[(start + i) % n], poses[(start + i + 1) % n]) for i in range(length))


def auto_phases(items, n, panel):
    """按呼吸标签切段：呼气段里动的部分是发力，吸气段里动的部分是下放，其余是停顿。对不上返回 None。"""
    breath = _breath(panel, n)
    if not breath or len(set(breath)) < 2:
        return None
    poses = _poses(items, n)
    # 第 i 帧的标签说的是"走到这一帧"的那一步
    moved = [not _same(poses[i - 1 if i else n - 1], poses[i]) for i in range(n)]
    s0 = next(i for i in range(n) if breath[i] != breath[i - 1])
    runs = []
    for k in range(n):
        i = (s0 + k) % n
        if runs and runs[-1][0] == breath[i]:
            runs[-1][2] += 1
        else:
            runs.append([breath[i], i, 1])
    seq = []

    def add(kind, st, ln):
        if ln <= 0:
            return
        if seq and seq[-1][0] == kind:
            seq[-1][2] += ln
        else:
            seq.append([kind, st % n, ln])

    for label, st, ln in runs:
        idx = [k for k in range(ln) if moved[(st + k) % n]]
        kind = "up" if label in ("呼气", "把气呼完") else "down" if label == "吸气" else None
        if not idx:
            add("hold", st, ln)
        elif kind is None:
            return None
        else:
            a, b = idx[0], idx[-1] + 1
            add("hold", st, a)
            add(kind, st + a, b - a)
            add("hold", st + b, ln - b)
    if len(seq) > 1 and seq[0][0] == seq[-1][0]:
        seq[-1][2] += seq[0][2]
        seq = seq[1:]
    if sorted(x[0] for x in seq if x[0] != "hold") != ["down", "up"]:
        return None
    out = {}
    for i, (kind, st, ln) in enumerate(seq):
        if kind == "hold":
            prev = next(seq[(i - d) % len(seq)][0] for d in range(1, len(seq)) if seq[(i - d) % len(seq)][0] != "hold")
            kind = "top" if prev == "up" else "bottom"
        out[kind] = [(st - 1) % n, ln]       # 换成"从哪一帧出发、走几帧"
    return out


def beat_phases(beat, items, n):
    """规则表写明帧区间的动作：停顿只算前后都不动的那一段。"""
    poses = _poses(items, n)
    a, b = beat["up"]
    c, d = beat["down"]
    out = {"up": [a, b - a], "down": [c, d - c]}
    top, bottom = (c - b) % n, (a - d) % n
    if top and _static_run(poses, n, b, top):
        out["top"] = [b % n, top]
    if bottom and _static_run(poses, n, d, bottom):
        out["bottom"] = [d % n, bottom]
    return out


def hold_frame(items, n):
    """最长的静止段中间那一帧；太短返回 None。"""
    poses = _poses(items, n)
    still = [_same(poses[i], poses[(i + 1) % n]) for i in range(n)]
    if all(still):
        return None
    start = next(i for i in range(n) if not still[i - 1] and still[i]) if any(still) else 0
    best = (0, 0)
    i = 0
    while i < n:
        k = (start + i) % n
        if still[k]:
            j = i
            while j < n and still[(start + j) % n]:
                j += 1
            if j - i > best[0]:
                best = (j - i, k)
            i = j
        else:
            i += 1
    return (best[1] + best[0] // 2) % n if best[0] >= MIN_HOLD else None


# ---------- 生成 Lottie ----------

def _rgb(c):
    c = c.lstrip("#")
    if len(c) == 3:
        c = "".join(x * 2 for x in c)
    if not re.fullmatch(r"[0-9a-fA-F]{6}", c):
        raise MotionError(f"颜色写法不支持：{c}")
    return [round(int(c[i:i + 2], 16) / 255, 4) for i in (0, 2, 4)] + [1]


def _simplify(seq):
    keep, i, n = [0], 0, len(seq) - 1
    while i < n:
        j = i + 1
        for c in range(i + 2, n + 1):
            ok = True
            for m in range(i + 1, c):
                u = (m - i) / (c - i)
                if any(abs(a + (b - a) * u - v) > EPS for a, b, v in zip(seq[i], seq[c], seq[m])):
                    ok = False
                    break
            if not ok:
                break
            j = c
        keep.append(j)
        i = j
    return keep


def _r1(v):
    return round(v, 1)


def _bezier(p, closed):
    pts = [[_r1(p[i]), _r1(p[i + 1])] for i in range(0, len(p), 2)]
    zero = [[0, 0] for _ in pts]
    return {"c": closed, "v": pts, "i": zero, "o": zero}


def _keys(keys, make):
    out = []
    for n, (t, v) in enumerate(keys):
        k = {"t": t, "s": make(v)}
        if n < len(keys) - 1:
            k["i"] = {"x": [1], "y": [1]}
            k["o"] = {"x": [0], "y": [0]}
        out.append(k)
    return out


def _prop(keys, make):
    return {"a": 0, "k": make(keys[0][1])} if len(keys) == 1 else {"a": 1, "k": _keys(keys, make)}


TRANSFORM = {"ty": "tr", "p": {"a": 0, "k": [0, 0]}, "a": {"a": 0, "k": [0, 0]}, "s": {"a": 0, "k": [100, 100]},
             "r": {"a": 0, "k": 0}, "o": {"a": 0, "k": 100}, "sk": {"a": 0, "k": 0}, "sa": {"a": 0, "k": 0}}


def _shape(item, n):
    seq = [_vec(item, k) for k in range(n + 1)] if item["anim"] else [_vec(item, 0)]
    keys = [(i, seq[i]) for i in (_simplify(seq) if len(seq) > 1 else [0])]
    t, at = item["tag"], item["attrs"]
    if t in ("polyline", "polygon", "line"):
        closed = t == "polygon"
        ks = {"a": 0, "k": _bezier(keys[0][1], closed)} if len(keys) == 1 else {"a": 1, "k": _keys(keys, lambda v: [_bezier(v, closed)])}
        g = [{"ty": "sh", "ks": ks}]
    elif t in ("circle", "ellipse"):
        size = (lambda v: [_r1(v[2] * 2), _r1(v[2] * 2)]) if t == "circle" else (lambda v: [_r1(v[2] * 2), _r1(v[3] * 2)])
        g = [{"ty": "el", "p": _prop(keys, lambda v: [_r1(v[0]), _r1(v[1])]), "s": _prop(keys, size)}]
    else:
        v = keys[0][1]
        g = [{"ty": "rc", "p": {"a": 0, "k": [_r1(v[0] + v[2] / 2), _r1(v[1] + v[3] / 2)]},
              "s": {"a": 0, "k": [_r1(v[2]), _r1(v[3])]}, "r": {"a": 0, "k": v[4]}}]
    alpha = round(item["opacity"] * 100, 2)
    fill, stroke = at.get("fill"), at.get("stroke")
    if stroke and stroke != "none":
        st = {"ty": "st", "c": {"a": 0, "k": _rgb(stroke)}, "o": {"a": 0, "k": alpha}, "w": {"a": 0, "k": float(at.get("stroke-width", 1))},
              "lc": 2 if at.get("stroke-linecap") == "round" else 1, "lj": 2 if at.get("stroke-linejoin") == "round" else 1, "ml": 4}
        if at.get("stroke-dasharray"):
            d = _nums(at["stroke-dasharray"])
            st["d"] = [{"n": "d", "nm": "d", "v": {"a": 0, "k": d[0]}}, {"n": "g", "nm": "g", "v": {"a": 0, "k": d[1] if len(d) > 1 else d[0]}}]
        g.append(st)
    if fill is None and t != "line":
        fill = "#000000"
    if fill and fill != "none":
        g.append({"ty": "fl", "c": {"a": 0, "k": _rgb(fill)}, "o": {"a": 0, "k": alpha}, "r": 1})
    g.append(TRANSFORM)
    return {"ty": "gr", "it": g}


def _layer(index, name, shapes, n, pos=(0, 0), scale=100):
    return {"ddd": 0, "ind": index, "ty": 4, "nm": name, "sr": 1,
            "ks": {"o": {"a": 0, "k": 100}, "r": {"a": 0, "k": 0}, "p": {"a": 0, "k": [pos[0], pos[1], 0]},
                   "a": {"a": 0, "k": [0, 0, 0]}, "s": {"a": 0, "k": [scale, scale, 100]}},
            "ao": 0, "shapes": shapes, "ip": 0, "op": n + 1, "st": 0, "bm": 0}


def lottie(clip_id, items, n, dur, cfg=None):
    fig = clip_id.split("#")[0]
    shapes = [_shape(it, n) for it in reversed(items)]         # Lottie 里排在前面的在上层
    cfg = cfg or (LADDER.get(fig) if "#" in clip_id else None)
    if cfg:
        s = cfg["scale"]
        back = _shape({"tag": "rect", "attrs": {"fill": "#f9fafb", "stroke": "#e5e7eb"}, "dx": 0, "dy": 0, "anim": {}, "opacity": 1,
                       "a": {"x": "4", "y": "4", "width": "412", "height": "262", "rx": "10"}}, n)
        layers = [_layer(1, "figure", shapes, n, ((W - 210 * s) / 2, 250 - cfg["ground"] * s), round(s * 100)), _layer(2, "panel", [back], n)]
    else:
        layers = [_layer(1, "figure", shapes, n)]
    # 末帧 n 和第 0 帧相同，留着它，循环和跨循环点的定帧才能走到头
    return {"v": "5.7.0", "fr": round(n / dur, 4), "ip": 0, "op": n + 1, "w": W, "h": H, "nm": clip_id, "ddd": 0, "assets": [], "layers": layers}


# ---------- 生成片段 ----------

def make_clip(clip_id, mode, exercises, rules, read_svg):
    items, n, dur, panel = read_panel(clip_id, rules, read_svg)
    clip = {"exercises": sorted(exercises), "frames": n, "dur": dur, "w": W, "h": H}
    if mode == "reps":
        beat = rules["beats"].get(clip_id)
        phases = beat_phases(beat, items, n) if beat else auto_phases(items, n, panel)
        if not phases:
            raise MotionError(f"{clip_id}：按次动作对不上节拍：图上要有成对的呼吸标签，或者在动作示意.md 的节拍段登记")
        clip["phases"] = phases
    elif clip_id in rules["loops"]:
        clip["loop"] = True
    else:
        hold = hold_frame(items, n)
        if hold is None:
            raise MotionError(f"{clip_id}：计时动作找不到撑住的那一段：连续动作在动作示意.md 的计时动作登记 循环")
        clip["hold"] = hold
    clip["lottie"] = lottie(clip_id, items, n, dur, ladder_cfg(clip_id, rules, read_svg))
    return clip


def wanted_clips(plans, rules, index):
    """{片段号: (计次方式, 用它的动作)}。"""
    by_id = {e["id"]: e for e in index}
    out = {}
    for ex in needed(plans) - set(rules["skip"]):
        e = by_id.get(ex)
        if not e:
            raise MotionError(f"{ex}：不在动作索引里")
        out.setdefault(e["figure"], (e["mode"], set()))[1].add(ex)
    ladder_of = {(p["code"], name): ls for p in plans["products"].values() for name, ls in p.get("ladders", {}).items()}
    # 共用图的级：分级片段，或者复用别的动作的片段（同一个做法）——都要把这一级的动作记进片段
    for r in rules["levels"]:
        lv = next((x for x in ladder_of.get((r["family"], r["ladder"]), []) if x["level"] == r["level"]), None)
        if lv and lv["exercise"] in by_id:
            out.setdefault(r["clip"], (by_id[lv["exercise"]]["mode"], set()))[1].add(lv["exercise"])
    return out


def _dist_svg(fig):
    return (DIST / "img" / f"{fig}.svg").read_text(encoding="utf-8")


def build_clips(plans, rules, index, read_svg=_dist_svg):
    clips = {}
    for cid, (mode, exercises) in sorted(wanted_clips(plans, rules, index).items()):
        try:
            clips[cid] = make_clip(cid, mode, exercises, rules, read_svg)
        except MotionError as e:
            raise BuildError(f"动作示意：{e}") from e
    return clips


def text(clips, version):
    """一段动图一行，改动时 diff 看得清。"""
    rows = [f"{json.dumps(k, ensure_ascii=False)}:{json.dumps(v, ensure_ascii=False, separators=(',', ':'))}" for k, v in sorted(clips.items())]
    return (f'{{"format":"{FORMAT}","version":{json.dumps(version, ensure_ascii=False)},"clips":{{\n' + ",\n".join(rows) + "\n}}\n")


# ---------- 核对 ----------

def _lerp_key(keys, frame, values):
    if frame <= keys[0]["t"]:
        return values(keys[0])
    for a, b in zip(keys, keys[1:]):
        if a["t"] <= frame <= b["t"]:
            u = (frame - a["t"]) / (b["t"] - a["t"])
            return [x + (y - x) * u for x, y in zip(values(a), values(b))]
    return values(keys[-1])


def _prop_at(prop, frame):
    return _lerp_key(prop["k"], frame, lambda k: k["s"]) if prop["a"] else prop["k"]


def _shape_at(group, frame):
    g = group["it"][0]
    if g["ty"] == "sh":
        flat = lambda bez: [c for p in bez["v"] for c in p]
        ks = g["ks"]
        return _lerp_key(ks["k"], frame, lambda k: flat(k["s"][0])) if ks["a"] else flat(ks["k"])
    if g["ty"] == "el":
        p, s = _prop_at(g["p"], frame), _prop_at(g["s"], frame)
        return [p[0], p[1], s[0] / 2, s[1] / 2]
    p, s = g["p"]["k"], g["s"]["k"]
    return [p[0] - s[0] / 2, p[1] - s[1] / 2, s[0], s[1], g["r"]["k"]]


def verify_clip(clip, items, n):
    """逐帧核对：Lottie 关键帧插值的坐标和 SVG 相差不超过 TOLERANCE。返回问题列表。"""
    shapes = list(reversed(clip["lottie"]["layers"][0]["shapes"]))
    if len(shapes) != len(items):
        return [f"元素数量和 SVG 不一致（{len(shapes)} / {len(items)}）"]
    worst = 0.0
    for item, shape in zip(items, shapes):
        for k in range(n + 1 if item["anim"] else 1):
            want = _vec(item, k)
            if item["tag"] == "circle":
                want = [want[0], want[1], want[2], want[2]]
            elif item["tag"] == "ellipse":
                want = want[:4]
            got = _shape_at(shape, k)
            if len(got) != len(want):
                return [f"<{item['tag']}> 坐标个数不一致"]
            worst = max(worst, max(abs(a - b) for a, b in zip(got, want)))
    return [f"和 SVG 最多差 {worst:.2f} 像素，超过 {TOLERANCE}"] if worst > TOLERANCE + 1e-9 else []


def _check_phases(cid, clip, items):
    n = clip["frames"]
    ph = clip.get("phases") or {}
    out = []
    if "up" not in ph or "down" not in ph:
        return [f"{cid}：发力、下放不成对"]
    for name, seg in ph.items():
        if name not in ("up", "down", "top", "bottom") or len(seg) != 2 or seg[1] <= 0 or seg[1] > n or not 0 <= seg[0] < n:
            out.append(f"{cid}：节拍段 {name} 写得不对：{seg}")
    if out:
        return out
    poses = _poses(items, n)
    at = lambda f: poses[f % n]
    end = lambda s: s[0] + s[1]
    if _same(at(ph["up"][0]), at(end(ph["up"])), 1.0):
        out.append(f"{cid}：发力段前后姿势一样，帧区间不对")
    if _same(at(ph["down"][0]), at(end(ph["down"])), 1.0):
        out.append(f"{cid}：下放段前后姿势一样，帧区间不对")
    if not _same(at(end(ph["up"])), at(ph["down"][0]), TOLERANCE):
        out.append(f"{cid}：发力的终点和下放的起点姿势不同，接不上")
    if not _same(at(end(ph["down"])), at(ph["up"][0]), TOLERANCE):
        out.append(f"{cid}：下放的终点和发力的起点姿势不同，接不上")
    for name in ("top", "bottom"):
        if name in ph and not _static_run(poses, n, ph[name][0], ph[name][1]):
            out.append(f"{cid}：停顿段 {name} 里人在动")
    return out


def check(plans, rules, clips, index, read_svg=_dist_svg, conditions=None):
    """返回问题列表（字符串）。"""
    out = []
    by_id = {e["id"]: e for e in index}
    need = needed(plans)
    products = list(plans["products"].values())
    families = {p["code"] for p in products}
    for ex in sorted(need - set(rules["skip"])):
        e = by_id.get(ex)
        if not e:
            out.append(f"{ex}：进跟练，但不在动作索引里")
            continue
        clip = clips.get(e["figure"])
        if not clip:
            out.append(f"{ex}：进跟练，但 motions.json 没有片段 {e['figure']}")
        elif ex not in clip["exercises"]:
            out.append(f"{ex}：片段 {e['figure']} 的 exercises 里没有它")
    for ex in rules["skip"]:
        if ex not in by_id:
            out.append(f"不生成：动作 {ex} 不在动作索引里")
    for cid, clip in sorted(clips.items()):
        try:
            items, n, _dur, _panel = read_panel(cid, rules, read_svg)
        except MotionError as e:
            out.append(str(e))
            continue
        if n != clip["frames"]:
            out.append(f"{cid}：帧数和 SVG 不一致")
            continue
        out += [f"{cid}：{m}" for m in verify_clip(clip, items, n)]
        mode = next((by_id[x]["mode"] for x in clip["exercises"] if x in by_id), None)
        if mode == "reps":
            out += _check_phases(cid, clip, items)
        elif "loop" not in clip and not isinstance(clip.get("hold"), int):
            out.append(f"{cid}：计时动作要有 hold 或 loop")
    for r in rules["levels"]:
        where = f"共用图 {r['family']} {r['ladder']} 第 {r['level']} 级"
        if r["family"] not in families:
            out.append(f"{where}：家族不存在")
            continue
        clip = clips.get(r["clip"])
        if not clip:
            out.append(f"{where}：片段 {r['clip']} 不存在")
        for p in products:
            if p["code"] != r["family"]:
                continue
            ladder = p.get("ladders", {}).get(r["ladder"])
            lv = next((x for x in ladder or [] if x["level"] == r["level"]), None)
            if not lv:
                out.append(f"{where}：这一级不存在")
            elif lv["name"] != r["name"]:
                out.append(f"{where}：级名是「{lv['name']}」，表里写的是「{r['name']}」")
            elif sum(1 for x in ladder if x["exercise"] == lv["exercise"]) < 2:
                out.append(f"{where}：这一级有自己的动作，不用登记")
            elif clip and lv["exercise"] not in clip["exercises"]:
                out.append(f"{where}：片段 {r['clip']} 不是给 {lv['exercise']} 用的")
    text_side = {k: v.get("text") for k, v in (conditions or {}).items()}
    for r in rules["variants"]:
        where = f"条件变体 {r['family']} {r['exercise']} {r['condition']}"
        if r["family"] not in families:
            out.append(f"{where}：家族不存在")
            continue
        if conditions is not None and r["condition"] not in text_side:
            out.append(f"{where}：条件不存在")
            continue
        if conditions is not None and text_side[r["condition"]] == r["value"]:
            out.append(f"{where}：这是正文那一边，不用登记")
        hit = False
        for p in products:
            if p["code"] != r["family"]:
                continue
            for row in p["rows"]:
                c = row.get("condition")
                if c and c["name"] == r["condition"] and c["value"] == r["value"] and row["export"].get("ok") and r["exercise"] in row["moves"]:
                    hit = True
        if not hit:
            out.append(f"{where}：训练单里没有这样的可导出行")
    for r in rules["hide"]:
        where = f"不显示 {r['family']} {r['exercise']}"
        rows = [row for p in products if p["code"] == r["family"] for row in p["rows"]]
        if not rows:
            out.append(f"{where}：家族不存在")
        elif not any(r["exercise"] in row["moves"] for row in rows):
            out.append(f"{where}：这个家族的训练单里没有这个动作")
    for ex, beat in rules["beats"].items():
        e = by_id.get(ex)
        if not e:
            out.append(f"节拍段：动作 {ex} 不在动作索引里")
        elif e["mode"] != "reps":
            out.append(f"节拍段：{ex} 不是按次动作")
    for ex in rules["loops"]:
        e = by_id.get(ex)
        if not e or e["mode"] == "reps":
            out.append(f"计时动作：{ex} 不是计时动作")
    return out
