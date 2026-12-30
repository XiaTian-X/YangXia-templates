"""warmup_adult 组（v1.8 时叫 warmup）：成人版（18–39、40–64 的健身房 / 居家 / 纯徒手）的热身、拉伸示意图。
3D 火柴人，每个动作两个小视角的循环动图（合集用 collection()，世界最伟大的拉伸用 sheet() 分步）。
原文：content/adult/warmup.md（含各场地的版本块）。
图号：wu-activate、wu-mobility、wu-mobility-gym、wu-standing-cat、wu-greatest、wu-gym-extra、wu-home-extra、wu-balance、
      st-a、st-b、st-wrist、st-neck、st-c、st-home-a/b/c。（13–17 岁的 4 张在 warmup_teen.py。）

库里没有、在本文件里补的本地函数：
  _Spine / _add_mid / anim / drw：躯干中点 'mid'（拱背 / 塌背，猫牛式用）；画的时候临时把躯干折线换成
      pelvis → mid → chest → neck，画完马上还原，不影响别的组。
  head_tilt：头向左右侧倒（库里 head 只有俯仰）。
  rot_upper：上身（肩、臂、头）绕竖直轴转（躯干旋转、二头拉伸）；库里 twist 只转肩膀点。
  shift：整段关节平移（耸肩 / 沉肩）。
  face_look：改脸的朝向（世界最伟大的拉伸第 3 步"眼睛跟着手看"）。
  wallz3d：和身体侧面平行的墙（平面 z = 常数）；库里 wall3d 是正对的墙。
  views2：格内两个小视角（左右各一个，都用 animate 动起来）+ 视角名 + 动图角标。
"""
import math
import lesson_catalog
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import figures3d as F3  # noqa: E402
from figures3d import (body, full, ik, fit, timeline, frames_to_J, animate, animate_prop, prop3d, box3d, floor,  # noqa: E402,F401
                       draw, play_badge, small, collection, sheet, mk, guide, wall3d, door3d, stack3d, PROP_LIGHT, SEG, FPS,
                       _rot, _add, _sub, _norm, _len, _lerp, _cross)
from figures import ACC, OK, PROP, INK, cross, arrow  # noqa: E402

TITLES = {k: v["title"] for k, v in lesson_catalog.load().items()}

S = 0.62           # 小视角缩放
GY = 205           # 格内地面 y（格高 230）
XL, XR = 105, 315  # 左半格 / 右半格的人体中心
TY = 125           # 俯视图的中线 y
LIFT = {"q34": 14, "front": 16, "back": 14}      # 这些视角的地面上移量
DEBUG = {}         # 名字 → (Js, [视角])，自检脚本用来画逐帧条带


# ================================================================ 本地小工具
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
    back = (-t[1], t[0], 0.0)            # 躯干在矢状面里"背的方向"
    J = dict(J)
    J["mid"] = _add(_add(p, _sub(c, p), 0.5), back, bend)
    return J


def anim(Js, tot, view, X0, gy=GY, s=S):
    with _Spine("mid" in Js[0]):
        return animate(Js, tot, view, X0, gy, s)


def drw(J, view, X0, gy, s=1.0, ghost=False):
    with _Spine("mid" in J):
        return draw(J, view, X0, gy, s, ghost)


def _facing(J):
    t = _norm(_sub(J["chest"], J["pelvis"]))
    sv = _norm(_sub(J["sh_r"], J["sh_l"]))
    return _norm(_cross(t, sv))


def head_tilt(J, ang):
    """头向侧面倒：正 = 倒向右肩。"""
    if not ang:
        return J
    J = dict(J)
    f, n = _facing(J), J["chest"]        # 以颈根（胸口顶端）为轴，整段颈 + 头一起倒
    for k in ("neck", "head", "face"):
        J[k] = _add(n, _rot(_sub(J[k], n), f, ang))
    return J


UPPER = ("sh_r", "sh_l", "el_r", "el_l", "wr_r", "wr_l", "neck", "head", "face")


def rot_upper(J, ang, keys=UPPER):
    """上身绕竖直轴（过胸口）转：正 = 向左转。"""
    if not ang:
        return J
    J = dict(J)
    c = J["chest"]
    for k in keys:
        J[k] = _add(c, _rot(_sub(J[k], c), (0, 1, 0), ang))
    return J


def shift(J, keys, d):
    J = dict(J)
    for k in keys:
        J[k] = _add(J[k], d)
    return J


def face_look(J, d, w):
    """把脸的朝向往方向 d 转（w = 0…1）。"""
    if w <= 0:
        return J
    J = dict(J)
    h = J["head"]
    f0 = _norm(_sub(J["face"], h))
    f = _norm(_lerp(f0, _norm(d), w))
    J["face"] = _add(h, f, SEG["head"] * 0.62)
    return J


def blend(J, J2, keys, k):
    J = dict(J)
    for kk in keys:
        J[kk] = _lerp(J[kk], J2[kk], k)
    return J


ARM_R = ("el_r", "wr_r")
ARM_L = ("el_l", "wr_l")


def tl(keys, first=0, fps=FPS):
    """timeline，但从第 first 个关键帧开始播（循环不变）：拉伸类让静态首帧就是拉伸到位的样子。"""
    return timeline(keys[first:] + keys[:first], fps)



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
    """直接给逐帧参数（绕圈类动作，角度一路加上去，首尾无缝）。seq: [(参数, 锚点)]。"""
    return [(full(q), a) for q, a in seq], len(seq) / float(fps)


def wallz3d(z, x1=-70, x2=60, h=190):
    """和身体侧面平行的墙（平面 z = z）。"""
    return [((x1, 0, z), (x1, h, z)), ((x2, 0, z), (x2, h, z)), ((x1, h, z), (x2, h, z)), ((x1, 0, z), (x2, 0, z))]


def pad_at(x, z=0.0, half=24, dx=9):
    """跪地时膝盖下面那块折起来的垫子。"""
    return box3d(x - dx, x + dx, 0, 2.5, z - half, z + half)


def ring(cx, cy, r, col=ACC):
    return ('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="none" stroke="%s" stroke-width="2" stroke-dasharray="4 4" opacity="0.8"/>'
            % (cx, cy, r, col))


def P(J, view, X0, gy=GY, s=S):
    return F3.project(J, view, X0, gy, s)


def views2(Js, tot, v1, lab1, v2, lab2, xl=XL, xr=XR, props=(), over_l="", over_r="", s=S, w=420,
           near=40, far=-60, ty=TY, extra=()):
    """格内两个小视角（左 v1、右 v2）。props: [(3D 线段, 左边浅色?, 右边浅色?)]；
    extra: [(make, 颜色)] 跟着人动的道具（animate_prop 的 make）。"""
    half = w / 2.0
    out = []
    for v, x0, x1, x2, lab, over, side in ((v1, xl, 14, half - 6, lab1, over_l, 0), (v2, xr, half + 6, w - 14, lab2, over_r, 1)):
        gy = ty if v == "top" else GY - LIFT.get(v, 0)    # 正面 / 背面 / 斜前方：近处地面会往下画，整体上移，别压住视角名
        o = "" if v == "top" else floor(v, x1, x2, gy, X0=x0, near=near, far=far, s=s)
        for p in props:
            segs, light = p[0], p[1 + side]
            o += prop3d(segs, v, x0, gy, s=s, col=PROP_LIGHT if light else PROP, w=3)
        o += anim(Js, tot, v, x0, gy, s)
        for make in extra:
            o += animate_prop(Js, tot, v, x0, gy, make, s=s)
        o += over
        o += small(x0, GY + 16, lab, anchor="middle")
        out.append(o)
    sep = '<line x1="%.1f" y1="40" x2="%.1f" y2="%d" stroke="#e5e7eb" stroke-width="1.5" stroke-dasharray="4 4"/>' % (half, half, GY + 4)
    return out[0] + out[1] + sep + play_badge(w - 65, 26)


# ================================================================ 共用姿势
STAND = dict(torso=90, uarm=-90, uarm_ab=6, farm=-90, farm_ab=4, thigh=-90, thigh_ab=3, shin=-90, shin_ab=3, foot_out=10)
ANK_R = ("ankle_r", (0, 4, 15))
_J_ST = body(STAND, ANK_R)
ANK_L = ("ankle_l", _J_ST["ankle_l"])          # 单腿站时钉住左踝（右腿是动的那条，在侧面图里是近侧）
LEG_L = dict(thigh_l=-90, thigh_ab_l=3, shin_l=-90, shin_ab_l=3, foot_l=0)   # 单腿动作：左腿（支撑腿）固定，不跟右腿参数走

