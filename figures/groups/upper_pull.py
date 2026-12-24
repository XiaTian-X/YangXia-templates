"""upper_pull 组（v1.8 时叫 upper2）：拉类上肢动作示意图——桌下反向划船、门框划船、毛巾自阻划船、单臂哑铃划船、
俯身反向飞鸟、俯卧 YTW、反向雪天使、哑铃弯举、毛巾自阻弯举。
居家版、纯徒手版、13–17 岁版（a13）、健身房版（C3、C5）共用。用 figures/figures3d.py 的 3D 火柴人画，
每张图两个动图视角 + 关键帧 + 编号要点。

本文件里的本地小工具（库里没有的）：
  hunch()   把躯干画成弓背（胸口中段往背后鼓、头往下垂），用于"弓背"错误示范；
  shrug()   肩膀整体上提（手臂跟着平移），用于"耸肩"错误示范；
  prone()   俯卧姿势 + 手臂按"水平角 / 抬起角"直接摆（YTW、反向雪天使用）；
  yaw_all() 整套关节绕竖直轴转（俯视图让头朝上，字母 Y、T、W 正着看）；
  静态道具：门框（实心墙 + 门洞）、偏到一侧的长凳、毛巾。
"""
import math
import lesson_catalog
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from figures3d import *   # noqa: F401,F403
from figures3d import _add, _sub, _len, _norm, _rot, _dot, _cross   # noqa: F401
from figures import cross, arrow, label, OK, ACC, INK, FAR, PROP   # noqa: F401

GA, GK = 250, 232          # 动图面板地面 y（面板高 270）/ 关键帧面板地面 y（面板高 250）
DEBUG = {}                 # 自检用：图号 -> (Js, 视角列表, 接触点)
TOWEL = '#0ea5e9'          # 毛巾
DB_COL = '#4b5563'         # 哑铃


# ======================================================================= 通用小工具
def lerp3(a, b, u):
    return tuple(a[i] + (b[i] - a[i]) * u for i in range(3))


def shift(segs, dx=0, dy=0, dz=0):
    return [((a[0] + dx, a[1] + dy, a[2] + dz), (b[0] + dx, b[1] + dy, b[2] + dz)) for a, b in segs]


def static_prop(make, J, view, X0, GY, s=1.0):
    """把 animate_prop 用的 make(J) 画成静态线段（关键帧面板用）。"""
    o = []
    for a, b, col, w in make(J):
        P = project({"a": a, "b": b}, view, X0, GY, s)
        o.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="%s" stroke-linecap="round"/>'
                 % (P["a"][0], P["a"][1], P["b"][0], P["b"][1], col, w))
    return "".join(o)


def apanel(Js, tot, view, X0, GY=GA, props=(), moving=None, s=1.0, fl=True, extra='', breath=None):
    """上排动图面板：地面 + 固定道具 + 人 + 跟手走的道具 + 动图角标。props = [(segs, 颜色)]。"""
    o = floor(view, 20, 400, GY, X0=X0) if fl else ''
    for segs, col in props:
        o += prop3d(segs, view, X0, GY, s, col=col)
    o += animate(Js, tot, view, X0, GY, s, breath_at=breath)
    if moving:
        o += animate_prop(Js, tot, view, X0, GY, moving, s)
    return o + extra + play_badge(355, 26)


def kpanel(J, view, X0, GY=GK, props=(), moving=None, s=1.0, ghost=None, fl=True, w=210):
    """关键帧面板：返回 (svg, P)。ghost = 半透明起始姿势的 J。"""
    o = floor(view, 8, w - 8, GY, X0=X0) if fl else ''
    for segs, col in props:
        o += prop3d(segs, view, X0, GY, s, col=col)
    if ghost is not None:
        g, _ = draw(ghost, view, X0, GY, s, ghost=True)
        o += g
    sv, P = draw(J, view, X0, GY, s)
    o += sv
    if moving:
        o += static_prop(moving, J, view, X0, GY, s)
    return o, P


def proj(view, X0, GY, pt, s=1.0):
    return project({"a": pt}, view, X0, GY, s)["a"]


def off(p, dx, dy):
    return (p[0] + dx, p[1] + dy)


def mid2(a, b, t=0.5):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def straight_body(alpha, back=True):
    """身体绷直成一条线时的参数：back=True 仰着（头在 -x 一侧，桌下划船），
    alpha = 身体与地面的夹角（头高）。"""
    return dict(torso=180 - alpha, head=-8, thigh=-alpha, shin=-alpha, thigh_ab=3, shin_ab=0,
                foot=90 - alpha, foot_out=0)


def shrug(J, dy=9):
    """耸肩：肩、肘、腕整体上移 dy。"""
    J = dict(J)
    for k in ("sh_r", "el_r", "wr_r", "sh_l", "el_l", "wr_l"):
        J[k] = (J[k][0], J[k][1] + dy, J[k][2])
    return J


def hunch(J, amt=11, head_drop=10):
    """弓背：躯干中段往背后鼓（画法：把 chest 点挪到鼓包顶点），头、颈往胸口方向垂。"""
    J = dict(J)
    pv, ch, nk = J["pelvis"], J["chest"], J["neck"]
    up = _norm(_sub(ch, pv))
    face = _norm(_sub(J["face"], J["head"]))
    backv = _norm(_sub(tuple(-f for f in face), tuple(up[i] * _dot(tuple(-f for f in face), up) for i in range(3))))
    J["chest"] = _add(_add(pv, up, 46), backv, amt)
    # 颈和头往前下方垂
    for k in ("neck", "head", "face"):
        J[k] = _add(J[k], face, head_drop * (0.5 if k == "neck" else 1.0))
        J[k] = _add(J[k], up, -head_drop * (0.3 if k == "neck" else 0.7))
    return J


def yaw_all(J, deg, center):
    """整套关节绕过 center 的竖直轴转 deg 度（正 = 从上往下看逆时针，人向左转）。"""
    out = {}
    for k, v in J.items():
        r = _rot(_sub(v, center), (0, 1, 0), deg)
        out[k] = _add(center, r)
    return out


# ======================================================================= 1. 桌下反向划船
TBL_H, TBL_HW = 78, 75          # 桌高；桌子长边的一半（人在长边正中间）
TR_ANK = ('ankle_r', (95, 4, 11))
TR_TOP = 4                      # 桌面厚度


def _tr_body(alpha):
    return body(straight_body(alpha), TR_ANK)


_b0 = _tr_body(4)
TR_G = (_b0["sh_r"][0] + 18, TBL_H - TR_TOP - 3, 27)        # 右手握点（桌沿外下角，略比肩宽）
TR_EDGE = TR_G[0] - 2                                         # 桌沿 x
TR_TABLE = table3d(TR_EDGE - 82, TR_EDGE, h=TBL_H, half_w=TBL_HW)


def _tr_grip(side):
    return (TR_G[0], TR_G[1], TR_G[2] if side == "r" else -TR_G[2])


def _tr_arms(J):
    J = ik(J, "arm_r", _tr_grip("r"), (0.35, -1, 0.7))
    return ik(J, "arm_l", _tr_grip("l"), (0.35, -1, -0.7))


def _tr_alpha_for(dist):
    """身体角度：让右肩到握点的距离 = dist（二分）。"""
    lo, hi = 0.0, 40.0
    for _ in range(30):
        m = (lo + hi) / 2
        d = _len(_sub(_tr_body(m)["sh_r"], TR_G))
        if d > dist:
            lo = m
        else:
            hi = m
    return (lo + hi) / 2


TR_A0 = _tr_alpha_for(59.4)     # 手臂伸直
TR_A1 = _tr_alpha_for(25)       # 胸口拉到接近桌沿


def _tr_fix(q, anc):
    return _tr_arms(body(q, anc))


def _tr_bent():
    """最简单的一级：膝盖弯曲、脚踩地（上身同起始姿势）。"""
    J = body(dict(straight_body(TR_A0), foot=0, foot_out=0), TR_ANK)
    for sd, z in (("r", 11), ("l", -11)):
        J = ik(J, "leg_" + sd, (J["pelvis"][0] + 66, 4, z), (0.2, 1, 0))
    return _tr_arms(J)


