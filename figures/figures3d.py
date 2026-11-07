"""3D 火柴人（v1.8）：一套关节数据，投影出侧面 / 正面 / 背面 / 斜前方 / 俯视，并生成循环动图（SVG SMIL）。
只用 Python 标准库（兼容 Python 3.9）。

坐标：x 向前（人面朝的方向），y 向上，z 指向人的右手边；地面 y = 0；单位约等于像素（身高约 183）。
肢段方向用两个角度：
  θ（矢状面角，度）：0 = 向前，90 = 向上，-90 = 向下，180 = 向后（与 v1.7 侧视图一致）。
     注意动画是按数值插值的：从 -90 转到"向后上方"要写 -205，不要写 155，否则手臂会从前面绕过去。
  φ（外展角，度）：0 = 在矢状面内，正值 = 向身体外侧张开（左右各自向外），负值 = 向中线收。
姿势参数（右侧为默认，左侧同名加 _l 覆盖，缺省与右侧相同）：
  torso 躯干矢状角（90 直立，0 向前平，180 向后平），lean 躯干侧倾（正 = 向右倒），
  twist 上身转体（正 = 右肩往后转），head 头相对躯干的俯仰（负 = 低头），
  uarm/uarm_ab 上臂，farm/farm_ab 前臂，thigh/thigh_ab 大腿，shin/shin_ab 小腿，foot 脚的矢状角，foot_out 脚尖外八
  整体旋转（绕骨盆，按 pitch → roll → yaw 的顺序）：
  pitch 整个人向前倾倒（正 = 头往前倒），roll 整个人向右侧翻（正 = 右侧朝下），yaw 原地转向（正 = 向左转）。
  例：仰卧 = torso 180、腿向前 thigh 0；俯卧 = torso 0、腿 thigh 180；侧卧（右侧着地）= 站直再 pitch -90, roll 90。
锚点 anchor = (关节名, (x, y, z))：整个人平移到让这个关节落在该点。关节名：
  pelvis chest neck head face hip_r knee_r ankle_r toe_r sh_r el_r wr_r（左侧 _l）
"""
import math

from figures import INK, FAR, ACC, OK, PROP, GROUND, label, marker, cross, check, arrow, wrap, text_w  # noqa: F401

SEG = dict(torso=62, neck=9, head=12, uarm=31, farm=29, thigh=45, shin=43, foot=15)
HIP_W, SH_W = 10, 19          # 半髋宽、半肩宽

BASE = dict(torso=90, lean=0, twist=0, head=0, pitch=0, roll=0, yaw=0,
            uarm=-90, uarm_ab=6, farm=-90, farm_ab=6,
            thigh=-90, thigh_ab=3, shin=-90, shin_ab=3, foot=0, foot_out=10)
SIDED = ["uarm", "uarm_ab", "farm", "farm_ab", "thigh", "thigh_ab", "shin", "shin_ab", "foot", "foot_out"]
PROP_LIGHT = "#cbd5e1"


# ---------- 向量小工具 ----------
def _dir(theta, phi, side):
    t, p = math.radians(theta), math.radians(phi)
    return (math.cos(p) * math.cos(t), math.cos(p) * math.sin(t), side * math.sin(p))


def _add(a, b, k=1.0):
    return (a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _len(v):
    return math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)


def _norm(v):
    d = _len(v) or 1.0
    return (v[0] / d, v[1] / d, v[2] / d)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _rot(v, axis, ang):
    """罗德里格斯旋转：v 绕单位向量 axis 转 ang 度（右手定则）。"""
    a = math.radians(ang)
    c, s = math.cos(a), math.sin(a)
    ax = axis
    d = _dot(v, ax)
    cr = _cross(ax, v)
    return tuple(v[i] * c + cr[i] * s + ax[i] * d * (1 - c) for i in range(3))


def full(params):
    p = dict(BASE)
    p.update(params)
    for k in SIDED:
        p.setdefault(k + "_l", p[k])
    return p