# 四足跪姿：躯干接近水平，大腿竖直，小腿和脚背平放在地上；手在肩膀正下方
KNEE_Q = ("knee_r", (0, 5, 13))
_Q0 = dict(torso=13, head=-4, uarm=-90, uarm_ab=6, farm=-90, farm_ab=0, thigh=-90, thigh_ab=3, shin=180, shin_ab=0,
           foot=180, foot_out=0, bend=0)
QUAD = fit(_Q0, KNEE_Q, "torso", lambda J: J["wr_r"][1], 3.0, -10, 40)
_W_FIX = body(QUAD, KNEE_Q)
WR_PTS = {"_r": _W_FIX["wr_r"], "_l": _W_FIX["wr_l"]}

STRETCH_NOTE = ('拉到"有明显拉扯感但不疼"就停。呼吸：拉进去时慢慢呼气（约 2 秒）→ 停住时自然呼吸，比平时稍慢、稍深，'
                '每次呼气再放松一点 → 回来时吸气；不弹震、不憋气。分左右的动作两边各做一次。动图里停住的时间缩短了，实际按上面的规则保持。')


# ================================================================ 热身：动态激活
def m_neck_flex():
    """颈部侧屈：头慢慢倒向右肩，停 2 秒，回正，再倒向左肩，停 2 秒。"""
    a = dict(STAND, ht=0.0)
    r, l = dict(a, ht=40.0), dict(a, ht=-40.0)
    fr, tot = tl([(a, ANK_R, 1.2, 0.4), (r, ANK_R, 1.2, 2.0), (a, ANK_R, 1.2, 0.4), (l, ANK_R, 1.2, 2.0)], 1)
    Js = frames_to_J(fr, lambda q, anc: head_tilt(body(q, anc), q["ht"]))
    DEBUG["neck_flex"] = (Js, ["front", "q34"])
    # 右下角小图标：绕圈 + 红叉（别绕圈）
    icon = ring(388, 150, 13) + cross(388, 150, 9) + mk((388, 178), "!2")
    return views2(Js, tot, "front", "正面", "q34", "斜前方", xr=300, over_r=icon)


def m_shoulder_roll():
    """肩绕环：手指搭肩，用手肘画最大的圆；向前绕一圈、向后绕一圈。"""
    seq, n = [], 26
    base = dict(STAND, uarm_ab=24)
    for i in range(n):
        seq.append((dict(base, uarm=-90 + 360.0 * i / n), ANK_R))
    for i in range(4):
        seq.append((dict(base, uarm=-90), ANK_R))
    for i in range(n):
        seq.append((dict(base, uarm=-90 - 360.0 * i / n), ANK_R))
    for i in range(4):
        seq.append((dict(base, uarm=-90), ANK_R))
    fr, tot = manual(seq)

    def fix(q, anc):
        J = body(q, anc)
        J["wr_r"] = _add(J["sh_r"], (3, 6, 3))        # 手指搭在肩上：小臂折回到肩
        J["wr_l"] = _add(J["sh_l"], (3, 6, -3))
        return J
    Js = frames_to_J(fr, fix)
    DEBUG["shoulder_roll"] = (Js, ["side", "front"])
    trace = ""                                                    # 正面图里两个肘尖走过的轨迹（向前绕的那一圈）
    for k in ("el_r", "el_l"):
        path = [P(J, "front", XR)[k] for J in Js[:n]]
        trace += ('<polyline points="%s" fill="none" stroke="%s" stroke-width="2" stroke-dasharray="4 4" opacity="0.8"/>'
                  % (" ".join("%.1f,%.1f" % q for q in path + path[:1]), ACC))
    return views2(Js, tot, "side", "侧面", "front", "正面", over_r=trace)


def m_chest_open():
    """扩胸 + 交叉：双臂水平后展 ↔ 交叉抱肩，来回摆动。"""
    op = dict(STAND, uarm=0, uarm_ab=98, farm=0, farm_ab=100, hug=0.0)
    hg = dict(STAND, uarm=0, uarm_ab=-30, farm=0, farm_ab=-40, hug=1.0)

    def fix(q, anc):
        J = body(q, anc)
        k = q["hug"]
        if k > 0:
            J2 = ik(J, "arm_r", _add(J["sh_l"], (8, -4, 2)), (1, -0.3, 0.7))
            J2 = ik(J2, "arm_l", _add(J["sh_r"], (6, -13, -2)), (1, -0.5, -0.7))
            J = blend(J, J2, ARM_R + ARM_L, k)
        return J
    fr, tot = timeline([(op, ANK_R, 0.8, 0.3), (hg, ANK_R, 0.8, 0.3)])
    Js = frames_to_J(fr, fix)
    DEBUG["chest_open"] = (Js, ["front", "q34"])
    return views2(Js, tot, "front", "正面", "q34", "斜前方")


def wu_activate():
    cells = [
        ("颈部侧屈", m_neck_flex(),
         [(1, "头缓慢侧倒向肩膀，停 2 秒，回正再倒向另一侧"), ("!2", "别绕圈 → 颈椎不适合环绕，只做左右侧倒"), (0, "呼吸：呼气，头慢慢倒向肩膀（约 1 秒）→ 停 2 秒，自然呼吸 → 吸气，回正（约 1 秒）")]),
        ("肩绕环", m_shoulder_roll(),
         [(3, "手指搭在肩上"), (4, "用手肘画最大的圆"), (5, "向前绕、向后绕都要做"), (0, "呼吸：手肘往上画时吸气，往下画时呼气；一圈约 2 秒")]),
        ("扩胸 + 交叉", m_chest_open(),
         [(6, "双臂水平向后展开，扩胸"), (7, "再交叉抱肩，来回摆动"), (0, "呼吸：吸气，双臂后展扩胸（约 1 秒）→ 呼气，交叉抱肩（约 1 秒）")]),
    ]
    return coll("动态激活：颈部侧屈、肩绕环、扩胸 + 交叉", cells, note="按顺序做，中间不休息。跟着动作呼吸，不憋气。")


# ---------------------------------------------------------------- 猫牛式
CAT = dict(QUAD, bend=13, head=-38)
COW = dict(QUAD, bend=-9, head=24)


def cat_frames(cow, cat, anchor):
    fr, tot = timeline([(cow, anchor, 1.8, 0.6), (cat, anchor, 1.8, 0.6)])
    return frames_to_J(fr, lambda q, anc: _add_mid(body(q, anc), q["bend"])), tot


def m_cat_cow():
    Js, tot = cat_frames(COW, CAT, KNEE_Q)
    DEBUG["cat_cow"] = (Js, ["side", "q34"])
    kn = Js[0]["knee_r"]
    return views2(Js, tot, "side", "侧面", "q34", "斜前方", xl=88, xr=300, props=[(pad_at(kn[0]), False, False)])


def standing_cat_frames():
    """第六章跪姿退路。只换为站姿支撑，沿用原猫牛式的上身与示意节奏。"""
    def standing(pose):
        return dict(STAND, **{k: pose[k] for k in ("torso", "bend", "head", "uarm", "uarm_ab", "farm", "farm_ab")})

    # 以人和凳子的中间为画面中心，让斜前方视角的凳脚也在地面范围内。
    js, total = cat_frames(standing(COW), standing(CAT), ("ankle_r", (-40, 4, 15)))
    # 长凳面以双手的接触点定位，所有帧共用一件静止道具。绘图尺寸不作为器材规格。
    x, y, _ = js[0]["wr_r"]
    bench = box3d(x - 6, x + 22, y - 4, y, -37, 37)
    for a in (x - 3, x + 19):
        for z in (-32, 32):
            bench.append(((a, y - 4, z), (a, 0, z)))
    return js, total, bench


def wu_standing_cat():
    js, total, bench = standing_cat_frames()
    DEBUG["standing_cat"] = (js, ["side", "q34"])
    pair = views2(js, total, "side", "侧面", "q34", "斜前方", xl=103, xr=308,
                  near=60, s=0.96, props=[(bench, False, False)])
    return coll("猫牛式 · 跪着膝盖仍疼时的站姿做法",
                [("站姿猫牛式", pair, [(1, "双手扶长凳或桌沿，站着弯腰做。图中扶长凳。"),
                                     (2, "吸气，塌腰抬头。"),
                                     (3, "呼气，弓背低头。")])], cols=1, W=420)


