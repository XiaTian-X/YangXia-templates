"""v1.8 健身房版（content/adult/moves.gym.md）C1、C2、C4、D1–D5 动作示意图：双视角动图 + 关键帧 + 文字要点。
用 figures/figures3d.py 的 3D 火柴人。gym_cd 组。
本地补充（库里没有的）：
  shrug()        —— 肩膀上提 / 下沉、前伸 / 后缩（沉肩、夹肩胛、耸肩错误示范）
  gait()         —— 走路的脚踝轨迹（支撑期脚贴地匀速后移、摆动期抬脚前送），配合地面 / 跑带刻度滚动，脚不打滑
  scroll_marks() —— 滚动的地面 / 跑带刻度（动图）
  机器道具：高位下拉器、坐姿划船器、龙门架、前高后低的斜凳、跑步机（都是 3D 线段，两个视角自动投影）
"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from figures3d import *   # noqa: F401,F403
from figures3d import _add, _sub, _norm, _len, _cross   # noqa: F401
from figures import arrow, cross, OK, ACC, PROP, INK, FAR   # noqa: F401

GA, GK = 250, 232          # 动图面板地面 y（面板高 270）/ 关键帧面板地面 y（面板高 250）
BREATH_AT = (14, 38)        # 呼吸标签：左边"侧面"格左上角、小标题下面（两个视角只画一次）
DEBUG = {}                 # 自检用：图号 -> [(名字, Js, 视角列表, 静态道具, 动道具 make, 接触点)]
DARK = "#4b5563"           # 手里的器械（杆、把手、哑铃）
CABLE = "#9ca3af"


# ======================================================================== 小工具
def shrug(J, up=0.0, fwd=0.0, sides=("_r", "_l")):
    """肩膀沿躯干方向上提 up（负 = 沉肩），沿胸口朝向前伸 fwd（负 = 夹肩胛）。只挪肩点，之后再用 ik 放手。"""
    t = _norm(_sub(J["chest"], J["pelvis"]))
    f = (t[1], -t[0], 0.0)
    J = dict(J)
    for s in sides:
        J["sh" + s] = _add(_add(J["sh" + s], t, up), f, fwd)
    return J


def _dot3(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def ik_pick(J, limb, target, cost, n=24):
    """ik 的变体：在肘 / 膝能落的那一圈位置里取 cost(中间关节坐标) 最小的一个（库的 ik 只给一个弯曲方向）。"""
    side = limb.split("_")[1]
    root = J[("sh_" if limb.startswith("arm") else "hip_") + side]
    u = _norm(_sub(target, root))
    a = _norm(_cross(u, (0, 0, 1))) if abs(u[2]) < 0.9 else _norm(_cross(u, (1, 0, 0)))
    b = _cross(u, a)
    best = None
    for i in range(n):
        th = 2 * math.pi * i / n
        pole = _add(_add((0, 0, 0), a, math.cos(th)), b, math.sin(th))
        JJ = ik(J, limb, target, pole)
        c = cost(JJ[("el_" if limb.startswith("arm") else "knee_") + side])
        if best is None or c < best[0]:
            best = (c, JJ)
    return best[1]


def mv(segs, dx=0.0, dy=0.0, dz=0.0):
    """平移一组 3D 线段。"""
    return [((a[0] + dx, a[1] + dy, a[2] + dz), (b[0] + dx, b[1] + dy, b[2] + dz)) for a, b in segs]


def torso_axes(J):
    t = _norm(_sub(J["chest"], J["pelvis"]))
    return t, (t[1], -t[0], 0.0)


def segs_lines(segs, view, X0, GY, s=1.0, ghost=False):
    """[(a, b, 颜色, 线宽)] 静态画出来（关键帧里手上的器械）。"""
    o = []
    op = ' opacity="0.28"' if ghost else ""
    for a, b, col, w in segs:
        P = project({"a": a, "b": b}, view, X0, GY, s)
        o.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="%s" stroke-linecap="round"%s/>'
                 % (P["a"][0], P["a"][1], P["b"][0], P["b"][1], col, w, op))
    return "".join(o)


def db_segs(p, axis, half=9, col=DARK):
    """哑铃（握把中心 p）→ [(a, b, 颜色, 线宽)]。"""
    out = []
    for i, (a, b) in enumerate(dumbbell3d(p, axis, half)):
        out.append((a, b, col, 4 if i == 0 else 5))
    return out


def apanel(view, X0, Js, tot, statics=(), make=None, under=None, s=1.0, near=40, far=-60, extra="", gy=GA, breath=False):
    """一格动图：地面 + 静态道具 + （人后面的动道具）+ 人 + 手里的动道具。statics = [(线段, 颜色)]。
    gy：地面（y=0、x=0 处）在面板里的高度；正面 / 斜前方有纵深的器械可以调小一点。"""
    o = [floor(view, 20, 400, gy, X0=X0, near=near, far=far, s=s)]
    for segs, col in statics:
        o.append(prop3d(segs, view, X0, gy, s=s, col=col))
    if under:
        o.append(animate_prop(Js, tot, view, X0, gy, under, s=s))
    o.append(animate(Js, tot, view, X0, gy, s=s, breath_at=BREATH_AT if breath else None))
    if make:
        o.append(animate_prop(Js, tot, view, X0, gy, make, s=s))
    o.append(extra)
    o.append(play_badge(355, 26))
    return "".join(o)


def kpanel(view, X0, J, statics=(), make=None, under=None, s=0.8, ghost=None, near=40, far=-60, fl=True, gy=GK):
    """一格关键帧（静态）。ghost = 半透明起始姿势的 J。返回 (svg, 投影点 P)。"""
    o = [floor(view, 8, 202, gy, X0=X0, near=near, far=far, s=s) if fl else ""]
    for segs, col in statics:
        o.append(prop3d(segs, view, X0, gy, s=s, col=col))
    if ghost is not None:
        if under:
            o.append(segs_lines(under(ghost), view, X0, gy, s, ghost=True))
        g, _ = draw(ghost, view, X0, gy, s=s, ghost=True)
        o.append(g)
        if make:
            o.append(segs_lines(make(ghost), view, X0, gy, s, ghost=True))
    if under:
        o.append(segs_lines(under(J), view, X0, gy, s))
    svg, P = draw(J, view, X0, gy, s=s)
    o.append(svg)
    if make:
        o.append(segs_lines(make(J), view, X0, gy, s))
    return "".join(o), P


def pt(P, k, dx=0, dy=0):
    return (P[k][0] + dx, P[k][1] + dy)


def proj1(p, view, X0, GY, s):
    return project({"a": p}, view, X0, GY, s)["a"]


# ---------- 走路：脚踝轨迹 ----------
STANCE_FR = 0.6


def foot_path(ph, half, lift):
    """ph∈[0,1)：0 = 脚跟着地（脚在最前）。支撑期脚相对骨盆匀速后移，摆动期抬起前送。返回 (前后偏移, 抬高, 脚角)。"""
    ph = ph % 1.0
    if ph < STANCE_FR:
        u = ph / STANCE_FR
        return half - 2 * half * u, 0.0, 0.0
    u = (ph - STANCE_FR) / (1 - STANCE_FR)
    sm = (1 - math.cos(math.pi * u)) / 2
    return -half + 2 * half * sm, lift * math.sin(math.pi * u), -22 * (1 - u) + 8 * u


def gait(J, ph, half, lift, z, deck=lambda x: 0.0, foot_add=0.0):
    """按相位把两只脚放到地面（或跑带）上：右脚相位 ph，左脚 ph+0.5。deck(x) 给出该处地面高度。"""
    pel = J["pelvis"]
    for side, sg, off in (("_r", 1, 0.0), ("_l", -1, 0.5)):
        dx, up, fa = foot_path(ph + off, half, lift)
        x = pel[0] + dx
        an = (x, deck(x) + 4 + up, sg * z)
        J = ik(J, "leg_" + side[1], an, (1, 0.15, 0))
        a = math.radians(fa + foot_add)
        J["toe" + side] = (an[0] + 15 * math.cos(a), an[1] + 15 * math.sin(a), an[2] + sg * 2.5)
    return J


LEG_REACH = 87.75    # 支撑腿几乎伸直（腿长 88）


def pelvis_y(ph, half, z, px=0.0, deck=lambda x: 0.0):
    """支撑腿几乎伸直时骨盆的高度：取正在着地的脚里要求最低的那个（走路时骨盆自然起伏）。"""
    best = None
    for off in (0.0, 0.5):
        p = (ph + off) % 1.0
        if p < STANCE_FR:
            dx = foot_path(p, half, 0)[0]
            dz = HIP_W - z
            h = deck(px + dx) + 4 + math.sqrt(LEG_REACH ** 2 - dx ** 2 - dz ** 2)
            best = h if best is None else min(best, h)
    return best


def scroll_marks(n, x1, x2, dx_of, y_of, z1, z2, L=10, col=GROUND, w=3):
    """滚动刻度的 make 函数：J['scroll'][0] 为当前滚动距离；刻度间距 (x2-x1)/n；靠近两端时缩短成点，循环时看不出跳动。"""
    span = x2 - x1
    D = span / n

    def make(J):
        off = J["scroll"][0] % D
        out = []
        for i in range(n):
            x = x1 + ((i * D - off) % span)
            k = min(1.0, (x - x1) / 12.0, (x2 - x) / 12.0)
            k = max(k, 0.0)
            xa, xb = x - L * k / 2, x + L * k / 2
            out.append(((xa, y_of(xa), z1), (xb, y_of(xb), z2), col, w))
        return out
    return make


# ======================================================================== C1 高位下拉
LP_OX = -40                     # 整个场景往后挪，让人和器械在正面视角里上下居中
LP_PV = ("pelvis", (LP_OX, 47, 0))
LP_GRIP = 34
LP_TX, LP_PX, LP_TOP = 108, 4, 206
LP_SIT = dict(torso=92, head=0, thigh=0, thigh_ab=8, shin=-92, shin_ab=7, foot=0, foot_out=12,
              uarm=80, farm=80, uarm_ab=20, farm_ab=20, bx=8, by=168, up=5, fw=2)
LP_SET = dict(LP_SIT, by=162, up=-2, fw=0)
LP_BOT = dict(LP_SIT, torso=100, by=113, bx=0, up=-3, fw=-4)


def lp_fix(q, anc):
    J = body(q, anc)
    J = shrug(J, q["up"], q["fw"])
    bar = (q["bx"] + LP_OX, q["by"], 0.0)
    J = ik(J, "arm_r", (bar[0], bar[1], LP_GRIP), (-0.35, -1, 0.3))
    J = ik(J, "arm_l", (bar[0], bar[1], -LP_GRIP), (-0.35, -1, -0.3))
    J["bar"] = bar
    return J


def lp_bar(J):
    x, y, _ = J["bar"]
    return [((x, y, -50), (x, y, 50), DARK, 5), ((x, y, -50), (x - 3, y - 8, -56), DARK, 5),
            ((x, y, 50), (x - 3, y - 8, 56), DARK, 5)]


def lp_cable(J):
    x, y, _ = J["bar"]
    return [((LP_PX + LP_OX, LP_TOP - 4, 0), (x, y + 1, 0), CABLE, 2.5)]


def lp_machine():
    s = box3d(-22, 22, 37, 42, -18, 18) + [((0, 0, 0), (0, 37, 0)), ((-30, 0, 0), (LP_TX, 0, 0)),
                                         ((0, 0, -20), (0, 0, 20))]
    s += [((LP_TX - 10, 60, 0), (40, 60, 0))]
    s += stack3d(LP_TX, h=LP_TOP, half_w=16, depth=20)
    s += [((LP_TX, LP_TOP, 0), (LP_PX, LP_TOP, 0))] + box3d(LP_PX - 4, LP_PX + 4, LP_TOP - 6, LP_TOP + 2, -3, 3)
    return mv(s, LP_OX)


def lp_pad():
    return mv(box3d(26, 40, 54, 62, -26, 26), LP_OX)


def lat_pulldown():
    # 呼吸：坐好停→沿用吸气；沉肩、拉下→呼气（合计约 1 秒）；底部停→沿用；送回 2 秒→吸气
    fr, tot = timeline([(LP_SIT, LP_PV, 0.3, 0.4, "呼气"), (LP_SET, LP_PV, 0.8, 0.1, "呼气"), (LP_BOT, LP_PV, 2.0, 0.4, "吸气")])
    Js = frames_to_J(fr, lp_fix)
    st_side = [(lp_machine(), PROP), (lp_pad(), PROP)]
    st_front = [(lp_machine(), PROP_LIGHT), (lp_pad(), PROP_LIGHT)]
    a1 = apanel("side", 205, Js, tot, st_side, lp_bar, lp_cable, breath=True)
    a2 = apanel("front", 210, Js, tot, st_front, lp_bar, lp_cable, near=80, far=-70, gy=226)
    j0, j1, j2 = lp_fix(full(LP_SIT), LP_PV), lp_fix(full(LP_SET), LP_PV), lp_fix(full(LP_BOT), LP_PV)
    S = 0.72
    s, P = kpanel("front", 105, j1, [(lp_machine(), PROP_LIGHT), (lp_pad(), PROP_LIGHT)], lp_bar, lp_cable, s=S,
                  near=80, far=-70, gy=214)
    pad = proj1((33 + LP_OX, 62, -26), "front", 105, 214, S)
    k1 = s + mk((pad[0] + 16, pad[1] - 2), 1) + mk(pt(P, "wr_l", 16, -14), 3)
    s, P = kpanel("side", 100, j2, st_side, lp_bar, lp_cable, s=S, ghost=j0)
    k2 = (s + arrow(pt(P, "wr_r", 26, -50), pt(P, "wr_r", 26, -8)) + mk(pt(P, "sh_r", -20, -10), 4)
          + mk(pt(P, "el_r", -16, 8), 5) + mk(pt(P, "wr_r", 16, 10), 6))
    neck = dict(LP_BOT, torso=78, head=-34, bx=-26, by=128, up=2, fw=0)
    jn = lp_fix(full(neck), LP_PV)
    s, P = kpanel("side", 100, jn, st_side, lp_bar, lp_cable, s=S)
    k3 = s + cross(180, 64) + mk(pt(P, "wr_r", -16, -14), "!11")
    lean = dict(LP_BOT, torso=128, head=6, bx=-8, by=118)
    jl = lp_fix(full(lean), LP_PV)
    s, P = kpanel("side", 108, jl, st_side, lp_bar, lp_cable, s=S, ghost=j2)
    k4 = (s + cross(180, 64) + arrow(pt(P, "head", 30, -20), pt(P, "head", 4, -26), curve=-6, w=2.5)
          + mk(pt(P, "head", -10, 28), "!12"))
    DEBUG["gym-lat-pulldown"] = [("lat", Js, ["side", "front"], lp_machine() + lp_pad(), lambda J: lp_bar(J) + lp_cable(J),
                                  [lambda J: [("wr_r", (J["bar"][0], J["bar"][1], LP_GRIP)), ("wr_l", (J["bar"][0], J["bar"][1], -LP_GRIP))]])]
    return sheet("高位下拉", [("侧面", a1), ("正面", a2)],
                 [("正面：宽握，大腿压在垫下", k1), ("先沉肩，再拉到锁骨", k2), ("错误：拉到颈后", k3), ("错误：仰身借力", k4)],
                 [("准备", [(1, "座位调到坐下时大腿刚好塞进压垫下面、被压住"), (2, "重量从最轻的开始试"),
                          (3, "站起来双手宽握（比肩宽 1.5 倍）抓住杆，带着杆坐下")]),
                  ("做法", [(4, "先沉肩：肩膀往下放，再开始拉"), (5, "想着“用手肘往腰的方向拉”"),
                          (6, "把杆拉到锁骨附近，胸略微挺起迎向杆"), (7, "慢慢让杆回到头顶，感觉背被拉长"),
                          (8, "做完握着杆慢慢站起来，让配重片轻轻落回，不直接松手")]),
                  ("要点", [(9, "练到背阔肌（决定倒三角）"), (10, "上身只有一点点后仰，不来回晃")]),
                  ("常见错误", [("!11", "拉到颈后 → 伤肩，不要做；杆从脸前拉到锁骨"),
                            ("!12", "靠仰身借力 → 减片，上身只后仰一点点"),
                            ("!13", "只用手臂拉 → 拉之前先把肩胛骨往下沉，这一步最关键")]),
                  ("呼吸节奏", "先沉肩 → 呼气，把杆拉下约 1 秒 → 吸气，慢慢送回约 2 秒；不憋气。")],
                 note="做不了：减片，握距窄一点（比肩稍宽）。肩疼：握距窄一点、只拉到下巴高度；还疼换坐姿划船，或今天不做。"
                      "器械被占：用辅助引体机（它的配重越大越轻松）。")




# ======================================================================== C2 坐姿划船
SR_OX = -60
SR_PV = ("pelvis", (SR_OX, 46, 0))
SR_PX = 128                    # 滑轮（相对坐标）
SR_HY = 77
SR_ST = dict(torso=90, head=0, thigh=15, thigh_ab=8, shin=-25, shin_ab=4, foot=70, foot_out=0,
             hx=54, hy=80, fw=5, up=0)
SR_END = dict(SR_ST, hx=14, hy=74, fw=-5)


def sr_fix(q, anc):
    J = body(q, anc)
    J = shrug(J, q["up"], q["fw"])
    h = (q["hx"] + SR_OX, q["hy"], 0.0)
    pole = (-1, -0.35, 0.25) if q["hx"] < 40 else (-0.3, -1, 0.3)
    J = ik(J, "arm_r", (h[0], h[1], 5), pole)
    J = ik(J, "arm_l", (h[0], h[1], -5), (pole[0], pole[1], -pole[2]))
    J["hdl"] = h
    return J


def sr_handle(J):
    x, y, _ = J["hdl"]
    return [((x, y - 5, 5), (x, y + 5, 5), DARK, 5), ((x, y - 5, -5), (x, y + 5, -5), DARK, 5),
            ((x, y, 5), (x + 9, y, 0), DARK, 4), ((x, y, -5), (x + 9, y, 0), DARK, 4)]


def sr_cable(J):
    x, y, _ = J["hdl"]
    return [((x + 9, y, 0), (SR_PX + SR_OX, SR_HY, 0), CABLE, 2.5)]


def sr_machine(front=PROP):
    s = box3d(-22, 22, 36, 41, -18, 18) + [((0, 0, 0), (0, 36, 0)), ((-30, 0, 0), (150, 0, 0)), ((0, 0, -20), (0, 0, 20))]
    s += box3d(89, 93, 22, 68, -24, 24) + [((91, 22, 0), (91, 0, 0))]
    s += [((SR_PX + 4, SR_HY, 0), (140, SR_HY, 0))] + box3d(SR_PX - 4, SR_PX + 4, SR_HY - 4, SR_HY + 4, -3, 3)
    s += stack3d(150, h=150, half_w=16, depth=20)
    return mv(s, SR_OX)


def low_cable_row():
    """矮凳、双侧脚撑和最低滑轮。绳长随手柄位置变化，配重相应升降。"""
    seat = ("pelvis", (SR_OX, 33, 0))
    start = dict(SR_ST, hx=49, hy=61, foot=65)
    end = dict(SR_END, hx=14, hy=60, foot=65)
    pulley = (55, 13, 0)
    frame = box3d(-78, -42, 22, 27, -18, 18)
    for z in (-15, 15):
        frame.extend([((x, 0, z), (x, 22, z)) for x in (-75, -45)])
        frame.extend([((22, 0, z), (36, 30, z)), ((36, 30, z), (46, 0, z)),
                      ((22, 0, z), (94, 0, z))])
    frame += stack3d(85, h=155) + box3d(51, 59, 9, 17, -4, 4)
    frame += [((55, 0, 0), (55, 146, 0)), ((55, 146, 0), (85, 146, 0))]

    def pose(q, anc):
        J = shrug(body(q, anc), q["up"], q["fw"])
        x, y = SR_OX + q["hx"], q["hy"]
        J["hdl"] = (x, y, 0)
        for side, sign in (("r", 1), ("l", -1)):
            grip = (x, y, 5 * sign)
            J = ik(J, "arm_" + side, grip, (-1, -0.55, 0.28 * sign))
            if _len(_sub(J["wr_" + side], grip)) > 0.01:
                raise ValueError("低位划船的手没有握到把手")
            J = ik(J, "leg_" + side, (21, 5, 15 * sign), (0.5, 1, 0))
        return J

    def cable(J):
        x, y, _ = J["hdl"]
        link = (x + 9, y, 0)
        height = 62 + max(0, _len(_sub(link, pulley)) - 39)
        plate = box3d(76, 94, height, height + 7, -13, 13)
        return [(link, pulley, CABLE, 2.5), ((85, 146, 0), (85, height + 7, 0), CABLE, 2.5),
                *((a, b, DARK, 2) for a, b in plate)]

    fr, tot = timeline([(start, seat, 1, 0, "呼气"), (end, seat, 2, 0, "吸气")])
    Js = frames_to_J(fr, pose)
    a1 = apanel("side", 205, Js, tot, [(frame, PROP)], sr_handle, cable, s=1.22, breath=True)
    a2 = apanel("q34", 212, Js, tot, [(frame, PROP_LIGHT)], sr_handle, cable, near=100, far=-90, gy=232)
    statics = [(frame, PROP)]

    def panel(q, anchor=seat):
        return kpanel("side", 98, pose(full(q), anchor), statics, sr_handle, cable, s=0.91)

    reach = dict(start, torso=52, head=-8, hx=85, hy=37)
    k1, _ = panel(reach, ("pelvis", (SR_OX + 10, 33, 0)))
    k2, P = panel(start)
    k2 += guide(P["pelvis"], P["neck"])
    k3, P = panel(end)
    k3 += arrow(pt(P, "wr_r", 44, -12), pt(P, "wr_r", 11, -12))
    k4, _ = panel(dict(end, torso=120, hx=4))
    k4 += cross(177, 62)
    return sheet("龙门架低位划船", [("侧面", a1), ("斜前方", a2)],
                 [("屈膝直背拿放", k1), ("坐直，双脚有支撑", k2),
                  ("手肘贴身拉向肚脐", k3), ("错误：后仰借力", k4)],
                 [("准备", [(1, "只在 C2 器械被占且现场条件通过时使用。固定矮凳，滑轮调到最低，装好 V 型把手"),
                          (2, "重新从轻选重，确认插销就位。屈膝直背拿把手，坐直，双脚有可靠支撑，膝微屈")]),
                  ("做法", [(3, "肩胛骨先向后夹，手肘贴身，双手拉向肚脐。慢慢送回，不耸肩，上身不摇"),
                          (4, "结束时屈膝直背送回，等配重落稳再松手")]),
                  ("呼吸节奏", "呼气，拉约 1 秒 → 吸气，送回约 2 秒，不憋气。")],
                 note="组次、现场核对和停练条件见本版第七章。垫上做法只供查阅。")


def seated_row():
    fr, tot = timeline([(SR_ST, SR_PV, 1.0, 0.4, "呼气"), (SR_END, SR_PV, 2.0, 0.4, "吸气")])
    Js = frames_to_J(fr, sr_fix)
    a1 = apanel("side", 205, Js, tot, [(sr_machine(), PROP)], sr_handle, sr_cable, breath=True)
    a2 = apanel("q34", 215, Js, tot, [(sr_machine(), PROP_LIGHT)], sr_handle, sr_cable, near=100, far=-90, gy=232)
    j0, j1 = sr_fix(full(SR_ST), SR_PV), sr_fix(full(SR_END), SR_PV)
    S, X = 0.72, 100
    st = [(sr_machine(), PROP)]
    # 1 拿把手：屈膝、背挺直往前够（骨盆在座上往前挪一点，脚仍踩踏板）
    rq = full(dict(SR_ST, torso=48, head=-8, hx=100, hy=74, fw=6))
    rj = sr_fix(rq, ("pelvis", (SR_OX + 10, 46, 0)))
    for side, sg in (("r", 1), ("l", -1)):
        rj = ik(rj, "leg_" + side, j0["ankle_" + side], (1, 0.6, 0))
        rj["toe_" + side] = j0["toe_" + side]
    s, P = kpanel("side", X, rj, st, sr_handle, sr_cable, s=S)
    k1 = s + mk(pt(P, "chest", -14, -22), 1) + mk(pt(P, "toe_r", 10, -20), 2)
    s, P = kpanel("side", X, j1, st, sr_handle, sr_cable, s=S, ghost=j0)
    k2 = (s + arrow(pt(P, "wr_r", 46, -18), pt(P, "wr_r", 14, -18)) + guide(pt(P, "pelvis", 0, 0), pt(P, "neck", 0, -2))
          + mk(pt(P, "pelvis", -22, -6), 4) + mk(pt(P, "sh_r", -18, -8), 5) + mk(pt(P, "wr_r", 10, 18), 6))
    sw0 = sr_fix(full(dict(SR_ST, torso=62, head=-6)), SR_PV)
    sw1 = sr_fix(full(dict(SR_END, torso=120, head=4, hx=6)), SR_PV)
    s, P = kpanel("side", X, sw1, st, sr_handle, sr_cable, s=S, ghost=sw0)
    k3 = (s + cross(180, 64) + arrow(pt(P, "head", 40, -16), pt(P, "head", 6, -22), curve=-8, w=2.5)
          + mk(pt(P, "head", -18, 22), "!11"))
    rb = full(dict(SR_ST, torso=36, head=-42, hx=96, hy=70, fw=8))
    rbj = sr_fix(rb, SR_PV)
    s, P = kpanel("side", X, rbj, st, sr_handle, sr_cable, s=S)
    k4 = s + cross(180, 64) + mk(pt(P, "chest", -6, -26), "!14")
    DEBUG["gym-seated-row"] = [("row", Js, ["side", "q34"], sr_machine(), lambda J: sr_handle(J) + sr_cable(J),
                                [lambda J: [("wr_r", (J["hdl"][0], J["hdl"][1], 5)), ("wr_l", (J["hdl"][0], J["hdl"][1], -5))]])]
    return sheet("坐姿划船", [("侧面", a1), ("斜前方", a2)],
                 [("拿把手：屈膝、背挺直", k1), ("夹肩胛，拉到肚脐", k2), ("错误：上身前后大幅摆动", k3), ("错误：弓着背拿把手", k4)],
                 [("准备", [(1, "拿把手：屈膝、背挺直往前够，抓住后先用腿把身体推回坐直"),
                          (2, "坐好，双脚蹬住踏板，膝盖微屈"), (3, "重量从最轻的开始试")]),
                  ("做法", [(4, "上身保持垂直，不要前后摇"), (5, "肩胛骨先向后夹"),
                          (6, "把手拉到肚脐位置，手肘贴着身体"), (7, "慢慢送回，让肩胛骨被拉开，但上身不塌"),
                          (8, "做完也是屈膝把把手送回去，不弓着背放")]),
                  ("要点", [(9, "练到中背、菱形肌"), (10, "侧面录像自查：上身一直垂直，送回时背没有弓")]),
                  ("常见错误", [("!11", "上身像划船一样前后大幅摆动 → 减片，上身保持垂直"),
                            ("!12", "耸肩 → 肩膀往下放，先夹肩胛再拉"),
                            ("!13", "拉到胸口、位置太高 → 把手拉到肚脐"),
                            ("!14", "弓着背拿、放把手 → 屈膝、背挺直去够")]),
                  ("呼吸节奏", "呼气，拉约 1 秒 → 吸气，慢慢送回约 2 秒；进阶时顶点停 1 秒，把气慢慢呼完再送回；不憋气。")],
                 note="做不了：减片。进阶：顶点停 1 秒。腰疼：看是不是在前后摇、减片；还疼换胸靠斜凳的支撑划船（D2）。"
                      "器械被占：龙门架低位划船，或支撑划船。")


# ======================================================================== C4 面拉
FP_OX = -50
FP_TX = 118                    # 配重塔（相对坐标）
FP_PY = 172                    # 滑轮高度：与脸同高
FP_LEG = dict(torso=90, head=0, thigh=-76, thigh_ab=4, shin=-92, shin_ab=2, foot=0, foot_out=8,
              thigh_l=-108, thigh_ab_l=4, shin_ab_l=2, foot_out_l=12)
FP_ANK = ("ankle_r", (FP_OX + 14, 4, 12))


def _fp_legs():
    q = fit(full(dict(FP_LEG, shin_l=-110)), FP_ANK, "thigh_l", lambda J: J["ankle_l"][1], 4, -150, -91,
            keys=["thigh_l", "shin_l"])
    return q["thigh_l"]


FP_TL = _fp_legs()
FP_ST = dict(FP_LEG, thigh_l=FP_TL, shin_l=FP_TL, hx=48, hy=166, hz=6, up=0, fw=4)
FP_END = dict(FP_ST, torso=93, hx=2, hy=173, hz=30, fw=-5)


def fp_fix(q, anc):
    J = body(q, anc)
    J = shrug(J, q["up"], q["fw"])
    x = q["hx"] + FP_OX + 14
    J = ik(J, "arm_r", (x, q["hy"], q["hz"]), (-0.3, -0.25, 1))
    J = ik(J, "arm_l", (x, q["hy"], -q["hz"]), (-0.3, -0.25, -1))
    J["rope"] = (x + 16 + q["hz"] * 0.2, q["hy"] - 2, 0.0)
    return J


def fp_rope(J):
    r = J["rope"]
    return [(J["wr_r"], r, DARK, 4), (J["wr_l"], r, DARK, 4)]


def fp_cable(J):
    return [(J["rope"], (FP_TX - 12 + FP_OX, FP_PY, 0), CABLE, 2.5)]


def fp_machine():
    s = stack3d(FP_TX, h=205, half_w=16, depth=20) + [((FP_TX - 10, 8, 0), (FP_TX - 10, 205, 0))]
    s += box3d(FP_TX - 16, FP_TX - 10, FP_PY - 5, FP_PY + 5, -4, 4)
    return mv(s, FP_OX)


def face_pull():
    fr, tot = timeline([(FP_ST, FP_ANK, 1.0, 0.4, "呼气"), (FP_END, FP_ANK, 2.0, 0.5, "吸气", "把气呼完")])
    Js = frames_to_J(fr, fp_fix)
    a1 = apanel("side", 200, Js, tot, [(fp_machine(), PROP)], fp_rope, fp_cable, breath=True)
    a2 = apanel("front", 210, Js, tot, [(fp_machine(), PROP_LIGHT)], fp_rope, fp_cable, near=80, far=-70, gy=232)
    j0, j1 = fp_fix(full(FP_ST), FP_ANK), fp_fix(full(FP_END), FP_ANK)
    S, X = 0.74, 100
    st = [(fp_machine(), PROP)]
    s, P = kpanel("side", X, j0, st, fp_rope, fp_cable, s=S)
    k1 = s + mk(pt(P, "wr_r", 4, 22), 3) + mk(pt(P, "ankle_l", -18, -18), 4)
    s, P = kpanel("side", X, j1, st, fp_rope, fp_cable, s=S, ghost=j0)
    k2 = (s + arrow(pt(P, "rope", 20, -26), pt(P, "head", 22, -26)) + mk(pt(P, "wr_r", 18, 18), 5))
    s, P = kpanel("front", 105, j1, [(fp_machine(), PROP_LIGHT)], fp_rope, fp_cable, s=S, near=80, far=-70, gy=226)
    k3 = (s + guide(pt(P, "el_l", -10, 0), pt(P, "el_r", 10, 0)) + mk(pt(P, "wr_l", 16, -12), 7)
          + mk(pt(P, "el_l", 14, 14), 9))
    bad = dict(FP_ST, torso=103, head=4, hx=18, hy=128, hz=12, fw=-3, up=4)
    jb = fp_fix(full(bad), FP_ANK)
    jb = ik(jb, "arm_r", jb["wr_r"], (-1, -0.6, 0.2))
    jb = ik(jb, "arm_l", jb["wr_l"], (-1, -0.6, -0.2))
    s, P = kpanel("side", X, jb, st, fp_rope, fp_cable, s=S, ghost=j1)
    k4 = s + cross(36, 64) + mk(pt(P, "el_r", -16, 10), "!11")
    DEBUG["gym-face-pull"] = [("fp", Js, ["side", "front"], fp_machine(), lambda J: fp_rope(J) + fp_cable(J), [])]
    return sheet("面拉", [("侧面", a1), ("正面", a2)],
                 [("后退一两步，把绳拉紧", k1), ("朝自己的脸拉", k2), ("正面：手在耳朵两侧", k3), ("错误：太重，变成划船", k4)],
                 [("准备", [(1, "滑轮调到与脸同高，挂绳索把手"), (2, "用轻重量，从最轻的开始"),
                          (3, "双手握绳两端，掌心相对"), (4, "后退一两步把绳拉紧，双脚一前一后站稳")]),
                  ("做法", [(5, "把绳索朝自己的脸拉"), (6, "同时双手向两侧外分，拇指指向后方"),
                          (7, "拉到手在耳朵两侧、肩胛夹紧"), (8, "慢慢送回")]),
                  ("要点", [(9, "拉到位时拳头比手肘略高（像“展示肌肉”）"), (10, "练到后肩、上背，改善圆肩驼背，久坐必做")]),
                  ("常见错误", [("!11", "用太重，变成划船 → 用轻重量，从最轻的开始"),
                            ("!12", "耸肩 → 肩膀往下放，照镜子看肩膀有没有耸起来")]),
                  ("呼吸节奏", "呼气，拉向脸约 1 秒 → 吸气，慢慢送回约 2 秒；进阶时顶点停 1 秒，把气慢慢呼完再送回；不憋气。")],
                 note="做不了：减片，或往前站一点让绳子松一些。进阶：顶点停 1 秒。肩疼：减片、拉的高度降到下巴；"
                      "还疼换俯身哑铃反式飞鸟（用很轻的重量），或今天不做。")


# ======================================================================== D1 高脚杯深蹲
GS_STANCE = 19
GS_ANK = ("ankle_r", (0, 4, GS_STANCE))
GS_UP = plant(dict(torso=90, head=0, thigh=-90, thigh_ab=6, shin=-90, foot_out=18), "shin_ab", GS_STANCE)
GS_DN = plant(dict(torso=60, head=-12, thigh=-10, thigh_ab=24, shin=-116, foot_out=18), "shin_ab", GS_STANCE)


def gs_fix(q, anc, away=0.0):
    J = body(q, anc)
    t, f = torso_axes(J)
    c = _add(_add(J["chest"], f, 13 + away), t, -12 + away * 0.3)
    for side, sg in (("r", 1), ("l", -1)):
        hand = (c[0], c[1], sg * 4.5)
        # 手肘尽量靠里（|z| 小，蹲下时落在两膝之间）、不高过手
        J = ik_pick(J, "arm_" + side, hand,
                    lambda E, h=hand, sg=sg, P0=J["pelvis"]: 2 * abs(E[2] - sg * 9) + max(0.0, E[1] - (h[1] - 12)) * 3
                    + 3 * max(0.0, -5 - _dot3(_sub(E, P0), f)))
    J["db"] = (c[0], c[1] - 10, 0.0)
    return J


def gs_db(J):
    return db_segs(J["db"], (0, 1, 0), 9)


def goblet_squat():
    fr, tot = timeline([(GS_UP, GS_ANK, 2.0, 0.6, "吸气", "自然呼吸"), (GS_DN, GS_ANK, 1.0, 0.4, "呼气", "吸气")])
    Js = frames_to_J(fr, gs_fix)
    a1 = apanel("side", 205, Js, tot, (), gs_db, breath=True)
    a2 = apanel("front", 210, Js, tot, (), gs_db)
    up, dn = gs_fix(full(GS_UP), GS_ANK), gs_fix(full(GS_DN), GS_ANK)
    X = 112
    s, P = kpanel("side", X, dn, (), gs_db, s=0.9, ghost=up)
    k1 = (s + arrow((190, 86), (190, 150)) + mk(pt(P, "db", 18, 14), 1) + mk(pt(P, "pelvis", -18, 6), 5)
          + mk(pt(P, "neck", -18, -12), 3))
    s, P = kpanel("front", 105, dn, (), gs_db, s=0.9)
    k2 = (s + guide(P["knee_r"], P["toe_r"]) + guide(P["knee_l"], P["toe_l"]) + mk(pt(P, "knee_l", 22, -8), 9)
          + mk(pt(P, "el_r", -26, 8), 4) + mk(pt(P, "ankle_l", 22, 4), 2))
    bad = gs_fix(full(dict(GS_DN, torso=40, head=-18)), GS_ANK, away=30)
    s, P = kpanel("side", X, bad, (), gs_db, s=0.9)
    k3 = s + cross(180, 64) + mk(pt(P, "wr_r", 16, -18), "!11")
    heel = dict(GS_DN, foot=-38, torso=48, head=-20)
    hj = gs_fix(full(heel), ("toe_r", dn["toe_r"]))
    s, P = kpanel("side", X, hj, (), gs_db, s=0.9)
    k4 = s + cross(180, 64) + mk(pt(P, "ankle_r", -18, 2), "!12")
    DEBUG["gym-goblet-squat"] = [("gs", Js, ["side", "front"], [], gs_db, [("ankle_r", GS_ANK[1], 0.5)])]
    return sheet("高脚杯深蹲", [("侧面", a1), ("正面", a2)],
                 [("挺胸蹲到大腿平行地面", k1), ("正面：手肘在两膝之间", k2), ("错误：哑铃离开胸口", k3), ("错误：脚跟离地", k4)],
                 [("准备", [(1, "哑铃竖着，双手捧住上面那一端，抱在胸前锁骨下方"),
                          (2, "双脚比肩略宽，脚尖微微朝外")]),
                  ("做法", [(3, "挺胸下蹲"), (4, "手肘落在两膝之间"), (5, "蹲到大腿平行地面"), (6, "站起来，站直")]),
                  ("要点", [(7, "哑铃全程贴着胸口"), (8, "自查：手肘碰到膝盖内侧时，背还是挺的"),
                          (9, "膝盖和脚尖朝同一个方向"), (10, "练到腿、臀、核心")]),
                  ("常见错误", [("!11", "哑铃离开胸口（会让你往前倒）→ 抱紧，贴在锁骨下方"),
                            ("!12", "脚跟离地 → 可以在脚跟下垫两片杠铃片")]),
                  ("呼吸节奏", "吸气，下蹲约 2 秒 → 呼气，站起约 1 秒；进阶时最低点停 1 秒，停住时自然呼吸；不憋气。")],
                 note="做不了：不拿哑铃空蹲，或一只手扶着立柱，蹲到能控制的深度。进阶：加一档，或在最低点停 1 秒。"
                      "膝盖疼：蹲浅一点；还疼换腿弯举 + 哑铃臀桥，今天不做蹲。拿、放哑铃也像深蹲一样蹲下去，不弯腰一甩。")


# ======================================================================== D2 支撑划船（胸靠斜凳）
CS_INC = 40
CS_PV = ("pelvis", (0, 66, 0))
CS_T = (math.cos(math.radians(CS_INC)), math.sin(math.radians(CS_INC)), 0.0)
CS_F = (CS_T[1], -CS_T[0], 0.0)
CS_P0 = _add((0, 66, 0), CS_F, 8)                    # 骨盆前方的靠背面
CS_HINGE = _add(CS_P0, CS_T, -(CS_P0[1] - 45) / CS_T[1])
CS_TOP = _add(_add((0, 66, 0), CS_T, 74), CS_F, 8)    # 靠背上端（胸口上方一点）
CS_ANKX, CS_ANKY = -67, 12
CS_ST = dict(torso=CS_INC, head=-10, thigh=-100, thigh_ab=14, shin=-100, foot=0, foot_out=10,
             hx=2, hy=-58, up=0, fw=3)
CS_END = dict(CS_ST, hx=-28, hy=-34, fw=-4)


def cs_fix(q, anc):
    J = body(q, anc)
    for side, sg in (("r", 1), ("l", -1)):
        # 脚放得靠后、腿几乎伸直斜撑；前脚掌着地、脚跟抬起（脚尖 y≈1，脚的方向按踝的高度算）
        J = ik(J, "leg_" + side, (CS_ANKX, CS_ANKY, sg * 22), (1, -0.1, 0))
        a = J["ankle_" + side]
        fa = math.asin((1.0 - CS_ANKY) / 15.0)
        J["toe_" + side] = (a[0] + 15 * math.cos(fa), a[1] + 15 * math.sin(fa), a[2] + sg * 1)
    J = shrug(J, q["up"], q["fw"])
    for side, sg in (("r", 1), ("l", -1)):
        sh = J["sh_" + side]
        tgt = (sh[0] + q["hx"], sh[1] + q["hy"], sg * (22 + (q["hy"] + 58) * 0.05))
        pole = (-1, 1.2, sg * 0.15)
        J = ik(J, "arm_" + side, tgt, pole)
    return J


def cs_db(J):
    return db_segs(J["wr_r"], (1, 0, 0), 8) + db_segs(J["wr_l"], (1, 0, 0), 8)


def cs_bench():
    hw, th = 14, 6
    s = []
    lo, hi = CS_HINGE, CS_TOP
    lo2, hi2 = _add(lo, CS_F, th), _add(hi, CS_F, th)
    for z in (-hw, hw):
        s += [((lo[0], lo[1], z), (hi[0], hi[1], z)), ((lo2[0], lo2[1], z), (hi2[0], hi2[1], z)),
              ((hi[0], hi[1], z), (hi2[0], hi2[1], z))]
    s += [((hi[0], hi[1], -hw), (hi[0], hi[1], hw)), ((hi2[0], hi2[1], -hw), (hi2[0], hi2[1], hw))]
    s += box3d(lo[0] - 44, lo[0], 39, 45, -hw, hw)
    s += [((lo[0] - 36, 0, 0), (lo[0] - 36, 39, 0)), ((hi2[0] - 4, 0, 0), (hi2[0] - 4, hi2[1], 0)),
          ((lo[0] - 46, 0, 0), (hi2[0] + 4, 0, 0)), ((lo[0] - 36, 0, -16), (lo[0] - 36, 0, 16)),
          ((hi2[0] - 4, 0, -16), (hi2[0] - 4, 0, 16)), ((lo[0] + 4, 44, 0), (hi2[0] - 4, 30, 0))]
    return s


def cs_row():
    fr, tot = timeline([(CS_ST, CS_PV, 1.0, 0.4, "呼气"), (CS_END, CS_PV, 2.0, 0.4, "吸气")])
    Js = frames_to_J(fr, cs_fix)
    a1 = apanel("side", 200, Js, tot, [(cs_bench(), PROP)], cs_db, breath=True)
    a2 = apanel("front", 210, Js, tot, [(cs_bench(), PROP_LIGHT)], cs_db, gy=226, near=72, far=-75)
    j0, j1 = cs_fix(full(CS_ST), CS_PV), cs_fix(full(CS_END), CS_PV)
    S, X = 0.9, 110
    st = [(cs_bench(), PROP)]
    s, P = kpanel("side", X, j0, st, cs_db, s=S)
    k1 = s + mk(pt(P, "chest", 8, -28), 3) + mk(pt(P, "ankle_r", -2, -22), 3) + mk(pt(P, "wr_r", 20, 8), 4)
    s, P = kpanel("side", X, j1, st, cs_db, s=S, ghost=j0)
    k2 = (s + arrow(pt(P, "wr_r", 26, 36), pt(P, "wr_r", 18, 4), curve=-6) + mk(pt(P, "el_r", -4, -22), 5)
          + mk(pt(P, "sh_r", 22, -16), 6))
    s, P = kpanel("front", 105, j1, [(cs_bench(), PROP_LIGHT)], cs_db, s=S, gy=214, near=72, far=-75)
    k3 = s + guide(pt(P, "el_r", 0, 0), pt(P, "el_r", 0, 40)) + mk(pt(P, "el_r", -18, -6), 5)
    lift = dict(CS_END, torso=CS_INC + 26, head=-4, hx=-12, hy=-48)
    jl = cs_fix(full(lift), CS_PV)
    s, P = kpanel("side", X, jl, st, cs_db, s=S)
    k4 = s + cross(180, 64) + arrow(pt(P, "chest", 10, 30), pt(P, "chest", 4, 6), w=2.5) + mk(pt(P, "chest", 26, 20), "!11")
    DEBUG["gym-cs-row"] = [("cs", Js, ["side", "front"], cs_bench(), cs_db,
                            [("ankle_r", (CS_ANKX, CS_ANKY, 22), 0.5), ("ankle_l", (CS_ANKX, CS_ANKY, -22), 0.5)])]
    return sheet("支撑划船（胸靠斜凳）", [("侧面", a1), ("正面", a2)],
                 [("胸口贴凳，手臂垂下", k1), ("手肘贴身拉到腰侧", k2), ("正面：手肘贴着身体", k3), ("错误：胸口离开凳子", k4)],
                 [("准备", [(1, "凳子调到 30–45°（和上斜卧推一样）"), (2, "哑铃先放在凳子前端两侧的地上"),
                          (3, "面朝靠背趴好，胸口贴住靠背上端，双脚踩地撑稳"), (4, "再伸手拿起哑铃，自然垂下、掌心相对")]),
                  ("做法", [(5, "手肘贴身，往后上方拉到腰侧"), (6, "顶点夹肩胛"), (7, "慢慢放到手臂伸直"),
                          (8, "做完先把哑铃放回地上，再起身")]),
                  ("要点", [(9, "胸口全程贴着凳子，腰不用出力"), (10, "练到整个背；新手最推荐")]),
                  ("常见错误", [("!11", "胸口离开凳子、抬起上身借力 → 胸口贴住，换轻一档"),
                            ("!12", "耸肩 → 肩膀往下放"), ("!13", "手肘外展成 90° → 手肘贴着身体拉")]),
                  ("呼吸节奏", "呼气，拉起约 1 秒 → 吸气，慢慢放下约 2 秒；不憋气。")],
                 note="做不了：换轻一档。肩疼：手肘更贴身、换轻一点。胸口不适停练。突发胸痛、胸闷、胸口压迫感或呼吸困难，立即拨打 120。凳子被占：单臂哑铃划船（C3）。"
                      "起始期下一轮能把背挺直了，再换史密斯俯身划船。稳定期先不换（见正文）。")


# ======================================================================== D3 哑铃推举（站姿）
SP_ANK = ("ankle_r", (0, 4, 10))
SP_ST = dict(torso=90, head=0, thigh=-90, thigh_ab=0, shin=-90, shin_ab=0, foot_out=8, hx=12, hy=4, hz=14)
SP_UP = dict(SP_ST, hx=3, hy=56, hz=5)


def sp_fix(q, anc):
    J = body(q, anc)
    for side, sg in (("r", 1), ("l", -1)):
        sh = J["sh_" + side]
        J = ik(J, "arm_" + side, (sh[0] + q["hx"], sh[1] + q["hy"], sh[2] + sg * q["hz"]), (0.4, -1, sg * 0.5))
    return J


def sp_db(J):
    return db_segs(J["wr_r"], (0, 0, 1), 8) + db_segs(J["wr_l"], (0, 0, 1), 8)


def standing_press():
    fr, tot = timeline([(SP_ST, SP_ANK, 1.0, 0.4, "呼气"), (SP_UP, SP_ANK, 2.0, 0.3, "吸气")])
    Js = frames_to_J(fr, sp_fix)
    a1 = apanel("side", 205, Js, tot, (), sp_db, s=0.9, breath=True)
    a2 = apanel("front", 210, Js, tot, (), sp_db, s=0.9)
    j0, j1 = sp_fix(full(SP_ST), SP_ANK), sp_fix(full(SP_UP), SP_ANK)
    S = 0.8
    s, P = kpanel("side", 100, j0, (), sp_db, s=S)
    k1 = s + mk(pt(P, "wr_r", 20, -4), 2) + mk(pt(P, "pelvis", -22, 0), 4)
    s, P = kpanel("side", 100, j1, (), sp_db, s=S, ghost=j0)
    k2 = (s + arrow((170, 120), (170, 66)) + guide(pt(P, "ankle_r", 0, 6), pt(P, "wr_r", 0, -8))
          + mk(pt(P, "wr_r", 22, -2), 5) + mk(pt(P, "pelvis", -20, 10), 7))
    s, P = kpanel("front", 105, j1, (), sp_db, s=S, ghost=j0)
    k3 = s + mk(pt(P, "ankle_l", 20, -6), 3) + mk(pt(P, "wr_l", 20, 4), 5)
    bad = dict(SP_UP, torso=107, head=6, thigh=-80, shin=-93, hx=-6)
    jb = sp_fix(full(bad), SP_ANK)
    s, P = kpanel("side", 100, jb, (), sp_db, s=S)
    k4 = (s + cross(180, 64) + arrow(pt(P, "pelvis", 36, -10), pt(P, "pelvis", 14, -2), curve=6, w=2.5)
          + mk(pt(P, "pelvis", 48, -16), "!9"))
    DEBUG["gym-standing-press"] = [("sp", Js, ["side", "front"], [], sp_db, [("ankle_r", SP_ANK[1], 0.5)])]
    return sheet("哑铃推举（站姿）", [("侧面", a1), ("正面", a2)],
                 [("起始：哑铃在肩上", k1), ("推到头顶，身体一条直线", k2), ("正面：从肩推到头顶", k3), ("错误：腰向前拱", k4)],
                 [("准备", [(1, "上铃：哑铃垂在身体两侧，先像弯举一样弯到肩上"), (2, "掌心朝前（或相对），哑铃停在肩上"),
                          (3, "双脚与髋同宽站立")]),
                  ("做法", [(4, "核心收紧、屁股夹紧，防止腰往前塌"), (5, "哑铃从肩推到头顶"), (6, "慢慢降回肩部")]),
                  ("要点", [(7, "自查：推起来时腰没有往前拱，身体是一条直线"), (8, "练到肩、核心")]),
                  ("常见错误", [("!9", "腰向前拱成弓形 → 收紧核心、夹紧屁股，或改回坐姿肩推")]),
                  ("呼吸节奏", "呼气，推起约 1 秒 → 吸气，慢慢降回肩部约 2 秒；不憋气。")],
                 note="重量比坐姿肩推轻一档（站着更难稳）。做不了：改坐姿肩推（B3）。腰疼：换坐姿肩推；肩疼：掌心相对、只推到头顶前方。"
                      "推不动了：把哑铃往身体两侧放低、松手落地，松手前先看一眼旁边有没有人。")


# ======================================================================== D4 农夫行走
FW_HALF, FW_LIFT, FW_Z = 22, 9, 9
FW_STRIDE = 2 * FW_HALF / STANCE_FR          # 一个步态周期身体前进的距离
FW_N = 14                                     # 帧数（约 1.2 秒走两步）
FW_BASE = dict(torso=90, head=0, uarm=-90, farm=-90, uarm_ab=11, farm_ab=5, foot_out=6, up=0)


def fw_fix(q, anc):
    ph = q["ph"]
    sw = 4 * math.cos(2 * math.pi * ph)
    q2 = dict(q, uarm=-90 - sw, farm=-90 - sw, uarm_l=-90 + sw, farm_l=-90 + sw)
    J = body(q2, anc)
    J = gait(J, ph, FW_HALF, FW_LIFT, FW_Z)
    J["scroll"] = (ph * FW_STRIDE, 50, 0)
    return J


def fw_db(J):
    return db_segs(J["wr_r"], (1, 0, 0), 8) + db_segs(J["wr_l"], (1, 0, 0), 8)


HAND = 8      # 手腕到握把中心（地上的哑铃：手掌包住握把，画一小段"手"连到握把）


def floor_db(J, hs):
    out = []
    for h, side in zip(hs, ("r", "l")):
        out += db_segs(h, (1, 0, 0), 8)
        out.append((J["wr_" + side], h, INK, 5))
    return out


def farmer_walk():
    fr = []
    for i in range(FW_N):
        ph = i / float(FW_N)
        fr.append((full(dict(FW_BASE, ph=ph)), ("pelvis", (0, pelvis_y(ph, FW_HALF, FW_Z), 0))))
    tot = FW_N / float(FPS)
    Js = with_breath(frames_to_J(fr, fw_fix), ["自然呼吸"] * len(fr))      # 走路全程自然呼吸
    D = FW_STRIDE / 2                         # 刻度间距：一个周期正好滚过两格，循环无跳动
    marks = scroll_marks(10, -5 * D, 5 * D, None, lambda x: 0.0, 0, 0, L=12, col="#9ca3af", w=3)
    a1 = (floor("side", 20, 400, GA) + animate_prop(Js, tot, "side", 210, GA, marks) + animate(Js, tot, "side", 210, GA, breath_at=BREATH_AT)
          + animate_prop(Js, tot, "side", 210, GA, fw_db) + play_badge(355, 26))
    a2 = apanel("front", 210, Js, tot, (), fw_db)
    S, X = 0.85, 105
    # 1 蹲下抓起：像深蹲一样，背挺直
    pk = plant(dict(torso=45, head=-4, thigh=20, thigh_ab=22, shin=-118, foot_out=14), "shin_ab", 17, lo=-30, hi=60)
    pj = body(pk, ("ankle_r", (0, 4, 17)))
    dbp = []
    for side, sg in (("r", 1), ("l", -1)):
        h = (pj["ankle_" + side][0] + 6, 9, sg * 33)        # 哑铃在脚两侧、两膝外面
        pj = ik(pj, "arm_" + side, (h[0], h[1] + HAND, h[2]), (0, 0.2, sg))
        dbp.append(h)
    pmake = lambda J: floor_db(J, dbp)  # noqa: E731
    stand = body(dict(FW_BASE), ("ankle_r", (0, 4, 10)))
    # 正面看最清楚：屈膝蹲下、膝盖朝脚尖，双臂在两膝外侧垂下抓住脚两侧的哑铃（和侧面的"弯腰拿"一眼能分开）。
    # 侧面看手臂会被腿挡住、腿折成一团，所以不用侧面。
    s, P = kpanel("front", 100, pj, (), pmake, s=1.15, gy=226)
    k1 = (s + arrow((190, 196), (190, 116)) + guide(P["knee_r"], P["toe_r"]) + guide(P["knee_l"], P["toe_l"])
          + mk(pt(P, "wr_l", 22, 6), 1) + mk(pt(P, "head", 0, -30), 2))
    jw = Js[3]
    s, P = kpanel("front", X, jw, (), fw_db, s=S)
    k2 = (s + guide(pt(P, "sh_r", -26, 0), pt(P, "sh_l", 26, 0)) + mk(pt(P, "sh_l", 28, -16), 8)
          + mk(pt(P, "wr_r", -22, 0), 3))
    bq = dict(FW_BASE, ph=0.15, lean=-9, head=4, uarm_ab=4, farm_ab=0, uarm_ab_l=20, farm_ab_l=12)
    jb = fw_fix(full(bq), ("pelvis", (0, 85, 0)))
    jb = shrug(jb, 7, 0, sides=("_l",))
    for side in ("r", "l"):
        d = _sub(jb["wr_" + side], jb["el_" + side])
        jb = ik(jb, "arm_" + side, _add(jb["sh_" + side], (0, -58, (1 if side == "r" else -1) * (9 if side == "r" else 20))), (0, 0, 1 if side == "r" else -1))
    s, P = kpanel("front", X, jb, (), fw_db, s=S)
    k3 = (s + cross(180, 64) + guide(pt(P, "sh_r", -26, 0), pt(P, "sh_r", 70, 0), col=ACC)
          + mk(pt(P, "sh_l", 24, -16), "!10"))
    bend = dict(torso=-40, head=-14, thigh=-98, shin=-88, thigh_ab=4, shin_ab=0, foot_out=8)
    bj = body(bend, ("ankle_r", (0, 4, 12)))
    bdb = []
    for side, sg in (("r", 1), ("l", -1)):
        h = (bj["ankle_" + side][0] + 12, 9, sg * 22)
        bj = ik(bj, "arm_" + side, (h[0], h[1] + HAND, h[2]), (-1, 0, sg * 0.3))
        bdb.append(h)
    bmake = lambda J: floor_db(J, bdb)  # noqa: E731
    s, P = kpanel("side", 100, bj, (), bmake, s=S)
    k4 = s + cross(180, 64) + mk(pt(P, "chest", -4, -28), "!11")
    reach = [_len(_sub(pj["wr_r"], _add(dbp[0], (0, HAND, 0)))), _len(_sub(bj["wr_r"], _add(bdb[0], (0, HAND, 0))))]
    DEBUG["gym-farmer-walk"] = [("fw", Js, ["side", "front"], [], lambda J: fw_db(J) + marks(J), []),
                                ("reach", [], [], [], None, reach)]
    return sheet("农夫行走", [("侧面", a1), ("正面", a2)],
                 [("正面：蹲下抓起两侧的哑铃", k1), ("正面：两肩一样高", k2), ("错误：耸肩、身体歪", k3), ("错误：弯腰拿", k4)],
                 [("准备", [(1, "哑铃放在脚两侧"), (2, "像深蹲一样蹲下去抓住，背挺直站起来")]),
                  ("做法", [(3, "双手各提一个哑铃，自然垂在身侧"), (4, "挺胸沉肩、核心收紧"), (5, "正常步伐往前走"),
                          (6, "找一段空地来回走，转身时放慢，看着前面别撞到人"), (7, "走完蹲下放下，再休息")]),
                  ("要点", [(8, "照镜子走：两肩一样高，身体不往一边歪"), (9, "练到握力、核心、斜方肌")]),
                  ("常见错误", [("!10", "耸肩、身体左右歪 → 挺胸沉肩，歪了就换轻一档"),
                            ("!11", "弯腰拿、弯腰放 → 像深蹲一样蹲下去拿、放")]),
                  ("呼吸节奏", "吸气，蹲下抓住哑铃 → 呼气，站起来约 1–2 秒 → 走的时候自然呼吸，大约 2 步吸、2 步呼，用平时走路的步子，不用赶 → 吸气，蹲下放铃；不憋气。")],
                 note="选重量：走到最后握力有点吃紧，但身体不歪。做不了：换轻一档，或者每组少走一会儿。"
                      "腰疼：马上蹲下放下，换轻的；手腕、手肘疼：换轻的。")


# ======================================================================== D5 跑步机坡度快走
TM_INC = 6.0
TM_X1, TM_X2, TM_H = -66, 74, 14          # 跑带后端、前端（相对人的骨盆）、后端高度
TM_HALF, TM_LIFT, TM_Z = 22, 8, 8
TM_STRIDE = 2 * TM_HALF / STANCE_FR
TM_N = 13
TM_RAIL = 125                             # 扶手高度
TM_PX = -14                               # 人站在跑带中间偏后
TM_BASE = dict(torso=87, head=0, uarm_ab=8, farm_ab=4, foot_out=4)


def tm_deck(inc):
    k = math.tan(math.radians(inc))
    return lambda x: TM_H + (x - TM_X1) * k


def tm_machine(inc):
    d = tm_deck(inc)
    base, front = [], []
    for z in (-24, 24):
        base += [((TM_X1, d(TM_X1), z), (TM_X2, d(TM_X2), z)), ((TM_X1, d(TM_X1) - 10, z), (TM_X2, d(TM_X2) - 10, z)),
                 ((TM_X1, d(TM_X1), z), (TM_X1, d(TM_X1) - 10, z)), ((TM_X2, d(TM_X2), z), (TM_X2, d(TM_X2) - 10, z))]
        base += [((TM_X1 + 6, 0, z), (TM_X1 + 6, d(TM_X1 + 6) - 10, z)), ((TM_X2 - 6, 0, z), (TM_X2 - 6, d(TM_X2 - 6) - 10, z))]
        sz = z * 1.25
        base += [((TM_X1 + 4, d(TM_X1 + 4) - 1, sz), (TM_X2 - 4, d(TM_X2 - 4) - 1, sz))]       # 两侧边条
        top = (TM_X2 + 6, 140, z)
        front += [((TM_X2 - 2, d(TM_X2 - 2), z), top), ((TM_X2 + 3, TM_RAIL, z), (TM_X2 - 26, TM_RAIL, z))]   # 立柱、扶手
    base += [((TM_X1, d(TM_X1), -24), (TM_X1, d(TM_X1), 24)), ((TM_X2, d(TM_X2), -24), (TM_X2, d(TM_X2), 24))]
    front += box3d(TM_X2 + 2, TM_X2 + 12, 136, 152, -26, 26)
    return base, front


def tm_fix(q, anc, inc=TM_INC):
    ph = q["ph"]
    c = math.cos(2 * math.pi * ph)
    ua, ul = -90 - 24 * c, -90 + 24 * c
    q2 = dict(q, uarm=ua, farm=ua + 70, uarm_l=ul, farm_l=ul + 70)
    J = body(q2, anc)
    J = gait(J, ph, TM_HALF, TM_LIFT, TM_Z, deck=tm_deck(inc), foot_add=inc)
    J["scroll"] = (ph * TM_STRIDE, 50, 0)
    return J


def tm_clip(J):
    p = _add(J["pelvis"], (6, 6, 8))
    return [((TM_X2 + 4, 142, 6), p, "#f59e0b", 2), (p, _add(p, (1, 2, 0)), "#f59e0b", 6)]


def treadmill():
    d = tm_deck(TM_INC)
    fr = []
    for i in range(TM_N):
        ph = i / float(TM_N)
        fr.append((full(dict(TM_BASE, ph=ph)), ("pelvis", (TM_PX, pelvis_y(ph, TM_HALF, TM_Z, TM_PX, d), 0))))
    tot = TM_N / float(FPS)
    Js = with_breath(frames_to_J(fr, tm_fix), ["自然呼吸"] * len(fr))      # 快走全程自然呼吸
    base, front = tm_machine(TM_INC)
    D = TM_STRIDE / 4
    nm = int((TM_X2 - TM_X1 - 8) // D)
    marks = scroll_marks(nm, TM_X1 + 4, TM_X1 + 4 + nm * D, None, lambda x: d(x) + 0.5, -18, 18, L=0.01, col="#9ca3af", w=2.5)

    def belt(J):
        return marks(J) + tm_clip(J)
    a1 = apanel("side", 200, Js, tot, [(base, PROP), (front, PROP)], belt, s=1.0, breath=True)
    a2 = apanel("q34", 205, Js, tot, [(base, PROP), (front, PROP_LIGHT)], belt, near=90, far=-80, gy=236)
    S = 0.8
    # 1 上去前：站在两侧边条上、夹安全夹（坡度 0）
    b0, f0 = tm_machine(0)
    d0 = tm_deck(0)
    q1 = plant(dict(torso=90, head=0, thigh=-90, thigh_ab=12, shin=-90, uarm=-80, farm=-60, foot_out=6), "shin_ab", 30)
    j1 = body(q1, ("ankle_r", (TM_PX - 4, d0(TM_PX - 4) + 4, 30)))
    s, P = kpanel("side", 125, j1, [(b0, PROP), (f0, PROP)], tm_clip, s=S)
    k1 = s + mk(pt(P, "toe_r", 16, -14), 1) + mk(pt(P, "pelvis", -24, 6), 2)
    jw = Js[2]
    s, P = kpanel("side", 125, jw, [(base, PROP), (front, PROP)], tm_clip, s=S)
    k2 = s + mk(pt(P, "wr_r", -18, 12), 4) + mk(pt(P, "head", -28, 2), 8)
    bx = 28                                  # 抓扶手时人往前凑、身体往后坐
    qb = full(dict(TM_BASE, ph=0.2, torso=99, head=4))
    jb = tm_fix(qb, ("pelvis", (bx, pelvis_y(0.2, TM_HALF, TM_Z, bx, d) - 3, 0)))
    grip = []
    for side, sg in (("r", 1), ("l", -1)):
        g = (TM_X2 - 22, TM_RAIL, sg * 24)
        jb = ik(jb, "arm_" + side, g, (-0.3, -1, sg * 0.5))
        grip.append(_len(_sub(jb["wr_" + side], g)))
    s, P = kpanel("side", 125, jb, [(base, PROP), (front, PROP)], tm_clip, s=S)
    k3 = s + cross(36, 64) + mk(pt(P, "wr_r", 20, -22), "!11")
    DEBUG["gym-treadmill"] = [("tm", Js, ["side", "q34"], base + front, belt, []), ("grip", [], [], [], None, grip)]
    return sheet("跑步机坡度快走", [("侧面", a1), ("斜前方", a2)],
                 [("上去前：站边条、夹安全夹", k1), ("坡度快走，手不扶扶手", k2), ("错误：抓着扶手走坡度", k3)],
                 [("准备", [(1, "上去之前先站在两侧的边条上"), (2, "把带绳子的安全夹夹在衣服上"),
                          (3, "从最低速启动，走稳了再加速度、加坡度")]),
                  ("做法", [(4, "坡度快走，手不抓扶手"), (5, "第 1 周坡度从低处开始，能连贯说话再每次往上加一点"),
                          (6, "下来前先把坡度降回 0、速度降到最低"), (7, "按停止键，等皮带停稳再下")]),
                  ("要点", [(8, "强度：能连贯说话，但没法唱歌"), (9, "吃降压药或控制心率的药：只看说话测试"),
                          (10, "新手前两周不建议跑步，坡度快走对膝盖友好得多")]),
                  ("常见错误", [("!11", "抓着扶手走坡度 → 等于没爬坡；要扶着才站得稳，说明坡度太高，降下来")]),
                  ("呼吸节奏", "跟着步子自然呼吸：前 2–3 分钟呼吸平稳，之后比平时快、有点喘，但一直能连贯说话（说话测试）。喘到说不成句，就降坡度或速度；不憋气。")],
                 note="膝盖不舒服：降低坡度，或者换椭圆机。椭圆机：踏板停稳时扶着固定扶手上、下，脚全程踩实踏板，身体直立别往前趴。"
                      "划船机：先蹬腿→上身微微后倒→手拉到肚脐，回去反过来；呼气，蹬腿往后拉约 1 秒 → 吸气，送回去约 2 秒；拿不准就选椭圆机。")


FIGS = {
    "gym-lat-pulldown": ("高位下拉", lat_pulldown),
    "gym-low-cable-row": ("龙门架低位划船", low_cable_row),
    "gym-seated-row": ("坐姿划船", seated_row),
    "gym-face-pull": ("面拉", face_pull),
    "gym-goblet-squat": ("高脚杯深蹲", goblet_squat),
    "gym-cs-row": ("支撑划船（胸靠斜凳）", cs_row),
    "gym-standing-press": ("哑铃推举（站姿）", standing_press),
    "gym-farmer-walk": ("农夫行走", farmer_walk),
    "gym-treadmill": ("跑步机坡度快走", treadmill),
}