# ---------- 正运动学 ----------
def body(params, anchor=("ankle_r", (0, 4, 19))):
    """返回关节字典 {名: (x,y,z)}。"""
    p = full(params)
    J = {"pelvis": (0.0, 0.0, 0.0)}
    tdir = _dir(p["torso"], 0, 1)
    fdir = _dir(p["torso"] - 90, 0, 1)            # 胸口朝向
    if p["lean"]:
        tdir = _rot(tdir, (1, 0, 0), p["lean"])
        fdir = _rot(fdir, (1, 0, 0), p["lean"])
    J["chest"] = _add(J["pelvis"], tdir, SEG["torso"])
    hdir = _dir(p["torso"] + p["head"], 0, 1)
    hface = _dir(p["torso"] + p["head"] - 90, 0, 1)
    if p["lean"]:
        hdir = _rot(hdir, (1, 0, 0), p["lean"])
        hface = _rot(hface, (1, 0, 0), p["lean"])
    J["neck"] = _add(J["chest"], hdir, SEG["neck"])
    J["head"] = _add(J["neck"], hdir, SEG["head"])
    J["face"] = _add(J["head"], hface, SEG["head"] * 0.62)
    shv = (0, 0, SH_W)
    if p["lean"]:
        shv = _rot(shv, (1, 0, 0), p["lean"])
    if p["twist"]:
        shv = _rot(shv, tdir, -p["twist"])
    for side, sg, suf in [("_r", 1, ""), ("_l", -1, "_l")]:
        g = lambda k: p[k + suf]  # noqa: E731
        hip = (0.0, 0.0, sg * HIP_W)
        sh = _add(J["chest"], shv, sg)
        el = _add(sh, _dir(g("uarm"), g("uarm_ab"), sg), SEG["uarm"])
        wr = _add(el, _dir(g("farm"), g("farm_ab"), sg), SEG["farm"])
        kn = _add(hip, _dir(g("thigh"), g("thigh_ab"), sg), SEG["thigh"])
        an = _add(kn, _dir(g("shin"), g("shin_ab"), sg), SEG["shin"])
        fo = _dir(g("foot"), 0, 1)
        fo = _rot(fo, (0, 1, 0), -sg * g("foot_out"))
        toe = _add(an, fo, SEG["foot"])
        J.update({"hip" + side: hip, "sh" + side: sh, "el" + side: el, "wr" + side: wr,
                  "knee" + side: kn, "ankle" + side: an, "toe" + side: toe})
    # 整体旋转
    if p["pitch"] or p["roll"] or p["yaw"]:
        out = {}
        for k, v in J.items():
            if p["pitch"]:
                v = _rot(v, (0, 0, 1), -p["pitch"])
            if p["roll"]:
                v = _rot(v, (1, 0, 0), p["roll"])
            if p["yaw"]:
                v = _rot(v, (0, 1, 0), p["yaw"])
            out[k] = v
        J = out
    name, pt = anchor
    ref = J[name]
    off = (pt[0] - ref[0], pt[1] - ref[1], pt[2] - ref[2])
    return {k: _add(v, off) for k, v in J.items()}


def ik(J, limb, target, pole):
    """两节肢段反解：把 limb（'arm_r' / 'arm_l' / 'leg_r' / 'leg_l'）的末端放到 target（世界坐标），
    中间关节（肘 / 膝）朝 pole 方向（世界坐标里的一个方向向量）弯。返回新的 J（脚尖跟着踝平移）。
    够不到时伸直指向 target。"""
    J = dict(J)
    kind, side = limb.split("_")
    s = "_" + side
    if kind == "arm":
        a, b, c = "sh" + s, "el" + s, "wr" + s
        l1, l2 = SEG["uarm"], SEG["farm"]
    else:
        a, b, c = "hip" + s, "knee" + s, "ankle" + s
        l1, l2 = SEG["thigh"], SEG["shin"]
    A = J[a]
    d = _sub(target, A)
    dist = min(max(_len(d), abs(l1 - l2) + 0.01), l1 + l2 - 0.01)
    u = _norm(d)
    x = (dist ** 2 + l1 ** 2 - l2 ** 2) / (2 * dist)
    h = math.sqrt(max(l1 ** 2 - x ** 2, 0))
    pv = _norm(pole)
    n = _sub(pv, tuple(u[i] * _dot(pv, u) for i in range(3)))
    n = _norm(n) if _len(n) > 1e-6 else _norm(_cross(u, (0, 0, 1)))
    mid = _add(_add(A, u, x), n, h)
    end = _add(A, u, dist)
    if kind == "leg":
        toe_off = _sub(J["toe" + s], J[c])
        J["toe" + s] = _add(end, toe_off)
    J[b], J[c] = mid, end
    return J


def fit(q, anc, key, measure, target, lo, hi, keys=None, it=32):
    """二分调参数：调 key（或同时调 keys 里的一组参数，取同一个值），使 measure(body(q, anc)) == target。
    measure 对参数须单调。返回调好的参数 dict。常用于"脚尖贴地""脚不左右挪"。"""
    names = keys or [key]

    def f(v):
        qq = dict(q)
        for k in names:
            qq[k] = v
        return measure(body(qq, anc)) - target
    flo = f(lo)
    for _ in range(it):
        mid = (lo + hi) / 2
        fm = f(mid)
        if (fm > 0) == (flo > 0):
            lo, flo = mid, fm
        else:
            hi = mid
    qq = dict(q)
    for k in names:
        qq[k] = (lo + hi) / 2
    return qq


def plant(q, key, z, joint="ankle_r", lo=-40, hi=60):
    """调 key（通常 shin_ab），让 joint 相对骨盆的 z 等于 z（站距不变、脚不左右挪）。"""
    return fit(q, ("pelvis", (0, 0, 0)), key, lambda J: J[joint][2], z, lo, hi)


# ---------- 投影 ----------
ELEV = 18   # 正面 / 背面 / 斜前方：相机略高、微微往下看（度）
Q34 = 40    # 斜前方：从人的右前方多少度看


def project(J, view, X0, GY, s=1.0):
    """投影到画面坐标。结果先规整到 6 位小数：不同 Python 版本或系统数学库的三角函数末位可能不同，
    规整后会落到同一个浮点数上，后面格式化成 1 位小数时结果就一致（不能从数学上保证，但常见情况稳定）。"""
    return {k: (round(x, 6), round(y, 6)) for k, (x, y) in _project(J, view, X0, GY, s).items()}