# ---------------------------------------------------------------- 髋绕环
def m_hip_circle():
    """手叉腰，髋部画大圆；先一个方向一圈，再反方向一圈。双脚不动。"""
    p0 = _J_ST["pelvis"]
    ar, al = _J_ST["ankle_r"], _J_ST["ankle_l"]
    R, n = 11.0, 28
    Js = []
    for d in (1, -1):
        for i in range(n):
            a = d * 2 * math.pi * i / n
            q = dict(STAND, torso=90 + 7 * math.cos(a), lean=-7 * math.sin(a))
            pel = (p0[0] + R * math.cos(a), p0[1] - 2.5, R * math.sin(a))
            J = body(q, ("pelvis", pel))
            J = ik(J, "leg_r", ar, (1, 0, 0.15))
            J = ik(J, "leg_l", al, (1, 0, -0.15))
            J = ik(J, "arm_r", _add(J["pelvis"], (-1, 11, 17)), (-0.4, 0, 1))
            J = ik(J, "arm_l", _add(J["pelvis"], (-1, 11, -17)), (-0.4, 0, -1))
            Js.append(J)
    tot = len(Js) / float(FPS)
    DEBUG["hip_circle"] = (Js, ["side", "front"])
    return views2(Js, tot, "side", "侧面", "front", "正面")


# ---------------------------------------------------------------- 前后摆腿（侧身扶墙，左手扶墙，右腿摆）
WALLZ = -56
HAND_WZ = (6, 128, WALLZ + 3)


def _swing(a):
    """右腿前后摆的姿势：a > 0 向前，a < 0 向后（度）。"""
    if a >= 0:
        return dict(STAND, thigh=-90 + a, shin=-90 + 0.8 * a - 6, foot=0.3 * a, **LEG_L)
    return dict(STAND, thigh=-90 + a, shin=-90 + 1.2 * a, foot=0.6 * a, **LEG_L)


def m_leg_swing_fb():
    keys = []
    for f, b in ((22, -18), (38, -28), (54, -38)):     # 幅度由小到大
        keys += [(_swing(f), ANK_L, 0.55, 0.0), (_swing(b), ANK_L, 0.55, 0.0)]
    fr, tot = timeline(keys)
    Js = frames_to_J(fr, lambda q, anc: ik(body(q, anc), "arm_l", HAND_WZ, (0, -1, -0.5)))
    DEBUG["leg_swing_fb"] = (Js, ["side", "front"])
    return views2(Js, tot, "side", "侧面", "front", "正面", xl=110, xr=300,
                  props=[(wallz3d(WALLZ + 1), True, False)])


def wu_mobility():
    cells = [
        ("猫牛式", m_cat_cow(),
         [(1, "四足跪姿：手在肩膀正下方、膝盖在髋部正下方"), (2, "吸气：塌腰、抬头"), (3, "呼气：弓背、低头")]),
        ("髋绕环", m_hip_circle(),
         [(4, "手叉腰"), (5, "用髋部画大圆，两个方向都要转"), (0, "呼吸：自然呼吸，慢慢画，一圈约 2–3 秒")]),
        ("前后摆腿", m_leg_swing_fb(),
         [(6, "扶墙站立"), (7, "一条腿像钟摆一样前后甩"), (8, "幅度由小到大，做完换另一条腿"), (0, "呼吸：跟着摆动自然呼吸，不用每摆一下换一次气；一前一后约 1 秒")]),
    ]
    return coll("动态激活：猫牛式、髋绕环、前后摆腿", cells,
                      note="按顺序做，中间不休息。猫牛式膝盖下面垫一块折起来的垫子；跪着膝盖还是疼，就双手扶长凳或桌沿、站着弯腰做。")


# ---------------------------------------------------------------- 躯干旋转（健身房版）
def m_trunk_rot():
    arms = dict(STAND, uarm=0, uarm_ab=86, farm=0, farm_ab=86, rot=0.0)
    lft, rgt = dict(arms, rot=55.0), dict(arms, rot=-55.0)
    fr, tot = tl([(arms, ANK_R, 0.9, 0.15), (lft, ANK_R, 0.9, 0.3), (arms, ANK_R, 0.9, 0.15), (rgt, ANK_R, 0.9, 0.3)], 1)
    Js = frames_to_J(fr, lambda q, anc: rot_upper(body(q, anc), q["rot"]))
    DEBUG["trunk_rot"] = (Js, ["side", "top"])
    return views2(Js, tot, "side", "侧面", "top", "俯视（从上往下看）")


# ---------------------------------------------------------------- 侧向摆腿（面对墙，双手扶墙，右腿在身体前面左右摆）
WALLX = 48
HANDS_WX = {"_r": (WALLX - 2, 140, 24), "_l": (WALLX - 2, 140, -24)}


def _lat(a):
    return dict(STAND, thigh=-82, shin=-82, thigh_ab=a, shin_ab=a, foot=0, foot_out=10, **LEG_L)


def lat_fix(q, anc):
    J = body(q, anc)
    J = ik(J, "arm_r", HANDS_WX["_r"], (0, -1, 0.6))
    J = ik(J, "arm_l", HANDS_WX["_l"], (0, -1, -0.6))
    return J


def m_leg_swing_lat():
    keys = []
    for i, o in ((-16, 24), (-24, 34), (-30, 44)):     # 幅度由小到大（负 = 摆过身体前面到另一侧）
        keys += [(_lat(o), ANK_L, 0.55, 0.0), (_lat(i), ANK_L, 0.55, 0.0)]
    fr, tot = timeline(keys)
    Js = frames_to_J(fr, lat_fix)
    DEBUG["leg_swing_lat"] = (Js, ["back", "top"])
    wall = wall3d(WALLX, h=190, half_w=60)
    return views2(Js, tot, "back", "背面", "top", "俯视（从上往下看）", xr=300, props=[(wall, False, False)])


def wu_mobility_gym():
    cells = [
        ("躯干旋转", m_trunk_rot(),
         [(1, "双脚固定，双臂平举"), (2, "上身左右转到舒服的最大幅度"), (0, "呼吸：呼气，上身转向一侧（约 1 秒）→ 吸气，转回正中（约 1 秒）→ 换另一侧")]),
        ("猫牛式", m_cat_cow(),
         [(3, "四足跪姿：双手撑地在肩膀正下方、膝盖跪地在髋部正下方"), (4, "吸气塌腰抬头，呼气弓背低头")]),
        ("髋绕环", m_hip_circle(),
         [(5, "手叉腰，用髋部画大圆，两个方向都要转"), (0, "呼吸：自然呼吸，慢慢画，一圈约 2–3 秒")]),
        ("前后摆腿", m_leg_swing_fb(),
         [(6, "扶墙站立，一条腿像钟摆一样前后甩"), (7, "幅度由小到大，做完换另一条腿"), (0, "呼吸：跟着摆动自然呼吸，不用每摆一下换一次气；一前一后约 1 秒")]),
        ("侧向摆腿", m_leg_swing_lat(),
         [(8, "面对墙，双手扶墙"), (9, "一条腿在身体前面左右横向摆，幅度由小到大"), (10, "上身别跟着转，做完换腿"), (0, "呼吸：跟着摆动自然呼吸，不用每摆一下换一次气；一左一右约 1 秒")]),
    ]
    return coll("动态激活：躯干旋转、猫牛式、髋绕环、摆腿", cells,
                      note="按顺序做，中间不休息。猫牛式膝盖下面垫一块折起来的垫子；跪着膝盖还是疼，就双手扶长凳或桌沿、站着弯腰做。")


# ================================================================ 世界最伟大的拉伸（sheet，分步）
ANK_G = ("ankle_r", (0, 4, 12))
G_BACK = (-128, 13, -12)        # 左脚（后脚）踝：脚尖撑地，整个动作不动
G_LH = (8, 3, -6)               # 左手撑地（右脚内侧）
G_RH = (-6, 3, 32)              # 第 4 步右手落在右脚外侧
G_LH4 = (-6, 3, -6)             # 第 4 步左手（屁股后坐，手跟着往后挪一点）
_G0 = dict(torso=80, head=0, uarm=-90, uarm_ab=8, farm=-90, farm_ab=4, thigh=-8, thigh_ab=2, shin=-80, shin_ab=0, foot=0,
           foot_out=0, thigh_l=-125, thigh_ab_l=0, shin_l=-140, shin_ab_l=0, foot_l=-55, foot_out_l=0,
           twist=0, gl=0.0, rh=0.0, look=0.0, h4=0.0)
G1 = dict(_G0)                                                                          # 弓步
G2 = dict(_G0, torso=2, head=-12, uarm=-96, uarm_ab=-20, farm=-40, farm_ab=-10, gl=1.0)    # 左手撑地，右肘向下
G3 = dict(G2, twist=62, head=0, uarm=90, uarm_ab=2, farm=90, farm_ab=0, look=1.0)       # 右手转向天花板
G4 = dict(_G0, torso=0, head=-30, thigh=-38, shin=-38, foot=70, gl=1.0, rh=1.0, h4=1.0,        # 右腿蹬直，屁股后坐，脚尖勾起
          uarm=-80, farm=-80)


