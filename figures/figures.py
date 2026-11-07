"""火柴人动作示意图生成器（SVG）。
每个姿势用各肢段的绝对角度描述（度，0=向右，90=向上），按正运动学算出关节点。
侧视图：近侧肢体深色，远侧肢体浅色。
"""
import math


def _q(v):
    """格式化前规整到 6 位小数，让不同 Python 版本的三角函数末位差异不影响输出（见 figures3d.project）。"""
    return round(v, 6)

L = dict(torso=62, neck=9, head=12, uarm=31, farm=29, hand=6, thigh=45, shin=43, foot=15)
INK = "#1f2937"      # 近侧
FAR = "#9ca3af"      # 远侧
ACC = "#e11d48"      # 强调（箭头、错误）
OK = "#059669"       # 正确提示
PROP = "#6b7280"     # 道具
GROUND = "#d1d5db"


def P(p, ang, length):
    a = math.radians(ang)
    return (p[0] + length * math.cos(a), p[1] - length * math.sin(a))


class Pose:
    """angles: torso, head(相对躯干延长线的偏角), uarm, farm, thigh, shin, foot,
    以及远侧 uarm2, farm2, thigh2, shin2, foot2（缺省同近侧）。
    anchor: ('ankle', (x,y)) 近侧踝 / ('hip',(x,y)) / ('hand',(x,y)) 近侧手 / ('knee',(x,y))"""

    def __init__(self, anchor, **a):
        self.a = dict(torso=90, head=0, uarm=-90, farm=-90, thigh=-90, shin=-90, foot=0)
        self.a.update(a)
        for k in ["uarm", "farm", "thigh", "shin", "foot"]:
            self.a.setdefault(k + "2", self.a[k])
        self.anchor = anchor
        self.solve()

    def solve(self):
        a = self.a
        kind, pt = self.anchor
        if kind == "hip":
            hip = pt
        elif kind == "ankle":
            knee = P(pt, a["shin"] + 180, L["shin"])
            hip = P(knee, a["thigh"] + 180, L["thigh"])
        elif kind == "knee":
            hip = P(pt, a["thigh"] + 180, L["thigh"])
        elif kind == "toe":
            an = P(pt, a["foot"] + 180, L["foot"])
            knee = P(an, a["shin"] + 180, L["shin"])
            hip = P(knee, a["thigh"] + 180, L["thigh"])
        elif kind == "hand":
            elbow = P(pt, a["farm"] + 180, L["farm"])
            sh = P(elbow, a["uarm"] + 180, L["uarm"])
            hip = P(sh, a["torso"] + 180, L["torso"])
        self.hip = hip
        self.sh = P(hip, a["torso"], L["torso"])
        self.neck = P(self.sh, a["torso"] + a["head"], L["neck"])
        self.headc = P(self.neck, a["torso"] + a["head"], L["head"])
        self.j = {}
        for s in ["", "2"]:
            el = P(self.sh, a["uarm" + s], L["uarm"])
            wr = P(el, a["farm" + s], L["farm"])
            kn = P(hip, a["thigh" + s], L["thigh"])
            an = P(kn, a["shin" + s], L["shin"])
            toe = P(an, a["foot" + s], L["foot"])
            self.j[s] = dict(el=el, wr=wr, kn=kn, an=an, toe=toe)

    def svg(self, dx=0, dy=0, ghost=False, hide_far_arm=False, hide_far_leg=False):
        op = ' opacity="0.28"' if ghost else ""
        t = lambda p: f"{_q(p[0]+dx):.1f},{_q(p[1]+dy):.1f}"
        out = [f'<g{op} fill="none" stroke-linecap="round" stroke-linejoin="round">']

        def poly(pts, col, w):
            out.append(f'<polyline points="{" ".join(t(p) for p in pts)}" stroke="{col}" stroke-width="{w}"/>')
        f, n = self.j["2"], self.j[""]
        if not hide_far_leg:
            poly([self.hip, f["kn"], f["an"], f["toe"]], FAR, 7)
        if not hide_far_arm:
            poly([self.sh, f["el"], f["wr"]], FAR, 6)
        c = self.a.get("curve", 0)
        if c:
            (x1, y1), (x2, y2) = self.hip, self.sh
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            nx, ny = (y2 - y1), -(x2 - x1)
            d = math.hypot(nx, ny) or 1
            cx, cy = mx + nx / d * c, my + ny / d * c
            out.append(f'<path d="M{t(self.hip)} Q{_q(cx+dx):.1f},{_q(cy+dy):.1f} {t(self.sh)} L{t(self.neck)}" stroke="{INK}" stroke-width="8"/>')
        else:
            poly([self.hip, self.sh, self.neck], INK, 8)
        poly([self.hip, n["kn"], n["an"], n["toe"]], INK, 7)
        poly([self.sh, n["el"], n["wr"]], INK, 6)
        hc = self.headc
        out.append(f'<circle cx="{_q(hc[0]+dx):.1f}" cy="{_q(hc[1]+dy):.1f}" r="{L["head"]}" fill="#fff" stroke="{INK}" stroke-width="5"/>')
        out.append("</g>")
        return "\n".join(out)