def _project(J, view, X0, GY, s=1.0):
    if view == "top":    # 从上往下看，人面朝右，人的右手在画面下方
        return {k: (X0 + v[0] * s, GY + v[2] * s) for k, v in J.items()}
    if view == "side":   # 从人的右侧看，人面朝右
        return {k: (X0 + v[0] * s, GY - v[1] * s) for k, v in J.items()}
    if view == "lside":  # 从人的左侧看，人面朝左
        return {k: (X0 - v[0] * s, GY - v[1] * s) for k, v in J.items()}
    ce, se = math.cos(math.radians(ELEV)), math.sin(math.radians(ELEV))
    if view == "front":  # 面对人；人的右手在画面左边
        return {k: (X0 - v[2] * s, GY - (v[1] * ce - v[0] * se) * s) for k, v in J.items()}
    if view == "back":   # 在人身后
        return {k: (X0 + v[2] * s, GY - (v[1] * ce + v[0] * se) * s) for k, v in J.items()}
    if view == "q34":    # 人的右前方
        cy, sy = math.cos(math.radians(Q34)), math.sin(math.radians(Q34))
        out = {}
        for k, v in J.items():
            depth = v[0] * cy + v[2] * sy
            horiz = v[0] * sy - v[2] * cy
            out[k] = (X0 + horiz * s, GY - (v[1] * ce - depth * se) * s)
        return out
    raise ValueError(view)


def _depth(view, v):
    """离相机越近值越大（用于决定近侧/远侧）。"""
    if view == "side":
        return v[2]
    if view == "lside":
        return -v[2]
    if view == "front":
        return v[0]
    if view == "back":
        return -v[0]
    if view == "q34":
        return v[0] * math.cos(math.radians(Q34)) + v[2] * math.sin(math.radians(Q34))
    return v[1]   # top


CHAINS = {
    "leg_l": ["hip_l", "knee_l", "ankle_l", "toe_l"],
    "arm_l": ["sh_l", "el_l", "wr_l"],
    "trunk": ["pelvis", "chest", "neck"],
    "shl": ["sh_l", "sh_r"],
    "hipl": ["hip_l", "hip_r"],
    "leg_r": ["hip_r", "knee_r", "ankle_r", "toe_r"],
    "arm_r": ["sh_r", "el_r", "wr_r"],
}
WIDTH = dict(leg_l=7, arm_l=6, trunk=8, shl=6, hipl=6, leg_r=7, arm_r=6)
SHADED = ("side", "lside", "q34")      # 这些视角里远侧肢体画浅灰


def _near(view, J):
    """哪一侧离相机近：'_r' 或 '_l'。"""
    return "_r" if _depth(view, J["sh_r"]) + _depth(view, J["hip_r"]) >= _depth(view, J["sh_l"]) + _depth(view, J["hip_l"]) else "_l"


def _order(view, near):
    far = "_l" if near == "_r" else "_r"
    if view in ("side", "lside"):
        return ["leg" + far, "arm" + far, "trunk", "leg" + near, "arm" + near]
    if view == "q34":
        return ["leg" + far, "arm" + far, "hipl", "trunk", "shl", "leg" + near, "arm" + near]
    return ["leg_l", "leg_r", "hipl", "trunk", "shl", "arm_l", "arm_r"]


def _color(chain, view, near):
    if view in SHADED and (chain.endswith("_l") or chain.endswith("_r")) and not chain.endswith(near):
        return FAR
    return INK


def _pts(P, names):
    return " ".join("%.1f,%.1f" % P[n] for n in names)


def _w(c, s):
    return WIDTH[c] * (s if s < 1 else 1)


def face_visible(J, view):
    """脸朝着相机或侧对相机时才画"脸"的小圆点；背对相机（比如背面视角）时不画。"""
    return _depth(view, J["face"]) >= _depth(view, J["head"]) - 2.0


SHADOW = "#cbd5e1"


def _shadows(J, view, X0, GY, s):
    """脚踩在地上（离地 < 7）时，在脚底画一个浅色椭圆"影子"：任何视角都能看出这只脚是着地的。
    返回 [(cx, cy, rx), (cx, cy, rx)]，脚离地时 rx = 0。俯视不画。"""
    out = []
    for sd in ("_r", "_l"):
        a, t = J["ankle" + sd], J["toe" + sd]
        m = ((a[0] + t[0]) / 2, 0.0, (a[2] + t[2]) / 2)
        on = min(a[1], t[1]) < 7 and view != "top"
        p = project({"m": m}, view, X0, GY, s)["m"]
        out.append((p[0], p[1] + 1.5, (10 * min(s, 1)) if on else 0.0))
    return out


def _shadow_ry(view, s):
    return (2.2 if view in ("side", "lside") else 3.6) * min(s, 1)


def draw(J, view, X0, GY, s=1.0, ghost=False, near=None):
    """静态画一个姿势。返回 (svg, 投影后的点字典 P)。ghost=True 画成半透明（表示起始位置）。"""
    P = project(J, view, X0, GY, s)
    near = near or _near(view, J)
    op = ' opacity="0.28"' if ghost else ""
    o = ['<g%s fill="none" stroke-linecap="round" stroke-linejoin="round">' % op]
    if not ghost:
        for cx, cy, rx in _shadows(J, view, X0, GY, s):
            if rx:
                o.append('<ellipse cx="%.1f" cy="%.1f" rx="%.1f" ry="%.1f" fill="%s" stroke="none"/>' % (cx, cy, rx, _shadow_ry(view, s), SHADOW))
    for c in _order(view, near):
        o.append('<polyline points="%s" stroke="%s" stroke-width="%.1f"/>' % (_pts(P, CHAINS[c]), _color(c, view, near), _w(c, s)))
    for w in ("wr_l", "wr_r"):
        col = FAR if (view in SHADED and not w.endswith(near)) else INK
        o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="%s" stroke="none"/>' % (P[w][0], P[w][1], 4.5 * min(s, 1), col))
    h, f = P["head"], P["face"]
    o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="#fff" stroke="%s" stroke-width="5"/>' % (h[0], h[1], SEG["head"] * s, INK))
    if face_visible(J, view):
        o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="%s" stroke="none"/>' % (f[0], f[1], 2.6 * min(s, 1), INK))
    o.append("</g>")
    return "\n".join(o), P