def g_fix(q, anc):
    J = body(q, anc)
    J = ik(J, "leg_l", G_BACK, (0.3, -1, 0))
    if q["gl"] > 0:
        J = blend(J, ik(J, "arm_l", _lerp(G_LH, G_LH4, q["h4"]), (-0.3, 0.3, -1)), ARM_L, q["gl"])
    if q["rh"] > 0:
        J = blend(J, ik(J, "arm_r", G_RH, (-0.3, 0.3, 1)), ARM_R, q["rh"])
    return face_look(J, (0.1, 1, 0.45), q["look"])


def wu_greatest():
    fr, tot = timeline([(G1, ANK_G, 1.2, 0.8), (G2, ANK_G, 1.0, 2.0), (G3, ANK_G, 1.0, 2.0), (G2, ANK_G, 1.2, 0.2),
                        (G4, ANK_G, 1.4, 2.0)], fps=10)
    Js = frames_to_J(fr, g_fix)
    DEBUG["greatest"] = (Js, ["side", "q34"])
    GA, GK = 250, 232
    a1 = floor("side", 20, 400, GA) + anim(Js, tot, "side", 265, GA, 1.0) + play_badge(355, 26)
    a2 = floor("q34", 20, 400, GA - 6, X0=230) + anim(Js, tot, "q34", 230, GA - 6, 1.0) + play_badge(355, 26)
    j1, j2, j3, j4 = [g_fix(full(k), ANK_G) for k in (G1, G2, G3, G4)]
    s, X = 0.8, 150
    # 第 2 步（侧面），浅色 = 弓步起始
    g, _ = drw(j1, "side", X, GK, s, ghost=True)
    d, p = drw(j2, "side", X, GK, s)
    k1 = (floor("side", 8, 202, GK) + g + d + mk((p["wr_l"][0] + 24, p["wr_l"][1] - 4), 3)
          + mk((p["el_r"][0] - 30, p["el_r"][1] - 16), 4) + mk((p["knee_l"][0], p["knee_l"][1] - 20), 2))
    # 第 3 步（正面）
    XF = 112
    g, _ = drw(j2, "front", XF, GK, s, ghost=True)
    d, p = drw(j3, "front", XF, GK, s)
    k2 = (floor("front", 8, 202, GK, X0=XF, s=s) + g + d + mk((p["wr_r"][0] - 20, p["wr_r"][1] + 6), 5)
          + arrow((p["wr_r"][0] + 26, p["wr_r"][1] + 70), (p["wr_r"][0] + 26, p["wr_r"][1] + 14)))
    # 第 4 步（侧面）
    g, _ = drw(j2, "side", X, GK, s, ghost=True)
    d, p = drw(j4, "side", X, GK, s)
    k3 = (floor("side", 8, 202, GK) + g + d + mk((p["toe_r"][0] + 20, p["toe_r"][1] + 8), 6)
          + arrow((p["pelvis"][0] + 10, p["pelvis"][1] - 26), (p["pelvis"][0] - 26, p["pelvis"][1] - 26))
          + guide(p["hip_r"], p["ankle_r"]))
    # 错误：后膝跪到地上
    bad = dict(G1, torso=86, thigh=-2, shin=-86, thigh_l=-100, shin_l=180, foot_l=180)
    jb = body(bad, ANK_G)
    d, p = drw(jb, "side", X, GK, s)
    k4 = floor("side", 8, 202, GK) + d + cross(178, 62) + mk((p["knee_l"][0], p["knee_l"][1] - 20), "!11")
    return sheet("世界最伟大的拉伸", [("侧面", a1), ("斜前方", a2)],
                 [("第 2 步：左手撑地，右肘向下", k1), ("第 3 步：右手转向天花板", k2), ("第 4 步：蹬直右腿、屁股后坐", k3),
                  ("错误：后膝跪到地上", k4)],
                 [("准备", [(1, "站姿，右脚向前迈一大步成弓步"), (2, "左腿伸直、左膝离地，后脚脚尖撑地")]),
                  ("做法", [(3, "左手撑地，放在右脚内侧"), (4, "右手肘尽量向下够向地面，停 2 秒"),
                          (5, "右手从地面向上打开，转向天花板，眼睛跟着手看，停 2 秒"),
                          (6, "右手落回，右腿蹬直、屁股后坐，脚尖勾起，停 2 秒"), (7, "回到弓步，换边")]),
                  ("要点", [(8, "第 2 步拉开髋部"), (9, "第 3 步打开胸椎"), (10, "第 4 步拉大腿后侧")]),
                  ("常见错误", [("!11", "后膝跪到地上 → 左腿伸直，左膝离地"),
                            ("!12", "手往上打开时眼睛还盯着地面 → 眼睛跟着手看")]),
                  ("呼吸与节奏", "第 2、3、4 步：呼气，慢慢做到位（约 1 秒）→ 停 2 秒，停住时自然呼吸；手落回地面、回到弓步时吸气；不憋气，不要弹震。动图节奏：第 2、3、4 步各停约 2 秒（图里演示右腿在前的一侧）。")],
                 note="这一个动作同时打开髋、胸椎、大腿后侧——如果只做得了一个热身动作，做它。")


# ================================================================ 健身房版专项热身
# 绳索外旋：龙门架在身体左侧，右手握把手；大臂贴身、手肘弯 90°，小臂往外打开再慢慢收回
CAB_Z = -82
PULLEY = (0, 122, CAB_Z + 12)
_ER_IN = dict(STAND, uarm=-90, uarm_ab=0, farm=0, farm_ab=-60, uarm_l=-90, uarm_ab_l=6, farm_l=-90, farm_ab_l=4)
_ER_OUT = dict(_ER_IN, farm_ab=55)


def m_cable_er():
    fr, tot = timeline([(_ER_IN, ANK_R, 1.0, 0.4), (_ER_OUT, ANK_R, 2.0, 0.4)])
    Js = frames_to_J(fr)
    DEBUG["cable_er"] = (Js, ["front", "top"])
    tower = box3d(-10, 10, 0, 200, CAB_Z - 8, CAB_Z + 8) + box3d(-3, 3, 118, 126, CAB_Z + 8, CAB_Z + 14)

    def cable(J):
        w = J["wr_r"]
        return [(PULLEY, w, PROP, 2), (_add(w, (0, -6, 0)), _add(w, (0, 6, 0)), INK, 4)]
    return views2(Js, tot, "front", "正面", "top", "俯视（从上往下看）", xl=95, xr=315, props=[(tower, False, False)],
                  extra=[cable])


# 肩胛下拉：坐在高位下拉器上，手臂伸直握杆，只让肩膀往下沉、再放回去
PEL_LP = ("pelvis", (0, 47, 0))
_SC_UP = dict(torso=92, head=0, thigh=0, thigh_ab=6, shin=-92, shin_ab=0, foot=0, foot_out=6,
              uarm=86, uarm_ab=20, farm=86, farm_ab=20, shu=11.0)
_SC_DN = dict(_SC_UP, shu=0.0)
LP_PUL = (10, 226, 0)


def m_scap_pull():
    fr, tot = timeline([(_SC_UP, PEL_LP, 1.0, 0.4), (_SC_DN, PEL_LP, 1.2, 0.6)])
    Js = frames_to_J(fr, lambda q, anc: shift(body(q, anc), ("sh_r", "sh_l", "el_r", "el_l", "wr_r", "wr_l"), (0, q["shu"], 0)))
    DEBUG["scap_pull"] = (Js, ["side", "back"])
    mach = (box3d(-20, 18, 38, 44, -16, 16) + [((0, 0, 0), (0, 38, 0)), ((-20, 0, 0), (20, 0, 0))]
            + box3d(30, 40, 68, 75, -20, 20) + [((40, 71, 0), (60, 71, 0)), ((60, 71, 0), (60, 0, 0))]
            + box3d(-62, -48, 0, 232, -14, 14) + [((-55, 230, 0), (12, 230, 0))] + box3d(6, 14, 222, 230, -4, 4))

    def bar(J):
        a, b = J["wr_l"], J["wr_r"]
        m = _lerp(a, b, 0.5)
        return [(LP_PUL, m, PROP, 2), (_add(a, (0, 0, -12)), _add(b, (0, 0, 12)), PROP, 5)]
    return views2(Js, tot, "side", "侧面", "back", "背面", xl=110, xr=315, s=0.6, props=[(mach, False, True)], extra=[bar])