# ---------- 画布与零件 ----------
def arrow(p1, p2, col=ACC, curve=0, w=3):
    (x1, y1), (x2, y2) = p1, p2
    mx, my = (x1 + x2) / 2, (y1 + y2) / 2
    nx, ny = -(y2 - y1), (x2 - x1)
    d = math.hypot(nx, ny) or 1
    cx, cy = mx + nx / d * curve, my + ny / d * curve
    # 箭头方向取曲线末端切线
    ang = math.atan2(y2 - cy, x2 - cx)
    h = 10
    a1 = (x2 - h * math.cos(ang - 0.45), y2 - h * math.sin(ang - 0.45))
    a2 = (x2 - h * math.cos(ang + 0.45), y2 - h * math.sin(ang + 0.45))
    return (f'<path d="M{_q(x1):.1f},{_q(y1):.1f} Q{_q(cx):.1f},{_q(cy):.1f} {_q(x2):.1f},{_q(y2):.1f}" fill="none" stroke="{col}" stroke-width="{w}" stroke-linecap="round"/>'
            f'<polygon points="{_q(x2):.1f},{_q(y2):.1f} {_q(a1[0]):.1f},{_q(a1[1]):.1f} {_q(a2[0]):.1f},{_q(a2[1]):.1f}" fill="{col}"/>')


def label(x, y, text, col=INK, size=13, anchor="start", weight="normal"):
    text = str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return f'<text x="{_q(x):.1f}" y="{_q(y):.1f}" font-size="{size}" fill="{col}" text-anchor="{anchor}" font-weight="{weight}">{text}</text>'


def callout(pt, tx, ty, text, col=OK):
    """从身体某点引线到文字。"""
    return (f'<line x1="{_q(pt[0]):.1f}" y1="{_q(pt[1]):.1f}" x2="{_q(tx):.1f}" y2="{_q(ty-4):.1f}" stroke="{col}" stroke-width="1.5" stroke-dasharray="3 3"/>'
            f'<circle cx="{_q(pt[0]):.1f}" cy="{_q(pt[1]):.1f}" r="3.5" fill="{col}"/>' + label(tx, ty, text, col, 12))


def ground(x1, x2, y):
    return f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="{GROUND}" stroke-width="3"/>'


def wall(x, y1, y2):
    return (f'<line x1="{x}" y1="{y1}" x2="{x}" y2="{y2}" stroke="{PROP}" stroke-width="4"/>'
            + "".join(f'<line x1="{x}" y1="{y}" x2="{x+8}" y2="{y-8}" stroke="{GROUND}" stroke-width="2"/>' for y in range(int(y1) + 10, int(y2), 14)))


def chair(x, y, facing=1, seat_h=46, back_h=48, depth=40):
    """x=座面前沿，y=地面；facing=1 椅子朝右（人坐时面向右）。"""
    s = facing
    front, back = x, x - s * depth
    sy = y - seat_h
    return (f'<g stroke="{PROP}" stroke-width="4" stroke-linecap="round" fill="none">'
            f'<line x1="{front}" y1="{sy}" x2="{back}" y2="{sy}"/>'
            f'<line x1="{front}" y1="{sy}" x2="{front}" y2="{y}"/>'
            f'<line x1="{back}" y1="{sy - back_h}" x2="{back}" y2="{y}"/></g>')