# ---------- 动画 ----------
def _ease(u):
    return u * u * (3 - 2 * u)


def _lerp(a, b, u):
    if isinstance(a, tuple):
        return tuple(_lerp(x, y, u) for x, y in zip(a, b))
    return a + (b - a) * u


FPS = 12


class Frames(list):
    """帧列表；.breath 是逐帧的呼吸标签（"吸气" / "呼气" / "自然呼吸" / "把气呼完" / None）。"""
    breath = None


def timeline(keys, fps=FPS):
    """keys: [(参数dict, 锚点, 过渡秒数, 停留秒数[, 过渡时的呼吸[, 停留时的呼吸]]), ...]，最后一个过渡回第一个，循环。
    - 同一个动作的所有关键帧必须用同一个锚点关节（锚点坐标可以不同，会插值）。
    - 呼吸（可选）：第 5 项是"从这一帧过渡到下一帧"时的呼吸，第 6 项是"停在这一帧"时的呼吸；
      停留不写时沿用上一段过渡的呼吸。用 "吸气" / "呼气" / "自然呼吸" / "把气呼完"。
      写了呼吸的，animate(..., breath_at=(x, y)) 会画出跟动作同步切换的呼吸标签。
    返回 (帧列表 Frames [(参数dict, 锚点)]，带 .breath, 总秒数)。"""
    frames, breath = Frames(), []
    n = len(keys)
    total = 0.0
    move_b = [k[4] if len(k) > 4 else None for k in keys]
    for i in range(n):
        pa, aa, move, hold = keys[i][:4]
        pb, ab = keys[(i + 1) % n][:2]
        if aa[0] != ab[0]:
            raise ValueError("同一个动作的关键帧要用同一个锚点关节")
        hold_b = keys[i][5] if len(keys[i]) > 5 else move_b[i - 1]
        fa, fb = full(pa), full(pb)
        for _ in range(max(1, round(hold * fps)) if hold > 0 else 0):
            frames.append((fa, aa))
            breath.append(hold_b)
        steps = max(1, round(move * fps))
        for k in range(1, steps + 1):
            u = _ease(k / steps)
            q = {key: _lerp(fa[key], fb[key], u) for key in fa}
            frames.append((q, (aa[0], _lerp(aa[1], ab[1], u))))
            breath.append(move_b[i])
        total += hold + move
    if any(breath):
        frames.breath = breath
    return frames, total


def frames_to_J(frames, fix=None):
    """把帧序列算成关节列表（呼吸标签跟着带过去）。fix(q, anc) 可返回修正后的 J（比如每帧让脚尖贴地、让手扶住椅背）。"""
    out = Frames(fix(q, anc) if fix else body(q, anc) for q, anc in frames)
    out.breath = getattr(frames, "breath", None)
    return out


def with_breath(Js, labels):
    """自己逐帧生成的动画（不走 timeline）用它挂上呼吸标签：labels 与 Js 一样长。"""
    out = Frames(Js)
    out.breath = list(labels)
    return out


BREATH_STYLE = {"吸气": ("#2563eb", "#eff6ff"), "呼气": ("#ea580c", "#fff7ed"),
                "把气呼完": ("#ea580c", "#fff7ed"), "自然呼吸": ("#059669", "#ecfdf5")}


def _key_times(n):
    """离散动画用：n+1 个值（最后一个=第一个）对齐到 0, 1/n, …, 1，和连续动画的帧时刻一致，不会越播越提前。"""
    return ";".join("%.5f" % (i / n) for i in range(n)) + ";1"


def breath_badge(labels, total, x, y, s=1.0):
    """跟动作同步切换的呼吸标签（左上角是 (x, y)）。labels 逐帧，None 的帧不显示。
    每种标签一个"药丸"，用离散的透明度动画切换（不支持动画的地方显示第一帧的标签）。"""
    if not labels or not any(labels):
        return ""
    dur = "%.2fs" % total
    fs = 12 * s
    o = []
    for name in [k for k in BREATH_STYLE if k in labels]:
        col, bg = BREATH_STYLE[name]
        vals = ["1" if b == name else "0" for b in labels]
        vals.append(vals[0])
        v0 = vals[0]
        w = (text_w(name, fs) + 26 * s)
        an = ('<animate attributeName="opacity" dur="%s" repeatCount="indefinite" calcMode="discrete" keyTimes="%s" values="%s"/>'
              % (dur, _key_times(len(labels)), ";".join(vals)))
        icon = "↓" if name == "吸气" else ("↑" if name in ("呼气", "把气呼完") else "~")
        o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" fill="%s" stroke="%s" stroke-width="1.2" opacity="%s">%s</rect>'
                 % (x, y, w, 19 * s, 9.5 * s, bg, col, v0, an))
        o.append('<text x="%.1f" y="%.1f" font-size="%.1f" fill="%s" font-weight="bold" opacity="%s">%s %s%s</text>'
                 % (x + 8 * s, y + 13.5 * s, fs, col, v0, icon, name, an))
    return "".join(o)