def wu_gym_extra():
    cells = [
        ("B 日 · 绳索外旋", m_cable_er(),
         [(1, "龙门架滑轮调到手肘高度，挂最轻的一片（或用一根弹力带），侧身站"), (2, "大臂贴紧身体、手肘弯 90°"),
          (3, "小臂像开门一样往外打开，再慢慢收回"), (4, "只动小臂；做完换另一侧"), (0, "呼吸：呼气，往外打开（约 1 秒）→ 吸气，慢慢收回（约 2 秒）")]),
        ("C 日 · 肩胛下拉", m_scap_pull(),
         [(5, "坐在高位下拉器上，挂很轻的重量"), (6, "手臂伸直不弯"), (7, "只把肩膀往下沉、再放回去"),
          (8, "杆只动几厘米就对了"), (0, "呼吸：呼气，肩膀往下沉（约 1 秒）→ 停一下 → 吸气，慢慢放回（约 1 秒）")]),
    ]
    return coll("健身房版专项热身：绳索外旋、肩胛下拉", cells,
                      note="绳索外旋保护肩袖，B 日加做；肩胛下拉激活肩胛下沉，C 日加做。")


# ================================================================ 居家 / 纯徒手：两个没见过的热身动作
_ERF_IN = dict(STAND, uarm=-90, uarm_ab=0, farm=0, farm_ab=0)
_ERF_OUT = dict(_ERF_IN, farm_ab=68)


def m_er_free():
    fr, tot = timeline([(_ERF_IN, ANK_R, 1.0, 0.4), (_ERF_OUT, ANK_R, 1.6, 0.4)])
    Js = frames_to_J(fr)
    DEBUG["er_free"] = (Js, ["front", "top"])
    return views2(Js, tot, "front", "正面", "top", "俯视（从上往下看）")


def wu_home_extra():
    cells = [
        ("侧向摆腿", m_leg_swing_lat(),
         [(1, "面对墙站，双手扶墙"), (2, "一条腿在身体前面左右摆，像钟摆，幅度由小到大"), (3, "上身别跟着转，做完换腿"), (0, "呼吸：跟着摆动自然呼吸，不用每摆一下换一次气；一左一右约 1 秒")]),
        ("空手肩外旋", m_er_free(),
         [(4, "站直，大臂贴住身体两侧，手肘弯成 90°，小臂朝前"), (5, "大臂不离开身体，把小臂往外打开，像推开两扇门"),
          (6, "能开多少开多少，慢慢收回"), ("!7", "别耸肩"), (0, "呼吸：呼气，小臂往外打开（约 1–2 秒）→ 吸气，慢慢收回（约 1–2 秒）")]),
    ]
    return coll("两个没见过的热身动作：侧向摆腿、空手肩外旋", cells,
                      note=f"“{TITLES['A']}”加侧向摆腿；“{TITLES['B']}”加空手肩外旋（保护肩袖，俯卧撑前必做）。")


# ================================================================ 40–64 岁：刷牙时单腿站
SINK = box3d(14, 74, 0, 92, -40, 40) + [((62, 92, 0), (62, 106, 0)), ((62, 106, 0), (50, 106, 0))]
SINK_R = (16, 96, 20)
SINK_L = (16, 96, -20)
BRUSH_AT = (16, 165, -5)


def bal_fix(q, anc):
    J = body(q, anc)
    J = ik(J, "arm_r", SINK_R, (0.2, -1, 0.5))
    if q["two"] > 0:
        J = ik(J, "arm_l", SINK_L, (0.2, -1, -0.5))
    else:
        J = ik(J, "arm_l", BRUSH_AT, (0.2, -1, -0.8))
    return J


_BL_ST = dict(STAND, two=0.0, **LEG_L)
_BL_UP = dict(_BL_ST, thigh=-96, shin=-165, foot=-120)        # 抬起的脚往后勾，膝盖不往前顶到柜子
_BL_ST2 = dict(STAND, two=1.0, **LEG_L)
_BL_TT = fit(dict(_BL_ST2, thigh=-96, foot=-62), ANK_L, "shin", lambda J: J["toe_r"][1], 1.5, -140, -95)


def m_balance(two):
    a, b = (_BL_ST2, _BL_TT) if two else (_BL_ST, _BL_UP)
    fr, tot = tl([(a, ANK_L, 1.0, 0.6), (b, ANK_L, 1.0, 2.5)], 1)
    Js = frames_to_J(fr, bal_fix)
    DEBUG["balance%d" % two] = (Js, ["side", "front"])
    extra = []
    if not two:
        extra = [lambda J: [(J["wr_l"], _add(J["face"], (1, -3, 0)), PROP, 3)]]
    return views2(Js, tot, "side", "侧面", "front", "正面", xl=95, xr=300, props=[(SINK, False, True)], extra=extra)


def wu_balance():
    cells = [
        ("一只手扶着洗手台", m_balance(0),
         [(1, "一只手扶着洗手台，抬起一只脚站，再换腿"), (2, "站稳后可以只用一根手指轻扶"), ("!3", "别松手、别闭眼")]),
        ("站不稳就退一步", m_balance(1),
         [(4, "双手都扶着洗手台"), (5, "抬起的那只脚先用脚尖轻点地面"), (6, "先站短一点，稳了再慢慢加长")]),
    ]
    return coll("刷牙时单腿站", cells, sub="40–64 岁加做",
                      note="呼吸：慢慢抬起一只脚，抬的时候自然呼吸 → 站住时正常、均匀地呼吸，吸约 2 秒、呼约 2 秒，心里默数秒数，别憋气 → 慢慢放下脚，换腿。地面要干，穿防滑拖鞋。站着头晕，或者最近一年摔过跤，先问医生再做。")


# ================================================================ A 日拉伸
# 股四头肌：左手扶前面的墙，右手抓右脚踝拉向臀部；膝盖并拢、膝盖朝下
_QD_ST = dict(STAND, thigh_ab=0, shin_ab=0, thigh_ab_l=0, shin_ab_l=0, shin_l=-90, foot_l=0, uarm_l=-10, farm_l=-10,
              uarm_ab_l=8, farm_ab_l=0, grab=0.0)
ANK_QL = ("ankle_l", (0, 4, -10))
_QD_UP = dict(_QD_ST, shin=-262, foot=-200, grab=1.0)
_QD_J0 = body(_QD_ST, ANK_QL)
QD_WALL = _QD_J0["sh_l"][0] + 50
QD_HAND = (QD_WALL, _QD_J0["sh_l"][1] - 4, _QD_J0["sh_l"][2] - 4)


def quad_fix(q, anc):
    J = body(q, anc)
    J = ik(J, "arm_l", QD_HAND, (0, -1, -0.4))
    g = q["grab"]
    if g > 0:
        tgt = _add(J["ankle_r"], (-3, 2, 0))
        J = blend(J, ik(J, "arm_r", _lerp(J["wr_r"], tgt, min(1.0, g * 1.25)), (0.2, -1, 0.6)), ARM_R, 1.0)
    return J


def m_quad():
    fr, tot = tl([(_QD_ST, ANK_QL, 2.0, 0.6), (_QD_UP, ANK_QL, 1.4, 2.0)], 1)
    Js = frames_to_J(fr, quad_fix)
    DEBUG["quad"] = (Js, ["side", "front"])
    wall = wall3d(QD_WALL, h=190, half_w=45)
    return views2(Js, tot, "side", "侧面", "front", "正面", xl=88, xr=300, props=[(wall, False, True)])


# 腘绳肌：坐地，右腿伸直、左腿屈膝；背挺直，从髋部折叠前倾
PEL_S = ("pelvis", (0, 7, 0))
_HM_UP = dict(torso=92, head=0, uarm=-80, uarm_ab=14, farm=-60, farm_ab=0, thigh=0, thigh_ab=3, shin=0, shin_ab=0, foot=88,
              foot_out=0, thigh_l=0, thigh_ab_l=58, shin_l=180, shin_ab_l=-78, foot_l=150, foot_out_l=0)
_HM_DN = dict(_HM_UP, torso=48, head=-6, uarm=-30, farm=-22)


def m_hams():
    fr, tot = tl([(_HM_UP, PEL_S, 2.0, 0.6), (_HM_DN, PEL_S, 1.6, 2.0)], 1)
    Js = frames_to_J(fr)
    DEBUG["hams"] = (Js, ["side", "q34"])
    return views2(Js, tot, "side", "侧面", "q34", "斜前方", xl=70, xr=290, props=[(box3d(-30, 100, 0, 1.5, -30, 22), False, True)])


# 臀肌 · 仰卧 4 字：仰卧屈膝 → 右脚踝搭在左膝上 → 双手抱左大腿后侧拉向胸口
PEL_L = ("pelvis", (0, 12, 0))
_F4_HOOK = dict(torso=180, head=0, uarm=0, uarm_ab=12, farm=0, farm_ab=8, thigh=50, thigh_ab=4, shin=-78, shin_ab=0, foot=0,
                foot_out=0, x4=0.0, hold=0.0)
