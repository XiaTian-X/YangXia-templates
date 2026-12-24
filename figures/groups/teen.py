"""teen 组（v1.8）：13–17 岁版专有动作（a13-*）+ 成人纯徒手 / 居家版全身循环（d-*）示意图。
全部用 figures/figures3d.py 的 3D 火柴人：上排两个视角的循环动图 + 下排关键帧 + 编号文字。
本文件里另写的本地小工具（库里没有的）：z 向墙面、低单杠、动感单车（带曲柄和脚踏）、靠垫、毛巾、落地冲击线、
单车骑行逐帧生成（匀速转曲柄，不走 timeline 的缓动）。"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from figures3d import *   # noqa: F401,F403
from figures3d import _add, _sub, _len, _norm   # noqa: F401
from figures import marker, cross, check, arrow, OK, ACC, INK, PROP   # noqa: F401

GA, GK = 250, 232          # 动图面板地面 y（面板高 270）/ 关键帧面板地面 y（面板高 250）
GC = 206                   # 合集小格的地面 y（格高 230）
B = '呼'                   # 合集里"呼吸"那一条的小圆标（不占编号）
DBG = {}                   # 自检用：图号 → [(名字, Js, [视角...])]


def _dbg(fid, name, Js, views):
    DBG.setdefault(fid, []).append((name, Js, views))


# ======================= 本地小工具 =======================
def impact(x, y, col=ACC):
    """落地声音大：脚边的冲击短线。"""
    o = ''
    for ang in (160, 125, 55, 20):
        a = math.radians(ang)
        p1 = (x + 9 * math.cos(a), y - 9 * math.sin(a))
        p2 = (x + 19 * math.cos(a), y - 19 * math.sin(a))
        o += ('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="2.5" stroke-linecap="round"/>'
              % (p1[0], p1[1], p2[0], p2[1], col))
    return o


def zwall(z, x1, x2, h=190):
    """一面 z = 常数的墙（人侧身靠墙时用）：边框 + 几条竖线纹理。"""
    return [((x1, 0, z), (x1, h, z)), ((x2, 0, z), (x2, h, z)), ((x1, h, z), (x2, h, z)), ((x1, 0, z), (x2, 0, z))]


def cushion3d(x1, x2, y, z1, z2, t=7):
    return box3d(x1, x2, y, y + t, z1, z2)


def off(p, dx, dy):
    return (p[0] + dx, p[1] + dy)


# ======================= 跳跃（13–17 岁跳跃组 / 纯徒手版跳跃落地 共用姿势） =======================
TZ = 21.6                                   # 右脚尖离中线的距离（双脚与肩同宽）
TOE = ('toe_r', (0, 4, TZ))                 # 右脚尖钉在地上：整个动作脚不滑


def _tp(q):
    """保持脚尖左右位置不变（站距不变）。"""
    return plant(q, 'shin_ab', TZ, joint='toe_r', lo=-30, hi=60)


J_STAND = _tp(dict(torso=90, uarm=-90, farm=-88, thigh=-90, shin=-90, foot=0, foot_out=12))
J_PREP = _tp(dict(torso=62, head=-6, uarm=-148, farm=-140, uarm_ab=8, farm_ab=8, thigh=-50, thigh_ab=8,
                  shin=-112, foot=0, foot_out=12))
J_PUSH = _tp(dict(torso=84, uarm=62, farm=70, uarm_ab=8, farm_ab=8, thigh=-92, shin=-95, foot=-58, foot_out=12))
J_AIR = _tp(dict(torso=86, uarm=78, farm=84, uarm_ab=10, farm_ab=10, thigh=-88, shin=-96, foot=-52, foot_out=12))
J_TOUCH = _tp(dict(torso=78, head=-4, uarm=10, farm=14, uarm_ab=10, farm_ab=8, thigh=-78, thigh_ab=6, shin=-102,
                   foot=-38, foot_out=12))
J_LAND = _tp(dict(torso=60, head=-10, uarm=-6, farm=-2, uarm_ab=6, farm_ab=2, thigh=-44, thigh_ab=13, shin=-110,
                  foot=0, foot_out=14))          # 半蹲：膝角约 115°
J_TIP = _tp(dict(torso=90, uarm=-90, farm=-88, thigh=-90, shin=-90, foot=-56, foot_out=12))
AIR = ('toe_r', (3, 36, TZ))


def jump_frames():
    fr, tot = timeline([(J_STAND, TOE, 0.6, 0.4), (J_PREP, TOE, 0.25, 0.25), (J_PUSH, TOE, 0.2, 0.0),
                        (J_AIR, AIR, 0.22, 0.05), (J_TOUCH, TOE, 0.2, 0.0), (J_LAND, TOE, 0.9, 1.5)])
    return frames_to_J(fr), tot


def land_frames():
    fr, tot = timeline([(J_TIP, TOE, 0.3, 0.8), (J_LAND, TOE, 1.2, 2.0)])
    return frames_to_J(fr), tot


def two_anim(Js, tot, v2, x1=205, x2=210, s=1.0, props1='', props2='', gy=GA, lab2=None):
    """上排两格动图：侧面 + 第二视角。"""
    a1 = floor('side', 20, 400, gy) + props1 + animate(Js, tot, 'side', x1, gy, s) + play_badge(355, 26)
    if v2 == 'top':
        a2 = props2 + animate(Js, tot, 'top', x2, 150, s) + play_badge(355, 26)
    else:
        a2 = floor(v2, 20, 400, gy, X0=x2) + props2 + animate(Js, tot, v2, x2, gy, s) + play_badge(355, 26)
    return a1, a2


def stiff_land():
    """错误：直腿落地（脚掌拍地、膝盖不弯）。"""
    return body(dict(torso=88, uarm=-72, farm=-70, uarm_ab=14, farm_ab=14, thigh=-90, shin=-90, foot=0, foot_out=12), TOE)


def valgus_land():
    q = _tp(dict(J_LAND, thigh_ab=-3))
    return body(q, TOE)


def heel_up_land():
    """错误：只用脚尖落地、脚跟不放下。"""
    return body(dict(J_LAND, foot=-48, torso=58, thigh=-34, shin=-100), TOE)


def a13_jump():
    Js, tot = jump_frames()
    _dbg('a13-jump', 'jump', Js, ['side', 'front'])
    a1, a2 = two_anim(Js, tot, 'front', x1=200, x2=210, s=0.8)
    X = 112
    # k1 起跳（人缩小一点，腾空举手才放得下）
    g, _ = draw(body(J_PREP, TOE), 'side', X, GK, s=0.72, ghost=True)
    air = body(J_AIR, AIR)
    s, P = draw(air, 'side', X, GK, s=0.72)
    k1 = (floor('side', 8, 202, GK) + g + s + arrow((40, 200), (40, 140))
          + arrow((P['wr_r'][0] - 40, P['wr_r'][1] + 105), (P['wr_r'][0] + 10, P['wr_r'][1] + 16), curve=26)
          + mk(off(P['wr_r'], 20, 6), 3))
    # k2 落地
    g, Pg = draw(body(J_TOUCH, TOE), 'side', X, GK, ghost=True)
    s, P = draw(body(J_LAND, TOE), 'side', X, GK)
    k2 = (floor('side', 8, 202, GK) + g + s
          + mk((P['toe_r'][0] + 22, GK - 14), 4) + mk(off(P['pelvis'], -22, 4), 5)
          + mk(off(P['knee_r'], 6, -24), 6))
    # k3 错误：直腿落地
    s, P = draw(stiff_land(), 'side', X, GK)
    k3 = (floor('side', 8, 202, GK) + s + impact(P['toe_r'][0] - 6, GK - 2) + cross(175, 62)
          + mk(off(P['knee_r'], 18, 0), '!11'))
    # k4 错误：膝盖往里扣（正面）
    s, P = draw(valgus_land(), 'front', 105, GK)
    k4 = (floor('front', 8, 202, GK, X0=105) + s + cross(175, 62)
          + guide(off(P['toe_r'], 0, 0), off(P['toe_r'], 0, -60), ACC) + guide(P['toe_l'], off(P['toe_l'], 0, -60), ACC)
          + mk(off(P['knee_l'], 24, -4), '!13'))
    return sheet('跳跃组', [('侧面', a1), ('正面', a2)],
                 [('起跳：手臂从身后往上摆', k1), ('落地：坐下去把冲击接住', k2), ('错误：直腿落地', k3), ('错误：膝盖往里扣', k4)],
                 [('准备', [(1, '平整不滑的地面，穿运动鞋；塑胶跑道、草地最好'), (2, '双脚与肩同宽，微蹲，双臂在身后')]),
                  ('做法', [(3, '双臂从身后往上摆，借着摆臂向上跳起'), (4, '落地时前脚掌先触地，马上过渡到全脚掌'),
                          (5, '屈髋屈膝，像往椅子上坐一样把冲击"接住"'), (6, '膝盖对着脚尖方向，定住 1–2 秒'),
                          (7, '站直、调整好脚的位置，再跳下一次')]),
                  ('要点', [(8, '落地声音越小，说明你落得越对'), (9, '放在第一个做：热身完、腿还不累时落地最稳'),
                          (10, '第 1 周只练"落地定住"（见下一张图），第 2 周起再起跳')]),
                  ('常见错误', [('!11', '直腿落地、声音很大 → 屈髋屈膝，坐下去接住'),
                            ('!12', '只用脚尖落地 → 脚跟马上放下，过渡到全脚掌'),
                            ('!13', '膝盖往里扣 → 膝盖对着脚尖；扣了就停这一组')]),
                  ('呼吸与节奏', '起跳时呼气，落地定住时自然吸气。永远是轻快起跳、稳稳落地，第 3 周也不改节奏。'
                   '动图节奏：落地后定住 1–2 秒，站直再跳。')],
                 note='膝盖下方那块凸起的骨头疼、膝盖前面疼、脚后跟疼：这几天不跳，也不用别的动作代替。落地声音变大、落地发晃、膝盖往里扣：'
                      '这组就停。当天体育课已经跳了很多，这组就省掉。楼下有住户就不在家跳，去操场、院子；不在湿滑的瓷砖或瑜伽垫上跳。')


def a13_jump_land():
    Js, tot = land_frames()
    _dbg('a13-jump-land', 'land', Js, ['side', 'front'])
    a1, a2 = two_anim(Js, tot, 'front', x1=200, x2=210)
    X = 112
    tip, land = body(J_TIP, TOE), body(J_LAND, TOE)
    s, P = draw(tip, 'side', X, GK)
    k1 = floor('side', 8, 202, GK) + s + mk(off(P['ankle_r'], -22, -4), 1)
    g, _ = draw(tip, 'side', X, GK, ghost=True)
    s, P = draw(land, 'side', X, GK)
    k2 = (floor('side', 8, 202, GK) + g + s + arrow((38, 90), (38, 160)) + check(185, 62)
          + mk(off(P['pelvis'], -22, 4), 2) + mk((P['ankle_r'][0] - 20, GK - 12), 3))
    s, P = draw(land, 'front', 105, GK)
    k3 = (floor('front', 8, 202, GK, X0=105) + s + guide(P['knee_r'], P['toe_r']) + guide(P['knee_l'], P['toe_l'])
          + check(185, 62) + mk(off(P['knee_l'], 24, -6), 4))
    s, P = draw(heel_up_land(), 'side', X, GK)
    k4 = (floor('side', 8, 202, GK) + s + cross(175, 62) + mk(off(P['ankle_r'], -20, 4), '!9'))
    return sheet('跳跃组：第 1 周先学落地定住', [('侧面', a1), ('正面', a2)],
                 [('踮起脚尖站直', k1), ('快速落成半蹲，定住', k2), ('正面：膝盖对着脚尖', k3), ('错误：脚跟不放下', k4)],
                 [('准备', [(1, '双脚与肩同宽，踮起脚尖站直')]),
                  ('做法', [(2, '快速屈髋屈膝落成半蹲，屁股往后，像坐椅子'), (3, '脚跟放下，全脚掌踩稳'),
                          (4, '膝盖对着脚尖方向'), (5, '定住 2 秒，再站起来踮脚，重来一次')]),
                  ('要点', [(6, '这就是每次跳完要落成的样子'), (7, '第 2 周起再真正起跳（见上一张图）')]),
                  ('常见错误', [('!8', '直腿落下、声音很大 → 屈髋屈膝把冲击接住'),
                            ('!9', '只用脚尖、脚跟不放下 → 马上过渡到全脚掌'),
                            ('!10', '膝盖往里扣 → 膝盖对着脚尖方向')]),
                  ('呼吸与节奏', '落下定住时自然吸气，全程正常呼吸。动图节奏：快速落下，定住约 2 秒，再慢慢站起踮脚。')],
                 note='落地发晃、膝盖往里扣：这组就停，说明累了。手机放在正前方录一组，看膝盖是不是对着脚尖；视频看完删掉，不发到网上。'
                      '膝盖前面或脚后跟疼：这几天不练。')



# ======================= 13–17：扶墙单腿硬拉 =======================
WZ = -46                                    # 墙面 z（人的左边）
RD_ANK = ('ankle_l', (0, 4, -11))           # 左脚（靠墙一侧）站着不动
RD_HAND = (16, 116, WZ + 3)                 # 左手扶墙的位置（不动）
RD_UP = dict(torso=90, head=0, uarm=-90, farm=-90, uarm_ab=4, thigh_l=-86, shin_l=-94, thigh_ab_l=2, shin_ab_l=2,
             foot_out_l=6, foot_l=0, thigh=-104, shin=-124, foot=-24, foot_out=6, thigh_ab=3)
RD_DN = dict(torso=16, head=-6, uarm=-90, farm=-92, uarm_ab=4, thigh_l=-79, shin_l=-95, thigh_ab_l=2, shin_ab_l=2,
             foot_out_l=6, foot_l=0, thigh=-164, shin=-164, foot=-92, foot_out=0, thigh_ab=3)


def rd_fix(q, anc):
    J = body(q, anc)
    return ik(J, 'arm_l', RD_HAND, (-0.5, -1, 0))      # 肘尖始终朝下、朝后，回程不翻肘


def rd_wall(view, X0, GY, s=1.0, col=None):
    c = col or (PROP_LIGHT if view in ('side', 'q34') else PROP)
    x1, x2 = (-10, 60) if view == 'back' else (-70, 110)
    return prop3d(zwall(WZ, x1, x2, 175), view, X0, GY, s, col=c, w=3)


def a13_sl_rdl_wall():
    fr, tot = timeline([(RD_UP, RD_ANK, 2.0, 0.5), (RD_DN, RD_ANK, 1.0, 0.4)])
    Js = frames_to_J(fr, rd_fix)
    _dbg('a13-sl-rdl-wall', 'rdl', Js, ['side', 'q34'])
    a1 = floor('side', 20, 400, GA) + rd_wall('side', 170, GA) + animate(Js, tot, 'side', 170, GA) + play_badge(355, 26)
    a2 = (floor('q34', 20, 400, GA, X0=200) + rd_wall('q34', 200, GA) + animate(Js, tot, 'q34', 200, GA)
          + play_badge(355, 26))
    up, dn = rd_fix(full(RD_UP), RD_ANK), rd_fix(full(RD_DN), RD_ANK)
    # k1 背面：扶墙、单腿站
    s, P = draw(up, 'back', 120, GK, s=0.9)
    k1 = (floor('back', 8, 202, GK, X0=120, s=0.9) + rd_wall('back', 120, GK, 0.9) + s
          + mk(off(P['wr_l'], -2, -20), 1) + mk(off(P['knee_l'], -22, 0), 2))
    # k2 侧面：前倾成一块木板
    X = 92
    g, _ = draw(up, 'side', X, GK, s=0.9, ghost=True)
    s, P = draw(dn, 'side', X, GK, s=0.9)
    k2 = (floor('side', 8, 202, GK) + g + s + guide(off(P['head'], 4, -16), off(P['ankle_r'], -2, -14))
          + mk(off(P['pelvis'], 2, 26), 3) + mk(((P['head'][0] + P['ankle_r'][0]) / 2, (P['head'][1] + P['ankle_r'][1]) / 2 - 28), 4)
          + mk(off(P['toe_r'], -2, 18), 7))
    # k3 错误：站着的腿蹲下去
    bad = rd_fix(full(dict(RD_DN, thigh_l=-40, shin_l=-112, torso=22)), RD_ANK)
    s, P = draw(bad, 'side', X + 10, GK, s=0.84)
    k3 = floor('side', 8, 202, GK) + s + cross(175, 62) + mk(off(P['knee_l'], 14, 18), '!12')
    # k4 错误：抬腿那一侧的髋往外翻（背面）
    bad = rd_fix(full(dict(RD_DN, thigh_ab=26, shin_ab=26, foot_out=70, lean=-10)), RD_ANK)
    s, P = draw(bad, 'back', 120, GK, s=0.9)
    k4 = (floor('back', 8, 202, GK, X0=120, s=0.9) + rd_wall('back', 120, GK, 0.9) + s + cross(175, 62)
          + mk(off(P['knee_r'], 6, -22), '!11'))
    return sheet('扶墙单腿硬拉', [('侧面（墙在人的另一侧）', a1), ('斜前方', a2)],
                 [('背面：侧身扶墙，单腿站', k1), ('前倾：头到后脚跟像木板', k2), ('错误：站着的腿蹲下去', k3), ('错误：抬腿侧的髋外翻', k4)],
                 [('准备', [(1, '侧身站在墙边，靠墙那只手扶墙'), (2, '用靠墙一侧的腿站，膝盖微弯，不绷死也不蹲')]),
                  ('做法', [(3, '上身前倾、另一条腿同时向后抬，绕着髋转动'), (4, '从头到后脚跟像一块木板一起转'),
                          (5, '站着那条腿的大腿后侧拉紧了，就回来站直'), (6, '一边做完，转过身换另一条腿')]),
                  ('要点', [(7, '后脚脚尖朝下，不往外转'), (8, '动的是髋，不是腰；背一直是平的'),
                          (9, '一般倾到上身接近水平前就拉紧了，不用硬往下压')]),
                  ('常见错误', [('!10', '弯腰驼背 → 胸口往前送，后脑勺和后脚跟一直离得一样远'),
                            ('!11', '抬腿侧的髋往外翻 → 后脚尖朝地面，两边髋一样高'),
                            ('!12', '站着的腿蹲下去 → 只微弯，全程角度不变')]),
                  ('呼吸与节奏', '往前倾时吸气，回来时呼气。这个动作第 3 周也不改节奏。动图节奏：慢慢前倾约 2 秒，回来约 1 秒。')],
                 note='难度阶梯：扶墙 → 一根手指点墙 → 不扶。腰疼：前倾的幅度缩小一半；还疼就换成臀桥。'
                      '自查：从侧面录，或者把扫把杆竖着贴在背上，后脑勺、上背、屁股三点都贴着杆，背就是平的。')



# ======================= 13–17：高位派克俯卧撑 =======================
PK_SEAT = 44                                 # 普通椅子座高；椅面前沿 x = 0，椅背在 x = 40，贴墙
PK_W = 3                                     # 手腕在椅面前沿往里一点
PK_ANK = ('ankle_r', (-105, 10.5, 10))       # 前脚掌撑地（脚跟稍抬），脚不动
PK_HANDS = {'arm_r': (PK_W, PK_SEAT + 3, 21), 'arm_l': (PK_W, PK_SEAT + 3, -21)}
PK_BASE = dict(head=-10, thigh_ab=0, shin_ab=0, foot=-42, foot_out=0, uarm=-30, farm=-30)


def pk_body(q, anc, pole=(-1, 0.5, 0), poles=None):
    J = body(q, anc)
    for limb, tgt in PK_HANDS.items():
        pl = poles[limb] if poles else pole
        J = ik(J, limb, tgt, pl)
    return J


def pk_top(lg=80, head=-10):
    """手臂伸直的倒 V：腿角 lg（从水平量起），二分躯干角让肩到手腕刚好一臂长。"""
    q = dict(PK_BASE, thigh=lg - 180, shin=lg - 180, head=head)

    def f(t):
        return _len(_sub(body(dict(q, torso=t), PK_ANK)['sh_r'], PK_HANDS['arm_r']))
    lo, hi = -21.0, 30.0
    for _ in range(30):
        mid = (lo + hi) / 2
        if (f(mid) - 59.0) * (f(lo) - 59.0) > 0:
            lo = mid
        else:
            hi = mid
    return dict(q, torso=(lo + hi) / 2)


PK_UP = pk_top(89)
PK_DN = dict(PK_BASE, thigh=-127, shin=-127, torso=-12, head=-3)


def pk_fix(q, anc):
    return pk_body(q, anc)


def pk_props(view, X0, GY, s=1.0, light=False):
    ch = chair3d(0, seat_h=PK_SEAT, facing=-1, back_h=50)
    cu = cushion3d(9, 37, PK_SEAT, -17, 17, t=5)
    wl = wall3d(43, h=180, half_w=60)
    if light:      # 斜前方：挡在人前面的椅子前腿、前沿再描一遍浅色
        fr = [((0, 0, 22), (0, PK_SEAT, 22)), ((0, PK_SEAT, -22), (0, PK_SEAT, 22))]
        return prop3d(fr, view, X0, GY, s, col=PROP_LIGHT)
    if view == 'top':
        return (prop3d(box3d(0, 40, PK_SEAT, PK_SEAT, -22, 22), view, X0, GY, s, w=3)
                + prop3d(cu, view, X0, GY, s, col='#d97706', w=3) + prop3d(wl, view, X0, GY, s, w=5))
    if view == 'q34':
        wl = wall3d(43, h=120, half_w=40)
        return (prop3d(wl, view, X0, GY, s, col=PROP_LIGHT, w=3) + prop3d(ch, view, X0, GY, s)
                + prop3d(cu, view, X0, GY, s, col='#d97706', w=3))
    return (prop3d(wl, view, X0, GY, s, w=5) + prop3d(ch, view, X0, GY, s)
            + prop3d(cu, view, X0, GY, s, col='#d97706', w=3))


def a13_pike_high():
    fr, tot = timeline([(PK_UP, PK_ANK, 2.0, 0.5), (PK_DN, PK_ANK, 1.0, 0.3)])
    Js = frames_to_J(fr, pk_fix)
    _dbg('a13-pike-high', 'pike', Js, ['side', 'q34'])
    XS, XT = 280, 250
    a1 = floor('side', 20, 400, GA) + pk_props('side', XS, GA) + animate(Js, tot, 'side', XS, GA) + play_badge(355, 26)
    a2 = (floor('q34', 20, 400, GA, X0=XT) + pk_props('q34', XT, GA) + animate(Js, tot, 'q34', XT, GA)
          + pk_props('q34', XT, GA, light=True) + play_badge(355, 26))
    up, dn = pk_fix(full(PK_UP), PK_ANK), pk_fix(full(PK_DN), PK_ANK)
    X, S = 152, 0.82
    s, P = draw(up, 'side', X, GK, s=S)
    pp = pk_props('side', X, GK, S)
    seat = project({'a': (20, PK_SEAT + 7, 0), 'b': (42, 120, 0)}, 'side', X, GK, S)
    k1 = (floor('side', 8, 202, GK) + pp + s + mk(off(seat['b'], -6, 0), 1) + mk(off(seat['a'], 0, -16), 2)
          + mk(off(P['wr_r'], -14, 16), 3) + mk(off(P['pelvis'], 0, -22), 7))
    g, _ = draw(up, 'side', X, GK, s=S, ghost=True)
    s, P = draw(dn, 'side', X, GK, s=S)
    k2 = (floor('side', 8, 202, GK) + pp + g + s + arrow((off(P['head'], -4, -70)), off(P['head'], -2, -24))
          + mk(off(P['head'], 20, -30), 5) + mk(off(P['el_r'], -4, -20), 9))
    # 错误 1：屁股不够高（脚离椅子太远，变成普通的上斜俯卧撑）
    flat_anc = ('ankle_r', (-175, 10.5, 10))
    q = dict(PK_BASE, thigh=-158, shin=-158, head=-4)

    def f(t):
        return _len(_sub(body(dict(q, torso=t), flat_anc)['sh_r'], PK_HANDS['arm_r']))
    lo, hi = -20.0, 40.0
    for _ in range(30):
        mid = (lo + hi) / 2
        if (f(mid) - 59.4) * (f(lo) - 59.4) > 0:
            lo = mid
        else:
            hi = mid
    bad = pk_body(dict(full(q), torso=(lo + hi) / 2), flat_anc)
    s, P = draw(bad, 'side', X + 12, GK, s=0.72)
    k4 = (floor('side', 8, 202, GK) + pk_props('side', X + 12, GK, 0.72) + s + cross(175, 62)
          + mk(off(P['pelvis'], 0, -22), '!10'))
    # 错误 2：手肘向两侧大张（俯视）
    bad = pk_body(full(PK_DN), PK_ANK, poles={'arm_r': (0, 0.4, 1), 'arm_l': (0, 0.4, -1)})
    s, P = draw(bad, 'top', 150, 125, s=S)
    k5 = pk_props('top', 150, 125, S) + s + cross(175, 62) + mk(off(P['el_r'], 2, 18), '!11')
    return sheet('高位派克俯卧撑', [('侧面', a1), ('斜前方', a2)],
                 [('倒 V：屁股是最高点', k1), ('头顶落向垫子', k2), ('错误：屁股不够高', k4), ('错误：手肘向两侧张', k5)],
                 [('准备', [(1, '椅子靠背贴墙、不带轮子'), (2, '椅面上头会落下的位置，放靠垫或枕头'),
                          (3, '双手撑在椅面靠近你这一侧的边缘')]),
                  ('做法', [(4, '双脚往椅子方向走，屁股抬高成倒 V 字'), (5, '屈肘，头顶慢慢落向垫子（在两手连线前方）'),
                          (6, '接近垫子就推回倒 V')]),
                  ('要点', [(7, '屁股一直是全身最高的点；练的是肩'), (8, '眼睛一直看着垫子，不抬头'),
                          (9, '手肘往前、往身体方向收')]),
                  ('常见错误', [('!10', '屁股不够高（成了普通俯卧撑）→ 双脚再往椅子走一步'),
                            ('!11', '手肘向两侧大张 → 手肘往前、往身体方向收'),
                            ('!12', '下放太快、头"砸"下去 → 降到派克静撑')]),
                  ('呼吸与节奏', '头往下落时吸气，推回时呼气。下放控制住，推回要快；第 3 周起下放放慢到 3 秒。'
                   '动图节奏：慢慢下放约 2 秒，推回约 1 秒。')],
                 note='难度阶梯：派克静撑 → 高位（手撑椅子）→ 地面派克。做不到控制着慢慢下放，先做派克静撑：在椅子上摆好倒 V，手臂伸直不屈肘，撑住。'
                      '肩膀疼：退回派克静撑；还疼就换成上斜俯卧撑，告诉家长。自查：从侧面录，看屁股是不是最高的点。')



# ======================= 13–17：操场低单杠斜身引体 =======================
BR_H = 124                                   # 杠高：大约在人站直时的腰和胸口之间
BR_X = -108                                  # 杠的位置（脚跟在 x = 0）
BR_GZ = 25                                   # 握距：比肩略宽
BR_ANK = ('ankle_r', (0, 6, 10))             # 脚跟着地不动


def br_body(q, reach, sag=0, anc=BR_ANK, bar_h=BR_H, bar_x=BR_X, knee=0, tlo=128.0):
    """身体绷直绕脚跟转：二分身体角，让右肩到右手握点的距离 = reach，再把两臂反解到杠上。
    sag：屁股往下塌的角度（错误示范）；knee：屈膝（更容易的做法，小腿角）。"""
    grip = {'arm_r': (bar_x, bar_h, BR_GZ), 'arm_l': (bar_x, bar_h, -BR_GZ)}

    def mk_(t):
        qq = dict(q, torso=t + sag, thigh=t - 180 - sag, shin=t - 180 - sag + knee,
                  thigh_l=t - 180 - sag, shin_l=t - 180 - sag + knee, foot=t - 90 + knee * 0.3, foot_l=t - 90 + knee * 0.3)
        return body(qq, anc)

    def f(t):
        return _len(_sub(mk_(t)['sh_r'], grip['arm_r']))
    lo, hi = tlo, 179.0
    flo = f(lo) - reach
    for _ in range(28):
        mid = (lo + hi) / 2
        fm = f(mid) - reach
        if (fm > 0) == (flo > 0):
            lo, flo = mid, fm
        else:
            hi = mid
    J = mk_((lo + hi) / 2)
    t = math.radians((lo + hi) / 2)
    for limb, g in grip.items():
        zz = 0.55 if limb == 'arm_r' else -0.55
        J = ik(J, limb, g, (-math.cos(t), -math.sin(t), zz))
    return J


BR_Q = dict(head=-6, thigh_ab=0, shin_ab=0, foot_out=4)


def br_fix(q, anc):
    return br_body(q, q['reach'])


def bar_props(view, X0, GY, s=1.0, bar_h=BR_H, bar_x=BR_X):
    segs = [((bar_x, 0, -62), (bar_x, bar_h, -62)), ((bar_x, 0, 62), (bar_x, bar_h, 62))]
    return prop3d(segs, view, X0, GY, s, w=5) + prop3d(bar3d(bar_x, bar_h, 70), view, X0, GY, s, col=INK, w=5)


def a13_bar_row():
    HANG, TOP = dict(BR_Q, reach=59.0), dict(BR_Q, reach=24.0)
    fr, tot = timeline([(HANG, BR_ANK, 1.0, 0.4), (TOP, BR_ANK, 2.0, 1.0)])
    Js = frames_to_J(fr, br_fix)
    _dbg('a13-bar-row', 'row', Js, ['side', 'q34'])
    XS, XQ = 270, 250
    a1 = floor('side', 20, 400, GA) + bar_props('side', XS, GA) + animate(Js, tot, 'side', XS, GA) + play_badge(355, 26)
    a2 = (floor('q34', 20, 400, GA, X0=XQ) + bar_props('q34', XQ, GA) + animate(Js, tot, 'q34', XQ, GA)
          + play_badge(355, 26))
    hang, top = br_body(full(HANG), 59.0), br_body(full(TOP), 24.0)
    X, S = 170, 0.82
    pp = bar_props('side', X, GK, S)
    s, P = draw(hang, 'side', X, GK, s=S)
    k1 = (floor('side', 8, 202, GK) + pp + s + guide(off(P['head'], -4, -16), off(P['ankle_r'], 4, -16))
          + mk(off(P['wr_r'], 4, -20), 3) + mk(off(P['ankle_r'], 2, -32), 4) + mk(off(P['pelvis'], 2, 20), 8))
    g, _ = draw(hang, 'side', X, GK, s=S, ghost=True)
    s, P = draw(top, 'side', X, GK, s=S)
    k2 = (floor('side', 8, 202, GK) + pp + g + s + mk(off(P['sh_r'], -6, 22), 5) + mk(off(P['el_r'], 14, 12), 6)
          + mk(off(P['head'], -22, -8), 9))
    bad = br_body(full(HANG), 59.0, sag=14)
    s, P = draw(bad, 'side', X, GK, s=S)
    k3 = floor('side', 8, 202, GK) + pp + s + cross(175, 62) + mk(off(P['pelvis'], 0, 20), '!11')
    easy = br_body(full(dict(HANG, head=-4)), 59.0, anc=('ankle_r', (-38, 6, 10)), knee=62)
    s, P = draw(easy, 'side', X, GK, s=S)
    k4 = floor('side', 8, 202, GK) + pp + s + mk(off(P['knee_r'], 6, -22), 10)
    return sheet('操场低单杠斜身引体', [('侧面', a1), ('斜前方', a2)],
                 [('身体后倒，头到脚跟一条线', k1), ('先夹背，再把胸口拉向杠', k2), ('错误：屁股往下塌', k3), ('更容易：屈膝、脚踩地', k4)],
                 [('准备', [(1, '单杠在你腰到胸口之间、固定牢固，下面是塑胶或沙地'), (2, '先双手抓杠往下压几下，确认不晃'),
                          (3, '双手正握，比肩略宽')]),
                  ('做法', [(4, '人在杠下身体后倒，脚跟着地，身体绷直'), (5, '先把两块肩胛骨往后、往下夹'),
                          (6, '再弯手肘，把胸口拉向单杠'), (7, '拉到最近停 1 秒，慢慢放回到手臂伸直')]),
                  ('要点', [(8, '从头到脚跟一直绷成一条直线'), (9, '下巴微收，让胸口去碰杠'),
                          (10, '杠越高、身体越直立越容易；屈膝、脚踩地也更容易')]),
                  ('常见错误', [('!11', '屁股往下塌 → 收紧屁股；做不到就屈膝、站直一点'),
                            ('!12', '耸肩 → 拉之前先把肩膀往下放'),
                            ('!13', '下巴往前伸去够 → 下巴微收，让胸口去碰'),
                            ('!14', '只用手臂拽、背没感觉 → 先只练"夹肩胛骨"几次')]),
                  ('呼吸与节奏', '往上拉时呼气，放回时吸气。第 3 周起放回放慢到 3 秒。动图节奏：拉起约 1 秒，停 1 秒，慢慢放回约 2 秒。')],
                 note='不在杠上翻转、悬垂摆荡；下雨后单杠湿滑不做。手肘或肩膀疼：身体站直一点、拉的幅度小一点；还疼就换毛巾划船。'
                      '练的是后背（两块肩胛骨周围）和手臂前侧。自查：从侧面录，看身体是不是一条直线、胸口有没有拉到接近单杠。')



# ======================= 13–17：坐姿毛巾划船 =======================
TW_ANC = ('pelvis', (0, 11, 0))              # 坐在地上，骨盆不动
TW_REL = dict(torso=88, head=-4, uarm=-32, farm=-18, uarm_ab=10, farm_ab=-6, thigh=-1, shin=-6, thigh_ab=4,
              shin_ab=0, foot=78, foot_out=4)
TW_PULL = dict(TW_REL, torso=90, head=-2, uarm=-118, farm=-8, uarm_ab=6, farm_ab=-4, foot=70)
TOWEL = '#0e7490'


def tw_sole(J, side):
    """毛巾绕过的位置：脚掌（踝和脚尖之间，靠脚底一侧）。"""
    a, t = J['ankle' + side], J['toe' + side]
    return (a[0] * 0.45 + t[0] * 0.55 + 4, a[1] * 0.45 + t[1] * 0.55, a[2] * 0.45 + t[2] * 0.55)


def tw_towel(J):
    sr, sl = tw_sole(J, '_r'), tw_sole(J, '_l')
    return [(J['wr_r'], sr, TOWEL, 4), (J['wr_l'], sl, TOWEL, 4), (sr, sl, TOWEL, 4)]


def tw_static(J, view, X0, GY, s=1.0):
    o = ''
    for a, b, col, w in tw_towel(J):
        P = project({'a': a, 'b': b}, view, X0, GY, s)
        o += ('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="%s" stroke-linecap="round"/>'
              % (P['a'][0], P['a'][1], P['b'][0], P['b'][1], col, w))
    return o


def a13_towel_row_seated():
    # 放松 5 秒 → 用力 → 对抗 10 秒 → 放松（帧率 6：画面几乎不动，省体积）
    fr, tot = timeline([(TW_REL, TW_ANC, 0.6, 5.0), (TW_PULL, TW_ANC, 0.6, 10.0)], fps=6)
    Js = frames_to_J(fr)
    _dbg('a13-towel-row-seated', 'towel', Js, ['side', 'q34'])
    XS, XQ, SA = 130, 170, 1.35
    a1 = (floor('side', 20, 400, GA) + animate(Js, tot, 'side', XS, GA, SA)
          + animate_prop(Js, tot, 'side', XS, GA, tw_towel, SA) + play_badge(355, 26))
    GQ = GA - 34                     # 斜前方：伸出去的腿在画面里更低，地面线上移
    a2 = (floor('q34', 20, 400, GQ, X0=XQ, near=100, s=SA) + animate(Js, tot, 'q34', XQ, GQ, SA)
          + animate_prop(Js, tot, 'q34', XQ, GQ, tw_towel, SA) + play_badge(355, 26))
    rel, pull = body(TW_REL, TW_ANC), body(TW_PULL, TW_ANC)
    X, S = 52, 1.15
    s, P = draw(rel, 'side', X, GK, s=S)
    k1 = (floor('side', 8, 202, GK) + s + tw_static(rel, 'side', X, GK, S)
          + guide(off(P['pelvis'], -12, 0), off(P['neck'], -12, 0)) + mk(off(P['chest'], -26, 20), 1)
          + mk(off(P['toe_r'], 8, -20), 2))
    g, _ = draw(rel, 'side', X, GK, s=S, ghost=True)
    s, P = draw(pull, 'side', X, GK, s=S)
    k2 = (floor('side', 8, 202, GK) + g + s + tw_static(pull, 'side', X, GK, S)
          + arrow(off(P['el_r'], 6, 30), off(P['el_r'], -22, 30)) + arrow(off(P['toe_r'], -2, -26), off(P['toe_r'], 22, -26))
          + mk(off(P['el_r'], -32, 26), 4) + mk(off(P['sh_r'], -22, -6), 7))
    walled = body(dict(TW_REL, torso=91, thigh=14, shin=-24, foot=66), TW_ANC)
    wl = prop3d([((-19, 0, -40), (-19, 150, -40)), ((-19, 0, 40), (-19, 150, 40))], 'side', X, GK, S, w=5)
    s, P = draw(walled, 'side', X, GK, s=S)
    k3 = floor('side', 8, 202, GK) + wl + s + tw_static(walled, 'side', X, GK, S) + mk(off(P['knee_r'], 2, -24), 3)
    bad = body(dict(TW_REL, torso=58, head=-30, uarm=-60, farm=-30), TW_ANC)
    s, P = draw(bad, 'side', X, GK, s=S)
    k4 = floor('side', 8, 202, GK) + s + tw_static(bad, 'side', X, GK, S) + cross(175, 62) + mk(off(P['chest'], -4, -26), '!12')
    return sheet('坐姿毛巾划船', [('侧面', a1), ('斜前方', a2)],
                 [('坐直，毛巾绕过脚掌', k1), ('手肘往后拉、脚往前蹬', k2), ('坐不直：背靠墙、微屈膝', k3), ('错误：弯腰驼背', k4)],
                 [('准备', [(1, '坐在地上双腿伸直，腰背挺直'), (2, '毛巾中段绕过脚掌，双手握两端'),
                          (3, '坐不直就微微屈膝，或者背靠墙坐')]),
                  ('做法', [(4, '手肘往后拉，同时脚往前蹬'), (5, '用七成力对抗 10 秒'), (6, '放松 5 秒，再来下一次')]),
                  ('要点', [(7, '拉的时候两块肩胛骨往中间、往下夹'), (8, '手肘贴着身体往后拉，想着用后背把毛巾拉过来'),
                          (9, '两块肩胛骨中间发紧、发热，就是练对了')]),
                  ('常见错误', [('!10', '对抗时气卡住、不出声 → 小声数"一、二……十"'),
                            ('!11', '耸肩 → 先把肩膀放下再拉'),
                            ('!12', '弯腰驼背 → 背靠墙坐'),
                            ('!13', '只有手臂和腿在较劲、背没感觉 → 手肘贴着身体往后拉')]),
                  ('呼吸与节奏', '对抗时一定正常呼吸，可以小声数"一、二、三……十"。这个动作不改节奏，第 4 周也照原样做。'
                   '动图节奏：用力对抗 10 秒，放松 5 秒。')],
                 note='桌子、门框、单杠都用不了时用这个动作。腰疼：背靠墙坐；手肘疼：力气降到五成。')



# ======================= 合集小工具 =======================
VIEW_NAME = dict(side='侧面', front='正面', back='背面', q34='斜前方', top='俯视', lside='左侧面')
CS = 0.62                                    # 合集小格里人的缩放


def cell2(Js, tot, v1='side', v2='front', s=CS, x1=105, x2=315, gy=GC, props1='', props2='', top_gy=130, after2=''):
    """合集一格：左半格 v1、右半格 v2，两个都动。props1/props2 是已经投影好的道具 SVG。"""
    o = [play_badge(355, 26), small(16, 50, VIEW_NAME[v1]), small(226, 50, VIEW_NAME[v2]),
         '<line x1="210" y1="44" x2="210" y2="%d" stroke="#e5e7eb" stroke-width="1"/>' % (gy + 6)]
    for v, x, pr, (fx1, fx2) in ((v1, x1, props1, (12, 202)), (v2, x2, props2, (218, 408))):
        if v == 'top':
            o.append(pr + animate(Js, tot, v, x, top_gy, s))
        else:
            o.append(floor(v, fx1, fx2, gy, X0=x, near=80, s=s) + pr + animate(Js, tot, v, x, gy, s))
    o.append(after2)
    return "".join(o)


def stand_anc():
    return ('pelvis', (0, 92, 0))


# ---------------- 低冲击有氧 6 个动作 ----------------
ST = dict(torso=90, uarm=-90, farm=-80, uarm_ab=8, farm_ab=4, thigh=-90, shin=-90, foot_out=8)


def march(knee_th, knee_sh, arm_f, arm_b, farm_f=10, farm_b=-100, dur=0.32, mid=0.26):
    """原地踏步类：左右交替抬腿，对侧手臂往前。"""
    R = dict(ST, thigh=knee_th, shin=knee_sh, uarm_l=arm_f, farm_l=farm_f, uarm=arm_b, farm=farm_b,
             foot=-30, thigh_l=-90, shin_l=-90, foot_l=0)
    L = dict(ST, thigh_l=knee_th, shin_l=knee_sh, uarm=arm_f, farm=farm_f, uarm_l=arm_b, farm_l=farm_b,
             foot_l=-30)
    N = dict(ST, uarm=-90, farm=-60, uarm_l=-90, farm_l=-60)
    a = stand_anc()
    return timeline([(N, a, dur, 0.0), (R, a, mid, 0.05), (N, a, dur, 0.0), (L, a, mid, 0.05)])


def side_tap():
    a = stand_anc()
    N = dict(ST)
    up = dict(uarm=-90, farm=-90, uarm_ab=165, farm_ab=172, uarm_ab_l=165, farm_ab_l=172)
    R = dict(ST, thigh_ab=22, shin_ab=22, foot=-40, foot_out=20, thigh_ab_l=3, shin_ab_l=3, foot_l=0, foot_out_l=8, **up)
    L = dict(ST, thigh_ab_l=22, shin_ab_l=22, foot_l=-40, foot_out_l=20, **up)
    N['thigh_ab_l'] = N['shin_ab_l'] = 3
    return timeline([(N, a, 0.9, 0.05), (R, a, 0.9, 0.1), (N, a, 0.9, 0.05), (L, a, 0.9, 0.1)])


def butt_kick():
    a = stand_anc()
    N = dict(ST, uarm=-80, farm=-20, uarm_l=-80, farm_l=-20)
    R = dict(N, thigh=-96, shin=-222, foot=-200, uarm=-100, uarm_l=-60, thigh_l=-90, shin_l=-90, foot_l=0)
    L = dict(N, thigh_l=-96, shin_l=-222, foot_l=-200, uarm_l=-100, uarm=-60)
    return timeline([(N, a, 0.3, 0.0), (R, a, 0.3, 0.05), (N, a, 0.3, 0.0), (L, a, 0.3, 0.05)])


MC_HAND = ('wr_r', (60, 3, 22))
MC_Q = dict(head=-8, uarm=-90, farm=-90, uarm_ab=4, farm_ab=2, thigh_ab=3, shin_ab=0, foot=-75, foot_out=0)


def plank_fix(q, anc, low=None):
    """高位平板：身体一条直线，二分倾角让脚尖贴地。"""
    def mk_(t):
        return body(dict(q, torso=t, thigh=180 + t, shin=180 + t, thigh_l=180 + t, shin_l=180 + t), anc)
    lo, hi = -20.0, 40.0
    flo = mk_(lo)['toe_r'][1] - 1
    for _ in range(26):
        mid = (lo + hi) / 2
        fm = mk_(mid)['toe_r'][1] - 1
        if (fm > 0) == (flo > 0):
            lo, flo = mid, fm
        else:
            hi = mid
    return mk_((lo + hi) / 2)


MC_BASE = plank_fix(full(MC_Q), MC_HAND)


def mc_fix(q, anc):
    """登山跑：身体保持平板（同一个），dr / dl（0..1）把这条腿的脚往胸口方向收，脚尖轻点地。"""
    J = dict(MC_BASE)
    for side, key in (('_r', 'dr'), ('_l', 'dl')):
        u = q.get(key, 0.0)
        if u <= 0.001:
            continue
        a0 = MC_BASE['ankle' + side]
        tuck = (MC_BASE['pelvis'][0] - 4, a0[1] + 6, a0[2])
        tgt = (a0[0] + (tuck[0] - a0[0]) * u, a0[1] + (tuck[1] - a0[1]) * u + 20 * math.sin(math.pi * u), a0[2])
        J = ik(J, 'leg' + side, tgt, (1, 0.1, 0))
    return J


def climber():
    a = MC_HAND
    N, R, L = dict(MC_Q, dr=0.0, dl=0.0), dict(MC_Q, dr=1.0, dl=0.0), dict(MC_Q, dr=0.0, dl=1.0)
    fr, tot = timeline([(N, a, 0.6, 0.1), (R, a, 0.6, 0.1), (N, a, 0.6, 0.1), (L, a, 0.6, 0.1)])
    return frames_to_J(fr, mc_fix), tot


SQ_ST = 19
SQ_ANK = ('ankle_r', (0, 4, SQ_ST))
SQA_UP = plant(dict(torso=90, uarm=88, farm=90, uarm_ab=6, farm_ab=4, thigh=-90, thigh_ab=6, shin=-90, foot_out=15),
               'shin_ab', SQ_ST)
SQA_DN = plant(dict(torso=50, head=-14, uarm=-2, farm=-2, uarm_ab=4, farm_ab=0, thigh=-12, thigh_ab=16, shin=-116,
                    foot_out=15), 'shin_ab', SQ_ST)


def d_cardio_low():
    cells = []
    fr, tot = march(-40, -112, -40, -128, farm_f=30, farm_b=-110)
    Js = frames_to_J(fr)
    _dbg('d-cardio-low', 'march', Js, ['side', 'front'])
    cells.append(('1 原地快步踏步 + 大幅摆臂', cell2(Js, tot, 'side', 'front'),
                  [(1, '像快走一样原地踏步'), (2, '手臂前后摆开'), (B, '跟着步子自然呼吸，大约 2 步吸、2 步呼')]))
    fr, tot = march(0, -92, -55, -110, farm_f=20, farm_b=-90, dur=0.4, mid=0.32)
    Js = frames_to_J(fr)
    _dbg('d-cardio-low', 'highknee', Js, ['side', 'front'])
    P0 = body(ST, stand_anc())
    hip_y = GC - P0['pelvis'][1] * CS
    hl = '<line x1="30" y1="%.1f" x2="190" y2="%.1f" stroke="%s" stroke-width="1.5" stroke-dasharray="4 3"/>' % (hip_y, hip_y, OK)
    cells.append(('2 高抬膝踏步', cell2(Js, tot, 'side', 'front', props1=hl),
                  [(3, '膝盖抬到髋的高度（虚线），不跳'), (4, '一条腿抬起落下再换另一条；上身站直，别往后仰'),
                   (B, '跟着抬腿自然呼吸，大约 2 步吸、2 步呼')]))
    fr, tot = side_tap()
    Js = frames_to_J(fr)
    _dbg('d-cardio-low', 'sidetap', Js, ['front', 'side'])
    cells.append(('3 侧点步开合', cell2(Js, tot, 'front', 'side', x1=105, x2=315),
                  [(5, '一只脚向侧面点地，同时双臂上举'), (6, '收回再换另一侧，左右交替，不跳'),
                   (B, '吸气，脚向侧点地、双臂上举约 1 秒 → 呼气，收脚、手臂放下约 1 秒')]))
    fr, tot = butt_kick()
    Js = frames_to_J(fr)
    _dbg('d-cardio-low', 'buttkick', Js, ['side', 'back'])
    cells.append(('4 后踢腿踏步', cell2(Js, tot, 'side', 'back'),
                  [(7, '原地踏步时把脚跟往屁股方向踢'), (8, '大腿保持朝下不动，左右交替'), (B, '跟着步子自然呼吸，大约 2 步吸、2 步呼')]))
    Js, tot = climber()
    _dbg('d-cardio-low', 'climber', Js, ['side', 'q34'])
    cells.append(('5 慢速登山跑', cell2(Js, tot, 'side', 'q34', s=0.6, x1=110, x2=300, gy=GC - 30),
                  [(9, '撑成高位平板，手在肩膀正下方'), (10, '一侧膝盖往胸口收，脚尖轻点地，收回换腿'),
                   (11, '屁股和肩差不多高，别撅起来'),
                   (B, '呼气，一侧膝盖往胸口收约半秒到 1 秒 → 吸气，收回约半秒到 1 秒 → 换腿')]))
    fr, tot = timeline([(SQA_UP, SQ_ANK, 1.0, 0.2), (SQA_DN, SQ_ANK, 1.0, 0.1)])
    Js = frames_to_J(fr)
    _dbg('d-cardio-low', 'squatup', Js, ['side', 'front'])
    cells.append(('6 深蹲 + 起身时双臂上举', cell2(Js, tot, 'side', 'front', s=0.56, x1=100, x2=315),
                  [(12, '屁股往后下坐，起身时双臂上举'), (13, '节奏稍快，但不跳'), (B, '吸气，下蹲约 1 秒 → 呼气，起身同时双臂上举约 1 秒')]))
    return collection('低冲击有氧：6 个动作按 1→6 顺序循环', cells,
                      note='第 1–2 周：每个动作做满规定时间就换下一个，按顺序循环，全程不停、不跳。开头几分钟放慢节奏当热身，'
                           '之后保持在"能说完整句子，但有点喘"。跟着步子均匀地呼吸；喘到说不成句，就放慢节奏、换成原地慢步踏步，'
                           '呼吸调匀了再接着做。全程不憋气。登山跑也可以手撑在稳固的椅子或沙发边做（更容易，手腕也舒服）。'
                           '膝盖不舒服：高抬膝不要抬那么高。穿软底运动鞋或在垫子上做，别只穿袜子。',
                      sub='不跳的版本')



# ======================= 全身循环（纯徒手版 / 居家版） =======================
CQ_UP = plant(dict(torso=90, uarm=0, farm=0, uarm_ab=4, farm_ab=0, thigh=-90, thigh_ab=6, shin=-90, foot_out=15),
              'shin_ab', SQ_ST)
CQ_DN = plant(dict(torso=50, head=-14, uarm=-2, farm=-2, uarm_ab=4, farm_ab=0, thigh=-12, thigh_ab=16, shin=-116,
                   foot_out=15), 'shin_ab', SQ_ST)


def c_squat():
    fr, tot = timeline([(CQ_UP, SQ_ANK, 2.0, 0.5), (CQ_DN, SQ_ANK, 1.0, 0.3)])
    return frames_to_J(fr), tot


PU_HAND = ('wr_r', (60, 3, 25))
PU_UP = dict(torso=12, head=-6, uarm=-90, uarm_ab=6, farm=-90, farm_ab=4, thigh=192, shin=192, foot=-75,
             thigh_ab=2, shin_ab=0, foot_out=0)
PU_DN = dict(torso=2, head=-6, uarm=-205, uarm_ab=38, farm=-80, farm_ab=-22, thigh=182, shin=182, foot=-75,
             thigh_ab=2, shin_ab=0, foot_out=0)


def pu_fix(q, anc):
    """身体一条直线，二分倾角让脚尖贴地（和参考实现一样）。"""
    def mk_(t):
        return body(dict(q, torso=t, thigh=180 + t, shin=180 + t, thigh_l=180 + t, shin_l=180 + t), anc)
    lo, hi = -20.0, 40.0
    flo = mk_(lo)['toe_r'][1] - 1
    for _ in range(26):
        mid = (lo + hi) / 2
        fm = mk_(mid)['toe_r'][1] - 1
        if (fm > 0) == (flo > 0):
            lo, flo = mid, fm
        else:
            hi = mid
    return mk_((lo + hi) / 2)


def c_pushup():
    fr, tot = timeline([(PU_UP, PU_HAND, 2.0, 0.5), (PU_DN, PU_HAND, 1.0, 0.3)])
    return frames_to_J(fr, pu_fix), tot


TB_H, TB_X = 74, -140                       # 餐桌高、桌沿位置（脚跟在 x = 0）


def c_table_row():
    def fx(q, anc):
        return br_body(q, q['reach'], bar_h=TB_H, bar_x=TB_X, tlo=151.0)
    fr, tot = timeline([(dict(BR_Q, reach=59.0), BR_ANK, 1.0, 0.4), (dict(BR_Q, reach=26.0), BR_ANK, 2.0, 0.0)])
    return frames_to_J(fr, fx), tot


def table_props(view, X0, GY, s):
    col = PROP_LIGHT if view == 'q34' else PROP
    return prop3d(table3d(TB_X - 100, TB_X, h=TB_H, half_w=45), view, X0, GY, s, col=col, w=3)


# 单臂哑铃划船（居家版）：左手左膝撑在沙发 / 床沿上，右手拿哑铃
SA_ANC = ('pelvis', (0, 91, 0))
SA_Q = dict(torso=12, head=-8, uarm=-90, farm=-90, uarm_ab=2, farm_ab=0, uarm_l=-90, farm_l=-90, uarm_ab_l=6,
            farm_ab_l=0, thigh=-80, shin=-95, thigh_ab=4, shin_ab=2, foot=0, foot_out=6,
            thigh_l=-90, shin_l=180, thigh_ab_l=2, shin_ab_l=2, foot_l=-120, foot_out_l=0)
SA_TOP = dict(SA_Q, uarm=-205, farm=-92, uarm_ab=6)


def sa_bench(view, X0, GY, s):
    J = body(SA_Q, SA_ANC)
    top = J['knee_l'][1] - 4
    return prop3d(box3d(-40, 76, top - 30, top, -34, 2) + [((-34, 0, -30), (-34, top - 30, -30)), ((70, 0, -30), (70, top - 30, -30)),
                                                         ((-34, 0, -2), (-34, top - 30, -2)), ((70, 0, -2), (70, top - 30, -2))],
                  view, X0, GY, s, col=PROP_LIGHT if view == 'q34' else PROP, w=3)


def sa_db(J):
    return [(a, b, INK, 4) for a, b in dumbbell3d(J['wr_r'], (1, 0, 0), 8)]


def c_sa_row():
    fr, tot = timeline([(SA_Q, SA_ANC, 1.0, 0.4), (SA_TOP, SA_ANC, 2.0, 0.0)])
    return frames_to_J(fr), tot


# 臀桥：肩和脚固定，髋往上顶
GB_CHEST = ('chest', (-40, 7, 0))
GB_ANK = {'leg_r': (58, 6, 11), 'leg_l': (58, 6, -11)}


def gb_fix(q, anc):
    J = body(q, anc)
    for leg, t in GB_ANK.items():
        J = ik(J, leg, t, (0.3, 1, 0))
    return J


GB_DN = dict(torso=180, head=0, uarm=0, farm=0, uarm_ab=10, farm_ab=0, thigh=40, shin=-60, foot=0, foot_out=4)
GB_UP = dict(GB_DN, torso=207, head=-27)


def c_bridge(home=False):
    """往上顶约 1 秒，放下约 2 秒；居家版循环顶点停 2 秒，纯徒手版循环顶点不停（以正文为准）。"""
    fr, tot = timeline([(GB_DN, GB_CHEST, 1.0, 0.3), (GB_UP, GB_CHEST, 2.0, 2.0 if home else 0.0)])
    return frames_to_J(fr, gb_fix), tot


# 平板支撑（小臂撑地）：从趴着撑起 → 保持 → 放下
PL_EL = ('el_r', (60, 4, 19))
PL_Q = dict(head=-6, uarm=-90, farm=0, uarm_ab=0, farm_ab=-6, thigh_ab=2, shin_ab=0, foot=-75, foot_out=0)


def pl_fix(q, anc):
    u = q.get('lift', 1.0)          # 0 = 趴着（髋落地），1 = 撑起成一条直线

    def mk_(t):
        return body(dict(q, torso=t * u + 24 * (1 - u), thigh=180 + t, shin=180 + t, thigh_l=180 + t, shin_l=180 + t), anc)
    lo, hi = -20.0, 40.0
    flo = mk_(lo)['toe_r'][1] - 1
    for _ in range(26):
        mid = (lo + hi) / 2
        fm = mk_(mid)['toe_r'][1] - 1
        if (fm > 0) == (flo > 0):
            lo, flo = mid, fm
        else:
            hi = mid
    return mk_((lo + hi) / 2)


def c_plank():
    D, U = dict(PL_Q, lift=0.0, torso=0), dict(PL_Q, lift=1.0, torso=0)
    fr, tot = timeline([(D, PL_EL, 1.0, 0.6), (U, PL_EL, 1.0, 3.0)])
    return frames_to_J(fr, pl_fix), tot


def circuit_cells(home):
    cells = []
    Js, tot = c_squat()
    _dbg('d-circuit-home' if home else 'd-circuit-bw', 'squat', Js, ['side', 'front'])
    cells.append(('1 徒手深蹲', cell2(Js, tot, 'side', 'front', s=0.6, x1=100),
                  [(1, '屁股向后下坐，膝盖顺着脚尖方向'), (2, '蹲到大腿与地面平行，脚跟发力站起'),
                   (B, '吸气，下蹲约 2 秒 → 呼气，站起约 1 秒')]))
    Js, tot = c_pushup()
    _dbg('d-circuit-home' if home else 'd-circuit-bw', 'pushup', Js, ['side', 'top'])
    cells.append(('2 俯卧撑（你当前的难度级）', cell2(Js, tot, 'side', 'top', s=0.6, x1=90, x2=300, top_gy=135),
                  [(3, '手肘向后约 45°，身体一条直线下放'), (4, '胸部接近地面再推起；用你现在练的那一级'),
                   (B, '吸气，下放约 2 秒 → 呼气，推起约 1 秒')]))
    if home:
        Js, tot = c_sa_row()
        _dbg('d-circuit-home', 'sarow', Js, ['side', 'q34'])
        cells.append(('3 单臂哑铃划船（每侧）', cell2(Js, tot, 'side', 'q34', s=0.6, x1=95, x2=310,
                                               props1=sa_bench('side', 95, GC, 0.6), props2=sa_bench('q34', 310, GC, 0.6))
                      + animate_prop(Js, tot, 'side', 95, GC, sa_db, s=0.6) + animate_prop(Js, tot, 'q34', 310, GC, sa_db, s=0.6),
                      [(5, '一手一膝撑在沙发或床沿上，背平直像一张桌子'), (6, '手肘贴着身体往后上方拉到腰侧'),
                       (7, '胸口始终朝下，身体不跟着转；做完换另一侧'),
                       (B, '呼气，拉起约 1 秒 → 吸气，放下约 2 秒（顶点不停）')]))
    else:
        Js, tot = c_table_row()
        _dbg('d-circuit-bw', 'tablerow', Js, ['side', 'q34'])
        cells.append(('3 背部主力划船（桌下或门框）', cell2(Js, tot, 'side', 'q34', s=0.55, x1=150, x2=330,
                                                  props1=table_props('side', 150, GC, 0.55),
                                                  after2=table_props('q34', 330, GC, 0.55)),
                      [(5, '结实的四腿实木桌，躺在长边正中间'), (6, '身体绷直，先夹肩胛骨，再把胸拉向桌沿'),
                       (7, '握力累了就换成超人式'),
                       (B, '呼气，拉起约 1 秒 → 吸气，放下约 2 秒（顶点不停）；换成超人式：呼气，抬起约 1 秒 → 吸气，放下约 1 秒')]))
    Js, tot = c_bridge(home)
    _dbg('d-circuit-home' if home else 'd-circuit-bw', 'bridge', Js, ['side', 'q34'])
    cells.append(('4 臀桥', cell2(Js, tot, 'side', 'q34', s=0.65, x1=110, x2=310),
                  [(8, '先夹紧屁股，再把髋顶到肩到膝一条直线'), (9, '慢慢放下，屁股轻轻碰到地面就顶下一次'),
                   (B, ('呼气，往上顶约 1 秒 → 顶点停 2 秒，停住时自然呼吸 → 吸气，放下约 2 秒' if home
                        else '呼气，往上顶约 1 秒 → 吸气，放下约 2 秒（顶点不停）'))]))
    Js, tot = c_plank()
    _dbg('d-circuit-home' if home else 'd-circuit-bw', 'plank', Js, ['side', 'q34'])
    cells.append(('5 平板支撑', cell2(Js, tot, 'side', 'q34', s=0.6, x1=105, x2=300),
                  [(10, '手肘在肩正下方，头到脚跟一条直线'), (11, '腰往下掉、屁股开始晃，马上停'),
                   (B, '撑住时自然呼吸，吸约 2 秒、呼约 2 秒，小声数"吸、二，呼、二"，数得出声就没憋气')]))
    return cells


def d_circuit_bw():
    return collection('全身循环：5 个动作按 1→5 连着做', circuit_cells(False),
                      note='1→5 连着做完算一轮，中间不休息，一轮结束再休息。每个动作照它在动作库里的呼吸节奏做（发力时呼气、还原时吸气）；'
                           '动作之间换得快，换动作时也照常呼吸，不憋气。每个动作的做法见第七章前三节力量课，按正常节奏做：'
                           '第 3–4 周也不用放慢下放、不用顶点停顿。动图节奏：深蹲、俯卧撑下放约 2 秒、起来约 1 秒。')


def d_circuit_home():
    return collection('全身循环：5 个动作按 1→5 连着做', circuit_cells(True),
                      note='1→5 连着做完算一轮，中间不休息，一轮结束再休息。每个动作照它在动作库里的呼吸节奏做（发力时呼气、还原时吸气）；'
                           '动作之间换得快，换动作时也照常呼吸，不憋气。每个动作的做法见第七章前三节力量课，按正常节奏做：'
                           '第 3–4 周也不用放慢下放，单臂划船不用顶点停 2 秒。动图节奏：深蹲、俯卧撑下放约 2 秒、起来约 1 秒。')



# ======================= 居家版：动感单车调车 =======================
BK_CR = 17                                    # 曲柄长
BK_SX = 0                                     # 坐垫中心 x
BK_ANK_OFF = (-7, 6)                          # 踝在脚踏（前脚掌）后上方
BK_RIDER = dict(torso=56, head=8, thigh_ab=3, shin_ab=0, foot=-22, foot_out=0, uarm=-30, farm=0)


def bk_geo():
    """先定曲柄中心前后位置（脚踏水平时前膝在脚踏轴正上方），再定坐垫高（最低点膝盖弯约 27°）。"""
    bbx, sy = 18.0, 96.0
    for _ in range(3):
        # 坐垫高：最低点 髋—踝 距离对应膝盖弯 27°
        d = math.sqrt(45 ** 2 + 43 ** 2 + 2 * 45 * 43 * math.cos(math.radians(27)))
        ax, ay = bbx + BK_ANK_OFF[0], 28 - BK_CR + BK_ANK_OFF[1]
        sy = ay + math.sqrt(d * d - (ax - BK_SX) ** 2) - 6
        # 前后：二分 bbx，让脚踏水平时前膝 x = 脚踏 x
        lo, hi = 0.0, 40.0
        for _ in range(30):
            mid = (lo + hi) / 2
            J = bk_rider(0, bbx=mid, sy=sy, arms=False)
            if J['knee_r'][0] - (mid + BK_CR) > 0:
                lo = mid
            else:
                hi = mid
        bbx = (lo + hi) / 2
    return bbx, sy


def bk_rider(theta, bbx=None, sy=None, q=None, seat_dy=0, arms=True):
    bbx = BK_BBX if bbx is None else bbx
    sy = (BK_SY if sy is None else sy) + seat_dy
    J = body(q or BK_RIDER, ('pelvis', (BK_SX, sy + 6, 0)))
    for leg, th, z in (('leg_r', theta, 11), ('leg_l', theta + 180, -11)):
        a = math.radians(th)
        ped = (bbx + BK_CR * math.cos(a), 28 + BK_CR * math.sin(a))
        J = ik(J, leg, (ped[0] + BK_ANK_OFF[0], ped[1] + BK_ANK_OFF[1], z), (1, 0.15, 0))
    if arms:
        for arm, z in (('arm_r', 17), ('arm_l', -17)):
            J = ik(J, arm, (BK_HX, BK_HY, z), (-0.3, -1, 0.3 if z > 0 else -0.3))
    J['crank'] = (theta, 200, 0)          # 记下曲柄角（给 animate_prop 用；y 设高，自检不当成穿地）
    return J


BK_BBX, BK_SY = 18.0, 96.0
BK_BBX, BK_SY = bk_geo()
BK_HX, BK_HY = BK_SX + 60, BK_SY + 8          # 车把：比坐垫略高（新手调高一点）


def bike_frame(seat_y=None, bar_y=None):
    sy = BK_SY if seat_y is None else seat_y
    hy = BK_HY if bar_y is None else bar_y
    sx, bbx, hx = BK_SX, BK_BBX, BK_HX
    fw = (hx + 14, 34, 0)
    s = [((sx - 40, 0, -22), (sx - 40, 0, 22)), ((hx + 26, 0, -22), (hx + 26, 0, 22)),
         ((sx - 40, 0, 0), (hx + 26, 0, 0)),
         ((sx - 3, sy, 0), (bbx - 6, 8, 0)),                 # 坐管
         ((sx - 14, sy, 0), (sx + 12, sy, 0)), ((sx - 12, sy + 3, -7), (sx - 12, sy + 3, 7)),   # 坐垫
         ((bbx - 6, 8, 0), (hx - 4, hy - 6, 0)),            # 前管到车把
         ((hx - 4, hy - 6, 0), (hx, hy, 0)), ((hx, hy, -18), (hx, hy, 18)),
         ((bbx, 28, 0), fw)]
    for k in range(10):
        a1, a2 = 2 * math.pi * k / 10, 2 * math.pi * (k + 1) / 10
        s.append(((fw[0] + 20 * math.cos(a1), fw[1] + 20 * math.sin(a1), 0), (fw[0] + 20 * math.cos(a2), fw[1] + 20 * math.sin(a2), 0)))
    return s


def bk_crank(J):
    th = J['crank'][0]
    o = []
    for d, z, col in ((0, 11, INK), (180, -11, PROP)):
        a = math.radians(th + d)
        ped = (BK_BBX + BK_CR * math.cos(a), 28 + BK_CR * math.sin(a), z)
        o.append(((BK_BBX, 28, z), ped, col, 4))
        o.append(((ped[0] - 6, ped[1], z), (ped[0] + 6, ped[1], z), col, 5))
    return o


def bk_static_crank(J, view, X0, GY, s):
    o = ''
    for a, b, col, w in bk_crank(J):
        P = project({'a': a, 'b': b}, view, X0, GY, s)
        o += ('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="%s" stroke-linecap="round"/>'
              % (P['a'][0], P['a'][1], P['b'][0], P['b'][1], col, w))
    return o


def bk_frames():
    """匀速蹬一圈（不走缓动）：0° → 最低点 −90°，停 0.6 秒看膝盖，再转完一圈。"""
    out, fps = [], FPS
    for k in range(int(0.6 * fps)):
        out.append(-90.0 * k / (0.6 * fps))
    out += [-90.0] * int(0.6 * fps)
    n = int(1.8 * fps)
    for k in range(n):
        out.append(-90.0 - 270.0 * k / n)
    return [bk_rider(t) for t in out], len(out) / float(fps)


def d_bike_setup():
    Js, tot = bk_frames()
    _dbg('d-bike-setup', 'bike', Js, ['side', 'q34'])
    XS, XQ, S = 190, 200, 1.0
    a1 = (floor('side', 20, 400, GA) + prop3d(bike_frame(), 'side', XS, GA, S) + animate(Js, tot, 'side', XS, GA, S)
          + animate_prop(Js, tot, 'side', XS, GA, bk_crank, S) + play_badge(355, 26))
    GQ = GA - 24                     # 斜前方：车的前端在画面里更低，地面线上移一点
    a2 = (floor('q34', 20, 400, GQ, X0=XQ, near=96, s=S) + prop3d(bike_frame(), 'q34', XQ, GQ, S) + animate(Js, tot, 'q34', XQ, GQ, S)
          + animate_prop(Js, tot, 'q34', XQ, GQ, bk_crank, S) + play_badge(355, 26))
    X, K = 92, 0.74
    bf = prop3d(bike_frame(), 'side', X, GK, K)
    # k1 站在车旁
    stand = body(dict(torso=90, uarm=-90, farm=-88, thigh=-90, shin=-90), ('pelvis', (BK_SX - 30, 92, 46)))
    s, P = draw(stand, 'side', X, GK, K)
    seat = project({'a': (BK_SX + 12, BK_SY, 0)}, 'side', X, GK, K)['a']
    k1 = (floor('side', 8, 202, GK) + bf + bk_static_crank(bk_rider(-30), 'side', X, GK, K) + s
          + guide(off(P['pelvis'], -14, 0), off(seat, 14, 0)) + mk(off(seat, 26, -12), 1))
    # k2 最低点：膝盖微屈
    J = bk_rider(-90)
    s, P = draw(J, 'side', X, GK, K)
    k2 = (floor('side', 8, 202, GK) + bf + s + bk_static_crank(J, 'side', X, GK, K)
          + mk(off(P['knee_r'], 22, -6), 2) + check(185, 62))
    # k3 脚踏水平：前膝在脚踏轴正上方；车把与坐垫齐平或更高
    J = bk_rider(0)
    s, P = draw(J, 'side', X, GK, K)
    ped = project({'a': (BK_BBX + BK_CR, 28, 11)}, 'side', X, GK, K)['a']
    bar = project({'a': (BK_HX, BK_HY, 0), 'b': (BK_SX - 14, BK_SY, 0)}, 'side', X, GK, K)
    k3 = (floor('side', 8, 202, GK) + bf + s + bk_static_crank(J, 'side', X, GK, K)
          + guide(off(P['knee_r'], 0, -12), (P['knee_r'][0], ped[1] + 8)) + mk(off(P['knee_r'], 20, -20), 3)
          + guide(bar['b'], (bar['a'][0] + 16, bar['b'][1]), '#6b7280') + mk(off(bar['a'], 18, -14), 4))
    # k4 错误：坐垫太高，最低点腿完全伸直
    hi_frame = bike_frame(seat_y=BK_SY + 12)
    J = bk_rider(-90, seat_dy=12)
    s, P = draw(J, 'side', X, GK, K)
    k4 = (floor('side', 8, 202, GK) + prop3d(hi_frame, 'side', X, GK, K) + s + bk_static_crank(J, 'side', X, GK, K)
          + cross(175, 62) + mk(off(P['knee_r'], 22, -6), '!10'))
    return sheet('动感单车：骑之前先调车', [('侧面', a1), ('斜前方', a2)],
                 [('站在车旁：坐垫与髋骨齐平', k1), ('最低点：膝盖还微微弯着', k2), ('脚踏水平：膝盖在轴上方', k3),
                  ('错误：坐垫太高，腿蹬直', k4)],
                 [('准备', [(1, '站在车旁，把坐垫调到大致与髋骨齐平')]),
                  ('做法', [(2, '骑上去，脚踏到最低点时膝盖微屈约 25–30°，不完全伸直'),
                          (3, '脚踏转到前后水平，前膝大致在脚踏轴（前脚掌）正上方'),
                          (4, '新手车把调高一点，与坐垫齐平或更高'),
                          (5, '上车：先把阻力拧大，手扶车把跨过去坐稳，脚掌最宽处踩在踏板中间'),
                          (6, '停车：别突然停腿，先把阻力拧大（很多车往下按旋钮就是刹车），踏板停了再下车')]),
                  ('要点', [(7, '永远保持一点阻力，转速稳在 60–90 rpm'), (8, '屁股不要左右晃，核心收紧'),
                          (9, '手不要死撑车把，重量在腿上')]),
                  ('常见错误', [('!10', '膝盖后侧疼、屁股晃 → 坐垫太高，调低'),
                            ('!11', '膝盖前侧疼 → 坐垫太低，调高 2–3cm'),
                            ('!12', '腰疼、手麻 → 车把调高，手轻轻搭着')]),
                  ('呼吸与节奏', '用说话测试管强度：热身能唱歌，稳态能说完整句子但有点喘。跟着踩踏均匀地呼吸；喘到说不成句，就把阻力调小、踩慢一点，呼吸调匀了再加回去。别用大阻力低转速硬踩，那最伤膝。'
                   '动图节奏：慢慢蹬一圈，脚踏到最低点停一下，看膝盖还弯着。')],
                 note='自查：侧面录 10 秒，看脚踏到最低点时膝盖是不是还微微弯着，屁股有没有左右晃。'
                      '车上没有转速显示：数 10 秒里右脚踩到最低点几次，乘 6 就是每分钟转速。')



# ======================= 纯徒手版：跳跃落地 =======================
J_SOFT = _tp(dict(torso=68, head=-8, uarm=-30, farm=-20, uarm_ab=10, farm_ab=6, thigh=-52, thigh_ab=10, shin=-108,
                  foot=0, foot_out=12))
J_DIP = _tp(dict(torso=74, head=-4, uarm=-120, farm=-110, uarm_ab=8, farm_ab=8, thigh=-62, thigh_ab=8, shin=-106,
                 foot=0, foot_out=12))
J_AIR2 = _tp(dict(torso=88, uarm=-40, farm=-30, uarm_ab=12, farm_ab=10, thigh=-88, shin=-94, foot=-52, foot_out=12))
AIR2 = ('toe_r', (2, 26, TZ))


def d_jump_land():
    fr, tot = timeline([(J_STAND, TOE, 0.4, 0.4), (J_DIP, TOE, 0.25, 0.1), (J_PUSH, TOE, 0.18, 0.0),
                        (J_AIR2, AIR2, 0.2, 0.05), (J_TOUCH, TOE, 0.22, 0.0), (J_SOFT, TOE, 0.8, 1.0)])
    Js = frames_to_J(fr)
    _dbg('d-jump-land', 'jumpland', Js, ['side', 'front'])
    a1, a2 = two_anim(Js, tot, 'front', x1=200, x2=210, s=0.85)
    X = 150
    g, _ = draw(body(J_STAND, TOE), 'side', X, GK, ghost=True)
    s, P = draw(body(J_TOUCH, TOE), 'side', X, GK)
    k1 = (floor('side', 10, 270, GK) + s + mk((P['toe_r'][0] + 24, GK - 14), 3)
          + arrow((P['toe_r'][0] - 40, GK - 70), (P['toe_r'][0] - 40, GK - 20)))
    g, _ = draw(body(J_TOUCH, TOE), 'side', X, GK, ghost=True)
    s, P = draw(body(J_SOFT, TOE), 'side', X, GK)
    k2 = (floor('side', 10, 270, GK) + g + s + check(250, 62) + mk(off(P['knee_r'], 22, -10), 4)
          + mk((P['toe_r'][0] + 24, GK - 14), 5))
    s, P = draw(stiff_land(), 'side', X, GK)
    k3 = (floor('side', 10, 270, GK) + s + impact(P['toe_r'][0] - 6, GK - 2) + cross(245, 62)
          + mk(off(P['knee_r'], 20, 0), '!7'))
    return sheet('跳跃落地', [('侧面', a1), ('正面', a2)],
                 [('前脚掌先着地', k1), ('膝盖微屈缓冲，声音小', k2), ('错误：直腿落地，声音大', k3)],
                 [('准备', [(1, '楼下没人、膝盖没有任何不适，才做跳的动作'), (2, '穿软底运动鞋，或在垫子上做；别只穿袜子')]),
                  ('做法', [(3, '落地时前脚掌先着地'), (4, '膝盖微屈缓冲，把落地的劲卸掉')]),
                  ('要点', [(5, '声音越小，说明你落得越对'), (6, '这份计划默认用不跳的低冲击版；跳只是第 4 周可选')]),
                  ('常见错误', [('!7', '直腿落地、"咚"一声 → 前脚掌先着地，膝盖微屈缓冲'),
                            ('!8', '膝盖不舒服还在跳 → 先把所有动作换成低冲击版本')]),
                  ('呼吸与节奏', '发力（起跳）时呼气，落地还原时吸气。动图节奏：轻轻起跳，落地缓冲后停一下再站直。')],
                 note='楼下有邻居就用低冲击版，效果差不了多少，还更护膝盖。小腿特别酸是正常的，练完一定拉小腿。'
                      '膝盖不舒服：先全部换成低冲击版本；还不舒服就改成户外快走代替有氧部分。',
                 sub='第 4 周可选')


FIGS = {
    'a13-jump': ('跳跃组', a13_jump),
    'a13-jump-land': ('跳跃组：落地定住', a13_jump_land),
    'a13-sl-rdl-wall': ('扶墙单腿硬拉', a13_sl_rdl_wall),
    'a13-pike-high': ('高位派克俯卧撑', a13_pike_high),
    'a13-bar-row': ('操场低单杠斜身引体', a13_bar_row),
    'a13-towel-row-seated': ('坐姿毛巾划船', a13_towel_row_seated),
    'd-cardio-low': ('低冲击有氧 6 个动作', d_cardio_low),
    'd-circuit-bw': ('全身循环（桌下 / 门框划船）', d_circuit_bw),
    'd-circuit-home': ('全身循环（单臂哑铃划船）', d_circuit_home),
    'd-bike-setup': ('动感单车调车', d_bike_setup),
    'd-jump-land': ('跳跃落地', d_jump_land),
}