def animate(Js, total, view, X0, GY, s=1.0, near=None, breath_at=None):
    """把关节列表（frames_to_J 的结果）画成循环播放的 SVG 片段（SMIL）。第一帧就是静态显示的样子。
    breath_at=(x, y)：在这里画跟动作同步的呼吸标签（需要 timeline 关键帧写了呼吸，或用 with_breath 挂上）。
    同一个动作的两个视角只在其中一个面板画一次即可。"""
    near = near or _near(view, Js[0])
    order = _order(view, near)
    seq = {c: [] for c in order}
    pts = {"head": [], "face": [], "wr_l": [], "wr_r": []}
    vis = [face_visible(J, view) for J in Js]
    for J in Js:
        P = project(J, view, X0, GY, s)
        for c in order:
            seq[c].append(_pts(P, CHAINS[c]))
        for k in pts:
            pts[k].append(P[k])
    dur = "%.2fs" % total
    o = ['<g fill="none" stroke-linecap="round" stroke-linejoin="round">']
    if view != "top":
        sh = [_shadows(J, view, X0, GY, s) for J in Js]
        ry = _shadow_ry(view, s)
        for i in range(2):
            seq_i = [f[i] for f in sh] + [sh[0][i]]
            if not any(v[2] for v in seq_i):
                continue
            a = lambda k: ";".join("%.1f" % v[k] for v in seq_i)  # noqa: E731
            o.append('<ellipse cx="%.1f" cy="%.1f" rx="%.1f" ry="%.1f" fill="%s" stroke="none">'
                     '<animate attributeName="cx" dur="%s" repeatCount="indefinite" values="%s"/>'
                     '<animate attributeName="cy" dur="%s" repeatCount="indefinite" values="%s"/>'
                     '<animate attributeName="rx" dur="%s" repeatCount="indefinite" values="%s"/></ellipse>'
                     % (seq_i[0][0], seq_i[0][1], seq_i[0][2], ry, SHADOW, dur, a(0), dur, a(1), dur, a(2)))
    for c in order:
        vals = ";".join(seq[c] + [seq[c][0]])
        o.append('<polyline points="%s" stroke="%s" stroke-width="%.1f"><animate attributeName="points" dur="%s" '
                 'repeatCount="indefinite" values="%s"/></polyline>' % (seq[c][0], _color(c, view, near), _w(c, s), dur, vals))

    def dot(key, r, fill, stroke=None):
        P = pts[key] + pts[key][:1]
        cx = ";".join("%.1f" % p[0] for p in P)
        cy = ";".join("%.1f" % p[1] for p in P)
        st = ' stroke="%s" stroke-width="5"' % stroke if stroke else ' stroke="none"'
        return ('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="%s"%s>'
                '<animate attributeName="cx" dur="%s" repeatCount="indefinite" values="%s"/>'
                '<animate attributeName="cy" dur="%s" repeatCount="indefinite" values="%s"/></circle>'
                % (P[0][0], P[0][1], r, fill, st, dur, cx, dur, cy))
    for w in ("wr_l", "wr_r"):
        col = FAR if (view in SHADED and not w.endswith(near)) else INK
        o.append(dot(w, 4.5 * min(s, 1), col))
    o.append(dot("head", SEG["head"] * s, "#fff", INK))
    rf = 2.6 * min(s, 1)
    if all(vis):
        o.append(dot("face", rf, INK))
    elif any(vis):   # 转身过程中：按帧显示 / 隐藏
        d = dot("face", rf if vis[0] else 0, INK)
        rv = ";".join(("%.1f" % rf) if v else "0" for v in vis + vis[:1])
        d = d.replace("</circle>", '<animate attributeName="r" dur="%s" repeatCount="indefinite" calcMode="discrete" keyTimes="%s" values="%s"/></circle>'
                      % (dur, _key_times(len(vis)), rv))
        o.append(d)
    o.append("</g>")
    if breath_at and getattr(Js, "breath", None):
        o.append(breath_badge(Js.breath, total, breath_at[0], breath_at[1]))
    return "\n".join(o)


def animate_prop(Js, total, view, X0, GY, make, s=1.0):
    """跟着人动的道具（哑铃、毛巾、杠铃杆……）：make(J) 返回 [(3D 点a, 3D 点b, 颜色, 线宽)]，逐帧动画。"""
    dur = "%.2fs" % total
    first = make(Js[0])
    o = []
    for i in range(len(first)):
        xs1, ys1, xs2, ys2 = [], [], [], []
        for J in Js + Js[:1]:
            a, b, col, w = make(J)[i]
            P = project({"a": a, "b": b}, view, X0, GY, s)
            xs1.append("%.1f" % P["a"][0]); ys1.append("%.1f" % P["a"][1])
            xs2.append("%.1f" % P["b"][0]); ys2.append("%.1f" % P["b"][1])
        a, b, col, w = first[i]
        anim = "".join('<animate attributeName="%s" dur="%s" repeatCount="indefinite" values="%s"/>' % (n, dur, ";".join(v))
                       for n, v in (("x1", xs1), ("y1", ys1), ("x2", xs2), ("y2", ys2)))
        o.append('<line x1="%s" y1="%s" x2="%s" y2="%s" stroke="%s" stroke-width="%s" stroke-linecap="round">%s</line>'
                 % (xs1[0], ys1[0], xs2[0], ys2[0], col, w, anim))
    return "".join(o)


