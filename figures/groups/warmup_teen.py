"""13–17 岁：热身第 2 步动态激活 + A / B / C 日拉伸（v1.8：3D 火柴人，每格两个小视角动图）。
原文：content/teen/warmup.md（文字以它为准）；跪地垫毛巾、膝盖下方骨头疼的处理见 content/teen/moves.md 开头。
图号：wu-a13-activate、st-a13-a、st-a13-b、st-a13-c。

库里没有、在本文件里补的本地函数：
  _add_mid / anim / _Spine：躯干中点 'mid'（参数 bend：正 = 拱背，负 = 塌背），画的时候临时把躯干折线换成
      pelvis → mid → chest → neck，猫牛式才能拱背 / 塌背；画完马上还原，不影响别的组。
  _carry_arms：上身转体（twist）时让手臂跟着肩膀一起转（库里 twist 只转肩膀点，手臂方向不变）。
  _step_target：迈步时脚走一条小弧线（不擦地）。
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import figures3d as F3  # noqa: E402
from figures3d import (body, full, ik, fit, plant, timeline, frames_to_J, animate, prop3d, box3d, floor,  # noqa: E402,F401
                       draw, play_badge, small, collection, mk, wall3d, door3d, PROP_LIGHT, SEG, FPS,
                       _rot, _add, _sub, _norm, _len, _lerp, _ease)
from figures import ACC, OK, PROP  # noqa: E402

S = 0.62          # 小视角缩放
GY = 205          # 格内地面 y（格高 230）
XL, XR = 105, 315  # 左半格 / 右半格的人体中心
TY = 125           # 俯视图的中线 y
LIFT = {"q34": 14, "front": 16, "back": 14}      # 右半格这些视角的地面上移量（别压住视角名）
DEBUG = {}        # 名字 → (Js, [视角])，自检脚本用来画逐帧条带

# ---------------------------------------------------------------- 本地小工具


class _Spine(object):
    """临时让躯干多一个中点（拱背 / 塌背）。"""

    def __init__(self, on):
        self.on = on

    def __enter__(self):
        if self.on:
            self.old = F3.CHAINS["trunk"]
            F3.CHAINS["trunk"] = ["pelvis", "mid", "chest", "neck"]

    def __exit__(self, *a):
        if self.on:
            F3.CHAINS["trunk"] = self.old


def _add_mid(J, bend):
    p, c = J["pelvis"], J["chest"]
    t = _norm(_sub(c, p))
    back = (-t[1], t[0], 0.0)            # 躯干在矢状面里的"背的方向"
    m = _add(_add(p, _sub(c, p), 0.5), back, bend)
    J = dict(J)
    J["mid"] = m
    return J


def anim(Js, tot, view, X0, gy=GY, s=S):
    with _Spine("mid" in Js[0]):
        return animate(Js, tot, view, X0, gy, s)


def drw(J, view, X0, gy=GY, s=S, ghost=False):
    with _Spine("mid" in J):
        return draw(J, view, X0, gy, s, ghost)


def _carry_arms(J, twist):
    """上身转体时手臂跟着转：肘、腕绕躯干轴转同样的角度。"""
    if not twist:
        return J
    J = dict(J)
    ax = _norm(_sub(J["chest"], J["pelvis"]))
    for sd in ("_r", "_l"):
        sh, el, wr = J["sh" + sd], J["el" + sd], J["wr" + sd]
        el2 = _add(sh, _rot(_sub(el, sh), ax, -twist))
        wr2 = _add(el2, _rot(_sub(wr, el), ax, -twist))
        J["el" + sd], J["wr" + sd] = el2, wr2
    return J


def _step_target(a, b, t, lift=12.0):
    p = _lerp(a, b, t)
    return (p[0], p[1] + lift * math.sin(math.pi * max(0.0, min(1.0, t))), p[2])



def coll(title, cells, **kw):
    """collection() 前先把条目按顺序重新编号（"!" 开头的错误条目保持红色）。"""
    n, out = 0, []
    for name, svg, items in cells:
        its = []
        for num, text in items:
            n += 1
            its.append(("!%d" % n if str(num).startswith("!") else n, text))
        out.append((name, svg, its))
    return collection(title, out, **kw)

def manual(seq, fps=FPS):
    """直接给逐帧参数（绕圈类动作用，角度一路加上去，首尾无缝）。seq: [(参数, 锚点)]。"""
    return [(full(q), a) for q, a in seq], len(seq) / float(fps)


def ring(cx, cy, r, col=ACC):
    return ('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="none" stroke="%s" stroke-width="2" stroke-dasharray="4 4" opacity="0.8"/>'
            % (cx, cy, r, col))


def views2(Js, tot, v2, lab2, xl=XL, xr=XR, props=(), over_l="", over_r="", s=S, near=40, far=-60):
    """格内两个小视角：左 = 侧面，右 = v2。props: [(3D 线段, 第二视角里是否画浅色)]。"""
    # 右半格的地面 / 中线：俯视用 TY；斜前方整体上移，近处地面别压住底部视角名（v1.8 审图后修）
    gy2 = TY if v2 == "top" else GY - LIFT.get(v2, 0)
    left = floor("side", 14, 204, GY)
    right = "" if v2 == "top" else floor(v2, 216, 406, gy2, X0=xr, near=near, far=far, s=s)
    for segs, light in props:
        left += prop3d(segs, "side", xl, GY, s=s, w=3)
        right += prop3d(segs, v2, xr, gy2, s=s, col=PROP_LIGHT if light else PROP, w=3)
    left += anim(Js, tot, "side", xl, GY, s) + over_l
    right += anim(Js, tot, v2, xr, gy2, s) + over_r
    sep = '<line x1="210" y1="40" x2="210" y2="%d" stroke="#e5e7eb" stroke-width="1.5" stroke-dasharray="4 4"/>' % (GY + 4)
    labs = small(xl, GY + 16, "侧面", anchor="middle") + small(xr, GY + 16, lab2, anchor="middle")
    return left + right + sep + labs + play_badge(355, 26)


def P(J, view, X0, s=S):
    return F3.project(J, view, X0, GY, s)


# ---------------------------------------------------------------- 共用姿势
STAND = dict(torso=90, uarm=-90, uarm_ab=6, farm=-90, farm_ab=4, thigh=-90, thigh_ab=3, shin=-90, shin_ab=3, foot_out=10)
ANK_R = ("ankle_r", (0, 4, 15))
TOWEL = box3d(-9, 9, 0, 2.5, -24, 24)          # 跪姿时膝盖下的毛巾（以膝盖为原点）


def _towel_at(x, z=0.0, half=24):
    return box3d(x - 9, x + 9, 0, 2.5, z - half, z + half)


# 四足跪姿：躯干接近水平，大腿竖直，小腿和脚背平放在地上；手在肩膀正下方
KNEE_Q = ("knee_r", (0, 5, 13))
_Q0 = dict(torso=13, head=-4, uarm=-90, uarm_ab=6, farm=-90, farm_ab=0, thigh=-90, thigh_ab=3, shin=180, shin_ab=0,
           foot=180, foot_out=0, bend=0)
QUAD = fit(_Q0, KNEE_Q, "torso", lambda J: J["wr_r"][1], 3.0, -10, 40)


def quad_fix(q, anc):
    return _add_mid(body(q, anc), q.get("bend", 0))


# ================================================================ 热身：动态激活

def m_arm_circle():
    """手臂大绕环：向前绕两圈、向后绕两圈（只演示方向，不代表次数）。"""
    seq = []
    n = 14                                   # 每圈帧数（约 1.2 秒一圈）
    for i in range(2 * n):                   # 向前绕：角度一路往上加
        a = -90 + 360.0 * i / n
        seq.append((dict(STAND, uarm=a, farm=a, uarm_ab=10, farm_ab=0), ANK_R))
    for k in range(4):
        seq.append((dict(STAND, uarm=-90, farm=-90, uarm_ab=10, farm_ab=0), ANK_R))
    for i in range(2 * n):                   # 向后绕：角度一路往下减
        a = -90 - 360.0 * i / n
        seq.append((dict(STAND, uarm=a, farm=a, uarm_ab=10, farm_ab=0), ANK_R))
    for k in range(4):
        seq.append((dict(STAND, uarm=-90, farm=-90, uarm_ab=10, farm_ab=0), ANK_R))
    fr, tot = manual(seq)
    Js = frames_to_J(fr)
    DEBUG["arm_circle"] = (Js, ["side", "q34"])
    p = P(Js[0], "side", XL)
    over = ring(p["sh_r"][0], p["sh_r"][1], 60 * S)
    return views2(Js, tot, "q34", "斜前方", over_l=over)


# 弓步转体：右脚向前迈（近侧），左脚不动（锚点左脚尖），上身转向右（前腿）一侧
_LT_ST = dict(STAND, uarm=-75, uarm_ab=12, farm=5, farm_ab=-55, thigh_ab=3, foot_out=6, foot_out_l=6, st=0.0, twist=0)
TOE_L = ("toe_l", body(_LT_ST, ("ankle_l", (0, 4, -15)))["toe_l"])
_LT_LG = dict(_LT_ST, thigh_l=-100, shin_l=-165, foot_l=-45, st=1.0)
_LT_TW = dict(_LT_LG, twist=45)
_FOOT0 = body(_LT_ST, TOE_L)["ankle_r"]
_FOOT1 = (_FOOT0[0] + 84, 4.0, _FOOT0[2])


def lt_fix(q, anc):
    J = body(q, anc)
    J = ik(J, "leg_r", _step_target(_FOOT0, _FOOT1, q["st"], 14), (1, 0.4, 0))
    J["toe_r"] = _add(J["ankle_r"], (SEG["foot"] * math.cos(math.radians(6)), 0, SEG["foot"] * math.sin(math.radians(6))))
    return _carry_arms(J, q["twist"])


def m_lunge_twist():
    fr, tot = timeline([(_LT_ST, TOE_L, 0.9, 0.3), (_LT_LG, TOE_L, 0.8, 0.2), (_LT_TW, TOE_L, 0.8, 0.4),
                        (_LT_LG, TOE_L, 0.9, 0.1)])
    Js = frames_to_J(fr, lt_fix)
    DEBUG["lunge_twist"] = (Js, ["side", "front"])
    return views2(Js, tot, "front", "正面", xl=78, xr=315)


# 慢速徒手深蹲（同参考实现的站距和姿势）
STANCE = 19
ANK_SQ = ("ankle_r", (0, 4, STANCE))
SQ_UP = plant(dict(torso=90, uarm=0, farm=0, uarm_ab=4, farm_ab=0, thigh=-90, thigh_ab=6, shin=-90, foot_out=15), "shin_ab", STANCE)
SQ_DN = plant(dict(torso=50, head=-14, uarm=-2, farm=-2, uarm_ab=4, farm_ab=0, thigh=-12, thigh_ab=16, shin=-116, foot_out=15),
              "shin_ab", STANCE)


def m_squat():
    fr, tot = timeline([(SQ_UP, ANK_SQ, 2.0, 0.5), (SQ_DN, ANK_SQ, 2.0, 0.4)])
    Js = frames_to_J(fr)
    DEBUG["squat"] = (Js, ["side", "front"])
    return views2(Js, tot, "front", "正面", xl=100)


# 猫牛式
CAT = dict(QUAD, bend=13, head=-38)
COW = dict(QUAD, bend=-9, head=22)


def m_cat_cow(xl=88, xr=300):
    fr, tot = timeline([(CAT, KNEE_Q, 2.0, 0.6), (COW, KNEE_Q, 2.0, 0.6)])
    Js = frames_to_J(fr, quad_fix)
    DEBUG["cat_cow"] = (Js, ["side", "q34"])
    kn = Js[0]["knee_r"]
    return views2(Js, tot, "q34", "斜前方", xl=xl, xr=xr, props=[(_towel_at(kn[0]), False)])


# A 日落地练习：踮脚站直 → 快速屈髋屈膝落成半蹲，定住 2 秒
_LD_ST = plant(dict(STAND, thigh_ab=5, foot_out=12), "shin_ab", 16)
TOE_LD = ("toe_r", body(_LD_ST, ("ankle_r", (0, 4, 16)))["toe_r"])
_LD_TIP = dict(_LD_ST, foot=-52, foot_l=-52)
_LD_HALF = plant(dict(_LD_ST, torso=62, head=-10, uarm=-45, farm=-35, thigh=-38, thigh_ab=10, shin=-112, foot=0), "shin_ab", 16)


def m_land():
    fr, tot = timeline([(_LD_ST, TOE_LD, 0.8, 0.4), (_LD_TIP, TOE_LD, 0.3, 0.6), (_LD_HALF, TOE_LD, 1.1, 2.0)])
    Js = frames_to_J(fr)
    DEBUG["land"] = (Js, ["side", "front"])
    return views2(Js, tot, "front", "正面", xl=95)


# 手腕准备 1：双手十指交叉绕腕
_WR_ST = dict(STAND, uarm=-60, uarm_ab=20, farm=20, farm_ab=-40)


def m_wrist_circle():
    J0 = body(_WR_ST, ANK_R)
    c0 = (J0["chest"][0] + 26, J0["chest"][1] - 22, J0["chest"][2])
    seq, n = [], 12
    for i in range(3 * n):
        a = 2 * math.pi * i / n * (1 if i < 1.5 * n else -1)
        seq.append((dict(_WR_ST, ph=a), ANK_R))

    def fix(q, anc):
        J = body(q, anc)
        a = q["ph"]
        t = (c0[0] + 4 * math.cos(a), c0[1] + 6 * math.sin(a), c0[2] + 5 * math.cos(a))
        J = ik(J, "arm_r", (t[0], t[1], t[2] + 2), (-0.3, -1, 1))
        J = ik(J, "arm_l", (t[0], t[1], t[2] - 2), (-0.3, -1, -1))
        return J
    fr, tot = manual(seq)
    Js = frames_to_J(fr, fix)
    DEBUG["wrist_circle"] = (Js, ["side", "front"])
    ps, pf = P(Js[0], "side", XL), P(Js[0], "front", XR)
    return views2(Js, tot, "front", "正面", over_l=ring(ps["wr_r"][0], ps["wr_r"][1] - 2, 9),
                  over_r=ring(pf["wr_r"][0] + 1, pf["wr_r"][1] - 2, 10))


# 手腕准备 2：四足跪姿，手掌撑地，身体慢慢前后摇（膝、手都不动）
_W_FIX = body(QUAD, KNEE_Q)
WR_PTS = {"_r": _W_FIX["wr_r"], "_l": _W_FIX["wr_l"]}


def rock_fix(q, anc):
    qq = fit(q, anc, "torso", lambda J: _len(_sub(J["sh_r"], WR_PTS["_r"])), 59.0, -25, 40, it=18)
    J = body(qq, anc)
    J = ik(J, "arm_r", WR_PTS["_r"], (-1, 0, 0.2))
    J = ik(J, "arm_l", WR_PTS["_l"], (-1, 0, -0.2))
    return _add_mid(J, 0)


def m_rock():
    fw = dict(QUAD, thigh=-68, thigh_l=-68, head=-8)
    bk = dict(QUAD, thigh=-104, thigh_l=-104, head=-2)
    fr, tot = timeline([(fw, KNEE_Q, 1.4, 0.5), (bk, KNEE_Q, 1.4, 0.3)])
    Js = frames_to_J(fr, rock_fix)
    DEBUG["rock"] = (Js, ["side", "q34"])
    return views2(Js, tot, "q34", "斜前方", xl=88, xr=300)


def wu_a13_activate():
    cells = [
        ("1 手臂大绕环", m_arm_circle(),
         [(1, "站直，双臂伸直画大圈"), (2, "先向前绕，再向后绕"), (0, "呼吸：跟着画圈自然呼吸，大约画一圈吸、一圈呼；一圈约 1–2 秒")]),
        ("2 弓步转体", m_lunge_twist(),
         [(3, "向前迈一步成弓步，前膝对着脚尖"), (4, "上身（不是髋）转向前腿一侧，再转回来"),
          (5, "收腿站好，换另一条腿"), (0, "呼吸：迈步成弓步时自然呼吸 → 呼气，上身转过去（约 1 秒）→ 吸气，转回来、收腿（约 1–2 秒）")]),
        ("3 徒手深蹲（慢）", m_squat(),
         [(6, "屁股向后下坐，膝盖对着脚尖"), (7, "慢慢蹲到自己舒服的深度"), (8, "全脚掌踩稳，慢慢站起来"), (0, "呼吸：吸气，蹲下（约 2 秒）→ 呼气，站起（约 2 秒）")]),
        ("4 猫牛式", m_cat_cow(),
         [(9, "四足跪姿，膝盖下垫毛巾"), (10, "慢慢拱背，呼气"), (11, "慢慢塌背，吸气"),
          (12, "塌背时腰疼，就只做拱背那一半")]),
        ("5 A 日：落地练习", m_land(),
         [(13, "踮脚站直"), (14, "快速屈髋屈膝，落成半蹲"), (15, "膝盖对着脚尖，定住 2 秒"), (0, "呼吸：吸气，快速落成半蹲 → 定住 2 秒，自然呼吸、不要憋气 → 呼气，站直踮脚")]),
        ("6 B、C 日：手腕准备（一）", m_wrist_circle(),
         [(16, "双手十指交叉"), (17, "绕手腕画圈，两个方向都绕"), (0, "呼吸：绕腕时自然呼吸")]),
        ("7 B、C 日：手腕准备（二）", m_rock(),
         [(18, "四足跪姿，手掌撑地"), (19, "手和膝盖不动，身体慢慢往前、往后摇"), (0, "呼吸：呼气，身体往前移（约 1–2 秒）→ 吸气，往后坐回（约 1–2 秒）")]),
    ]
    return coll("热身第 2 步：动态激活", cells, sub="13–17 岁 · 按顺序做，A 日做 5，B、C 日做 6、7",
                      note="跪地的动作膝盖下垫折叠的毛巾；膝盖下方那块骨头一跪就疼，就换不跪的做法或者跳过。")


# ================================================================ A 日（下肢）拉伸

# 站姿股四头：左手扶前面的墙，右手抓右脚背拉向屁股；两膝并拢、膝盖朝下
_QD_ST = dict(STAND, thigh_ab=0, shin_ab=0, thigh_ab_l=0, shin_ab_l=0, shin_l=-90, foot_l=0, uarm_l=-10, farm_l=-10, uarm_ab_l=8, farm_ab_l=0, grab=0.0)
ANK_QL = ("ankle_l", (0, 4, -10))
_QD_UP = dict(_QD_ST, shin=-262, foot=-200, grab=1.0)
_QD_J0 = body(_QD_ST, ANK_QL)
WALL_X = _QD_J0["sh_l"][0] + 50
HAND_WALL_L = (WALL_X, _QD_J0["sh_l"][1] - 4, _QD_J0["sh_l"][2] - 4)


def quad_st_fix(q, anc):
    J = body(q, anc)
    J = ik(J, "arm_l", HAND_WALL_L, (0, -1, -0.4))
    g = q["grab"]
    if g > 0:
        nat = J["wr_r"]
        tgt = _add(J["ankle_r"], (-3, 2, 0))
        k = min(1.0, g * 1.25)
        J = ik(J, "arm_r", _lerp(nat, tgt, k), (0.2, -1, 0.6))
    return J


def m_quad_stretch():
    fr, tot = timeline([(_QD_ST, ANK_QL, 2.0, 0.6), (_QD_UP, ANK_QL, 1.4, 2.0)])
    Js = frames_to_J(fr, quad_st_fix)
    DEBUG["quad"] = (Js, ["side", "back"])
    wall = wall3d(WALL_X, h=190, half_w=45)
    return views2(Js, tot, "back", "背面", xl=88, props=[(wall, False)])


# 坐姿大腿后侧：坐在垫子上，右腿伸直，左腿弯曲；背挺直，从髋部往前倾
PEL_S = ("pelvis", (0, 7, 0))
_HM_UP = dict(torso=92, head=0, uarm=-80, uarm_ab=14, farm=-60, farm_ab=0, thigh=0, thigh_ab=3, shin=0, shin_ab=0, foot=88,
              foot_out=0, thigh_l=0, thigh_ab_l=58, shin_l=180, shin_ab_l=-78, foot_l=150, foot_out_l=0)
_HM_DN = dict(_HM_UP, torso=48, head=-6, uarm=-30, farm=-22)


def m_hams():
    fr, tot = timeline([(_HM_UP, PEL_S, 2.0, 0.6), (_HM_DN, PEL_S, 1.6, 2.0)])
    Js = frames_to_J(fr)
    DEBUG["hams"] = (Js, ["side", "q34"])
    mat = box3d(-40, 110, 0, 1.5, -40, 30)
    return views2(Js, tot, "q34", "斜前方", xl=70, xr=290, props=[(mat, False)])


# 弓步拉髋前侧：右膝在后跪地（垫毛巾），左脚在前；稍微收屁股，髋往前送
KNEE_H = ("knee_r", (0, 5, 10))
_HF_A = dict(torso=90, head=0, uarm=-90, farm=-90, thigh=-92, thigh_ab=0, shin=180, shin_ab=0, foot=180, foot_out=0,
             thigh_l=-8, thigh_ab_l=0, shin_l=-90, shin_ab_l=0, foot_l=0, foot_out_l=0)
_HF_B = dict(_HF_A, torso=93, thigh=-117)
_HF_FOOT = (body(_HF_B, KNEE_H)["knee_l"][0] - 4, 5.0, -10.0)


def hf_fix(q, anc):
    J = body(q, anc)
    J = ik(J, "leg_l", _HF_FOOT, (1, 0.3, 0))
    J["toe_l"] = _add(J["ankle_l"], (SEG["foot"], 0, 0))
    return J


def m_hipflex():
    fr, tot = timeline([(_HF_A, KNEE_H, 2.0, 0.6), (_HF_B, KNEE_H, 1.4, 2.0)])
    Js = frames_to_J(fr, hf_fix)
    DEBUG["hipflex"] = (Js, ["side", "q34"])
    return views2(Js, tot, "q34", "斜前方", xl=82, xr=300, props=[(_towel_at(0, 10, 12), False)])


# 扶墙拉小腿：双手扶墙，右脚往后撤一大步，后脚跟踩实、脚尖朝前，身体往墙靠
ANK_CF = ("ankle_l", (0, 4, -12))
_CF_ST = dict(STAND, thigh_ab=2, shin_ab=2, foot_out=0, foot_out_l=0, uarm=-10, farm=-5, uarm_ab=14, farm_ab=-6, st=0.0, torso=88)
_CF_J0 = body(_CF_ST, ANK_CF)
CF_WALL = _CF_J0["sh_r"][0] + 50
CF_HANDS = {"_r": (CF_WALL, _CF_J0["sh_r"][1] - 2, 24), "_l": (CF_WALL, _CF_J0["sh_r"][1] - 2, -24)}
CF_F0 = _CF_J0["ankle_r"]
CF_F1 = (CF_F0[0] - 78, 4.0, CF_F0[2])
_CF_BK = dict(_CF_ST, st=1.0, torso=84, thigh_l=-82, shin_l=-98)
_CF_IN = dict(_CF_ST, st=1.0, torso=74, thigh_l=-66, shin_l=-104, head=-4)


def cf_fix(q, anc):
    J = body(q, anc)
    J = ik(J, "leg_r", _step_target(CF_F0, CF_F1, q["st"], 12), (1, 0.1, 0))
    J["toe_r"] = _add(J["ankle_r"], (SEG["foot"], 0, 0))
    J = ik(J, "arm_r", CF_HANDS["_r"], (0, -1, 0.6))
    J = ik(J, "arm_l", CF_HANDS["_l"], (0, -1, -0.6))
    return J


def m_calf():
    fr, tot = timeline([(_CF_ST, ANK_CF, 1.0, 0.4), (_CF_BK, ANK_CF, 2.0, 0.2), (_CF_IN, ANK_CF, 1.4, 2.0),
                        (_CF_BK, ANK_CF, 1.0, 0.1)])
    Js = frames_to_J(fr, cf_fix)
    DEBUG["calf"] = (Js, ["side", "back"])
    wall = wall3d(CF_WALL + 2, h=190, half_w=45)
    return views2(Js, tot, "back", "背面", xl=110, props=[(wall, False)])


STRETCH_NOTE = ('每个拉伸拉到"感觉在哪里"那个位置有点紧就停，不弹震；拉进去时慢慢呼气（约 2 秒）→ 停住时自然呼吸、稍慢稍深，'
                '可以小声数秒，每次呼气再放松一点 → 回来时吸气；不憋气。分左右的两边都做。'
                '感觉跑到了别处（比如拉大腿前面却是膝盖疼、拉肩膀却是手腕疼），放松一点，重新摆。')


def st_a13_a():
    cells = [
        ("1 站姿股四头", m_quad_stretch(),
         [(1, "一手扶墙，另一只手抓同侧脚背拉向屁股"), (2, "两膝并拢，膝盖朝下"), (3, "别挺腰"),
          (4, "感觉在大腿前面")]),
        ("2 坐姿大腿后侧", m_hams(),
         [(5, "坐在垫子上，一腿伸直、另一腿弯曲"), (6, "背挺直，从髋部往前倾"), (7, "不弯腰去够脚"),
          (8, "感觉在伸直那条腿的大腿后面")]),
        ("3 弓步拉髋前侧", m_hipflex(),
         [(9, "后膝跪地（垫毛巾），前膝在前脚正上方"), (10, "稍微收屁股，髋往前送"),
          (11, "感觉在后腿那一侧的大腿根前面")]),
        ("4 扶墙拉小腿", m_calf(),
         [(12, "双手扶墙，一只脚往后撤一大步"), (13, "后脚跟踩实、脚尖朝前"), (14, "身体往墙靠"),
          (15, "感觉在后腿的小腿肚")]),
    ]
    return coll("A 日（下肢）拉伸", cells, sub="13–17 岁 · 练完当天做", note=STRETCH_NOTE)


# ================================================================ B 日（上肢推）拉伸

# 门框拉胸：右小臂竖着贴门框，手肘和肩同高；右脚往前迈一小步，身体慢慢往前
ANK_DR = ("ankle_l", (0, 4, -14))
_DR_ST = dict(STAND, st=0.0, foot_out=4, foot_out_l=4, shin_ab=2, thigh_ab=2)
_DR_J0 = body(_DR_ST, ANK_DR)
DR_X = _DR_J0["sh_r"][0] + 4
DR_Z = _DR_J0["sh_r"][2] + SEG["uarm"] - 2
DR_ELB = (DR_X, _DR_J0["sh_r"][1], DR_Z)
DR_F0 = _DR_J0["ankle_r"]
DR_F1 = (DR_F0[0] + 30, 4.0, DR_F0[2])
_DR_ON = dict(_DR_ST, st=0.0, arm=1.0)
_DR_IN = dict(_DR_ST, st=1.0, arm=1.0, torso=84, thigh_l=-100, head=0)
_DR_ST = dict(_DR_ST, arm=0.0)
_DR_ON = dict(_DR_ON)


def dr_fix(q, anc):
    J = body(q, anc)
    J = ik(J, "leg_r", _step_target(DR_F0, DR_F1, q["st"], 9), (1, 0.2, 0))
    J["toe_r"] = _add(J["ankle_r"], (SEG["foot"], 0, 0))
    a = q["arm"]
    if a > 0:
        sh = J["sh_r"]
        nat_el, nat_wr = J["el_r"], J["wr_r"]
        el = _add(sh, _norm(_sub(DR_ELB, sh)), SEG["uarm"])
        wr = _add(el, (0, SEG["farm"], 0))
        J["el_r"] = _lerp(nat_el, el, a)
        J["wr_r"] = _lerp(nat_wr, wr, a)
    return J


def m_door():
    fr, tot = timeline([(_DR_ST, ANK_DR, 1.2, 0.4), (_DR_ON, ANK_DR, 2.0, 0.3), (_DR_IN, ANK_DR, 1.4, 2.0),
                        (_DR_ON, ANK_DR, 1.0, 0.2)])
    Js = frames_to_J(fr, dr_fix)
    DEBUG["door"] = (Js, ["side", "front"])
    dr = door3d(DR_X, h=190, half_w=DR_Z + 3)
    return views2(Js, tot, "front", "正面", xl=95, xr=315, props=[(dr, True)])


# 横臂拉肩后侧：右臂伸直横过胸前，左手在手肘上方把它轻轻压向胸口
LARM = dict(uarm_l=-90, farm_l=-90, uarm_ab_l=6, farm_ab_l=4)
_CA_ST = dict(STAND, press=0.0)
_CA_UP = dict(STAND, **LARM)
_CA_UP.update(uarm=-2, uarm_ab=-62, farm=-2, farm_ab=-62, press=0.0)
_CA_PR = dict(STAND, **LARM)
_CA_PR.update(uarm=-2, uarm_ab=-74, farm=-2, farm_ab=-74, press=1.0)


def ca_fix(q, anc):
    J = body(q, anc)
    p = q["press"]
    if p > 0:
        el = J["el_r"]
        tgt = _add(_lerp(J["sh_r"], el, 0.8), (6, 0, 0))
        J2 = ik(J, "arm_l", tgt, (0.1, -1, -0.4))
        J["el_l"] = _lerp(J["el_l"], J2["el_l"], min(1.0, p * 1.4))
        J["wr_l"] = _lerp(J["wr_l"], J2["wr_l"], min(1.0, p * 1.4))
    return J


def m_cross_arm():
    fr, tot = timeline([(_CA_ST, ANK_R, 1.2, 0.4), (_CA_UP, ANK_R, 2.0, 0.2), (_CA_PR, ANK_R, 1.2, 2.0)])
    Js = frames_to_J(fr, ca_fix)
    DEBUG["cross_arm"] = (Js, ["side", "front"])
    return views2(Js, tot, "front", "正面")


# 举臂屈肘拉三头：右手举过头顶，弯肘让手落到后背，左手轻推右肘
_TR_ST = dict(STAND, push=0.0)
_TR_UP = dict(STAND, **LARM)
_TR_UP.update(uarm=95, uarm_ab=4, farm=95, farm_ab=0, push=0.0)
_TR_BD = dict(STAND, **LARM)
_TR_BD.update(uarm=100, uarm_ab=8, farm=258, farm_ab=-8, push=0.0)
_TR_PU = dict(STAND, **LARM)
_TR_PU.update(uarm=106, uarm_ab=4, farm=264, farm_ab=2, push=1.0, head=-36)   # 上臂竖起、肘尖高过头顶，手落到后背


def tr_fix(q, anc):
    J = body(q, anc)
    p = q["push"]
    for k in ("sh_r", "el_r", "wr_r"):          # 举臂到顶时肩膀跟着上提，肘尖才能明显高过头顶
        J[k] = _add(J[k], (0, 14 * p, 0))
    if p > 0:
        tgt = _add(J["el_r"], (2, 1, -5))
        J2 = ik(J, "arm_l", tgt, (0.5, -0.5, -1))
        k = min(1.0, p * 1.4)
        J["el_l"] = _lerp(J["el_l"], J2["el_l"], k)
        J["wr_l"] = _lerp(J["wr_l"], J2["wr_l"], k)
    return J


def m_triceps():
    fr, tot = timeline([(_TR_ST, ANK_R, 1.0, 0.3), (_TR_UP, ANK_R, 0.8, 0.2), (_TR_BD, ANK_R, 2.0, 0.2),
                        (_TR_PU, ANK_R, 1.6, 2.0)])
    Js = frames_to_J(fr, tr_fix)
    DEBUG["triceps"] = (Js, ["side", "back"])
    return views2(Js, tot, "back", "背面")


# 婴儿式：跪坐在脚跟上（膝下垫毛巾），上身往前趴，双臂往前伸，额头放在地上
KNEE_C = ("knee_r", (0, 5, 12))
_CH_SIT = dict(torso=90, head=0, uarm=-90, uarm_ab=8, farm=-90, farm_ab=0, thigh=-25, thigh_ab=2, shin=180, shin_ab=0,
               foot=180, foot_out=0)
_CH_DN = dict(_CH_SIT, torso=2, head=-38, uarm=-12, farm=-12, uarm_ab=10, farm_ab=0)


def m_child(xl=70, xr=300):
    fr, tot = timeline([(_CH_SIT, KNEE_C, 2.0, 0.6), (_CH_DN, KNEE_C, 1.6, 2.0)])
    Js = frames_to_J(fr)
    DEBUG["child"] = (Js, ["side", "q34"])
    return views2(Js, tot, "q34", "斜前方", xl=xl, xr=xr, props=[(_towel_at(0, 0, 24), False)])


def st_a13_b():
    cells = [
        ("1 门框拉胸", m_door(),
         [(1, "站在门口，一侧小臂竖着贴门框"), (2, "手肘和肩同高"), (3, "同侧脚往前迈一小步，身体慢慢往前"),
          (4, "感觉在胸口、肩膀前面")]),
        ("2 横臂拉肩后侧", m_cross_arm(),
         [(5, "一只手臂伸直，横过胸前"), (6, "另一只手在手肘上方，把它轻轻压向胸口"), (7, "感觉在肩膀后面")]),
        ("3 举臂屈肘拉三头", m_triceps(),
         [(8, "一只手举过头顶，弯肘让手落到后背"), (9, "另一只手轻推这只手肘"), (10, "感觉在上臂后面")]),
        ("4 婴儿式收尾", m_child(),
         [(11, "跪坐在脚跟上，膝下垫毛巾"), (12, "上身往前趴，双臂往前伸，额头放在地上"), (13, "感觉在后背、腋下")]),
    ]
    return coll("B 日（上肢推）拉伸", cells, sub="13–17 岁 · 练完当天做", note=STRETCH_NOTE)


# ================================================================ C 日（上肢拉）拉伸

# 穿针式：四足跪姿，右手从左手和左膝之间穿过去，右肩和右侧脸贴地
_TH_A = dict(QUAD, twist=0, thr=0.0)
_TH_B = dict(QUAD, torso=-22, twist=-60, head=-6, thr=1.0)      # 胸口往下沉，右肩、右侧脸落到垫子上（髋仍在膝盖正上方）


def th_fix(q, anc):
    J = body(q, anc)
    J = ik(J, "arm_l", WR_PTS["_l"], (-1, 0.3, -0.5))
    t = q["thr"]
    sh = J["sh_r"]
    nat = J["wr_r"]
    goal = (WR_PTS["_l"][0] - 20, 4.0, WR_PTS["_l"][2] - 24)
    mid = _lerp(nat, goal, t)
    # 先往里收再穿过去：中途抬离地面一点
    mid = (mid[0], mid[1] + 8 * math.sin(math.pi * t), mid[2])
    J = ik(J, "arm_r", mid, (0.2, 1, 0))
    # 侧脸贴地：颈 + 头以胸口顶端为轴，朝右肩倒 20°
    f = _norm(F3._cross(_norm(_sub(J["chest"], J["pelvis"])), _norm(_sub(J["sh_r"], J["sh_l"]))))
    for k in ("neck", "head", "face"):
        J[k] = _add(J["chest"], _rot(_sub(J[k], J["chest"]), f, 20 * t))
    return _add_mid(J, 0)


def m_thread():
    fr, tot = timeline([(_TH_A, KNEE_Q, 2.0, 0.5), (_TH_B, KNEE_Q, 1.6, 2.0)])
    Js = frames_to_J(fr, th_fix)
    DEBUG["thread"] = (Js, ["side", "front"])
    kn = Js[0]["knee_r"]
    return views2(Js, tot, "front", "正面", xl=88, xr=320, props=[(_towel_at(kn[0]), True)])


# 靠墙拉二头：右侧对墙，右手掌贴墙、手指朝后，手臂伸直和肩同高；身体慢慢往外（左）转开
_BI_ST = dict(STAND, tw=0.0, twist=0)
_BI_J0 = body(_BI_ST, ANK_R)
BI_WALLZ = _BI_J0["sh_r"][2] + 44
BI_HAND = (_BI_J0["sh_r"][0] - 36, _BI_J0["sh_r"][1] - 2, BI_WALLZ)      # 和肩同高、往后伸直贴墙
_BI_ON = dict(_BI_ST, tw=1.0)
_BI_TURN = dict(_BI_ST, tw=1.0, twist=-12, head=0)


def bi_fix(q, anc):
    J = body(q, anc)
    J = _carry_arms(J, q["twist"])
    k = q["tw"]
    if k > 0:
        J2 = ik(J, "arm_r", BI_HAND, (0, -1, 0))
        J["el_r"] = _lerp(J["el_r"], J2["el_r"], k)
        J["wr_r"] = _lerp(J["wr_r"], J2["wr_r"], k)
    return J


def bi_wall():
    z = BI_WALLZ + 4
    x1, x2 = -75, 45
    return [((x1, 0, z), (x1, 190, z)), ((x2, 0, z), (x2, 190, z)), ((x1, 190, z), (x2, 190, z)), ((x1, 0, z), (x2, 0, z))]


def m_biceps():
    # 从"贴墙、转开"那一帧开始播：静态首帧就是拉伸到位的样子（循环不变）
    fr, tot = timeline([(_BI_TURN, ANK_R, 1.2, 2.0), (_BI_ST, ANK_R, 1.4, 0.4), (_BI_ON, ANK_R, 2.0, 0.3)])
    Js = frames_to_J(fr, bi_fix)
    DEBUG["biceps"] = (Js, ["side", "top"])
    return views2(Js, tot, "top", "俯视（从上往下看）", props=[(bi_wall(), False)])


def st_a13_c():
    cells = [
        ("1 婴儿式", m_child(),
         [(1, "跪坐在脚跟上，膝下垫毛巾"), (2, "上身往前趴，双臂往前伸"), (3, "额头放在地上"), (4, "感觉在后背、腋下")]),
        ("2 穿针式", m_thread(),
         [(5, "四足跪姿，膝下垫毛巾"), (6, "一只手从另一只手和膝盖之间穿过去"), (7, "肩膀和侧脸贴地"),
          (8, "感觉在肩膀后面、上背")]),
        ("3 靠墙拉二头", m_biceps(),
         [(9, "侧对墙，手掌贴墙、手指朝后"), (10, "手臂伸直，和肩同高"), (11, "身体慢慢往外转开"),
          (12, "感觉在上臂前面、胸口")]),
        ("4 猫牛式收尾", m_cat_cow(),
         [(13, "四足跪姿，膝盖下垫毛巾"), (14, "慢慢拱背（呼气）、塌背（吸气）"), (15, "塌背时腰疼，就只做拱背那一半"),
          (16, "感觉在整个后背")]),
    ]
    return coll("C 日（上肢拉）拉伸", cells, sub="13–17 岁 · 练完当天做", note=STRETCH_NOTE)


FIGS = {
    "wu-a13-activate": ("13–17 岁动态激活", wu_a13_activate),
    "st-a13-a": ("13–17 岁 A 日拉伸", st_a13_a),
    "st-a13-b": ("13–17 岁 B 日拉伸", st_a13_b),
    "st-a13-c": ("13–17 岁 C 日拉伸", st_a13_c),
}