_F4_X = dict(_F4_HOOK, thigh=75, thigh_ab=40, shin=-10, x4=1.0)
_F4_PULL = dict(_F4_X, thigh_l=116, thigh_ab_l=4, shin_l=24, hold=1.0, head=8)


def f4_fix(q, anc):
    J = body(q, anc)
    if q["x4"] > 0:
        tgt = _add(J["knee_l"], (-4, 7, 5))
        J = blend(J, ik(J, "leg_r", tgt, (0.2, 0.5, 1)), ("knee_r", "ankle_r", "toe_r"), q["x4"])
    if q["hold"] > 0:
        p = _add(_lerp(J["hip_l"], J["knee_l"], 0.75), (0, -5, 0))
        J2 = ik(J, "arm_r", _add(p, (0, 0, 3)), (0, -0.3, 1))
        J2 = ik(J2, "arm_l", _add(p, (0, 0, -3)), (0, -0.3, -1))
        J = blend(J, J2, ARM_R + ARM_L, q["hold"])
    return J


def m_fig4():
    fr, tot = tl([(_F4_HOOK, PEL_L, 1.2, 0.5), (_F4_X, PEL_L, 2.0, 0.3), (_F4_PULL, PEL_L, 1.2, 2.0),
                        (_F4_X, PEL_L, 1.0, 0.2)], 2)
    Js = frames_to_J(fr, f4_fix)
    DEBUG["fig4"] = (Js, ["side", "top"])
    return views2(Js, tot, "side", "侧面", "top", "俯视（从上往下看）", xl=128, xr=338,
                  props=[(box3d(-110, 70, 0, 1.5, -34, 34), False, False)])


# 髋屈肌 · 跪姿弓步：右膝在后跪地（垫子），左脚在前；后侧臀部收紧，髋往前送
KNEE_H = ("knee_r", (0, 5, 10))
_HF_A = dict(torso=90, head=0, uarm=-90, farm=-90, thigh=-92, thigh_ab=0, shin=180, shin_ab=0, foot=180, foot_out=0,
             thigh_l=-8, thigh_ab_l=0, shin_l=-90, shin_ab_l=0, foot_l=0, foot_out_l=0)
_HF_B = dict(_HF_A, torso=93, thigh=-117)
_HF_FOOT = (body(_HF_B, KNEE_H)["knee_l"][0] - 4, 5.0, -10.0)


def hf_fix(q, anc):
    J = body(q, anc)
    J = ik(J, "leg_l", _HF_FOOT, (1, 0.3, 0))
    J["toe_l"] = _add(J["ankle_l"], (SEG["foot"], 0, 0))
    J = ik(J, "arm_r", _add(J["pelvis"], (2, 12, 17)), (-0.4, 0, 1))
    J = ik(J, "arm_l", _add(J["pelvis"], (2, 12, -17)), (-0.4, 0, -1))
    return J


def m_hipflex():
    fr, tot = tl([(_HF_A, KNEE_H, 2.0, 0.6), (_HF_B, KNEE_H, 1.4, 2.0)], 1)
    Js = frames_to_J(fr, hf_fix)
    DEBUG["hipflex"] = (Js, ["side", "q34"])
    return views2(Js, tot, "side", "侧面", "q34", "斜前方", xl=90, xr=300, props=[(pad_at(0, 10, 14), False, False)])


# 小腿 · 弓步压墙：双手扶墙，右腿往后撤一大步伸直，后脚跟压住地面，身体前倾
def _step_target(a, b, t, lift=12.0):
    p = _lerp(a, b, t)
    return (p[0], p[1] + lift * math.sin(math.pi * max(0.0, min(1.0, t))), p[2])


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
    fr, tot = tl([(_CF_ST, ANK_CF, 1.0, 0.4), (_CF_BK, ANK_CF, 2.0, 0.2), (_CF_IN, ANK_CF, 1.4, 2.0),
                        (_CF_BK, ANK_CF, 1.0, 0.1)], 2)
    Js = frames_to_J(fr, cf_fix)
    DEBUG["calf"] = (Js, ["side", "back"])
    wall = wall3d(CF_WALL + 2, h=190, half_w=45)
    return views2(Js, tot, "side", "侧面", "back", "背面", xl=110, props=[(wall, False, False)])


def st_a(title="A 日拉伸（5 个）"):
    cells = [
        ("股四头肌", m_quad(),
         [(1, "站立扶墙，手抓同侧脚踝拉向臀部"), (2, "膝盖并拢、骨盆微微后倾（收紧腹部）"), (3, "感觉在大腿前侧")]),
        ("腘绳肌", m_hams(),
         [(4, "坐地，一腿伸直一腿屈膝"), (5, "背挺直，从髋部折叠前倾"), ("!6", "弯腰去够脚 → 背挺直，从髋部往前倾"),
          (7, "感觉在大腿后侧")]),
        ("臀肌 · 仰卧 4 字", m_fig4(),
         [(8, "仰卧，右脚踝搭在左膝上成 4 字"), (9, "双手抱住左大腿后侧，拉向胸口"), (10, "感觉在右侧臀部深处")]),
        ("髋屈肌 · 跪姿弓步", m_hipflex(),
         [(11, "单膝跪地成弓步，膝盖下垫折起来的垫子"), (12, "后侧臀部用力收紧，然后把髋往前送"),
          (13, "感觉在后腿的大腿根前侧（久坐必做）")]),
        ("小腿 · 弓步压墙", m_calf(),
         [(14, "双手扶墙，一腿后撤伸直"), (15, "脚跟压住地面，身体前倾"), (16, "感觉在后腿小腿肚")]),
    ]
    return coll(title, cells,
                      note="跪着膝盖还是疼：髋屈肌改成站姿弓步（后腿伸直、后侧屁股夹紧、髋往前送）。" + STRETCH_NOTE)


# ================================================================ B 日拉伸
# 胸 · 门框拉伸：右小臂竖着贴门框，手肘与肩同高；身体向前送并转向另一侧（左）
ANK_DR = ("ankle_l", (0, 4, -14))
_DR_ST = dict(STAND, st=0.0, foot_out=4, foot_out_l=4, shin_ab=2, thigh_ab=2, arm=0.0, twist=0)
_DR_J0 = body(_DR_ST, ANK_DR)
DR_X = _DR_J0["sh_r"][0] + 4
DR_Z = _DR_J0["sh_r"][2] + SEG["uarm"] - 2
DR_ELB = (DR_X, _DR_J0["sh_r"][1], DR_Z)
DR_F0 = _DR_J0["ankle_r"]
DR_F1 = (DR_F0[0] + 30, 4.0, DR_F0[2])
_DR_ON = dict(_DR_ST, arm=1.0)
_DR_IN = dict(_DR_ST, st=1.0, arm=1.0, torso=84, thigh_l=-100, twist=-16)


def dr_fix(q, anc):
    J = body(q, anc)
    J = ik(J, "leg_r", _step_target(DR_F0, DR_F1, q["st"], 9), (1, 0.2, 0))
    J["toe_r"] = _add(J["ankle_r"], (SEG["foot"], 0, 0))
    a = q["arm"]
    if a > 0:
        sh = J["sh_r"]
        el = _add(sh, _norm(_sub(DR_ELB, sh)), SEG["uarm"])
        wr = _add(el, (0, SEG["farm"], 0))
        J = dict(J)
        J["el_r"] = _lerp(J["el_r"], el, a)
        J["wr_r"] = _lerp(J["wr_r"], wr, a)
    return J


def m_door():
    fr, tot = tl([(_DR_ST, ANK_DR, 1.2, 0.4), (_DR_ON, ANK_DR, 2.0, 0.3), (_DR_IN, ANK_DR, 1.4, 2.0),
                        (_DR_ON, ANK_DR, 1.0, 0.2)], 2)
    Js = frames_to_J(fr, dr_fix)
    DEBUG["door"] = (Js, ["side", "q34"])
    dr = door3d(DR_X, h=190, half_w=DR_Z + 3)
    return views2(Js, tot, "side", "侧面", "q34", "斜前方", xl=95, xr=300, props=[(dr, True, False)])


# 后三角 · 横臂：右臂伸直横过胸前，左手压住右上臂（不是手肘）拉向身体
LARM = dict(uarm_l=-90, farm_l=-90, uarm_ab_l=6, farm_ab_l=4)
_CA_ST = dict(STAND, press=0.0)
_CA_UP = dict(STAND, **LARM)
_CA_UP.update(uarm=-2, uarm_ab=-62, farm=-2, farm_ab=-62, press=0.0)
_CA_PR = dict(STAND, **LARM)
_CA_PR.update(uarm=-2, uarm_ab=-76, farm=-2, farm_ab=-76, press=1.0)