# ---------- 3D 道具：都是线段列表 [(a, b)]，用 prop3d 投影 ----------
def prop3d(segs, view, X0, GY, s=1.0, col=PROP, w=4):
    o = ['<g stroke="%s" stroke-width="%s" stroke-linecap="round" fill="none">' % (col, w)]
    for a, b in segs:
        P = project({"a": a, "b": b}, view, X0, GY, s)
        o.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f"/>' % (P["a"][0], P["a"][1], P["b"][0], P["b"][1]))
    o.append("</g>")
    return "".join(o)


def box3d(x1, x2, y1, y2, z1, z2):
    c = [(x, y, z) for x in (x1, x2) for y in (y1, y2) for z in (z1, z2)]
    e = []
    for i in range(8):
        for j in range(i + 1, 8):
            if sum(1 for k in range(3) if c[i][k] != c[j][k]) == 1:
                e.append((c[i], c[j]))
    return e


def chair3d(front_x, seat_h=46, depth=40, half_w=22, back_h=48, facing=1):
    """椅子：座面前沿在 x = front_x；facing=1 人坐时面朝 +x，-1 面朝 -x。"""
    fx, bx, y = front_x, front_x - facing * depth, seat_h
    s = []
    for z in (-half_w, half_w):
        s += [((fx, 0, z), (fx, y, z)), ((bx, 0, z), (bx, y + back_h, z)), ((fx, y, z), (bx, y, z))]
    s += [((fx, y, -half_w), (fx, y, half_w)), ((bx, y, -half_w), (bx, y, half_w)),
          ((bx, y + back_h, -half_w), (bx, y + back_h, half_w)), ((bx, y + back_h * 0.6, -half_w), (bx, y + back_h * 0.6, half_w))]
    return s


def bench3d(x1, x2, h=40, half_w=14, incline=0, back_len=70):
    """平凳 x1..x2；incline>0：在 x2 端加一段向后上方倾斜的靠背（角度，从水平量起）。"""
    s = box3d(x1, x2, h - 6, h, -half_w, half_w)
    for x in (x1 + 8, x2 - 8):
        s += [((x, 0, -half_w + 4), (x, h - 6, -half_w + 4)), ((x, 0, half_w - 4), (x, h - 6, half_w - 4))]
    if incline:
        a = math.radians(incline)
        tip = (x2 - back_len * math.cos(a), h + back_len * math.sin(a))
        for z in (-half_w, half_w):
            s.append(((x2, h, z), (tip[0], tip[1], z)))
        s.append(((tip[0], tip[1], -half_w), (tip[0], tip[1], half_w)))
    return s


def table3d(x1, x2, h=74, half_w=40):
    s = box3d(x1, x2, h - 4, h, -half_w, half_w)
    for x in (x1 + 4, x2 - 4):
        for z in (-half_w + 4, half_w - 4):
            s.append(((x, 0, z), (x, h - 4, z)))
    return s


def counter3d(x1, x2, h=90, half_w=60):
    return box3d(x1, x2, 0, h, -half_w, half_w)


def step3d(x1, x2, h=16, half_w=40):
    return box3d(x1, x2, 0, h, -half_w, half_w)


def wall3d(x, h=190, half_w=70, facing=-1):
    """一面墙：平面 x = x（竖直，左右延伸 half_w）。画成一圈边框 + 几条斜线纹理（在侧面看就是一条竖线）。"""
    s = [((x, 0, -half_w), (x, h, -half_w)), ((x, 0, half_w), (x, h, half_w)),
         ((x, h, -half_w), (x, h, half_w)), ((x, 0, -half_w), (x, 0, half_w))]
    return s


def door3d(x, h=190, half_w=40):
    """门框：两根立柱 + 顶梁，位于平面 x = x。"""
    return [((x, 0, -half_w), (x, h, -half_w)), ((x, 0, half_w), (x, h, half_w)), ((x, h, -half_w), (x, h, half_w))]


def bar3d(x, y, half_w=55):
    """横杆（单杠、杠铃杆、拉杆）：沿 z 方向。"""
    return [((x, y, -half_w), (x, y, half_w))]


def mat3d(x1, x2, half_w=26):
    return box3d(x1, x2, 0, 1.5, -half_w, half_w)


def dumbbell3d(p, axis=(0, 0, 1), half=9):
    """手里的哑铃：p 为握把中心，axis 为握把方向。返回线段（握把 + 两端短线代表铃片）。"""
    a = _norm(axis)
    e1, e2 = _add(p, a, -half), _add(p, a, half)
    # 铃片：垂直于握把的两条短线
    perp = _norm(_cross(a, (0, 1, 0))) if abs(a[1]) < 0.9 else (1, 0, 0)
    up = _norm(_cross(a, perp))
    s = [(e1, e2)]
    for e in (e1, e2):
        s.append((_add(e, up, -6), _add(e, up, 6)))
        s.append((_add(e, perp, -6), _add(e, perp, 6)))
    return s


def stack3d(x, h=180, half_w=16, depth=20):
    """器械配重塔。"""
    s = box3d(x - depth / 2, x + depth / 2, 0, h, -half_w, half_w)
    for i in range(6):
        y = 14 + 9 * i
        s.append(((x + depth / 2, y, -half_w), (x + depth / 2, y, half_w)))
    return s