def dumbbell(p, ang=0):
    x, y = p
    a = math.radians(ang)
    dx, dy = 9 * math.cos(a), -9 * math.sin(a)
    return (f'<line x1="{_q(x-dx):.1f}" y1="{_q(y-dy):.1f}" x2="{_q(x+dx):.1f}" y2="{_q(y+dy):.1f}" stroke="{PROP}" stroke-width="3"/>'
            f'<circle cx="{_q(x-dx):.1f}" cy="{_q(y-dy):.1f}" r="5" fill="{PROP}"/><circle cx="{_q(x+dx):.1f}" cy="{_q(y+dy):.1f}" r="5" fill="{PROP}"/>')


def panel(title, body, w, h, x0=0):
    return (f'<g transform="translate({x0},0)">'
            f'<rect x="4" y="4" width="{w-8}" height="{h-8}" rx="10" fill="#f9fafb" stroke="#e5e7eb"/>'
            + label(16, 26, title, INK, 14, weight="bold") + body + "</g>")


def figure(panels, title, w=280, h=250, note=None):
    W = w * len(panels)
    H = h + (34 if note else 0) + 30
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
             f'font-family="Noto Sans CJK SC, PingFang SC, Microsoft YaHei, sans-serif">',
             f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
             label(10, 21, title, INK, 15, weight="bold")]
    parts.append('<g transform="translate(0,28)">')
    for i, (pt, body) in enumerate(panels):
        parts.append(panel(pt, body, w, h, i * w))
    parts.append("</g>")
    if note:
        parts.append(label(10, H - 12, note, "#4b5563", 12))
    parts.append("</svg>")
    return "\n".join(parts)


# ---------- v2：编号标记 + 面板下方要点 ----------
def marker(pt, n, col=OK):
    x, y = pt
    return (f'<circle cx="{_q(x):.1f}" cy="{_q(y):.1f}" r="9" fill="{col}"/>'
            f'<text x="{_q(x):.1f}" y="{_q(y+4.5):.1f}" font-size="12" fill="#fff" text-anchor="middle" font-weight="bold">{n}</text>')


def cross(x, y, s=12):
    return (f'<line x1="{x-s}" y1="{y-s}" x2="{x+s}" y2="{y+s}" stroke="{ACC}" stroke-width="4" stroke-linecap="round"/>'
            f'<line x1="{x-s}" y1="{y+s}" x2="{x+s}" y2="{y-s}" stroke="{ACC}" stroke-width="4" stroke-linecap="round"/>')


def check(x, y, s=12):
    return f'<polyline points="{x-s},{y} {x-s/3},{y+s*0.7} {x+s},{y-s*0.7}" fill="none" stroke="{OK}" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>'


def text_w(s, size=13):
    """估算文字宽度：中日韩字符按 1 个字号，其他按 0.58 个字号。"""
    return sum(size if ord(c) > 0x2E7F else size * 0.58 for c in s)


NO_HEAD = "。，、；：？！）」』》…—%"


def wrap(s, width, size=13):
    """按像素宽度折行，返回行列表。标点不放到行首（挤进上一行）。"""
    out, cur = [], ""
    for c in s:
        if text_w(cur + c, size) > width and cur:
            if c in NO_HEAD:
                cur += c
                continue
            out.append(cur)
            cur = c
        else:
            cur += c
    if cur:
        out.append(cur)
    return out