def ca_fix(q, anc):
    J = body(q, anc)
    p = q["press"]
    if p > 0:
        tgt = _add(_lerp(J["sh_r"], J["el_r"], 0.7), (6, 0, 0))
        J = blend(J, ik(J, "arm_l", tgt, (0.1, -1, -0.4)), ARM_L, min(1.0, p * 1.4))
    return J


def m_cross_arm():
    fr, tot = tl([(_CA_ST, ANK_R, 1.2, 0.4), (_CA_UP, ANK_R, 2.0, 0.2), (_CA_PR, ANK_R, 1.2, 2.0)], 2)
    Js = frames_to_J(fr, ca_fix)
    DEBUG["cross_arm"] = (Js, ["front", "top"])
    return views2(Js, tot, "front", "正面", "top", "俯视（从上往下看）")


# 三头 · 举臂屈肘：右手举过头顶屈肘去摸后背，左手轻推右手肘
_TR_ST = dict(STAND, push=0.0)          # push 同时控制：左手推肘、右肩随举臂上提（让肘尖明显高过头顶）
_TR_UP = dict(STAND, **LARM)
_TR_UP.update(uarm=95, uarm_ab=4, farm=95, farm_ab=0, push=0.0)
_TR_BD = dict(STAND, **LARM)
_TR_BD.update(uarm=100, uarm_ab=8, farm=258, farm_ab=-8, push=0.0)
_TR_PU = dict(STAND, **LARM)
_TR_PU.update(uarm=106, uarm_ab=4, farm=264, farm_ab=2, push=1.0, head=-36)


def tr_fix(q, anc):
    J = body(q, anc)
    p = q["push"]
    J = shift(J, ("sh_r", "el_r", "wr_r"), (0, 14 * p, 0))
    if p > 0:
        J = blend(J, ik(J, "arm_l", _add(J["el_r"], (2, 1, -5)), (0.5, -0.5, -1)), ARM_L, min(1.0, p * 1.4))
    return J


def m_triceps():
    fr, tot = tl([(_TR_ST, ANK_R, 1.0, 0.3), (_TR_UP, ANK_R, 0.8, 0.2), (_TR_BD, ANK_R, 2.0, 0.2),
                        (_TR_PU, ANK_R, 1.6, 2.0)], 3)
    Js = frames_to_J(fr, tr_fix)
    DEBUG["triceps"] = (Js, ["side", "back"])
    return views2(Js, tot, "side", "侧面", "back", "背面")


def st_b(title="B 日（上肢推）拉伸"):
    cells = [
        ("胸 · 门框拉伸", m_door(),
         [(1, "小臂贴住门框，手肘与肩同高"), (2, "身体向前送，并转向另一侧"), (3, "感觉在胸口外侧"),
          (4, "没有门框：小臂贴住结实的立柱或墙角，做法一样")]),
        ("后三角 · 横臂", m_cross_arm(),
         [(5, "右臂横过胸前伸直"), (6, "左手压住右上臂，拉向身体"), ("!7", "压在手肘上 → 改压上臂"), (8, "感觉在右肩后侧")]),
        ("三头 · 举臂屈肘", m_triceps(),
         [(9, "右手举过头顶，屈肘去摸后背"), (10, "左手轻推右手肘"), (11, "感觉在右上臂后侧")]),
    ]
    return coll(title, cells, note=STRETCH_NOTE)


# ---------------------------------------------------------------- 手腕（居家 / 纯徒手 B 日）
def rock_fix(q, anc):
    qq = fit(q, anc, "torso", lambda J: _len(_sub(J["sh_r"], WR_PTS["_r"])), 59.6, -25, 40, it=18)
    J = body(qq, anc)
    J = ik(J, "arm_r", WR_PTS["_r"], (-1, 0, 0.2))
    J = ik(J, "arm_l", WR_PTS["_l"], (-1, 0, -0.2))
    return J


def hand_icon(cx, cy, back, upper, sc=1.5):
    """俯视的手掌特写（人头朝右）：back=False 指尖朝前（右），True 指尖朝向膝盖（左）。
    upper=True 是画面上方那只手（左手）；指尖朝前时拇指朝身体中线。"""
    t = 1 if upper else -1                       # 拇指朝画面下方 / 上方
    g = ['<g transform="translate(%.1f,%.1f) scale(%.2f)%s" stroke-linecap="round">'
         % (cx, cy, sc, " rotate(180)" if back else "")]
    g.append('<rect x="-15" y="-11" width="21" height="22" rx="7" fill="#fde2e7" stroke="%s" stroke-width="2.5"/>' % INK)
    for y in (-8, -2.7, 2.7, 8):
        g.append('<line x1="6" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="4.2"/>' % (y, 20 if abs(y) < 5 else 17, y, INK))
    g.append('<line x1="-5" y1="%d" x2="5" y2="%d" stroke="%s" stroke-width="4.5"/>' % (11 * t, 19 * t, INK))
    g.append("</g>")
    return "".join(g)


def m_wrist(back):
    st = dict(QUAD, thigh=-90, thigh_l=-90, head=-4)
    if back:     # 指尖朝向膝盖：屁股轻轻往后坐
        end = dict(QUAD, thigh=-50, thigh_l=-50, head=-2)
    else:        # 指尖朝前：肩膀往前移、移过手腕
        end = dict(QUAD, thigh=-114, thigh_l=-114, head=-8)
    fr, tot = tl([(st, KNEE_Q, 2.0, 0.5), (end, KNEE_Q, 1.2, 2.0)], 1)
    Js = frames_to_J(fr, rock_fix)
    DEBUG["wrist%d" % back] = (Js, ["side", "top"])
    d = -20 if back else 20
    palms = [(WR_PTS["_r"], _add(WR_PTS["_r"], (d, 0, 0))), (WR_PTS["_l"], _add(WR_PTS["_l"], (d, 0, 0)))]
    xl = 88
    kn = Js[0]["knee_r"]
    left = (floor("side", 14, 204, GY) + prop3d(pad_at(kn[0]), "side", xl, GY, s=S, w=3) + anim(Js, tot, "side", xl, GY, S)
            + prop3d(palms, "side", xl, GY, s=S, col=ACC, w=5) + small(xl, GY + 16, "侧面（红色 = 手掌）", anchor="middle"))
    # 右半格：手掌特写（从上往下看，人头朝右）
    cx = 318
    right = (small(cx, 52, "头的方向 →", col="#374151", size=12, anchor="middle")
             + hand_icon(cx, 90, back, True) + hand_icon(cx, 158, back, False))
    ax = cx + (44 if not back else -44)
    right += arrow((cx + (14 if not back else -14), 123), (ax, 123), col=ACC, w=2.5)
    right += small(cx, 186, "指尖朝前" if not back else "指尖朝向膝盖", col=ACC, size=12, anchor="middle")
    right += small(cx, GY + 16, "手部特写（从上往下看）", anchor="middle")
    sep = '<line x1="210" y1="40" x2="210" y2="%d" stroke="#e5e7eb" stroke-width="1.5" stroke-dasharray="4 4"/>' % (GY + 4)
    return left + right + sep + play_badge(355, 26)


def st_wrist():
    cells = [
        ("先让指尖朝前", m_wrist(0),
         [(1, "跪姿，手掌贴地，先让指尖朝前"), (2, "肩膀慢慢往前移、移过手腕（感到前臂内侧被拉开就停）")]),
        ("适应了：指尖朝向膝盖", m_wrist(1),
         [(3, "适应了再把手转过来，指尖朝向膝盖"), (4, "屁股轻轻往后坐"), (5, "感觉在前臂内侧")]),
    ]
    return coll(TITLES["B"] + "课后拉伸：手腕", cells,
                      note="俯卧撑和撑椅子后必做。膝盖下面垫一块折起来的垫子。" + STRETCH_NOTE)


# ---------------------------------------------------------------- 颈侧（健身房 B 日）
_NK_ST = dict(STAND, ht=0.0, g=0.0, shl=0.0)
_NK_IN = dict(_NK_ST, ht=30.0, g=1.0, shl=-5.0)


def nk_fix(q, anc):
    J = body(q, anc)
    J = head_tilt(J, q["ht"])
    J = shift(J, ("sh_l", "el_l", "wr_l"), (0, q["shl"], 0))
    if q["g"] > 0:
        tgt = _add(J["head"], (2, 4, -12))
        J = blend(J, ik(J, "arm_r", tgt, (0.2, 0.5, 1)), ARM_R, q["g"])
    return J


def m_neck_side(w=840):
    fr, tot = tl([(_NK_ST, ANK_R, 2.0, 0.5), (_NK_IN, ANK_R, 1.4, 2.5)], 1)
    Js = frames_to_J(fr, nk_fix)
    DEBUG["neck_side"] = (Js, ["front", "back"])
    return views2(Js, tot, "front", "正面", "back", "背面", xl=210, xr=630, s=0.78, w=w)