def bike3d(x, seat_h=88, bar_h=100):
    """动感单车简图（人面朝 +x）。座位在 x，把手在 x+52，飞轮在 x+40。"""
    s = [((x - 50, 0, 0), (x + 60, 0, 0)), ((x - 30, 0, -20), (x - 30, 0, 20)), ((x + 50, 0, -20), (x + 50, 0, 20)),
         ((x - 4, 0, 0), (x, seat_h, 0)), ((x - 12, seat_h, 0), (x + 10, seat_h, 0)),
         ((x + 10, 0, 0), (x + 46, bar_h, 0)), ((x + 46, bar_h, -16), (x + 46, bar_h, 16)),
         ((x + 40, 18, 0), (x + 40, 52, 0))]
    for i in range(8):     # 飞轮
        a1, a2 = 2 * math.pi * i / 8, 2 * math.pi * (i + 1) / 8
        s.append(((x + 40 + 22 * math.cos(a1), 35 + 22 * math.sin(a1), 0), (x + 40 + 22 * math.cos(a2), 35 + 22 * math.sin(a2), 0)))
    return s


def floor(view, x1, x2, GY, X0=None, near=40, far=-60, s=1.0):
    """地面：侧面画一条线；正面、背面、斜前方画成有纵深的浅色地带；俯视不画。"""
    if view == "top":
        return ""
    if view in ("front", "back", "q34") and X0 is not None:
        se = math.sin(math.radians(ELEV))
        y1, y2 = GY + far * se * s, GY + near * se * s      # 前方（x 大）的地面在画面上更低
        if view == "back":
            y1, y2 = GY - far * se * s, GY - near * se * s
        top, bot = min(y1, y2), max(y1, y2)
        return ('<rect x="%s" y="%.1f" width="%s" height="%.1f" fill="#f3f4f6"/>'
                '<line x1="%s" y1="%.1f" x2="%s" y2="%.1f" stroke="%s" stroke-width="3"/>' % (x1, top, x2 - x1, bot - top, x1, bot, x2, bot, GROUND))
    return '<line x1="%s" y1="%s" x2="%s" y2="%s" stroke="%s" stroke-width="3"/>' % (x1, GY, x2, GY, GROUND)


# ---------- 标注小件 ----------
def mk(pt, n):
    """编号圆点：n 可以是 3 或 '!10'（感叹号开头 = 红色，表示常见错误）。两位数自动缩小字号。"""
    s = str(n)
    red = s.startswith("!")
    s = s.lstrip("!")
    x, y = pt
    fs = 12 if len(s) == 1 else 10.5
    return ('<circle cx="%.1f" cy="%.1f" r="%s" fill="%s"/>' % (x, y, 9 if len(s) == 1 else 10, ACC if red else OK)
            + '<text x="%.1f" y="%.1f" font-size="%s" fill="#fff" text-anchor="middle" font-weight="bold">%s</text>' % (x, y + fs * 0.37, fs, s))


def play_badge(x, y):
    """动图角标。"""
    return ('<g class="badge" transform="translate(%s,%s)"><rect x="0" y="-12" width="46" height="18" rx="9" fill="#ecfdf5" stroke="%s"/>'
            '<polygon points="8,-8 8,2 16,-3" fill="%s"/>' % (x, y, OK, OK) + label(20, 2, "动图", OK, 11) + "</g>")


def guide(p1, p2, col=OK):
    """虚线对齐线（如"膝盖对脚尖""头到脚跟一条直线"）。"""
    return '<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="2" stroke-dasharray="5 4"/>' % (p1[0], p1[1], p2[0], p2[1], col)


def small(x, y, text, col="#6b7280", size=11, anchor="start"):
    return label(x, y, text, col, size, anchor)


# ---------- 排版 ----------
def _text_block(sections, W, y0):
    """sections: [(小标题, 条目)]；条目是 [(编号, 文字)]（编号 '!7' 为红色），或一段纯文字。
    每个小节：灰色粗体小标题 + 条目（宽度够就两列）。返回 (svg 片段, 占用高度)。"""
    o, y = [], y0
    colw = W / 2
    for head, items in sections:
        o.append(label(12, y + 4, head, "#374151", 13, weight="bold"))
        o.append('<line x1="%d" y1="%.1f" x2="%d" y2="%.1f" stroke="#e5e7eb" stroke-width="1"/>' % (12 + text_w(head, 13) + 8, y, W - 12, y))
        y += 22
        if isinstance(items, str):
            for t in wrap(items, W - 30, 13):
                o.append(label(14, y, t, INK, 13))
                y += 18
            y += 8
            continue
        two = all(text_w(t, 13) <= colw - 44 for _, t in items)
        per = 2 if two else 1
        for i in range(0, len(items), per):
            row = items[i:i + per]
            hmax = 1
            for k, (num, text) in enumerate(row):
                x = 14 + k * colw
                s = str(num)
                red = s.startswith("!")
                o.append(mk((x + 8, y - 5), s))
                ls = wrap(text, (colw if per == 2 else W) - 44, 13)
                for j, t in enumerate(ls):
                    o.append(label(x + 24, y + 18 * j, t, INK, 13))
                hmax = max(hmax, len(ls))
            y += 8 + 18 * hmax
        y += 6
    return "\n".join(o), y - y0


def _svg_open(W, H, title, sub=None):
    o = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" '
         'font-family="Noto Sans CJK SC, PingFang SC, Microsoft YaHei, sans-serif">' % (W, H, W, H),
         '<rect width="%d" height="%d" fill="#ffffff"/>' % (W, H), label(10, 22, title, INK, 16, weight="bold")]
    if sub:
        o.append(label(10 + text_w(title, 16) + 12, 22, sub, "#6b7280", 12))
    return o