def _tr_sag():
    """错误：屁股下沉——肩膀拉到高处，髋往地面掉，身体折成一个角。"""
    base = dict(straight_body(TR_A1), thigh=-1, shin=-1, head=-14)
    q = fit(base, TR_ANK, "torso", lambda J: _len(_sub(J["sh_r"], TR_G)), 33, 132, 178)
    return _tr_arms(body(q, TR_ANK))


def table_row():
    p0 = straight_body(TR_A0)
    p1 = dict(straight_body(TR_A1), head=-14)
    fr, tot = timeline([(p0, TR_ANK, 1.0, 0.5, "呼气"), (p1, TR_ANK, 2.0, 1.0, "吸气", "把气呼完")])   # 拉起 1 秒、顶点停 1 秒、下放 2 秒
    Js = frames_to_J(fr, _tr_fix)
    DEBUG["table-row"] = (Js, ["side", "top"], [("wr_r", _tr_grip("r"), 1.5), ("wr_l", _tr_grip("l"), 1.5)])
    a1 = apanel(Js, tot, "side", 265, props=[(TR_TABLE, PROP)], breath=(14, 38))
    a2 = apanel(Js, tot, "top", 255, GY=150, props=[(TR_TABLE, PROP_LIGHT)], fl=False)
    j0, j1 = _tr_fix(full(p0), TR_ANK), _tr_fix(full(p1), TR_ANK)
    S, X = 0.8, 112
    T = [(TR_TABLE, PROP)]
    k1, P = kpanel(j0, "side", X, props=T, s=S)
    k1 += (guide(P["ankle_r"], P["head"]) + mk(off(P["wr_r"], 16, -4), 4)
           + mk(off(P["ankle_r"], 2, -22), 5) + mk(off(P["pelvis"], 0, -18), 9))
    k2, P = kpanel(j1, "side", X, props=T, s=S, ghost=j0)
    k2 += (arrow(off(P["chest"], 30, 52), off(P["chest"], 30, 12)) + mk(off(P["sh_r"], -12, 22), 6)
           + mk(off(P["chest"], 30, -16), 7))
    k3, P = kpanel(_tr_bent(), "side", X, props=T, s=S)
    k3 += mk(off(P["knee_r"], 4, -20), 10)
    k4, P = kpanel(_tr_sag(), "side", X, props=T, s=S)
    k4 += cross(186, 62) + mk(off(P["pelvis"], 22, -16), "!12")
    return sheet("桌下反向划船", [("侧面", a1), ("俯视（桌面当作透明）", a2)],
                 [("起始：手臂伸直，脚跟着地", k1), ("先夹背，再把胸拉向桌沿", k2),
                  ("最简单：屈膝、脚踩地", k3), ("错误：屁股下沉", k4)],
                 [("准备", [(1, "只用结实的四腿实木餐桌；玻璃、折叠、带轮的桌子不行"),
                           (2, "躺在桌子长边的正中间、两条桌腿之间"),
                           (3, "先坐在桌子长边旁的地上，躺下，头先慢慢滑进桌底（别抬头），挪到胸口在桌沿正下方"),
                           (4, "双手从下往上包住桌沿，略比肩宽；硌手就垫毛巾")]),
                  ("做法", [(5, "身体绷直、脚跟着地，手臂伸直挂住"),
                           (6, "先沉肩，把两块肩胛骨往后、往下夹"),
                           (7, "再弯手肘，把胸口拉向桌沿，拉到最近停 1 秒"),
                           (8, "慢慢放下，直到手臂伸直")]),
                  ("要点", [(9, "头、髋、脚跟一条直线；练背的中上部和手臂前侧"),
                           (10, "屈膝脚踩地最简单，腿伸直更难，脚搭椅子最难")]),
                  ("常见错误", [("!11", "只用手臂拽、背没感觉 → 拉之前先沉肩夹背"),
                               ("!12", "屁股下沉 → 收紧屁股；做不到就屈膝"),
                               ("!13", "耸肩、下巴往前够 → 肩膀放下，下巴微收")]),
                  ("呼吸节奏", "呼气，把胸拉向桌沿约 1 秒 → 顶点停约 1 秒，把气慢慢呼完 → 吸气，慢慢放下约 2 秒（放慢几秒以正文为准）；不憋气。")],
                 note="防翻：桌沿伸出桌腿不超过一掌宽；桌面清空，桌子另一侧压几摞厚书或请人用手压住（靠墙只能防滑、防不了翘）；"
                      "未成年人每次都要家长压住；第一次先屈膝挂上去 5–10 秒，确认不翘不滑。"
                      "做完：先慢慢放下，屁股落地后再松手；屈膝躺平，往脚那头挪，从进来的桌子长边出去，头完全离开桌沿再坐起来。"
                      "手指手腕硌得疼垫毛巾；肩膀疼就拉小一点，还疼今天换别的划船。")




# ======================================================================= 2. 门框划船
DR_ANK = ('ankle_r', (0, 4, 12))
DR_XD = 16                      # 门框竖棱（门框和墙面相交的那道棱）所在的 x：脚尖正前方
DR_H = 180


def door_segs(xd=DR_XD, H=DR_H, jd=14):
    """实心墙上的门框：人正对的竖棱在 z = 0；墙在人的左手边（z<0），门洞在右手边（z>0）。"""
    return [((xd, 0, 0), (xd, H, 0)), ((xd + jd, 0, 0), (xd + jd, H, 0)), ((xd, H, 0), (xd + jd, H, 0)),
            ((xd, 0, -70), (xd, H + 16, -70)), ((xd, H + 16, -70), (xd, H + 16, 95)), ((xd, H, 0), (xd, H, 85)),
            ((xd, 0, 85), (xd, H, 85)), ((xd + jd, 0, 85), (xd + jd, H, 85)), ((xd, H + 16, 95), (xd, 0, 95)),
            ((xd, 0, -70), (xd, 0, 0))]


DR_DOOR = door_segs()
# 俯视用的平面图：墙（有厚度）在人的左前方，门洞在右前方，人正对的那道棱在 z = 0
DR_PLAN = (box3d(DR_XD, DR_XD + 14, 0, 0, -60, 0) + box3d(DR_XD, DR_XD + 14, 0, 0, 75, 92))


def _dr_params(beta):
    return dict(torso=90 + beta, head=-4, thigh=-90 + beta, shin=-90 + beta, foot=0, foot_out=0,
                thigh_ab=1, shin_ab=0)


def _dr_body(beta):
    return body(_dr_params(beta), DR_ANK)


def _dr_grips():
    sh = _dr_body(15)["sh_r"]
    hi = (DR_XD - 1, 0, 2)
    d2 = (hi[0] - sh[0]) ** 2 + (hi[2] - sh[2]) ** 2
    gy = sh[1] + math.sqrt(59.2 ** 2 - d2)
    return (DR_XD - 1, gy, 2), (DR_XD - 1, gy - 13, -2)


DR_GR, DR_GL = _dr_grips()      # 右手在上、左手在下，上下叠握在棱上


def _dr_arms(J):
    J = ik(J, "arm_r", DR_GR, (-1, -0.3, 0.8))
    return ik(J, "arm_l", DR_GL, (-1, -0.3, -0.8))


def _dr_fix(q, anc):
    return _dr_arms(body(q, anc))


def _dr_beta_for(dist):
    lo, hi = 0.0, 15.0
    for _ in range(30):
        m = (lo + hi) / 2
        if _len(_sub(_dr_body(m)["sh_r"], DR_GR)) > dist:
            hi = m
        else:
            lo = m
    return (lo + hi) / 2


DR_B1 = _dr_beta_for(30)