def st_neck():
    cells = [("颈侧", m_neck_side(),
              [(1, "头向右倒"), (2, "右手轻搭在头左侧，不要用力压"), (3, "左肩主动下沉"), (4, "感觉在左侧颈肩")])]
    return coll("B 日拉伸：颈侧", cells, cols=1, note=STRETCH_NOTE)


# ================================================================ C 日拉伸
# 背阔肌：双手抓住齐腰高的固定物，屁股向后坐、胸口向下沉
_LT_A = dict(STAND, torso=32, head=0, thigh=-80, shin=-95, thigh_ab=3, shin_ab=3)
_LT_B = dict(STAND, torso=8, head=6, thigh=-50, shin=-100, thigh_ab=3, shin_ab=3)
_LT_JB = body(_LT_B, ANK_R)
_LT_DX = math.sqrt(57.5 ** 2 - 11 ** 2 - 6 ** 2)
LT_H = {"_r": (_LT_JB["sh_r"][0] + _LT_DX, _LT_JB["sh_r"][1] + 6, 8), "_l": (_LT_JB["sh_r"][0] + _LT_DX, _LT_JB["sh_r"][1] + 6, -8)}


def lt_fix(q, anc):
    J = body(q, anc)
    J = ik(J, "arm_r", LT_H["_r"], (0, -1, 0.4))
    J = ik(J, "arm_l", LT_H["_l"], (0, -1, -0.4))
    return J


def m_lat():
    fr, tot = tl([(_LT_A, ANK_R, 2.0, 0.6), (_LT_B, ANK_R, 1.4, 2.0)], 1)
    Js = frames_to_J(fr, lt_fix)
    DEBUG["lat"] = (Js, ["side", "q34"])
    hx = LT_H["_r"][0]
    post = box3d(hx + 2, hx + 12, 0, 200, -10, 10)
    return views2(Js, tot, "side", "侧面", "q34", "斜前方", xl=80, xr=290, props=[(post, False, True)])


# 二头 · 墙面：右侧对墙，右臂向后伸直、手掌贴墙；上身慢慢转向另一侧（左）
_BI_ST = dict(STAND, tw=0.0, rot=0.0)
_BI_J0 = body(_BI_ST, ANK_R)
BI_WALLZ = _BI_J0["sh_r"][2] + 44
BI_HAND = (_BI_J0["sh_r"][0] - 36, _BI_J0["sh_r"][1] - 2, BI_WALLZ)      # 肩高、往后伸直贴墙
_BI_ON = dict(_BI_ST, tw=1.0)
_BI_TURN = dict(_BI_ST, tw=1.0, rot=12.0)


def bi_fix(q, anc):
    J = rot_upper(body(q, anc), q["rot"])
    k = q["tw"]
    if k > 0:
        J = blend(J, ik(J, "arm_r", BI_HAND, (0, -1, 0)), ARM_R, k)
    return J


def m_biceps():
    fr, tot = tl([(_BI_ST, ANK_R, 1.4, 0.4), (_BI_ON, ANK_R, 2.0, 0.3), (_BI_TURN, ANK_R, 1.2, 2.0)], 2)
    Js = frames_to_J(fr, bi_fix)
    DEBUG["biceps"] = (Js, ["side", "top"])
    z = BI_WALLZ + 3
    return views2(Js, tot, "side", "侧面", "top", "俯视（从上往下看）", props=[(wallz3d(z, -75, 45), False, False)])


# 胸椎旋转 · 穿针：四足跪姿，右手从左手和身体之间穿过去，右肩着地
_TH_A = dict(QUAD, twist=0, thr=0.0)
_TH_B = dict(QUAD, torso=-22, twist=-60, head=-6, thr=1.0)      # 胸口往下沉，右肩、右侧脸落到垫子上（髋仍在膝盖正上方）


def th_fix(q, anc):
    J = body(q, anc)
    J = ik(J, "arm_l", WR_PTS["_l"], (-1, 0.3, -0.5))
    t = q["thr"]
    goal = (WR_PTS["_l"][0] - 20, 4.0, WR_PTS["_l"][2] - 24)
    m = _lerp(J["wr_r"], goal, t)
    m = (m[0], m[1] + 8 * math.sin(math.pi * t), m[2])      # 中途稍微抬离地面再穿过去
    J = ik(J, "arm_r", m, (0.2, 1, 0))
    return head_tilt(J, 20 * t)          # 侧脸贴地


def m_thread():
    fr, tot = tl([(_TH_A, KNEE_Q, 2.0, 0.5), (_TH_B, KNEE_Q, 1.6, 2.0)], 1)
    Js = frames_to_J(fr, th_fix)
    DEBUG["thread"] = (Js, ["side", "front"])
    kn = Js[0]["knee_r"]
    return views2(Js, tot, "side", "侧面", "front", "正面", xl=88, xr=320, props=[(pad_at(kn[0]), False, True)])


# 婴儿式：跪坐，上身趴下双臂前伸，额头触地
KNEE_C = ("knee_r", (0, 5, 12))
_CH_SIT = dict(torso=90, head=0, uarm=-90, uarm_ab=8, farm=-90, farm_ab=0, thigh=-25, thigh_ab=2, shin=180, shin_ab=0,
               foot=180, foot_out=0)
_CH_DN = dict(_CH_SIT, torso=2, head=-38, uarm=-12, farm=-12, uarm_ab=10, farm_ab=0)


def m_child():
    fr, tot = tl([(_CH_SIT, KNEE_C, 2.0, 0.6), (_CH_DN, KNEE_C, 1.6, 2.0)], 1)
    Js = frames_to_J(fr)
    DEBUG["child"] = (Js, ["side", "q34"])
    return views2(Js, tot, "side", "侧面", "q34", "斜前方", xl=70, xr=300, props=[(pad_at(0, 0, 24), False, False)])


def st_c(title="C 日拉伸（4 个）"):
    cells = [
        ("背阔肌", m_lat(),
         [(1, "双手抓住齐腰高的固定物（门框、结实的桌沿、器械立柱）"), (2, "屁股向后坐、胸口向下沉"), (3, "感觉在腋下到腰的侧面")]),
        ("二头 · 墙面", m_biceps(),
         [(4, "手臂向后伸直，手掌贴墙、拇指朝下"), (5, "身体慢慢转向另一侧"), (6, "感觉在上臂前侧")]),
        ("胸椎旋转 · 穿针", m_thread(),
         [(7, "四足跪姿：手在肩膀正下方、膝盖在髋部正下方"), (8, "右手从左手和身体之间穿过去，右肩着地"),
          (9, "感觉在上背、肩胛之间")]),
        ("婴儿式", m_child(),
         [(10, "跪坐，上身趴下，双臂前伸"), (11, "额头触地"), (12, "感觉在整个背部，兼收尾放松")]),
    ]
    return coll(title, cells,
                      note="跪着的动作膝盖下面垫一块折起来的垫子；跪着膝盖还是疼，穿针改成双手扶长凳或桌沿、站着弯腰做，"
                           "婴儿式跳过、换成背阔肌拉伸。" + STRETCH_NOTE)


FIGS = {
    "wu-activate": ("动态激活：颈部侧屈、肩绕环、扩胸 + 交叉", wu_activate),
    "wu-mobility": ("动态激活：猫牛式、髋绕环、前后摆腿", wu_mobility),
    "wu-mobility-gym": ("动态激活：躯干旋转、猫牛式、髋绕环、摆腿（健身房版）", wu_mobility_gym),
    "wu-standing-cat": ("猫牛式 · 跪着膝盖仍疼时的站姿做法", wu_standing_cat),
    "wu-greatest": ("世界最伟大的拉伸", wu_greatest),
    "wu-gym-extra": ("健身房版专项热身：绳索外旋、肩胛下拉", wu_gym_extra),
    "wu-home-extra": ("侧向摆腿、空手肩外旋", wu_home_extra),
    "wu-balance": ("刷牙时单腿站（40–64 岁）", wu_balance),
    "st-a": ("A 日拉伸", st_a),
    "st-b": ("B 日拉伸", st_b),
    "st-wrist": (TITLES["B"] + "课后拉伸：手腕", st_wrist),
    "st-neck": ("B 日拉伸：颈侧", st_neck),
    "st-c": ("C 日拉伸", st_c),
}


# 健身房继续用原图。居家与徒手只换图题，共用原有动作、节奏和要点。
for key, render in (("A", st_a), ("B", st_b), ("C", st_c)):
    heading = TITLES[key] + "课后拉伸"
    FIGS["st-home-" + key.lower()] = (heading, lambda draw=render, title=heading: draw(title))