def _panel(x, y, w, h, sub, svg):
    return ('<g transform="translate(%.1f,%.1f)"><rect x="4" y="4" width="%.1f" height="%.1f" rx="10" fill="#f9fafb" stroke="#e5e7eb"/>'
            % (x, y, w - 8, h - 8) + label(16, 26, sub, INK, 14, weight="bold") + svg + "</g>")


def sheet(title, anim, keys, sections, note=None, W=840, ha=270, hk=250, sub=None):
    """单个动作的成图。
    anim：[(小标题, svg)] 上排动图，通常 2 格（每格宽 W/2 = 420，高 ha）；
    keys：[(小标题, svg)] 下排关键帧，3–4 格（每格宽 W/n，高 hk），带编号标记和红叉错误示范；可为空列表；
    sections：[(小标题, 条目)]，例如 [('准备', [...]), ('做法', [...]), ('要点', [...]), ('常见错误', [('!8', ...)]), ('呼吸与节奏', '...')]；
    note：底部灰字（降阶、疼了怎么办等）。面板内坐标从 (0,0) 开始，小标题占顶部 34px。"""
    top = 30
    rows = [(anim, ha)] + ([(keys, hk)] if keys else [])
    body_h = sum(h for _, h in rows)
    txt, th = _text_block(sections, W, top + body_h + 26)
    note_lines = wrap(note, W - 24, 12) if note else []
    H = top + body_h + 26 + th + (17 * len(note_lines) + 6 if note_lines else 0) + 6
    o = _svg_open(W, H, title, sub)
    y = top
    for panels, h in rows:
        pw = W / len(panels)
        for i, (st, svg) in enumerate(panels):
            o.append(_panel(i * pw, y, pw, h, st, svg))
        y += h
    o.append(txt)
    yy = top + body_h + 26 + th + 4
    for t in note_lines:
        o.append(label(12, yy, t, "#4b5563", 12))
        yy += 17
    o.append("</svg>")
    return "\n".join(o)


def collection(title, cells, note=None, W=840, ch=230, cols=2, sub=None):
    """合集（热身、拉伸）：cells = [(动作名, svg, 条目)]，每格宽 W/cols、高 ch，格内一般放两个小视角（都可动）；
    条目 [(编号, 文字)] 列在该格下面。"""
    cw = W / cols
    top = 30
    o_cells, y = [], top
    for r in range(0, len(cells), cols):
        row = cells[r:r + cols]
        # 先算这一行条目的最大高度
        blocks, hmax = [], 0
        for i, (name, svg, items) in enumerate(row):
            lines = []
            for num, text in items:
                ls = wrap(text, cw - 52, 12.5)
                lines.append((num, ls))
            h = sum(6 + 17 * len(ls) for _, ls in lines) + 8
            blocks.append(lines)
            hmax = max(hmax, h)
        for i, (name, svg, items) in enumerate(row):
            x = i * cw
            o_cells.append(_panel(x, y, cw, ch, name, svg))
            yy = y + ch + 14
            for num, ls in blocks[i]:
                s = str(num)
                o_cells.append(mk((x + 18, yy - 4), s))
                for j, t in enumerate(ls):
                    o_cells.append(label(x + 33, yy + 17 * j, t, INK, 12.5))
                yy += 6 + 17 * len(ls)
        y += ch + hmax + 6
    note_lines = wrap(note, W - 24, 12) if note else []
    H = y + (17 * len(note_lines) + 8 if note_lines else 0) + 6
    o = _svg_open(W, H, title, sub)
    o += o_cells
    yy = y + 6
    for t in note_lines:
        o.append(label(12, yy, t, "#4b5563", 12))
        yy += 17
    o.append("</svg>")
    return "\n".join(o)


# ---------- 自检 ----------
def check_frames(Js, name="", ground=0.0, tol=3.0, contacts=()):
    """自检：任何关节低于地面超过 tol 就报告；contacts=[(关节, 3D 点, 允许误差)] 检查手/脚是否真的贴在道具上。
    返回问题列表（字符串）。画图时调用，打印出来看。"""
    probs = []
    for i, J in enumerate(Js):
        for k, v in J.items():
            if k != "face" and v[1] < ground - tol:
                probs.append("%s 帧%d %s 低于地面 %.1f" % (name, i, k, ground - v[1]))
        for j, pt, eps in contacts:
            d = _len(_sub(J[j], pt))
            if d > eps:
                probs.append("%s 帧%d %s 离接触点 %.1f" % (name, i, j, d))
    return probs[:10]


def strip(path, Js, views, n=8, s=0.8):
    """调试：把动画均匀抽 n 帧画成 PNG（每个视角一行），检查运动过程。需要 cairosvg（只在画图时用）。"""
    import cairosvg
    W, Hrow = 150, 230
    parts = []
    for vi, v in enumerate(views):
        for i in range(n):
            J = Js[int(i * len(Js) / n)]
            svg, _ = draw(J, v, i * W + 75, 200 + vi * Hrow, s)
            parts.append(svg)
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d"><rect width="100%%" height="100%%" fill="#fff"/>'
           % (n * W, Hrow * len(views) + 20) + "".join(parts) + "</svg>")
    cairosvg.svg2png(bytestring=svg.encode(), write_to=path, output_width=n * W)