def door_row():
    p0 = _dr_params(15)
    p1 = dict(_dr_params(DR_B1), head=-8)
    fr, tot = timeline([(p0, DR_ANK, 1.0, 0.5, "呼气"), (p1, DR_ANK, 2.0, 1.0, "吸气", "把气呼完")])   # 拉近 1 秒、停 1 秒、放回 2 秒
    Js = frames_to_J(fr, _dr_fix)
    DEBUG["door-row"] = (Js, ["side", "top"], [("wr_r", DR_GR, 1.5), ("wr_l", DR_GL, 1.5), ("ankle_r", DR_ANK[1], 0.5)])
    a1 = apanel(Js, tot, "side", 230, props=[(DR_DOOR, PROP)], breath=(14, 38))
    plan = (label(285, 100, "墙", "#6b7280", 12) + label(285, 196, "门洞", "#6b7280", 12)
            + label(40, 140, "身后清空", "#6b7280", 12))
    a2 = apanel(Js, tot, "top", 225, GY=135, props=[(DR_PLAN, PROP)], fl=False, extra=plan, s=1.3)
    j0, j1 = _dr_fix(full(p0), DR_ANK), _dr_fix(full(p1), DR_ANK)
    D = [(DR_DOOR, PROP)]
    X = 120
    k1, P = kpanel(j0, "side", X, props=D, s=0.9)
    k1 += (guide(P["ankle_r"], P["head"]) + mk(off(P["wr_r"], 20, -12), 4) + mk(off(P["toe_r"], 4, -22), 5)
           + mk(off(P["pelvis"], -22, 0), 6))
    k2, P = kpanel(j1, "side", X, props=D, s=0.9, ghost=j0)
    k2 += (arrow(off(P["pelvis"], -50, -10), off(P["pelvis"], -18, -10)) + mk(off(P["pelvis"], -40, 14), 7))
    tw = _dr_arms(body(dict(p0, twist=28), DR_ANK))
    k3, P = kpanel(tw, "top", 105, GY=126, props=[(DR_PLAN, PROP)], fl=False, s=1.1)
    k3 += cross(186, 62) + mk(off(P["sh_l"], -6, -20), "!13")
    bad = fit(dict(torso=100, head=-4, thigh=-30, shin=-118, foot=0, foot_out=0, thigh_ab=1, shin_ab=0), DR_ANK,
              "torso", lambda J: -_len(_sub(J["sh_r"], DR_GR)), -58.5, 80, 140)
    k4, P = kpanel(_dr_arms(body(bad, DR_ANK)), "side", X, props=D, s=0.9)
    k4 += cross(40, 62) + mk(off(P["pelvis"], -22, 4), "!11")
    return sheet("门框划船", [("侧面", a1), ("俯视：正对门框那道棱", a2)],
                 [("起始：手臂伸直，身体后倒", k1), ("先夹背，再把胸口拉向门框", k2),
                  ("错误：身体往一边转（俯视）", k3), ("错误：屁股往后坐", k4)],
                 [("准备", [(1, "只用实心墙体的门框：先抓住往后拉几下，不晃不响才用"),
                           (2, "门扇固定全开，用没合页的那一侧门框（免得夹手）"),
                           (3, "站在门洞外面（身后是空地），正对门框和墙相交的那道棱，棱在两脚中间正前方"),
                           (4, "两手一上一下握住这道棱：手指勾住门洞里侧，拇指扣在墙的那一面，手在胸口高度")]),
                  ("做法", [(5, "双脚脚尖抵住门框底部，手臂伸直，身体慢慢往后倒"),
                           (6, "从头到脚跟绷成一条直线"),
                           (7, "先把肩胛骨往后夹，再把胸口拉向门框"),
                           (8, "慢慢放回，直到手臂伸直")]),
                  ("要点", [(9, "身体越往后倒越难：从接近直立开始"),
                           (10, "两只手用一样的力，胸口一直正对门框")]),
                  ("常见错误", [("!11", "屁股往后坐 → 身体保持直线，不是蹲着拉"),
                               ("!12", "只用手臂拉 → 先夹背，再弯手肘"),
                               ("!13", "身体往一边转 → 站直一点、拉浅一点")]),
                  ("呼吸节奏", "呼气，把胸口拉向门框约 1 秒 → 停约 1 秒，把气慢慢呼完 → 吸气，放回到手臂伸直约 2 秒（放慢几秒以正文为准）；不憋气。")],
                 note="防摔：身后清空、铺垫子，穿鞋（别只穿袜子），手出汗先擦干；感觉手要滑，先屈膝蹲下、让脚底着力再松手。"
                      "不要用门把手，也不要把毛巾、床单挂在门上拉；不要站进门洞里做：身后就是对面门框，往后倒会撞头。"
                      "手指手腕疼：站直一点、倒得少一点。")


# ======================================================================= 3. 毛巾自阻划船（等长）
TW_ANK = ('ankle_r', (20, 6, 11))          # 脚放在 x≈20：斜前方视角里脚和影子落在地面带内
TW_BASE = dict(torso=90, head=-6, thigh=-4, shin=-4, thigh_ab=1, shin_ab=0, foot=78, foot_out=0)
TW_REL = dict(TW_BASE, uarm=-62, farm=-28, uarm_ab=8, farm_ab=-6)
TW_PULL = dict(TW_BASE, uarm=-118, farm=-8, uarm_ab=8, farm_ab=-4)


def _sole(J, sd):
    a, t = J["ankle_" + sd], J["toe_" + sd]
    return (a[0] * 0.45 + t[0] * 0.55 + 4, a[1] * 0.45 + t[1] * 0.55, a[2] * 0.45 + t[2] * 0.55)


def towel_feet(J):
    """毛巾中段绕过双脚脚掌，两端在手里。"""
    sr, sl = _sole(J, "r"), _sole(J, "l")
    return [(J["wr_r"], sr, TOWEL, 4), (sr, sl, TOWEL, 5), (sl, J["wr_l"], TOWEL, 4)]


def towel_row():
    fr, tot = timeline([(TW_REL, TW_ANK, 1.0, 4.0, "呼气", "吸气"), (TW_PULL, TW_ANK, 1.0, 10.0, "吸气", "自然呼吸")], fps=6)
    fr.breath = ["吸气"] * 9 + ["自然呼吸"] * 15 + fr.breath[24:]     # 放松：先吸气把气喘匀（1.5 秒），之后自然呼吸   # 对抗 10 秒、放松约 5 秒
    Js = frames_to_J(fr)
    DEBUG["towel-row"] = (Js, ["side", "q34"], [("ankle_r", TW_ANK[1], 0.5)])
    a1 = apanel(Js, tot, "side", 210, moving=towel_feet, breath=(14, 38))
    a2 = apanel(Js, tot, "q34", 246, GY=215, moving=towel_feet)
    j0, j1 = body(TW_REL, TW_ANK), body(TW_PULL, TW_ANK)
    X = 115
    k1, P = kpanel(j0, "side", X, moving=towel_feet)
    k1 += (guide(P["pelvis"], P["neck"]) + mk(off(P["chest"], -22, 6), 1) + mk(off(P["toe_r"], 14, -14), 2))
    k2, P = kpanel(j1, "side", X, moving=towel_feet, ghost=j0)
    k2 += (arrow(off(P["wr_r"], 26, -22), off(P["wr_r"], -8, -22)) + arrow(off(P["toe_r"], -6, -30), off(P["toe_r"], 22, -30))
           + mk(off(P["el_r"], -16, 10), 3) + mk(off(P["toe_r"], 12, -48), 4) + mk(off(P["sh_r"], -22, -14), 5))
    k3, P = kpanel(j1, "q34", 121, GY=212, moving=towel_feet)
    hd = P["head"]
    k3 += ('<rect x="%.1f" y="%.1f" width="86" height="24" rx="12" fill="#ecfdf5" stroke="%s"/>' % (hd[0] + 16, hd[1] - 38, OK)
           + label(hd[0] + 59, hd[1] - 21, "一、二、三……", OK, 12, "middle") + mk(off(hd, 0, -40), "!9"))
    k4, P = kpanel(shrug(j1, 10), "side", X, moving=towel_feet)
    k4 += cross(186, 62) + mk(off(P["sh_r"], -18, -16), "!10")
    return sheet("毛巾自阻划船（等长）", [("侧面", a1), ("斜前方", a2)],
                 [("坐好：毛巾绕过双脚脚掌", k1), ("手往后拉、脚往前蹬，停住", k2),
                  ("对抗时小声数数", k3), ("错误：耸肩", k4)],
                 [("准备", [(1, "坐在地上，双腿伸直，腰背挺直"),
                           (2, "毛巾中段绕过双脚脚掌，双手握住两端")]),
                  ("做法", [(3, "手肘往后拉，拉到贴近腰侧"),
                           (4, "同时脚掌往前蹬，和手对抗"),
                           (5, "在这个位置用七成力对抗 10 秒，肩胛骨夹紧"),
                           (6, "放松 5 秒，再做下一次")]),
                  ("要点", [(7, "没有重量，用腿对抗手臂；力用多大由你控制"),
                           (8, "练背的中上部")]),
                  ("常见错误", [("!9", "憋气 → 对抗时边小声数数，数不出来就减点力"),
                               ("!10", "耸肩 → 先把肩膀放下再拉")]),
                  ("呼吸节奏", "呼气，手肘拉到腰侧约 1 秒 → 对抗 10 秒：自然呼吸，小声数“一、二、三……十”，数得出声就没憋气 → "
                              "放松 5 秒：吸气，把气喘匀。动图按真实时间播放。")],
                 note="有高血压的人跳过这个动作——等长发力会让血压明显升高。")