def card(title, panels, cues=None, note=None, w=280, h=240, cols=None):
    """panels: [(小标题, svg片段)]，每个面板坐标系 0..w × 0..h，面板标题占顶部约 30px。
    cols: 每行几个面板（缺省：≤3 个一行；4 个排 2×2；更多每行 3 个）。
    cues: [(编号, 文字)] 列在面板下方，绿色编号；编号写成 '!5' 显示红色 5（错误要点）。
    note: 底部灰色说明，自动折行。"""
    n = len(panels)
    if cols is None:
        cols = n if n <= 3 else (2 if n == 4 else 3)
    rows_p = (n + cols - 1) // cols
    W = w * cols
    per_row = 2 if W >= 520 else 1
    colw = W / per_row
    cue_lines = []
    yoff = 0
    if cues:
        for i in range(0, len(cues), per_row):
            row = cues[i:i + per_row]
            hmax = 1
            for k, (num, text) in enumerate(row):
                ls = wrap(text, colw - 40, 13)
                cue_lines.append((14 + k * colw, yoff, num, ls))
                hmax = max(hmax, len(ls))
            yoff += 8 + 18 * hmax
    note_lines = wrap(note, W - 24, 12) if note else []
    top = 30
    body_h = rows_p * h
    H = top + body_h + 14 + yoff + (17 * len(note_lines) + 8 if note_lines else 0) + 6
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
           f'font-family="Noto Sans CJK SC, PingFang SC, Microsoft YaHei, sans-serif">',
           f'<rect width="{W}" height="{H}" fill="#ffffff"/>', label(10, 22, title, INK, 16, weight="bold")]
    for i, (pt, body) in enumerate(panels):
        r, c = divmod(i, cols)
        out.append(f'<g transform="translate(0,{top + r * h})">')
        out.append(panel(pt, body, w, h, c * w))
        out.append('</g>')
    y0 = top + body_h + 24
    for x, yo, num, ls in cue_lines:
        s = str(num)
        red = s.startswith('!')
        s = s.lstrip('!')
        out.append(marker((x + 8, y0 + yo - 5), s, ACC if red else OK))
        for j, t in enumerate(ls):
            out.append(label(x + 24, y0 + yo + 18 * j, t, INK, 13))
    y = y0 + yoff + 2
    for t in note_lines:
        out.append(label(12, y, t, "#4b5563", 12))
        y += 17
    out.append('</svg>')
    return "\n".join(out)


def solve(make, key, target, lo, hi, it=40):
    """二分：调整参数 t 使 key(make(t)) == target（key 单调）。"""
    flo = key(make(lo)) - target
    for _ in range(it):
        mid = (lo + hi) / 2
        fm = key(make(mid)) - target
        if (fm > 0) == (flo > 0):
            lo, flo = mid, fm
        else:
            hi = mid
    return make((lo + hi) / 2)


# ---------- 正面视图 ----------
class Front:
    """正面火柴人。cx=身体中线 x，hip_y=髋部 y。
    uarmL/farmL/uarmR/farmR、thighL/shinL/thighR/shinR 为绝对角度（同上约定，0=向右，90=向上）。
    画面左侧是人的右手边（面对读者）。"""

    def __init__(self, cx, hip_y, lean=0, **a):
        self.a = dict(uarmL=-100, farmL=-95, uarmR=-80, farmR=-85, thighL=-95, shinL=-92, thighR=-85, shinR=-88)
        self.a.update(a)
        self.cx, self.hy = cx, hip_y
        self.hipL, self.hipR = (cx - 11, hip_y), (cx + 11, hip_y)
        top = P((cx, hip_y), 90 + lean, L["torso"])
        self.neck = top
        self.shL, self.shR = (top[0] - 20, top[1] + 4), (top[0] + 20, top[1] + 4)
        self.headc = P(top, 90 + lean, L["neck"] + L["head"])
        g = self.a
        self.elL = P(self.shL, g["uarmL"], L["uarm"]); self.wrL = P(self.elL, g["farmL"], L["farm"])
        self.elR = P(self.shR, g["uarmR"], L["uarm"]); self.wrR = P(self.elR, g["farmR"], L["farm"])
        self.knL = P(self.hipL, g["thighL"], L["thigh"]); self.anL = P(self.knL, g["shinL"], L["shin"])
        self.knR = P(self.hipR, g["thighR"], L["thigh"]); self.anR = P(self.knR, g["shinR"], L["shin"])

    def svg(self, ghost=False):
        op = ' opacity="0.28"' if ghost else ""
        t = lambda p: f"{_q(p[0]):.1f},{_q(p[1]):.1f}"
        o = [f'<g{op} fill="none" stroke="{INK}" stroke-linecap="round" stroke-linejoin="round">']
        o.append(f'<polyline points="{t(self.shL)} {t(self.shR)}" stroke-width="7"/>')
        o.append(f'<polyline points="{t(self.hipL)} {t(self.hipR)}" stroke-width="7"/>')
        o.append(f'<polyline points="{t((self.cx, self.hy))} {t(self.neck)}" stroke-width="8"/>')
        for a, b, c in [(self.shL, self.elL, self.wrL), (self.shR, self.elR, self.wrR)]:
            o.append(f'<polyline points="{t(a)} {t(b)} {t(c)}" stroke-width="6"/>')
        for a, b, c in [(self.hipL, self.knL, self.anL), (self.hipR, self.knR, self.anR)]:
            o.append(f'<polyline points="{t(a)} {t(b)} {t(c)}" stroke-width="7"/>')
        o.append(f'<circle cx="{_q(self.headc[0]):.1f}" cy="{_q(self.headc[1]):.1f}" r="{L["head"]}" fill="#fff" stroke-width="5"/>')
        o.append('</g>')
        return "\n".join(o)