# ======================================================================= 4. 单臂哑铃划船
BENCH_H = 38
SA_ANC = ('pelvis', (0, 86, 0))
SA_BASE = dict(torso=10, head=-14, thigh_l=-95, shin_l=180, shin_ab_l=0, thigh_ab_l=0, foot_l=-150,
               foot=0, foot_out=15, uarm=-90, farm=-90, uarm_ab=4, farm_ab=2)
SA_TOP = dict(SA_BASE, uarm=-202, farm=-96, uarm_ab=6, farm_ab=4)
SA_BENCH = shift(bench3d(-62, 88, h=BENCH_H, half_w=14), dz=-15)
SA_HAND_L = (66, BENCH_H + 4, -17)
SA_FOOT_R = (-16, 4, 30)


def _sa_fix(q, anc):
    J = body(q, anc)
    J = ik(J, "arm_l", SA_HAND_L, (-0.3, 0, -1))
    return ik(J, "leg_r", SA_FOOT_R, (1, 0.2, 0.3))


def dumbbell_r(axis):
    def make(J):
        return [(a, b, DB_COL, 5) for a, b in dumbbell3d(J["wr_r"], axis)]
    return make


def dumbbells(axis_r, axis_l=None):
    def make(J):
        out = [(a, b, DB_COL, 5) for a, b in dumbbell3d(J["wr_r"], axis_r)]
        return out + [(a, b, DB_COL, 5) for a, b in dumbbell3d(J["wr_l"], axis_l or axis_r)]
    return make


def sa_db_row():
    fr, tot = timeline([(SA_BASE, SA_ANC, 1.0, 0.5, "呼气"), (SA_TOP, SA_ANC, 2.5, 1.0, "吸气", "自然呼吸")])   # 拉起 1 秒、顶点夹一下、慢慢放下（具体秒数以正文为准）
    Js = frames_to_J(fr, _sa_fix)
    DEBUG["sa-db-row"] = (Js, ["side", "top"], [("wr_l", SA_HAND_L, 1.5), ("ankle_r", SA_FOOT_R, 1.5)])
    db = dumbbell_r((1, 0, 0))
    B = [(SA_BENCH, PROP)]
    a1 = apanel(Js, tot, "side", 190, props=B, moving=db, breath=(14, 38))
    a2 = apanel(Js, tot, "top", 205, GY=150, props=[(SA_BENCH, PROP_LIGHT)], moving=db, fl=False, s=1.2)
    j0, j1 = _sa_fix(full(SA_BASE), SA_ANC), _sa_fix(full(SA_TOP), SA_ANC)
    X = 100
    k1, P = kpanel(j0, "side", X, props=B, moving=db, s=0.9)
    k1 += (guide(P["pelvis"], P["neck"]) + mk(off(P["chest"], -14, -22), 5) + mk(off(P["wr_l"], 16, -8), 2)
           + mk(off(P["knee_l"], -6, -20), 1) + mk(off(P["ankle_r"], -20, -8), 3) + mk(off(P["wr_r"], 20, 6), 4))
    k2, P = kpanel(j1, "side", X, props=B, moving=db, s=0.9, ghost=j0)
    k2 += (arrow(off(P["wr_r"], 26, 50), off(P["wr_r"], 26, 8)) + mk(off(P["el_r"], 0, -20), 6)
           + mk(off(P["chest"], 6, -24), 7))
    flare = _sa_fix(full(dict(SA_TOP, uarm=-180, uarm_ab=80, farm=-92, farm_ab=0)), SA_ANC)
    k3, P = kpanel(flare, "top", 95, GY=138, props=[(SA_BENCH, PROP_LIGHT)], moving=db, s=0.9, fl=False)
    k3 += cross(186, 62) + mk(off(P["el_r"], 18, 8), "!12")
    hb = hunch(j0, 12, 12)
    k4, P = kpanel(hb, "side", X, props=B, moving=db, s=0.9)
    k4 += cross(186, 62) + mk(off(P["chest"], 0, -24), "!13")
    return sheet("单臂哑铃划船", [("侧面", a1), ("俯视：手肘贴着身体走", a2)],
                 [("起始：一手一膝撑住", k1), ("手肘贴身拉到腰侧", k2),
                  ("错误：手肘外展成 90°（俯视）", k3), ("错误：弓背", k4)],
                 [("准备", [(1, "左膝跪在长凳上（或沙发、床沿）"),
                           (2, "左手撑凳，手在肩膀正下方"),
                           (3, "右脚站地，稍往后、往外一点站稳"),
                           (4, "右手垂直持哑铃，手臂自然伸直")]),
                  ("做法", [(5, "背保持平直，像一张桌子"),
                           (6, "手肘贴着身体，往后上方拉到腰侧"),
                           (7, "顶点肩胛骨往中间夹（停几秒以正文为准）"),
                           (8, "慢慢放到手臂完全伸直（下放几秒以正文为准）")]),
                  ("要点", [(9, "胸口始终朝下；练腋下到腰侧的背阔肌和上背"),
                           (10, "一侧做完规定次数，再换另一侧")]),
                  ("常见错误", [("!11", "身体跟着转、甩上去 → 胸口朝下，慢慢拉"),
                               ("!12", "手肘外展成 90° → 手肘贴着身体走"),
                               ("!13", "弓背 → 背平得像桌面，撑的手在肩膀下"),
                               ("!14", "耸肩 → 肩膀离耳朵远一点")]),
                  ("呼吸节奏", "呼气，拉起约 1 秒 → 顶点夹一下（停不停、停几秒以正文为准，停住时自然呼吸）→ 吸气，慢慢放下（几秒以正文为准）；不憋气。")],
                 note="腰不舒服：先看背平不平、撑的手在不在肩膀正下方；可以把手和膝撑到更高的地方（比如沙发扶手）。"
                      "还疼就按正文换替代动作。")


# ======================================================================= 5. 俯身反向飞鸟
RF_ANK = ('ankle_r', (0, 4, 12))
_RF = dict(torso=45, head=-2, thigh=-70, shin=-96, thigh_ab=4, foot_out=8)
RF_DN = plant(dict(_RF, uarm=-90, farm=-98, uarm_ab=8, farm_ab=-4), "shin_ab", 12, lo=-30, hi=40)
RF_UP = plant(dict(_RF, uarm=-90, farm=-90, uarm_ab=86, farm_ab=74), "shin_ab", 12, lo=-30, hi=40)


def rear_fly():
    fr, tot = timeline([(RF_DN, RF_ANK, 1.0, 0.4, "呼气"), (RF_UP, RF_ANK, 2.0, 0.3, "吸气")])   # 打开约 1 秒、放下约 2 秒
    Js = frames_to_J(fr)
    db = dumbbells((1, 0, 0))
    DEBUG["rear-fly"] = (Js, ["side", "front"], [("ankle_r", RF_ANK[1], 0.5)])
    a1 = apanel(Js, tot, "side", 210, moving=db, breath=(14, 38))
    a2 = apanel(Js, tot, "front", 210, GY=232, moving=db)
    j0, j1 = body(RF_DN, RF_ANK), body(RF_UP, RF_ANK)
    k1, P = kpanel(j0, "side", 110, moving=db)
    k1 += (guide(P["pelvis"], P["head"]) + mk(off(P["chest"], -6, -26), 1) + mk(off(P["pelvis"], -22, 10), 2)
           + mk(off(P["el_r"], 18, 4), 3))
    k2, P = kpanel(j1, "front", 105, GY=226, moving=db, ghost=j0)
    k2 += (arrow(off(P["wr_r"], 14, 34), off(P["wr_r"], 6, 10), curve=-8)
           + arrow(off(P["wr_l"], -14, 34), off(P["wr_l"], -6, 10), curve=8)
           + guide(off(P["wr_r"], -6, 0), off(P["wr_l"], 6, 0)) + mk(off(P["wr_r"], 0, -22), 5) + mk(off(P["head"], 0, -26), 8))
    k3, P = kpanel(hunch(j0, 13, 12), "side", 110, moving=db)
    k3 += cross(186, 62) + mk(off(P["chest"], 2, -24), "!10")
    bad = body(dict(RF_UP, uarm_ab=70, farm=-40, farm_ab=20), RF_ANK)
    k4, P = kpanel(shrug(bad, 9), "front", 105, GY=226, moving=db)
    k4 += cross(186, 62) + mk(off(P["sh_r"], -4, -24), "!9") + mk(off(P["el_l"], 4, 22), "!12")
    return sheet("俯身反向飞鸟", [("侧面", a1), ("正面", a2)],
                 [("起始：屈髋前倾约 45°", k1), ("正面：像展翅一样打开", k2),
                  ("错误：弓背", k3), ("错误：耸肩、手肘越弯越多", k4)],
                 [("准备", [(1, "屁股往后推、上身前倾到约 45°，背挺直"),
                           (2, "弯的是大腿根，不是腰"),
                           (3, "双手持哑铃自然下垂，手肘微屈")]),
                  ("做法", [(4, "像展翅一样，双手往两侧打开"),
                           (5, "打开到手臂与地面平行"),
                           (6, "慢慢放回，手肘一直保持微屈")]),
                  ("要点", [(7, "练后肩和上背，是改善圆肩驼背的主力"),
                           (8, "从正面看，两只手一起到平")]),
                  ("常见错误", [("!9", "耸肩 → 肩膀离耳朵远一点"),
                               ("!10", "弓背 → 屁股往后推，背挺直"),
                               ("!11", "靠甩上去 → 慢慢打开、慢慢放"),
                               ("!12", "手肘越弯越多 → 手肘保持微屈不变")]),
                  ("呼吸节奏", "呼气，往两侧打开约 1 秒 → 吸气，慢慢放回约 2 秒；不憋气。")],
                 note="降阶 / 腰不舒服：坐在椅子前沿，上身前倾、胸口靠近大腿做，腰几乎不用出力。"
                      "骨量低、骨质疏松的不用坐姿版（也是弯腰拿哑铃），换成俯卧 T 字（见 YTW 里的 T）。")


# ======================================================================= 6–7. 俯卧：YTW、反向雪天使
PR_ANC = ('pelvis', (0, 12, 0))
PR_BASE = dict(torso=4, head=-12, thigh=184, shin=180, foot=-172, thigh_ab=3, shin_ab=0, foot_out=0,
               uarm=-90, farm=-90, ua_a=170, fa_a=170, lift=5)
REST, UP = -11.5, 7
PR_MAT = mat3d(-112, 112, 46)


def prone(**kw):
    return dict(PR_BASE, **kw)


def _prone_fix(q, anc):
    """手臂按"水平角"摆：ua_a / fa_a = 上臂 / 前臂与头的方向（+x）的夹角（0 = 往头顶伸，90 = 往两侧平伸，
    180 = 贴着身体往脚的方向），lift = 抬离水平面的角度（负 = 放在地上）。"""
    J = body(q, anc)
    e = math.radians(q["lift"])
    for sd, sg in (("r", 1), ("l", -1)):
        sh = J["sh_" + sd]
        a1, a2 = math.radians(q["ua_a"]), math.radians(q["fa_a"])
        u = (math.cos(e) * math.cos(a1), math.sin(e), sg * math.cos(e) * math.sin(a1))
        f = (math.cos(e) * math.cos(a2), math.sin(e), sg * math.cos(e) * math.sin(a2))
        J["el_" + sd] = _add(sh, u, SEG["uarm"])
        J["wr_" + sd] = _add(J["el_" + sd], f, SEG["farm"])
    return J


def top_up(J):
    """俯视用：整个人转 90°，头朝画面上方（人的右手在画面右边）。"""
    return yaw_all(J, 90, (0, 0, 0))


def rot_segs(segs, deg=90):
    return [(_rot(a, (0, 1, 0), deg), _rot(b, (0, 1, 0), deg)) for a, b in segs]


MAT_TOP = rot_segs(PR_MAT)


def _prone_sheet_anim(fid, keys, fps=8):
    fr, tot = timeline(keys, fps=fps)
    Js = frames_to_J(fr, _prone_fix)
    Jt = [top_up(J) for J in Js]
    DEBUG[fid] = (Js, ["side"], [])
    DEBUG[fid + ":extra"] = [("top", Jt, ["top"])]
    a1 = apanel(Js, tot, "side", 200, GY=205, s=1.25, breath=(14, 38))
    a2 = apanel(Jt, tot, "top", 210, GY=150, s=0.84, props=[(MAT_TOP, "#e5e7eb")], fl=False)
    return a1, a2


def _ptop(q, X=105, GY=136, s=0.6, ghost=None, w=210):
    J = top_up(_prone_fix(full(q), PR_ANC))
    g = top_up(_prone_fix(full(ghost), PR_ANC)) if ghost else None
    return kpanel(J, "top", X, GY=GY, s=s, props=[(MAT_TOP, "#e5e7eb")], ghost=g, fl=False, w=w)


Y_A, T_A, W_A = (35, 35), (90, 90), (124, 28)


def ytw():
    keys = []
    for a, b in (Y_A, T_A, W_A):
        keys += [(prone(ua_a=a, fa_a=b, lift=REST), PR_ANC, 1.0, 0.3, "呼气"),           # 放平停（沿用吸气）→ 抬起：呼气
                 (prone(ua_a=a, fa_a=b, lift=UP), PR_ANC, 1.0, 1.5, "吸气", "自然呼吸")]   # 停住：自然呼吸 → 放下：吸气
    a1, a2 = _prone_sheet_anim("ytw", keys)   # 每个字母：抬起约 1 秒，停约 1.5 秒，放下约 1 秒
    k1, P = _ptop(prone(ua_a=Y_A[0], fa_a=Y_A[1], lift=UP))
    k1 += mk(off(P["wr_r"], 16, 8), 2) + label(28, 64, "Y", OK, 22, weight="bold")
    k2, P = _ptop(prone(ua_a=T_A[0], fa_a=T_A[1], lift=UP))
    k2 += mk(off(P["wr_r"], -4, 20), 3) + label(28, 64, "T", OK, 22, weight="bold")
    k3, P = _ptop(prone(ua_a=W_A[0], fa_a=W_A[1], lift=UP))
    k3 += mk(off(P["el_r"], 10, 18), 4) + label(28, 64, "W", OK, 22, weight="bold")
    bad = _prone_fix(full(prone(ua_a=Y_A[0], fa_a=Y_A[1], lift=24, torso=20, head=12)), PR_ANC)
    k4, P = kpanel(bad, "side", 112, s=0.78)
    k4 += cross(186, 62) + mk(off(P["chest"], 0, -26), "!8")
    return sheet("俯卧 YTW", [("侧面", a1), ("俯视（从上往下看）", a2)],
                 [("Y：斜上方，拇指朝上", k1), ("T：两侧平举，拇指朝上", k2),
                  ("W：屈肘夹背，掌心朝下", k3), ("错误：用腰抬胸口", k4)],
                 [("准备", [(1, "趴在垫子上，额头轻触地面（可垫毛巾），腿伸直放松")]),
                  ("做法", [(2, "Y：手臂往头顶斜前方伸直，拇指朝上"),
                           (3, "T：手臂往两侧平伸，拇指朝上"),
                           (4, "W：屈肘、手在肩膀旁边，掌心朝下，手肘往后下方夹"),
                           (5, "每次只把手臂抬离地面几厘米，停 1–2 秒再放下"),
                           (6, "顺序：Y 做完规定次数换 T，再换 W")]),
                  ("要点", [(7, "抬不高没关系，关键是肩胛骨有夹紧的感觉；练上背、肩膀后面")]),
                  ("常见错误", [("!8", "用腰把胸口抬起来 → 额头一直贴着地面，胸口轻贴地"),
                               ("!9", "耸肩、用脖子发力 → 先把肩膀往下放，再抬手"),
                               ("!10", "甩手臂 → 每次在最高点停住再放")]),
                  ("呼吸节奏", "每个字母：呼气，手臂抬起约 1 秒 → 停 1–2 秒，停住时自然呼吸 → 吸气，放下约 1 秒；不憋气。")],
                 note="降阶：手臂只抬离地面一点点；或面对墙站，手贴墙摆 Y、T、W。先徒手做；拿不拿小哑铃以正文为准，13–17 岁不加负重。"
                      "哪个字母肩膀疼（举手过头的 Y 最常见），就只做不疼的字母，或者抬低一点。")