# ---------- 道具 ----------
def _g(inner, w=4, col=PROP, fill="none"):
    return f'<g stroke="{col}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round" fill="{fill}">{inner}</g>'


def line(x1, y1, x2, y2):
    return f'<line x1="{_q(x1):.1f}" y1="{_q(y1):.1f}" x2="{_q(x2):.1f}" y2="{_q(y2):.1f}"/>'


def bench(x1, x2, y, h=40, incline=0):
    """平凳：x1..x2 为凳面，y 为地面；incline>0 时右端抬高为斜凳靠背（角度）。"""
    top = y - h
    s = line(x1, top, x2, top) + line(x1 + 8, top, x1 + 8, y) + line(x2 - 8, top, x2 - 8, y)
    if incline:
        bx = x2
        tip = P((bx, top), 180 - incline, 70)
        s += line(bx, top, tip[0], tip[1])
    return _g(s, 5)


def table(x1, x2, y, h=74):
    top = y - h
    return _g(f'<rect x="{x1}" y="{top-6}" width="{x2-x1}" height="8" fill="{PROP}"/>' + line(x1 + 6, top, x1 + 6, y) + line(x2 - 6, top, x2 - 6, y), 4)


def doorframe(x, y, h=180):
    return _g(line(x, y, x, y - h) + line(x - 10, y - h, x + 30, y - h), 6)


def step(x1, x2, y, h=16):
    return _g(f'<rect x="{x1}" y="{y-h}" width="{x2-x1}" height="{h}" fill="#e5e7eb"/>', 3)


def mat(x1, x2, y):
    return f'<rect x="{x1}" y="{y-4}" width="{x2-x1}" height="5" rx="2" fill="#c7d2fe"/>'


def counter(x1, x2, y, h=90):
    return _g(f'<rect x="{x1}" y="{y-h}" width="{x2-x1}" height="{h}" fill="#f3f4f6"/>', 3)


def bar(x1, y1, x2, y2, w=5):
    """杠铃杆、单杠、手柄等直杆。"""
    return _g(line(x1, y1, x2, y2), w, INK)


def plate(x, y, r=14):
    return f'<circle cx="{_q(x):.1f}" cy="{_q(y):.1f}" r="{r}" fill="{PROP}"/>'


def cable(x_top, y_top, x_end, y_end):
    """绳索：从滑轮拉到手。"""
    return (f'<circle cx="{x_top}" cy="{y_top}" r="6" fill="none" stroke="{PROP}" stroke-width="3"/>'
            f'<line x1="{x_top}" y1="{y_top}" x2="{_q(x_end):.1f}" y2="{_q(y_end):.1f}" stroke="{PROP}" stroke-width="2" stroke-dasharray="5 3"/>')


def stack(x, y, h=170, w=26):
    """器械配重塔（侧视示意）。"""
    return _g(f'<rect x="{x}" y="{y-h}" width="{w}" height="{h}" fill="#f3f4f6"/>'
              + "".join(line(x + 4, y - 12 - 9 * i, x + w - 4, y - 12 - 9 * i) for i in range(6)), 3)


def towel(p1, p2):
    return f'<line x1="{_q(p1[0]):.1f}" y1="{_q(p1[1]):.1f}" x2="{_q(p2[0]):.1f}" y2="{_q(p2[1]):.1f}" stroke="#f59e0b" stroke-width="5" stroke-linecap="round"/>'


def backpack(x, y):
    return f'<rect x="{x-11}" y="{y-14}" width="22" height="28" rx="6" fill="#93c5fd" stroke="{PROP}" stroke-width="2"/>'


def bike(x, y):
    """动感单车（侧视简图），x 为车中心，y 为地面。"""
    s = line(x - 50, y, x + 50, y) + line(x - 10, y, x - 25, y - 85) + line(x - 35, y - 88, x - 12, y - 88)
    s += line(x - 10, y, x + 30, y - 90) + line(x + 22, y - 95, x + 44, y - 95)
    s += f'<circle cx="{x+30}" cy="{y-35}" r="24"/>'
    return _g(s, 4)