def reverse_snow_angel():
    S0 = prone(ua_a=170, fa_a=170, lift=5)
    S1 = prone(ua_a=14, fa_a=14, lift=5)
    a1, a2 = _prone_sheet_anim("reverse-snow-angel", [(S0, PR_ANC, 2.0, 0.6, "吸气", "自然呼吸"), (S1, PR_ANC, 2.0, 0.6, "呼气", "自然呼吸")])
    k1, P = _ptop(S0)
    k1 += mk(off(P["wr_r"], 18, 0), 2) + mk(off(P["head"], 24, -6), 1)
    k2, P = _ptop(prone(ua_a=90, fa_a=90, lift=5), ghost=S0)
    k2 += (arrow(off(P["wr_r"], 2, 60), off(P["wr_r"], 6, 14), curve=-14) + mk(off(P["wr_r"], -6, -20), 5)
           + mk(off(P["el_l"], 0, 26), 4))
    k3, P = _ptop(S1, ghost=prone(ua_a=90, fa_a=90, lift=5))
    k3 += (arrow(off(P["wr_r"], 44, 66), off(P["wr_r"], 10, 12), curve=-14) + mk(off(P["wr_r"], 18, 4), 6)
           + mk(off(P["sh_l"], -24, 14), 8))
    bad = _prone_fix(full(prone(ua_a=60, fa_a=60, lift=30, torso=18, head=12)), PR_ANC)
    k4, P = kpanel(bad, "side", 112, s=0.78)
    k4 += cross(186, 62) + mk(off(P["chest"], 0, -26), "!10")
    return sheet("反向雪天使", [("侧面", a1), ("俯视（从上往下看）", a2)],
                 [("起始：手在大腿两侧", k1), ("划到肩膀高度", k2), ("划到头顶，再划回", k3),
                  ("错误：手臂抬太高、抬胸", k4)],
                 [("准备", [(1, "趴在垫子上，额头轻触地面（可垫毛巾）"),
                           (2, "双臂放在大腿两侧，掌心朝下")]),
                  ("做法", [(3, "手臂抬离地面一点点（几厘米）"),
                           (4, "贴着地面上方，往两侧划一个大半圆"),
                           (5, "过了肩膀高度，把手掌转成拇指朝上"),
                           (6, "一直划到头顶上方，停一下"),
                           (7, "再慢慢划回大腿两侧，全程手臂不落地")]),
                  ("要点", [(8, "肩膀往下沉、离开耳朵；只抬手臂，胸口不往上抬"),
                           (9, "练上背、肩膀后面，改善圆肩驼背")]),
                  ("常见错误", [("!10", "手臂抬太高，用脖子和腰代偿 → 抬低一点"),
                               ("!11", "动作太快 → 慢慢划"),
                               ("!12", "手臂落地休息 → 划慢一点，抬低一点也行"),
                               ("!13", "耸肩 → 划到头顶时想着肩膀往下沉")]),
                  ("呼吸节奏", "吸气，手臂往头顶划约 2 秒 → 在头顶停一下 → 呼气，划回身体两侧约 2 秒；不憋气。")],
                 note="降阶：手臂贴着地面滑、不抬起来；或只划到肩膀高度就回来。手臂过头时肩膀疼：只划到不疼的位置（肩膀高度）；"
                      "还疼换成墙面天使。")


# ======================================================================= 8. 哑铃弯举
DC_ANK = ('ankle_r', (0, 4, 10))
DC_DN = plant(dict(uarm=-91, farm=-90, uarm_ab=7, farm_ab=7, foot_out=8), "shin_ab", 10, lo=-30, hi=40)
DC_UP = dict(DC_DN, farm=62, farm_ab=4)


def db_curl():
    fr, tot = timeline([(DC_DN, DC_ANK, 1.0, 0.4, "呼气"), (DC_UP, DC_ANK, 2.5, 0.3, "吸气")])   # 弯起约 1 秒、慢慢放下（秒数以正文为准）
    Js = frames_to_J(fr)
    db = dumbbells((0, 0, 1))
    DEBUG["db-curl"] = (Js, ["side", "front"], [("ankle_r", DC_ANK[1], 0.5)])
    a1 = apanel(Js, tot, "side", 205, moving=db, breath=(14, 38))
    a2 = apanel(Js, tot, "front", 210, moving=db)
    j0, j1 = body(DC_DN, DC_ANK), body(DC_UP, DC_ANK)
    k1, P = kpanel(j0, "side", 105, moving=db)
    k1 += mk(off(P["wr_r"], 22, 4), 2) + mk(off(P["ankle_r"], 24, -10), 1) + mk(off(P["el_r"], 22, -10), 3)
    k2, P = kpanel(j1, "side", 105, moving=db, ghost=j0)
    k2 += (arrow(off(P["el_r"], 58, 50), off(P["el_r"], 52, -6), curve=10) + mk(off(P["wr_r"], 22, -6), 4)
           + mk(off(P["el_r"], -20, 6), 3) + mk(off(P["wr_r"], 24, 20), 6))
    bad1 = body(dict(DC_UP, torso=106, head=-8, uarm=-66, farm=68, thigh=-84, shin=-94), DC_ANK)
    k3, P = kpanel(bad1, "side", 105, moving=db)
    k3 += cross(186, 62) + mk(off(P["pelvis"], -24, -10), "!9")
    bad2 = body(dict(DC_UP, uarm=-38, farm=88), DC_ANK)
    k4, P = kpanel(bad2, "side", 105, moving=db)
    k4 += cross(186, 62) + mk(off(P["el_r"], 18, 10), "!10")
    return sheet("哑铃弯举", [("侧面", a1), ("正面", a2)],
                 [("起始：掌心朝前", k1), ("弯起到肩前", k2), ("错误：身体后仰借力甩", k3), ("错误：手肘往前跑", k4)],
                 [("准备", [(1, "站直，双脚与髋同宽"),
                           (2, "手握哑铃垂在身体两侧，掌心朝前")]),
                  ("做法", [(3, "大臂夹紧身体两侧，全程不动"),
                           (4, "呼气，把哑铃弯起到肩前"),
                           (5, "慢慢放到手臂完全伸直（下放几秒以正文为准）")]),
                  ("要点", [(6, "手腕保持直，和小臂一条线"),
                           (7, "到顶时可以把小拇指再往外、往上转一点（做不做以正文为准）"),
                           (8, "练上臂前侧（二头）")]),
                  ("常见错误", [("!9", "身体往后仰借力甩 → 腰不动；太重换轻一档或两手轮流"),
                               ("!10", "手肘往前跑、大臂往前抬 → 大臂贴住身体"),
                               ("!11", "手腕往下折 → 手腕保持直"),
                               ("!12", "只放一半 → 每次放到手臂完全伸直")]),
                  ("呼吸节奏", "呼气，弯起约 1 秒 → 吸气，慢慢放下（几秒以正文为准）；进阶时顶点停 1 秒，把气慢慢呼完再放；不憋气。")],
                 note="降阶：两只手轮流做，或者坐着做。进阶（以正文为准）：顶点停 1 秒，或下放放慢。手肘或手腕疼：改成掌心相对握（锤式弯举）；还疼今天不做。")


# ======================================================================= 9. 毛巾自阻弯举
TC_CHX = 40
_TC = dict(torso=90, head=-6, thigh_l=-6, shin_l=-90, foot_l=0, thigh_ab_l=4, shin_ab_l=2, foot_out_l=8,
           thigh=12, shin=-70, foot=0, thigh_ab=3, shin_ab=0, foot_out=0,
           uarm=-90, farm=-80, uarm_ab=4, farm_ab=-4, uarm_ab_l=4, farm_ab_l=-18)     # 大臂贴体侧竖直，全程只动小臂
TC_ANK = ('ankle_l', body(_TC, ('pelvis', (TC_CHX - 14, 52, 0)))['ankle_l'])
TC_DN = _TC
TC_UP = dict(_TC, thigh=52, shin=-22, farm=58, farm_ab=-8, farm_ab_l=-26)
TC_CHAIR = chair3d(TC_CHX)


def towel_foot(J):
    a, t = J["ankle_r"], J["toe_r"]
    m_ = ((a[0] + t[0]) / 2, (a[1] + t[1]) / 2 - 4, (a[2] + t[2]) / 2)
    p, q = (m_[0], m_[1], m_[2] + 6), (m_[0], m_[1], m_[2] - 6)
    return [(J["wr_r"], p, TOWEL, 4), (p, q, TOWEL, 5), (q, J["wr_l"], TOWEL, 4)]


def towel_curl():
    fr, tot = timeline([(TC_DN, TC_ANK, 3.0, 0.4, "呼气"), (TC_UP, TC_ANK, 3.0, 0.4, "吸气")])   # 拉上来 3 秒、放回 3 秒
    Js = frames_to_J(fr)
    DEBUG["towel-curl"] = (Js, ["side", "q34"], [("ankle_l", TC_ANK[1], 0.5)])
    a1 = apanel(Js, tot, "side", 180, props=[(TC_CHAIR, PROP)], moving=towel_foot, breath=(14, 38))
    a2 = apanel(Js, tot, "q34", 215, GY=240, props=[(TC_CHAIR, PROP_LIGHT)], moving=towel_foot)
    j0, j1 = body(TC_DN, TC_ANK), body(TC_UP, TC_ANK)
    W3 = 280
    X = 120
    C = [(TC_CHAIR, PROP)]
    k1, P = kpanel(j0, "side", X, props=C, moving=towel_foot, w=W3)
    k1 += (mk(off(P["pelvis"], -10, -24), 1) + mk(off(P["toe_r"], 20, 8), 2) + mk(off(P["wr_r"], 20, -12), 3))
    k2, P = kpanel(j1, "side", X, props=C, moving=towel_foot, ghost=j0, w=W3)
    k2 += (arrow(off(P["wr_r"], -26, 40), off(P["wr_r"], -26, 2)) + arrow(off(P["toe_r"], 22, -24), off(P["toe_r"], 22, 14))
           + mk(off(P["wr_r"], -44, -4), 4) + mk(off(P["toe_r"], 40, 0), 7) + mk(off(P["el_r"], -20, 10), 8))
    stand = dict(TC_UP, thigh_l=-90, shin_l=-90, foot_out_l=8)
    bad = body(stand, ('ankle_l', (0, 4, -10)))
    k3, P = kpanel(bad, "lside", 175, moving=towel_foot, w=W3)       # 从左侧看：撑地的左腿在近侧
    k3 += cross(36, 62) + mk(off(P["ankle_l"], 24, -12), "!11")
    return sheet("毛巾自阻弯举（坐姿）", [("侧面", a1), ("斜前方", a2)],
                 [("起始：手臂伸直，脚踩毛巾", k1), ("弯举：腿往下压，手慢慢赢", k2), ("错误：站着单腿做", k3)],
                 [("准备", [(1, "坐在椅子前沿，另一只脚踩稳地面"),
                           (2, "一条腿抬起，毛巾中段套在这只脚的脚掌上"),
                           (3, "双手握住毛巾两端，手臂伸直")]),
                  ("做法", [(4, "弯举：腿往下踩着对抗，手用 3 秒慢慢赢，把脚拉上来"),
                           (5, "放下：腿继续往下压，手用 3 秒慢慢输回原位"),
                           (6, "每组换一条腿对抗")]),
                  ("要点", [(7, "腿压得越用力越难，强度完全由你控制"),
                           (8, "大臂贴住身体，只动小臂；练上臂前侧（二头）")]),
                  ("常见错误", [("!9", "大臂前后晃 → 大臂贴住身体不动"),
                               ("!10", "憋气 → 全程正常呼吸，可以小声数数"),
                               ("!11", "站着单腿做 → 容易站不稳，一定坐着做")]),
                  ("呼吸节奏", "呼气，手用约 3 秒慢慢把脚拉上来 → 吸气，用约 3 秒慢慢放回去；可以边做边小声数“一、二、三”，数得出声就没憋气。")],
                 note="有高血压的人跳过这个动作——用力对抗时容易憋气、血压升高。手肘疼：腿压得轻一点；还疼今天不做。")



# =====================================================================
# 补图（动作库扩充）：桌下反向划船的另外两级，分级小图（figures/levels.py）
# 文字来自 content/adult/moves.{bw,home}.md"难度调节"。
# =====================================================================
from levels import level_cell, levels_sheet   # noqa: E402

# 膝盖弯曲、脚踩地：脚不动，小腿接近竖直，肩、髋、膝一条直线（身体绕着脚转）
TRB_ANK = ('ankle_r', (TR_ANK[1][0] - 38, 4, 11))
TRB_SHIN = -104
HEAD_GAP = 8.5                # 挂着时头离地（正文：悬着时松手后脑勺会砸地，所以头不着地）；头圈描边和地面线宽约占 5.7，画面上再留一道缝


def _solved(dist_of, a, target, what):
    """二分求出的身体角度要真的达到目标距离，不能停在区间边上。"""
    if abs(dist_of(a) - target) > 1:
        raise SystemExit('桌下划船%s：身体角度求不到肩离握点 %.0f（停在 %.1f°，距离 %.1f）' % (what, target, a, dist_of(a)))
    return a


def _alpha_for_head(make, anc, gap):
    """身体角度：让头离地正好 gap（二分）。"""
    lo, hi = -45.0, 60.0
    for _ in range(30):
        m = (lo + hi) / 2
        J = body(make(m), anc)
        if J['head'][1] - SEG['head'] < gap:
            lo = m
        else:
            hi = m
    return hi


def trb_body(alpha):
    return dict(torso=180 - alpha, head=-8, thigh=-alpha, shin=TRB_SHIN, thigh_ab=3, shin_ab=0, foot=0, foot_out=0)


def _trb_alpha_for(dist):
    lo, hi = -45.0, 60.0          # 开始时肩比膝低（头低、身体斜着），所以角度可以是负的
    for _ in range(30):
        m = (lo + hi) / 2
        if _len(_sub(body(trb_body(m), TRB_ANK)['sh_r'], TR_G)) > dist:
            lo = m
        else:
            hi = m
    return (lo + hi) / 2


_trb_dist = lambda a: _len(_sub(body(trb_body(a), TRB_ANK)['sh_r'], TR_G))
# 起始：手臂尽量伸直，但头不能着地（屈膝后身体头低脚高，手臂完全伸直头会碰地，所以手臂略弯）
TRB_A0 = max(_trb_alpha_for(59.4), _alpha_for_head(trb_body, TRB_ANK, HEAD_GAP))
TRB_A1 = _solved(_trb_dist, _trb_alpha_for(25), 25, '膝盖弯曲')


def _trb_fix(q, anc):
    return _tr_arms(body(q, anc))


TRF_ANK = ('ankle_r', (95, 50, 11))         # 脚跟搭在椅面上（椅面高 46）
TRF_CHAIR_FRONT = 95 - 8                     # 椅面从前沿往 +x 伸 40：脚跟落在座面上


def _trf_alpha_for(dist):
    lo, hi = -20.0, 40.0
    for _ in range(30):
        m = (lo + hi) / 2
        if _len(_sub(body(straight_body(m), TRF_ANK)['sh_r'], TR_G)) > dist:
            lo = m
        else:
            hi = m
    return (lo + hi) / 2


# 脚垫高以后，手臂完全伸直时头会碰到地：起始姿势留出头离地（手臂接近伸直），宁可少下一点
TRF_A0 = max(_trf_alpha_for(59.4), _alpha_for_head(straight_body, TRF_ANK, HEAD_GAP))
TRF_A1 = _solved(lambda a: _len(_sub(body(straight_body(a), TRF_ANK)['sh_r'], TR_G)), _trf_alpha_for(25), 25, '脚搭椅子')


TR_BREATH = '呼气，把胸拉向桌沿约 1 秒 → 顶点停约 1 秒，把气慢慢呼完 → 吸气，慢慢放下约 2 秒'


def table_row_levels():
    keys = lambda a0, a1, anc: [(straight_body(a0), anc, 1.0, 0.5, '呼气'), (dict(straight_body(a1), head=-14), anc, 2.0, 1.0, '吸气', '把气呼完')]
    fr, tot = timeline([(trb_body(TRB_A0), TRB_ANK, 1.0, 0.5, '呼气'), (dict(trb_body(TRB_A1), head=-14), TRB_ANK, 2.0, 1.0, '吸气', '把气呼完')])
    Jb = frames_to_J(fr, _trb_fix)
    bent = level_cell('table-row-bent', Jb, tot, 'top', [TR_TABLE], title2='俯视（桌面当作透明）')
    fr, tot = timeline(keys(TRF_A0, TRF_A1, TRF_ANK))
    chair = chair3d(TRF_CHAIR_FRONT, seat_h=46, depth=40, half_w=24, facing=-1)
    for J in frames_to_J(fr, _tr_fix):
        a = J['ankle_r']
        if not (TRF_CHAIR_FRONT + 2 < a[0] < TRF_CHAIR_FRONT + 38 and 0 <= a[1] - 46 < 8):
            raise SystemExit('桌下划船脚搭椅子：脚跟要落在座面上，现在在 (%.1f, %.1f)' % (a[0], a[1]))
    Jf = frames_to_J(fr, _tr_fix)
    for name, Js in (('膝盖弯曲', Jb), ('脚搭椅子', Jf)):
        low = min(J['head'][1] - SEG['head'] for J in Js)
        if low < HEAD_GAP - 0.5:
            raise SystemExit('桌下划船%s：挂着时头离地只有 %.1f，头不能着地' % (name, low))
        for sd in ('r', 'l'):
            off_grip = max(_len(_sub(J['wr_' + sd], _tr_grip(sd))) for J in Js)
            if off_grip > 1.5:
                raise SystemExit('桌下划船%s：手离开了桌沿（最远 %.1f）' % (name, off_grip))
        top = max(Js, key=lambda J: J['chest'][1])
        t = _sub(top['chest'], top['pelvis'])
        tilt = abs(math.degrees(math.atan2(t[1], -t[0])))
        if tilt > 15 or top['chest'][0] > TR_EDGE + 6:
            raise SystemExit('桌下划船%s：拉到最高时身体要接近水平、胸口在桌沿下方（倾斜 %.0f°，胸口 x %.0f，桌沿 %.0f）' % (name, tilt, top['chest'][0], TR_EDGE))
    feet = level_cell('table-row-feet-up', Jf, tot, 'top', [TR_TABLE, chair], title2='俯视（桌面当作透明）')
    return levels_sheet('桌下反向划船：其他难度级', [
        ('膝盖弯曲、脚踩地（最简单）', bent, [(1, '膝盖弯曲，双脚踩在地上'), (2, '肩、髋、膝保持一条直线，别塌屁股'), (3, TR_BREATH)]),
        ('脚搭在椅子上（最难）', feet, [(4, '双脚搭在另一把椅子上，身体从头到脚跟一条直线'), (5, '和双腿伸直时一样：先夹背，再把胸拉向桌沿'),
                                (6, TR_BREATH)])], '桌下反向划船')


def low_bar_row():
    # 双脚沿用屈膝划船的接触点。横杠高于桌沿，起始能伸直手臂、头部不触地。
    x, h = -28, 91
    right, left = (x, h, 27), (x, h, -27)
    def fix(q, anchor):
        j = ik(body(q, anchor), "arm_r", right, (0.35, -1, 0.7))
        return ik(j, "arm_l", left, (0.35, -1, -0.7))
    p0 = trb_body(-7)
    p1 = dict(trb_body(18), head=-14)
    fr, tot = timeline([(p0, TRB_ANK, 1.0, 0.5, "呼气"),
                        (p1, TRB_ANK, 2.0, 1.0, "吸气", "把气呼完")])
    poses = frames_to_J(fr, fix)
    DEBUG["low-bar-row"] = (poses, ["side", "q34"], [("wr_r", right, 1.5), ("wr_l", left, 1.5)])
    posts = [((x, 0, z), (x, h, z)) for z in (-58, 58)]
    props = [(posts, PROP_LIGHT), (bar3d(x, h, 58), INK)]
    panels = [("侧面", apanel(poses, tot, "side", 211, props=props, breath=(14, 38))),
              ("斜前方", apanel(poses, tot, "q34", 211, GY=220, props=props))]
    first, last = [fix(full(p), TRB_ANK) for p in (p0, p1)]
    a, points = kpanel(first, "side", 157, props=props, w=280)
    a += guide(points["sh_r"], points["knee_r"]) + mk(off(points["ankle_r"], 21, -19), 2)
    b, points = kpanel(first, "q34", 140, GY=202, props=props, w=280)
    b += mk(off(points["wr_r"], 17, -15), 1)
    c, points = kpanel(last, "side", 157, props=props, ghost=first, w=280)
    c += mk(off(points["sh_r"], -18, 16), 3)
    return sheet("固定低杠反向划船", panels,
                 [("屈膝，双脚踩稳", a), ("双手正握，略比肩宽", b), ("先夹背，再把胸口拉向杠", c)],
                 [("准备", [(1, "逐次核对固定低杠允许横向拉，承重、高度、净空和地面适合自己"),
                           (2, "屈膝、双脚踩地，肩、髋、膝一条直线。只做这一种，不加重、不垫高脚")]),
                  ("做法", [(3, "先沉肩夹背，再拉近。别耸肩、抬下巴或塌髋。慢慢放下，坐稳再松手")]),
                  ("呼吸节奏", "呼气拉近约 1 秒，顶点停约 1 秒把气呼完，吸气慢放约 2 秒。第 3 周起放慢到 3 秒。")],
                 note=f"成人纯徒手“{lesson_catalog.load()['C']['title']}”可选，适用条件见成品。握不住、杠晃动或不舒服就停。")


FIGS = {
    "low-bar-row": ("固定低杠反向划船", low_bar_row),
    "table-row": ("桌下反向划船", table_row),
    "door-row": ("门框划船", door_row),
    "towel-row": ("毛巾自阻划船（等长）", towel_row),
    "sa-db-row": ("单臂哑铃划船", sa_db_row),
    "rear-fly": ("俯身反向飞鸟", rear_fly),
    "ytw": ("俯卧 YTW", ytw),
    "reverse-snow-angel": ("反向雪天使", reverse_snow_angel),
    "db-curl": ("哑铃弯举", db_curl),
    "towel-curl": ("毛巾自阻弯举", towel_curl),
    "table-row-levels": ("桌下反向划船：其他难度级", table_row_levels),
}
