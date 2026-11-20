"""v1.8 上肢推类动作示意图（upper_push 组，v1.8 时叫 upper）：3D 火柴人，两个视角 + 动图。
图号：pushup、pushup-ladder、pike-pushup、chair-dip、wall-angel、shoulder-tap、db-shoulder-press、lateral-raise。
文字全部来自 content/adult/moves.{home,bw,gym}.md 和 content/teen/moves.md 的对应动作。只用标准库，兼容 Python 3.9。"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from figures3d import *   # noqa: F401,F403,E402
from figures3d import _add, _sub, _len, _norm, project   # noqa: E402
from figures import arrow, cross, OK, ACC, PROP   # noqa: E402,F401

GA, GK = 250, 232          # 动图面板地面 y（面板高 270）/ 关键帧面板地面 y（面板高 250）
GC = 200                   # 合集小格地面 y（格高 230）
DEBUG = {}                 # 图号 -> [(名字, Js, 视角列表, contacts)]：自检画逐帧条带用
WARN = []                  # 自检：人或道具跑出面板


# ======================= 本地小工具 =======================
def bisect(f, lo, hi, it=26):
    """f 单调，求 f(x) = 0。"""
    flo = f(lo)
    for _ in range(it):
        mid = (lo + hi) / 2
        fm = f(mid)
        if (fm > 0) == (flo > 0):
            lo, flo = mid, fm
        else:
            hi = mid
    return (lo + hi) / 2


def bbox(Js, view, X0, GY, s=1.0, segs=()):
    xs, ys = [], []
    for J in Js:
        P = project(J, view, X0, GY, s)
        for k, v in P.items():
            r = SEG['head'] * s if k == 'head' else 3
            xs += [v[0] - r, v[0] + r]
            ys += [v[1] - r, v[1] + r]
    for a, b in segs:
        P = project({'a': a, 'b': b}, view, X0, GY, s)
        xs += [P['a'][0], P['b'][0]]
        ys += [P['a'][1], P['b'][1]]
    return min(xs), max(xs), min(ys), max(ys)


def cx_for(Js, view, cx, GY, s=1.0, segs=()):
    """返回 X0，让人（和道具）在水平方向以 cx 为中心。"""
    x1, x2, _, _ = bbox(Js, view, 0, GY, s, segs)
    return cx - (x1 + x2) / 2


def cy_for(Js, cy, s=1.0, segs=()):
    """俯视：返回 GY，让人在竖直方向以 cy 为中心。"""
    _, _, y1, y2 = bbox(Js, 'top', 0, 0, s, segs)
    return cy - (y1 + y2) / 2


def place(Js, view, cx, GY, s=1.0, segs=(), ymax=None):
    """返回 (X0, GY)：水平居中；最低点超过 ymax 时整体上移。"""
    X0 = cx_for(Js, view, cx, GY, s, segs)
    if ymax is not None:
        y2 = bbox(Js, view, X0, GY, s, segs)[3]
        if y2 > ymax:
            GY -= y2 - ymax
    return X0, GY


def inside(name, Js, view, X0, GY, s, box, segs=()):
    """box = (x1, x2, y1, y2)：面板内可画区域。超出就记进 WARN。"""
    x1, x2, y1, y2 = bbox(Js, view, X0, GY, s, segs)
    if x1 < box[0] or x2 > box[1] or y1 < box[2] or y2 > box[3]:
        WARN.append('%s %s 超出面板：x %.0f..%.0f y %.0f..%.0f（允许 %s）' % (name, view, x1, x2, y1, y2, box))


def recenter(Js, segs_list=(), dx=None):
    """正面 / 斜前方视角用：把人和道具沿 x 平移，让前后范围以 x=0 为中心（地面带才对得上脚）。"""
    if dx is None:
        xs = [v[0] for J in Js for k, v in J.items()]
        dx = -(min(xs) + max(xs)) / 2
    Js2 = [{k: (v[0] + dx, v[1], v[2]) for k, v in J.items()} for J in Js]
    segs2 = [[((a[0] + dx, a[1], a[2]), (b[0] + dx, b[1], b[2])) for a, b in sg] for sg in segs_list]
    return Js2, segs2, dx


def props(segs_list, view, X0, GY, s=1.0, col=PROP, w=4):
    return ''.join(prop3d(sg, view, X0, GY, s, col=col, w=w) for sg in segs_list)


def flat(segs_list):
    out = []
    for sg in segs_list:
        out += sg
    return out


def lerp3(a, b, u):
    return (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, a[2] + (b[2] - a[2]) * u)


def at(J, view, X0, GY, s=1.0):
    return project(J, view, X0, GY, s)


# ======================= 俯卧撑一类：身体一条直线 =======================
def plank(q, anc, joint='toe_r', y=1.0, lo=-20.0, hi=40.0, rel_arms=False, knee=False, rel_foot=None):
    """二分躯干角 t：躯干和大腿同一直线（knee=True 时小腿不跟着转，平放在地上），
    让 joint 的高度等于 y。rel_arms：手臂角度 = t + q['ru'] / q['rf']（跟着身体一起转）。"""
    def mk(t):
        qq = dict(q, torso=t, thigh=180 + t, thigh_l=180 + t)
        if not knee:
            qq.update(shin=180 + t, shin_l=180 + t)
        if rel_arms:
            qq.update(uarm=t + q['ru'], uarm_l=t + q['ru'], farm=t + q['rf'], farm_l=t + q['rf'])
        if rel_foot is not None:
            qq.update(foot=t + rel_foot, foot_l=t + rel_foot)
        return body(qq, anc)
    t = bisect(lambda t: mk(t)[joint][1] - y, lo, hi)
    return mk(t)


# ---------- 标准俯卧撑（参考实现） ----------
HAND = ('wr_r', (60, 3, 25))                   # 右手腕钉在地上
PU_UP = dict(torso=12, head=-6, uarm=-90, uarm_ab=6, farm=-90, farm_ab=4, thigh=192, shin=192, foot=-75,
             thigh_ab=2, shin_ab=0, foot_out=0)
PU_DN = dict(torso=2, head=-6, uarm=-205, uarm_ab=38, farm=-80, farm_ab=-22, thigh=182, shin=182, foot=-75,
             thigh_ab=2, shin_ab=0, foot_out=0)


def pu_fix(q, anc, torso=None):
    """每帧二分：身体保持一条直线，调整倾角让脚尖贴地。torso 给定时只调腿（画错误姿势用）。"""
    if torso is None:
        return plank(q, anc)

    def mk(t):
        return body(dict(q, torso=torso, thigh=t, shin=t, thigh_l=t, shin_l=t), anc)
    t = bisect(lambda t: mk(t)['toe_r'][1] - 1, 150.0, 240.0)
    return mk(t)


def pushup():
    fr, tot = timeline([(PU_UP, HAND, 2.0, 0.5, '吸气', '自然呼吸'), (PU_DN, HAND, 1.0, 0.3, '呼气')])
    Js = frames_to_J(fr, pu_fix)
    DEBUG['pushup'] = [('pushup', Js, ['side', 'top'], [])]
    a1 = floor('side', 20, 400, GA) + animate(Js, tot, 'side', 195, GA, breath_at=(14, 38)) + play_badge(355, 26)
    a2 = animate(Js, tot, 'top', 195, 150) + play_badge(355, 26)
    inside('pushup', Js, 'side', 195, GA, 1, (8, 412, 38, 262))
    up, dn = pu_fix(full(PU_UP), HAND), pu_fix(full(PU_DN), HAND)
    g, _ = draw(up, 'side', 88, GK, ghost=True)
    s, P = draw(dn, 'side', 88, GK)
    k1 = (floor('side', 8, 202, GK) + g + s + arrow((70, 120), (70, 175))
          + mk((P['pelvis'][0] - 10, P['pelvis'][1] - 26), 3) + mk((P['head'][0] - 6, P['head'][1] - 34), 5))
    s, P = draw(dn, 'top', 88, 140)
    k2 = s + mk((P['el_r'][0] - 8, P['el_r'][1] + 22), 4) + mk((P['wr_l'][0] + 16, P['wr_l'][1] - 18), 1)
    sag = pu_fix(full(dict(PU_UP, head=-2)), HAND, torso=34)
    s, P = draw(sag, 'side', 88, GK)
    k3 = floor('side', 8, 202, GK) + s + cross(175, 62) + mk((P['pelvis'][0], P['pelvis'][1] + 22), '!10')
    pike = pu_fix(full(dict(PU_UP, head=-14)), HAND, torso=-8)
    s, P = draw(pike, 'side', 88, GK)
    k4 = floor('side', 8, 202, GK) + s + cross(175, 62) + mk((P['pelvis'][0] + 4, P['pelvis'][1] - 24), '!10')
    return sheet('俯卧撑', [('侧面', a1), ('俯视（从上往下看）', a2)],
                 [('下放：胸口接近地面', k1), ('俯视：手肘约 45°', k2), ('错误：塌腰', k3), ('错误：撅屁股', k4)],
                 [('准备', [(1, '双手略比肩宽，手指张开朝前，放在胸口两侧偏下'), (2, '脚尖撑地，撑成高位平板')]),
                  ('做法', [(3, '收紧肚子、夹紧屁股，头到脚跟一条直线'), (4, '手肘向后约 45°，从上往下看手臂和身体像箭头'),
                          (5, '身体一条直线下放，胸口接近地面'), (6, '手掌推地，身体整块推起')]),
                  ('要点', [(7, '头跟身体在一条线上，别往下点头去够地面'), (8, '练哪里：胸、肩前侧、上臂后侧（三头）'),
                          (9, '自查：侧面录一组，看身体是不是一块板一样上下')]),
                  ('常见错误', [('!10', '塌腰或撅屁股 → 收紧肚子和屁股（像夹住一枚硬币），做不到就降一级'),
                            ('!11', '只下放一半 → 胸口下方放一条叠起的毛巾，碰到再推'),
                            ('!12', '手肘向两侧张成 T 字 → 手往脚的方向挪一点，手肘贴近身体')]),
                  ('呼吸节奏', '吸气，下放约 2 秒 → 呼气，推起约 1 秒；阶梯第 5 级"下放 3 秒"吸气数满 3 秒，推起还是约 1 秒；不憋气。')],
                 note='做不到标准就降一级（见俯卧撑难度阶梯）。手腕疼：换手撑得更高的那一级，或握拳撑地、手掌下垫折起来的毛巾。'
                      '肩膀前侧疼：手肘再往身体收一点，降一级。')


# ======================= 俯卧撑难度阶梯（合集） =======================
def _cell(name, Js, tot, view2, segs=(), segs2=None, s=0.7, light2=False, title2='斜前方', contacts=()):
    """合集一格：左半侧面、右半第二视角，都动起来。segs：固定道具（3D 线段组列表）。"""
    segs2 = segs if segs2 is None else segs2
    fs, fs2 = flat(segs), flat(segs2)
    X1 = cx_for(Js, 'side', 106, GC, s, fs)
    o = [floor('side', 14, 204, GC), props(segs, 'side', X1, GC, s, w=3), animate(Js, tot, 'side', X1, GC, s, breath_at=(14, 38))]
    inside(name, Js, 'side', X1, GC, s, (10, 208, 38, 212), fs)
    if view2 == 'top':
        G2 = cy_for(Js, 130, s, fs2)
        X2 = cx_for(Js, 'top', 314, G2, s, fs2)
        o.append(props(segs2, 'top', X2, G2, s, w=3))
        o.append(animate(Js, tot, 'top', X2, G2, s))
        inside(name, Js, 'top', X2, G2, s, (214, 410, 38, 212), fs2)
    else:
        X2 = cx_for(Js, view2, 314, GC, s, fs2)
        o.append(floor(view2, 214, 404, GC, X0=X2, s=s))
        o.append(props(segs2, view2, X2, GC, s, col=PROP_LIGHT if light2 else PROP, w=3))
        o.append(animate(Js, tot, view2, X2, GC, s))
        inside(name, Js, view2, X2, GC, s, (214, 410, 38, 212), fs2)
    o.append('<line x1="210" y1="44" x2="210" y2="214" stroke="#e5e7eb" stroke-width="1"/>')
    o.append(small(106, 220, '侧面', anchor='middle') + small(314, 220, title2, anchor='middle'))
    o.append(play_badge(358, 26))
    return ''.join(o)


def _ladder_std(down=2.0):
    fr, tot = timeline([(PU_UP, HAND, down, 0.5, '吸气', '自然呼吸'), (PU_DN, HAND, 1.0, 0.3, '呼气')])
    return frames_to_J(fr, pu_fix), tot


def pushup_ladder():
    cells, dbg = [], []
    # 1 推墙：站着，双手撑墙
    WX = 70
    wanc = ('wr_r', (WX - 3, 112, 24))
    w_up = dict(ru=-94, rf=-94, uarm_ab=6, farm_ab=4, head=-4, foot=0, thigh_ab=3, shin_ab=0, foot_out=4)
    w_dn = dict(w_up, ru=-150, rf=-55, uarm_ab=28, farm_ab=-14)   # 最低点胸口离墙还留一点空

    def wfix(q, anc):
        return plank(q, anc, joint='ankle_r', y=4.0, lo=30.0, hi=89.0, rel_arms=True)
    fr, tot = timeline([(w_up, wanc, 2.0, 0.5, '吸气', '自然呼吸'), (w_dn, wanc, 1.0, 0.3, '呼气')])
    Js = frames_to_J(fr, wfix)
    gap = min(WX - (J['head'][0] + SEG['head']) for J in Js)
    if gap < 3:
        WARN.append('ladder1 头离墙只剩 %.1f' % gap)
    wall = [wall3d(WX, h=170, half_w=50)]
    cells.append(('1 推墙俯卧撑（最容易）', _cell('ladder1', Js, tot, 'top', wall, title2='俯视'),
                  [(1, '站立，双手撑在墙上'), (2, '身体一条直线，胸口往墙靠，再推回'), (3, '吸气，靠近墙约 2 秒 → 呼气，推回约 1 秒')]))
    dbg.append(('ladder1', Js, ['side', 'top'], []))

    # 2 上斜：手撑餐桌 / 窗台 / 靠墙放稳的椅子
    TX = 60
    tanc = ('wr_r', (TX + 2, 77, 24))
    t_up = dict(ru=-100, rf=-100, uarm_ab=6, farm_ab=4, head=-6, thigh_ab=2, shin_ab=0, foot_out=0)
    t_dn = dict(t_up, ru=-207, rf=-82, uarm_ab=38, farm_ab=-22)

    def tfix(q, anc):
        return plank(q, anc, lo=0.0, hi=70.0, rel_arms=True, rel_foot=-87)
    fr, tot = timeline([(t_up, tanc, 2.0, 0.5, '吸气', '自然呼吸'), (t_dn, tanc, 1.0, 0.3, '呼气')])
    Js = frames_to_J(fr, tfix)
    tab = [table3d(TX, TX + 56, h=74, half_w=40), wall3d(TX + 58, h=150, half_w=50)]
    cells.append(('2 上斜：手撑餐桌 / 窗台 / 沙发或椅子', _cell('ladder2', Js, tot, 'top', tab, title2='俯视'),
                  [(4, '手撑餐桌、窗台、沙发或稳固的椅子（椅背抵墙）'), (5, '撑得越高越轻松；桌椅要靠墙放稳'), (6, '吸气，下放约 2 秒 → 呼气，推起约 1 秒')]))
    dbg.append(('ladder2', Js, ['side', 'top'], []))

    # 3 跪姿：膝盖着地
    k_up = dict(PU_UP, shin=178, shin_l=178, foot=178, foot_l=178)
    k_dn = dict(PU_DN, shin=178, shin_l=178, foot=178, foot_l=178)

    def kfix(q, anc):
        return plank(q, anc, joint='knee_r', y=5.0, lo=-10.0, hi=60.0, knee=True)
    fr, tot = timeline([(k_up, HAND, 2.0, 0.5, '吸气', '自然呼吸'), (k_dn, HAND, 1.0, 0.3, '呼气')])
    Js = frames_to_J(fr, kfix)
    cells.append(('3 跪姿俯卧撑', _cell('ladder3', Js, tot, 'top', title2='俯视'),
                  [(7, '膝盖着地（膝下垫折叠的毛巾）'), (8, '从膝到头保持一条直线，别撅屁股'), (9, '吸气，下放约 2 秒 → 呼气，推起约 1 秒')]))
    dbg.append(('ladder3', Js, ['side', 'top'], []))

    # 4 标准
    Js, tot = _ladder_std(2.0)
    cells.append(('4 标准俯卧撑', _cell('ladder4', Js, tot, 'top', title2='俯视'),
                  [(10, '脚尖撑地，头到脚跟一条直线'), (11, '手肘向后约 45°，胸口下到接近地面'), (12, '吸气，下放约 2 秒 → 呼气，推起约 1 秒')]))

    # 5 下放 3 秒
    Js, tot = _ladder_std(3.0)
    cells.append(('5 下放 3 秒的标准俯卧撑', _cell('ladder5', Js, tot, 'top', title2='俯视'),
                  [(13, '往下时心里数"一、二、三"，慢慢放'), (14, '吸气，下放数满 3 秒 → 呼气，推起还是约 1 秒')]))
    dbg.append(('ladder5', Js, ['side', 'top'], []))

    # 6 脚抬高：脚搭在椅子 / 沙发上
    e_up = dict(PU_UP)
    e_dn = dict(PU_DN)

    def efix(q, anc):
        return plank(q, anc, y=47.0, lo=-45.0, hi=20.0)
    fr, tot = timeline([(e_up, HAND, 2.0, 0.5, '吸气', '自然呼吸'), (e_dn, HAND, 1.0, 0.3, '呼气')])
    Js = frames_to_J(fr, efix)
    tx = max(J['toe_r'][0] for J in Js)
    ch = [chair3d(tx + 6, seat_h=46, depth=40, half_w=26, facing=1)]
    cells.append(('6 脚抬高俯卧撑（最难）', _cell('ladder6', Js, tot, 'top', ch, title2='俯视'),
                  [(15, '脚尖搭在椅子或沙发上'), (16, '身体仍是一条直线，别塌腰'), (17, '吸气，下放约 2 秒 → 呼气，推起约 1 秒')]))
    dbg.append(('ladder6', Js, ['side', 'top'], []))
    DEBUG['pushup-ladder'] = dbg
    return collection('俯卧撑难度阶梯', cells,
                      note='从 1 到 6 由易到难，每一级都按上面"俯卧撑"的做法和要点做；从哪一级开始、用到哪一级，以正文为准。',
                      sub='从易到难')


# ======================= 派克俯卧撑 =======================
PK_W = ('wr_r', (60, 3, 24))
PK_UP = dict(torso=-48, head=-16, uarm=-52, farm=-52, uarm_ab=4, farm_ab=2, thigh=-112, shin=-112, foot=-55,
             thigh_ab=4, shin_ab=0, foot_out=0)
_PK0 = body(PK_UP, PK_W)
PK_ANK = ('ankle_r', _PK0['ankle_r'])         # 右踝钉住：脚不动
PK_WR = (_PK0['wr_r'], _PK0['wr_l'])          # 双手位置固定，手臂每帧反解
PK_DN = dict(PK_UP, torso=-38, head=-15, thigh=-136, shin=-136)
PK_LOW = dict(PK_UP, torso=-14, head=-8, thigh=-158, shin=-158)      # 错误：屁股不够高


def arms_to(J, wr_r, wr_l, pole_back=0.7, flare=0.7, up=0.3):
    """双手钉在 wr_r / wr_l：手臂反解，手肘朝后（脚的方向）、向外 flare。"""
    J = ik(J, 'arm_r', wr_r, (-pole_back, up, flare))
    return ik(J, 'arm_l', wr_l, (-pole_back, up, -flare))


def pk_fix(q, anc, flare=0.7):
    return arms_to(body(q, anc), PK_WR[0], PK_WR[1], flare=flare)


def pillow3d(x, half=17, h=8, hw=20):
    return box3d(x - half, x + half, 0, h, -hw, hw)


def pike_pushup():
    fr, tot = timeline([(PK_UP, PK_ANK, 2.0, 0.5, '吸气', '自然呼吸'), (PK_DN, PK_ANK, 1.0, 0.3, '呼气')])
    Js = frames_to_J(fr, pk_fix)
    up, dn = Js[0], pk_fix(full(PK_DN), PK_ANK)
    hx = dn['head'][0]
    pil = [pillow3d(hx)]
    DEBUG['pike-pushup'] = [('pike', Js, ['side', 'top'], [('wr_r', PK_WR[0], 1.0), ('wr_l', PK_WR[1], 1.0),
                                                          ('ankle_r', PK_ANK[1], 0.5)])]
    fs = flat(pil)
    X1 = cx_for(Js, 'side', 210, GA, 1, fs)
    a1 = floor('side', 20, 400, GA) + props(pil, 'side', X1, GA) + animate(Js, tot, 'side', X1, GA, breath_at=(14, 38)) + play_badge(355, 26)
    inside('pike', Js, 'side', X1, GA, 1, (8, 412, 38, 262), fs)
    G2 = cy_for(Js, 150, 1, fs)
    X2 = cx_for(Js, 'top', 210, G2, 1, fs)
    a2 = props(pil, 'top', X2, G2, col=PROP_LIGHT) + animate(Js, tot, 'top', X2, G2) + play_badge(355, 26)
    inside('pike', Js, 'top', X2, G2, 1, (8, 412, 38, 262), fs)
    X = 116
    s, P = draw(up, 'side', X, GK)
    k1 = (floor('side', 8, 202, GK) + s + mk((P['pelvis'][0] - 4, P['pelvis'][1] - 26), 2)
          + mk((P['wr_r'][0] + 18, P['wr_r'][1] - 12), 1))
    g, _ = draw(up, 'side', X, GK, ghost=True)
    s, P = draw(dn, 'side', X, GK)
    k2 = (floor('side', 8, 202, GK) + props(pil, 'side', X, GK) + g + s + arrow((190, 100), (190, 170))
          + mk((P['head'][0] + 6, P['head'][1] - 30), 4) + mk((P['pelvis'][0] - 2, P['pelvis'][1] - 26), 7))
    G3 = cy_for([dn], 140, 1, fs)
    X3 = cx_for([dn], 'top', 105, G3, 1, fs)
    s, P = draw(dn, 'top', X3, G3)
    k3 = (props(pil, 'top', X3, G3, col=PROP_LIGHT) + s
          + guide(P['wr_r'], P['wr_l']) + guide(P['wr_r'], P['head']) + guide(P['wr_l'], P['head'])
          + mk((P['el_r'][0] - 6, P['el_r'][1] + 20), 8) + mk((P['head'][0] + 26, P['head'][1]), 5))
    low = pk_fix(full(PK_LOW), PK_ANK)
    s, P = draw(low, 'side', cx_for([low], 'side', 100, GK), GK)
    k4 = floor('side', 8, 202, GK) + s + cross(175, 62) + mk((P['pelvis'][0], P['pelvis'][1] - 24), '!10')
    return sheet('派克俯卧撑', [('侧面', a1), ('俯视（从上往下看）', a2)],
                 [('起始：屁股抬高成倒 V', k1), ('屈肘：头顶落向双手前方', k2), ('俯视：头和双手成三角形', k3),
                  ('错误：屁股不够高', k4)],
                 [('准备', [(1, '从俯卧撑姿势开始，双手略比肩宽撑地'), (2, '双脚往手的方向走，把屁股抬高成倒 V 字'),
                          (3, '第一次做：在头会落下的地方垫个枕头')]),
                  ('做法', [(4, '屈肘，头顶慢慢落向双手连线稍前方的地面'), (5, '头和双手成一个三角形'),
                          (6, '头接近地面（枕头）就推回倒 V')]),
                  ('要点', [(7, '屁股始终是整个动作里最高的点'), (8, '手肘向后约 45°，别向两侧大开'),
                          (9, '练哪里：肩膀和上臂后侧')]),
                  ('常见错误', [('!10', '屁股不够高（变成普通俯卧撑，练不到肩）→ 双脚再往手的方向走一步'),
                            ('!11', '手肘向两侧大开（肩膀会疼）→ 手肘向后约 45°'),
                            ('!12', '下放太快、头磕到地上 → 头下垫枕头，控制着慢慢放')]),
                  ('呼吸节奏', '吸气，屈肘让头慢慢往下落约 2 秒 → 呼气，推回倒 V 约 1 秒；难度阶梯里"下放 3 秒"那一级，吸气数满 3 秒；不憋气。')],
                 note='太难：先做高位派克——双手撑在稳固的椅子上（椅背抵墙）。进阶：下放 3 秒 → 脚抬高派克（双脚搭在椅子上）。'
                      '有高血压的不做派克（每一级都要低头），这个位置换成俯卧撑（见正文）。'
                      '手腕疼：换高位派克或握拳撑；肩膀疼：下得浅一点，还疼今天不做。')


# ======================= 椅上臂屈伸 =======================
CX = 40                                        # 椅子座面前沿 x（人背对椅子，面朝 +x）
DP_WR = ((CX - 3, 49, 21), (CX - 3, 49, -21))   # 双手撑在椅面前沿，固定不动
DP_UP_PEL = ('pelvis', (CX + 6, 46, 0))          # 屁股就在椅面前沿前面，和手腕差不多齐
DP_DN_PEL = ('pelvis', (CX + 6, 29, 0))          # 竖直往下放：水平位置不变
DP_UP = dict(torso=96, head=-4, thigh=-20, shin=-80, foot=0, foot_out=8)
DP_DN = dict(DP_UP)
DP_ANK = ((CX + 68, 4, 13), (CX + 68, 4, -13))


def dp_fix(q, anc, ank=DP_ANK):
    """骨盆按锚点走；手臂反解到椅面前沿（手肘朝后），腿反解到固定的脚。"""
    J = body(q, anc)
    J = ik(J, 'arm_r', DP_WR[0], (-1, 0.15, 0.12))
    J = ik(J, 'arm_l', DP_WR[1], (-1, 0.15, -0.12))
    J = ik(J, 'leg_r', ank[0], (1, 1, 0.15))
    J = ik(J, 'leg_l', ank[1], (1, 1, -0.15))
    for sd in ('_r', '_l'):                    # 脚平放
        a = J['ankle' + sd]
        J['toe' + sd] = (a[0] + 15, a[1] - 1, a[2])
    return J


def chair_dip():
    fr, tot = timeline([(DP_UP, DP_UP_PEL, 2.0, 0.5, '吸气', '自然呼吸'), (DP_DN, DP_DN_PEL, 1.0, 0.3, '呼气')])
    Js = frames_to_J(fr, dp_fix)
    ch = [chair3d(CX, seat_h=46, depth=40, half_w=24, facing=1)]
    wl = [wall3d(CX - 43, h=150, half_w=50)]
    DEBUG['chair-dip'] = [('dip', Js, ['side', 'q34'], [('ankle_r', DP_ANK[0], 1.0), ('wr_r', DP_WR[0], 1.0),
                                                       ('wr_l', DP_WR[1], 1.0)])]
    fs = flat(ch + wl)
    X1 = cx_for(Js, 'side', 205, GA, 1, fs)
    a1 = (floor('side', 20, 400, GA) + props(wl + ch, 'side', X1, GA) + animate(Js, tot, 'side', X1, GA, breath_at=(14, 38))
          + play_badge(355, 26))
    inside('dip', Js, 'side', X1, GA, 1, (8, 412, 38, 262), fs)
    Jq, cq, _ = recenter(Js, ch)
    X2, G2 = place(Jq, 'q34', 210, GA, 1, flat(cq), 258)
    a2 = (floor('q34', 20, 400, G2, X0=X2) + props(cq, 'q34', X2, G2) + animate(Jq, tot, 'q34', X2, G2)
          + play_badge(355, 26))
    inside('dip', Jq, 'q34', X2, G2, 1, (8, 412, 38, 262), flat(cq))
    up, dn = Js[0], dp_fix(full(DP_DN), DP_DN_PEL)
    X = 62
    base = floor('side', 8, 202, GK) + props(wl + ch, 'side', X, GK)
    s, P = draw(up, 'side', X, GK)
    k1 = (base + s + mk((P['wr_r'][0] - 16, P['wr_r'][1] - 12), 2) + mk((P['ankle_r'][0] + 6, P['ankle_r'][1] - 24), 3)
          + mk((P['sh_r'][0] + 20, P['sh_r'][1] - 4), 7))
    g, _ = draw(up, 'side', X, GK, ghost=True)
    s, P = draw(dn, 'side', X, GK)
    k2 = (base + g + s + arrow((180, 70), (180, 125)) + mk((P['el_r'][0] - 14, P['el_r'][1] - 12), 4)
          + mk((P['pelvis'][0] - 16, P['pelvis'][1] + 14), 6))
    far = dp_fix(full(dict(DP_UP, torso=90)), ('pelvis', (CX + 34, 28, 0)), ((CX + 86, 4, 13), (CX + 86, 4, -13)))
    s, P = draw(far, 'side', X, GK)
    k3 = base + s + cross(175, 62) + mk((P['pelvis'][0] + 4, P['pelvis'][1] + 22), '!9')
    deep = dp_fix(full(DP_DN), ('pelvis', (CX + 6, 13, 0)))
    s, P = draw(deep, 'side', X, GK)
    k4 = base + s + cross(175, 62) + mk((P['el_r'][0] - 14, P['el_r'][1] - 12), '!10')
    return sheet('椅上臂屈伸', [('侧面', a1), ('斜前方', a2)],
                 [('起始：手撑椅面边缘', k1), ('屈肘下放到约 90°', k2), ('错误：屁股离椅子太远', k3), ('错误：下放太深', k4)],
                 [('准备', [(1, '稳固、不带轮子的椅子（或沙发边、床沿），椅背抵墙'), (2, '背对椅子，双手撑在椅面边缘，指尖朝前'),
                          (3, '双腿前伸：膝盖弯曲更容易，伸直更难')]),
                  ('做法', [(4, '屈肘，把身体降到手肘约 90°'), (5, '手掌推椅面，推回手臂伸直')]),
                  ('要点', [(6, '背贴着椅子边上下，别离开椅子'), (7, '沉肩：肩膀远离耳朵'), (8, '练哪里：上臂后侧（三头）')]),
                  ('常见错误', [('!9', '屁股离椅子太远（肩膀压力大）→ 背贴着椅子边上下'),
                            ('!10', '下放太深 → 降到手肘约 90° 就推起'),
                            ('!11', '肩膀往前卷 → 沉肩，侧面录一组看看')]),
                  ('呼吸节奏', '吸气，屈肘下放约 2 秒 → 呼气，推起约 1 秒；难度阶梯里"下放 3 秒"那一级，吸气数满 3 秒；不憋气。')],
                 note='肩膀前侧有刺痛就别做这个动作（它是典型的肩前撞击姿势），换成跪姿窄距俯卧撑，同样练三头。'
                      '进阶：膝盖弯、脚踩近 → 双腿伸直 → 下放 3 秒。手肘疼：下得浅一点，还疼今天不做。')


# ======================= 墙面天使 =======================
WA_X = -12                                      # 墙面 x（人背靠墙，面朝 +x）：后脑勺刚好碰到墙
WA_ANK = ('ankle_r', (6, 4, 11))                # 脚跟离墙约一个脚掌
WA_W = dict(torso=90, head=0, thigh=-80, shin=-92, thigh_ab=0, shin_ab=1, foot=0, foot_out=8,
            uarm=90, uarm_ab=128, farm=90, farm_ab=10)
WA_Y = dict(WA_W, uarm_ab=50, farm_ab=34)


def wall_angel():
    fr, tot = timeline([(WA_W, WA_ANK, 2.0, 0.6, '吸气', '自然呼吸'), (WA_Y, WA_ANK, 2.0, 0.6, '呼气', '自然呼吸')])
    Js = frames_to_J(fr)
    wl = [wall3d(WA_X, h=188, half_w=75)]           # 侧面：墙只是一条竖线
    wf = [wall3d(WA_X, h=216, half_w=75)]           # 正面：墙要比举成 Y 的手高
    DEBUG['wall-angel'] = [('wallangel', Js, ['side', 'front'], [])]
    a1 = floor('side', 20, 400, GA) + props(wl, 'side', 190, GA) + animate(Js, tot, 'side', 190, GA, breath_at=(14, 38)) + play_badge(355, 26)
    inside('wallangel', Js, 'side', 190, GA, 1, (8, 412, 38, 262))
    a2 = (floor('front', 20, 400, GA, X0=210) + props(wf, 'front', 210, GA, col=PROP_LIGHT)
          + animate(Js, tot, 'front', 210, GA) + play_badge(355, 26))
    inside('wallangel', Js, 'front', 210, GA, 1, (8, 412, 38, 262))
    w, y = Js[0], body(WA_Y, WA_ANK)
    X = 80
    s, P = draw(w, 'side', X, GK)
    wx = X + WA_X
    k1 = (floor('side', 8, 202, GK) + props(wl, 'side', X, GK) + s
          + mk((P['head'][0] + 24, P['head'][1] - 4), 2) + mk((P['pelvis'][0] + 22, P['pelvis'][1] + 4), 2)
          + arrow((wx + 2, GK - 14), (P['ankle_r'][0] + 2, GK - 14), col=OK, w=2) + mk((P['toe_r'][0] + 20, GK - 22), 1))
    s, P = draw(w, 'front', 105, GK, s=0.9)
    k2 = (floor('front', 8, 202, GK, X0=105, s=0.9) + props(wf, 'front', 105, GK, 0.9, col=PROP_LIGHT) + s
          + mk((P['el_r'][0] - 4, P['el_r'][1] + 20), 3) + mk((P['el_l'][0] + 4, P['el_l'][1] + 20), 3))
    g, _ = draw(w, 'front', 105, GK, s=0.9, ghost=True)
    s, P = draw(y, 'front', 105, GK, s=0.9)
    k3 = (floor('front', 8, 202, GK, X0=105, s=0.9) + props(wf, 'front', 105, GK, 0.9, col=PROP_LIGHT) + g + s
          + arrow((P['el_r'][0] - 10, P['el_r'][1] + 30), (P['el_r'][0] - 14, P['el_r'][1] - 6), curve=-4)
          + arrow((P['el_l'][0] + 10, P['el_l'][1] + 30), (P['el_l'][0] + 14, P['el_l'][1] - 6), curve=4)
          + mk((P['wr_l'][0] + 16, P['wr_l'][1] + 4), 4))
    # 错误：臀和上背还贴着墙，只有腰往前拱——把躯干那一段画成往前弯的弧线
    s, P = draw(w, 'side', X, GK)
    trunk = '<polyline points="%s" stroke="%s" stroke-width="%.1f"/>' % (
        ' '.join('%.1f,%.1f' % P[n] for n in ('pelvis', 'chest', 'neck')), INK, 8.0)
    pe, che, ne = P['pelvis'], P['chest'], P['neck']
    ctl = ((pe[0] + che[0]) / 2 + 30, (pe[1] + che[1]) / 2 + 6)
    arch = ('<path d="M%.1f,%.1f Q%.1f,%.1f %.1f,%.1f L%.1f,%.1f" stroke="%s" stroke-width="8" fill="none"/>'
            % (pe[0], pe[1], ctl[0], ctl[1], che[0], che[1], ne[0], ne[1], INK))
    if trunk not in s:
        WARN.append('wall-angel 错误帧：没找到躯干线')
    s = s.replace(trunk, arch)
    bx = (pe[0] + 2 * ctl[0] + che[0]) / 4
    by = (pe[1] + 2 * ctl[1] + che[1]) / 4
    k4 = (floor('side', 8, 202, GK) + props(wl, 'side', X, GK) + s + cross(175, 62)
          + arrow((wx + 3, by), (bx - 6, by), w=2) + mk((bx + 22, by), '!9'))
    return sheet('墙面天使', [('侧面', a1), ('正面', a2)],
                 [('侧面：臀、上背、后脑勺贴墙', k1), ('正面：双臂弯成 W 贴墙', k2), ('沿墙滑成 Y，再滑回', k3),
                  ('错误：腰拱起来离墙', k4)],
                 [('准备', [(1, '背靠墙站，双脚离墙约一个脚掌（一小步），膝盖微弯'), (2, '臀、上背、后脑勺贴墙，腰也尽量贴住')]),
                  ('做法', [(3, '双臂弯成 W 形，手背和手肘尽量贴墙'), (4, '沿墙向上滑成 Y 形'), (5, '再慢慢滑回 W')]),
                  ('要点', [(6, '先收紧肚子，腰不要拱起来'), (7, '手背贴不到墙就停在能贴住的高度，别硬掰'),
                          (8, '练哪里：上背、肩膀周围，把紧的胸和肩前侧拉开')]),
                  ('常见错误', [('!9', '为了让手贴墙把腰拱起来 → 膝盖再弯一点、肚子往里收'),
                            ('!10', '耸肩 → 往下滑时想着把肩胛骨放进裤兜'),
                            ('!11', '手肘离墙 → 只滑到手肘还贴得住的高度')]),
                  ('呼吸节奏', '吸气，从 W 慢慢往上滑成 Y 约 2 秒 → 在 Y 停一下 → 呼气，慢慢滑回 W 约 2 秒 → 在 W 停一下，再开始下一次；不憋气。')],
                 note='降阶：手只滑到不疼、腰还不拱的高度，手背离墙一点也行；站着贴不住，可以仰卧在地上做。'
                      '举过头时肩膀夹着疼：只在 W 和肩膀高度之间滑；还疼就不做。')


# ======================= 平板肩点 =======================
ST_HAND = ('wr_r', (60, 3, 20))
ST_BASE = dict(PU_UP, uarm_ab=0, farm_ab=0, thigh_ab=9, thigh_ab_l=9, tr=0.0, tl=0.0)


def _tap_target(J, side, u, w0):
    """side 这只手从地面 w0 抬起，轻碰对侧肩膀（u = 0..1）。"""
    other = '_l' if side == '_r' else '_r'
    sh = J['sh' + other]
    top = (sh[0] - 2, sh[1] + 6, sh[2] * 0.75)
    p = lerp3(w0, top, u)
    return (p[0], p[1] + 16 * math.sin(math.pi * u), p[2])


def st_fix(q, anc):
    J = plank(q, anc)
    w0r, w0l = J['wr_r'], J['wr_l']
    tr, tl = q.get('tr', 0.0), q.get('tl', 0.0)
    if tr > 0.01:
        J = ik(J, 'arm_r', _tap_target(J, '_r', tr, w0r), (-0.2, -0.4, 1))
    if tl > 0.01:
        J = ik(J, 'arm_l', _tap_target(J, '_l', tl, w0l), (-0.2, -0.4, -1))
    return J


def shoulder_tap():
    base = ST_BASE
    tr = dict(base, tr=1.0)
    tl = dict(base, tl=1.0)
    fr, tot = timeline([(base, ST_HAND, 1.0, 0.4, '呼气'), (tr, ST_HAND, 1.0, 0.4, '吸气', '把气呼完'),
                        (base, ST_HAND, 1.0, 0.4, '呼气'), (tl, ST_HAND, 1.0, 0.4, '吸气', '把气呼完')])
    Js = frames_to_J(fr, st_fix)
    J0 = Js[0]
    DEBUG['shoulder-tap'] = [('tap', Js, ['side', 'top'], [('toe_r', J0['toe_r'], 0.5), ('toe_l', J0['toe_l'], 0.5)])]
    a1 = floor('side', 20, 400, GA) + animate(Js, tot, 'side', 195, GA, breath_at=(14, 38)) + play_badge(355, 26)
    inside('tap', Js, 'side', 195, GA, 1, (8, 412, 38, 262))
    a2 = animate(Js, tot, 'top', 195, 150) + play_badge(355, 26)
    inside('tap', Js, 'top', 195, 150, 1, (8, 412, 38, 262))
    X = cx_for([J0], 'side', 103, GK)
    s, P = draw(J0, 'side', X, GK)
    k1 = (floor('side', 8, 202, GK) + s + guide(P['sh_r'], P['wr_r']) + guide(P['head'], P['ankle_r'])
          + mk((P['wr_r'][0] + 16, P['wr_r'][1] - 14), 1) + mk((P['pelvis'][0] - 4, P['pelvis'][1] - 24), 3))
    tapJ = st_fix(full(tr), ST_HAND)
    XT = cx_for([J0], 'top', 103, 132, 0.95)
    s, P = draw(tapJ, 'top', XT, 132, s=0.95)
    k2 = (s + guide(P['ankle_r'], P['ankle_l']) + mk((P['ankle_l'][0] - 2, P['ankle_l'][1] - 18), 2)
          + mk((P['el_r'][0] + 4, P['el_r'][1] + 24), 4))
    sway = dict(J0)
    for k, wgt in (('pelvis', 1.0), ('hip_r', 1.0), ('hip_l', 1.0), ('knee_r', 0.75), ('knee_l', 0.75),
                   ('ankle_r', 0.35), ('ankle_l', 0.35), ('toe_r', 0.3), ('toe_l', 0.3)):
        v = sway[k]
        sway[k] = (v[0], v[1], v[2] + 14 * wgt)
    sway = ik(sway, 'arm_r', _tap_target(sway, '_r', 1.0, J0['wr_r']), (-0.2, -0.4, 1))
    s, P = draw(sway, 'top', XT, 132, s=0.95)
    k3 = (s + cross(175, 62) + arrow((P['pelvis'][0] - 4, P['pelvis'][1] - 24), (P['pelvis'][0] - 4, P['pelvis'][1] + 8), curve=8)
          + mk((P['pelvis'][0] - 26, P['pelvis'][1] + 16), '!9'))
    pike = pu_fix(full(dict(ST_BASE, head=-14)), ST_HAND, torso=-8)
    s, P = draw(pike, 'side', X, GK)
    k4 = floor('side', 8, 202, GK) + s + cross(175, 62) + mk((P['pelvis'][0] + 4, P['pelvis'][1] - 24), '!10')
    return sheet('平板肩点', [('侧面', a1), ('俯视（从上往下看）', a2)],
                 [('侧面：高位平板', k1), ('俯视：手碰对侧肩膀', k2), ('错误：髋部左右晃', k3), ('错误：撅屁股', k4)],
                 [('准备', [(1, '高位平板：手撑地，手在肩膀正下方'), (2, '双脚分开比肩宽，分得越宽越稳'),
                          (3, '头到脚跟一条直线，屁股和肩一样高')]),
                  ('做法', [(4, '一只手抬起，轻碰对侧肩膀'), (5, '碰到停一下，放回地面'), (6, '换另一只手，左右交替')]),
                  ('要点', [(7, '髋部不能左右晃——想象腰上放了一杯水'), (8, '练哪里：腹部（防止身体转动）和肩膀的稳定')]),
                  ('常见错误', [('!9', '髋左右晃 → 两脚再分宽一点、动作放慢'),
                            ('!10', '撅屁股 → 屁股放低到和肩一样高'),
                            ('!11', '手拍得太快 → 碰到肩膀停一下再放回')]),
                  ('呼吸节奏', '呼气，一只手抬起碰对侧肩约 1 秒 → 碰到停一下，把气呼完 → 吸气，放回约 1 秒 → 换另一只手；慢一点没关系，髋不晃比速度要紧；不憋气。')],
                 note='太难：先做跪姿版（膝盖着地）；稳了可以双脚并拢。手腕疼：手撑在桌沿或椅面上斜着做，或握拳撑，'
                      '或换成普通平板支撑。自查：请家人在你腰上放半瓶水的塑料瓶，做完一组没掉就说明髋够稳。')


# ======================= 哑铃肩推（坐姿） =======================
SP_CH = 30                                      # 椅子座面前沿 x
SP_PEL = ('pelvis', (-4, 52, 0))
SP_BASE = dict(torso=90, head=0, thigh=-4, thigh_ab=6, shin=-94, shin_ab=2, foot=0, foot_out=10, pr=0.0)
SP_TOP = dict(SP_BASE, pr=1.0)
DB_COL = '#374151'


def _press_target(J, side, u, flare=False):
    sg = 1 if side == '_r' else -1
    sh = J['sh' + side]
    # 起始：手肘略低于肩、上臂略向前（约 30°），小臂竖直，哑铃在耳侧
    a = (sh[0] + (0 if flare else 16), sh[1] + 18, sh[2] + sg * (27 if flare else 21))
    b = (sh[0] + 4, sh[1] + 57, sh[2] + sg * 5)
    return lerp3(a, b, u)


def sp_fix(q, anc, flare=False):
    J = body(q, anc)
    u = q.get('pr', 0.0)
    fw = 0.0 if flare else 0.5
    J = ik(J, 'arm_r', _press_target(J, '_r', u, flare), (fw, -0.35, 0.8))
    return ik(J, 'arm_l', _press_target(J, '_l', u, flare), (fw, -0.35, -0.8))


def dbs_lat(J):
    out = []
    for w in ('wr_r', 'wr_l'):
        p = J[w]
        for a, b in dumbbell3d((p[0], p[1] + 2, p[2]), axis=(0, 0, 1), half=8):
            out.append((a, b, DB_COL, 4))
    return out


def db_shoulder_press():
    fr, tot = timeline([(SP_BASE, SP_PEL, 1.0, 0.4, '呼气'), (SP_TOP, SP_PEL, 3.0, 0.3, '吸气')])
    Js = frames_to_J(fr, sp_fix)
    ch = [chair3d(SP_CH, seat_h=46, depth=40, half_w=24, facing=1)]
    wl = [wall3d(SP_CH - 43, h=170, half_w=50)]
    DEBUG['db-shoulder-press'] = [('press', Js, ['side', 'front'], [])]
    X1 = cx_for(Js, 'side', 205, GA, 1, flat(ch + wl))
    a1 = (floor('side', 20, 400, GA) + props(wl + ch, 'side', X1, GA) + animate(Js, tot, 'side', X1, GA, breath_at=(14, 38))
          + animate_prop(Js, tot, 'side', X1, GA, dbs_lat) + play_badge(355, 26))
    inside('press', Js, 'side', X1, GA, 1, (8, 412, 38, 262), flat(ch + wl))
    Jq, cq, dq = recenter(Js, ch)
    X2, G2 = place(Jq, 'front', 210, GA, 1, flat(cq), 258)
    a2 = (floor('front', 20, 400, G2, X0=X2) + props(cq, 'front', X2, G2, col=PROP_LIGHT) + animate(Jq, tot, 'front', X2, G2)
          + animate_prop(Jq, tot, 'front', X2, G2, dbs_lat) + play_badge(355, 26))
    inside('press', Jq, 'front', X2, G2, 1, (8, 412, 38, 262), flat(cq))
    st, top = Js[0], sp_fix(full(SP_TOP), SP_PEL)
    X = 125

    def dbs_static(J, view, X0, GY, s=1.0, ghost=False):
        o = []
        for a, b, col, w in dbs_lat(J):
            P = project({'a': a, 'b': b}, view, X0, GY, s)
            o.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="%s" stroke-linecap="round"%s/>'
                     % (P['a'][0], P['a'][1], P['b'][0], P['b'][1], col, w, ' opacity="0.28"' if ghost else ''))
        return ''.join(o)
    base = floor('side', 8, 272, GK) + props(wl + ch, 'side', X, GK)
    s, P = draw(st, 'side', X, GK)
    k1 = (base + s + dbs_static(st, 'side', X, GK) + mk((P['pelvis'][0] - 22, P['pelvis'][1] - 30), 1)
          + mk((P['toe_r'][0] + 6, GK - 22), 2) + mk((P['el_r'][0] + 18, P['el_r'][1] + 6), 3))
    (sq, tq), _, _ = recenter([st, top], (), dq)
    X3, G3 = place([sq, tq], 'front', 140, GK, 0.9, flat(cq), 236)
    g, _ = draw(sq, 'front', X3, G3, s=0.9, ghost=True)
    s, P = draw(tq, 'front', X3, G3, s=0.9)
    k2 = (floor('front', 8, 272, G3, X0=X3, s=0.9) + props(cq, 'front', X3, G3, 0.9, col=PROP_LIGHT) + g
          + dbs_static(sq, 'front', X3, G3, 0.9, ghost=True) + s + dbs_static(tq, 'front', X3, G3, 0.9)
          + arrow((P['wr_r'][0] - 24, P['wr_r'][1] + 60), (P['wr_r'][0] - 24, P['wr_r'][1] + 14))
          + mk((P['wr_l'][0] + 22, P['wr_l'][1] + 4), 4) + mk((P['sh_l'][0] + 22, P['sh_l'][1] + 2), 7))
    arch = sp_fix(full(dict(SP_TOP, torso=104, head=-8)), ('pelvis', (6, 52, 0)))
    s, P = draw(arch, 'side', X, GK)
    k3 = (base + s + dbs_static(arch, 'side', X, GK) + cross(245, 62)
          + mk((P['pelvis'][0] - 20, P['pelvis'][1] - 22), '!9'))
    return sheet('哑铃肩推（坐姿）', [('侧面', a1), ('正面', a2)],
                 [('起始：哑铃在耳侧，手肘略向前', k1), ('推到手臂接近伸直', k2), ('错误：腰往后仰', k3)],
                 [('准备', [(1, '新手坐在靠墙放稳的椅子上，背靠椅背'), (2, '双脚踩实地面'),
                          (3, '哑铃举到耳侧，手肘略向前')]),
                  ('做法', [(4, '向上推，手臂接近伸直就停（不用锁死）'), (5, '用 3 秒慢慢降回耳侧')]),
                  ('要点', [(6, '背挺直，肚子收紧、屁股夹紧，防止塌腰'), (7, '推的时候肩膀离耳朵远一点，别耸肩'),
                          (8, '练哪里：肩膀（前、中部）和上臂后侧')]),
                  ('常见错误', [('!9', '腰往后仰 → 肚子收紧、屁股夹紧'), ('!10', '耸肩 → 推时肩膀往下沉，离耳朵远一点'),
                            ('!11', '手肘完全张到身体两侧 → 手肘略向前')]),
                  ('呼吸节奏', '呼气，推起约 1 秒 → 吸气，用 3 秒慢慢降回耳侧；不憋气。')],
                 note='站着做：双脚与髋同宽、膝盖微松。降阶：两只手轮流推。疼了：肩前侧或推到头顶时疼，只推到额头高度；'
                      '还疼换侧平举，抬到略低于肩。自查：正前方录一组，看有没有耸肩、两边推得一样不一样高。')


# ======================= 侧平举 =======================
LR_ANK = ('ankle_r', (0, 4, 11))
LR_DN = dict(torso=85, head=5, thigh_ab=0, shin_ab=1, foot_out=8, uarm=-80, uarm_ab=12, farm=-76, farm_ab=8)
LR_UP = dict(LR_DN, uarm=-30, uarm_ab=88, farm=-30, farm_ab=79)
LR_HIGH = dict(LR_DN, uarm=-30, uarm_ab=118, farm=-30, farm_ab=112)


def dbs_fwd(J):
    out = []
    for w in ('wr_r', 'wr_l'):
        p = J[w]
        for a, b in dumbbell3d(p, axis=(1, 0, 0), half=8):
            out.append((a, b, DB_COL, 4))
    return out


def _dbs_draw(J, view, X0, GY, s=1.0, ghost=False):
    o = []
    for a, b, col, w in dbs_fwd(J):
        P = project({'a': a, 'b': b}, view, X0, GY, s)
        o.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="%s" stroke-linecap="round"%s/>'
                 % (P['a'][0], P['a'][1], P['b'][0], P['b'][1], col, w, ' opacity="0.28"' if ghost else ''))
    return ''.join(o)


def lateral_raise():
    fr, tot = timeline([(LR_DN, LR_ANK, 1.0, 0.5, '呼气'), (LR_UP, LR_ANK, 2.0, 0.3, '吸气')])
    Js = frames_to_J(fr)
    DEBUG['lateral-raise'] = [('lateral', Js, ['side', 'front'], [])]
    a1 = (floor('side', 20, 400, GA) + animate(Js, tot, 'side', 200, GA, breath_at=(14, 38)) + animate_prop(Js, tot, 'side', 200, GA, dbs_fwd)
          + play_badge(355, 26))
    inside('lateral', Js, 'side', 200, GA, 1, (8, 412, 38, 262))
    a2 = (floor('front', 20, 400, GA, X0=210) + animate(Js, tot, 'front', 210, GA)
          + animate_prop(Js, tot, 'front', 210, GA, dbs_fwd) + play_badge(355, 26))
    inside('lateral', Js, 'front', 210, GA, 1, (8, 412, 38, 262))
    dn, up, hi = Js[0], body(LR_UP, LR_ANK), body(LR_HIGH, LR_ANK)
    sc = 0.9
    fl = floor('front', 8, 202, GK, X0=105, s=sc)
    s, P = draw(dn, 'front', 105, GK, s=sc)
    k1 = (fl + s + _dbs_draw(dn, 'front', 105, GK, sc) + mk((P['ankle_l'][0] + 22, P['ankle_l'][1] - 20), 1)
          + mk((P['wr_r'][0] - 20, P['wr_r'][1] + 4), 2))
    g, _ = draw(dn, 'front', 105, GK, s=sc, ghost=True)
    s, P = draw(up, 'front', 105, GK, s=sc)
    k2 = (fl + g + _dbs_draw(dn, 'front', 105, GK, sc, ghost=True) + s + _dbs_draw(up, 'front', 105, GK, sc)
          + guide((P['wr_r'][0] - 6, P['sh_r'][1]), (P['wr_l'][0] + 6, P['sh_l'][1]))
          + arrow((P['wr_r'][0] + 8, P['wr_r'][1] + 60), (P['wr_r'][0] - 2, P['wr_r'][1] + 16), curve=-8)
          + arrow((P['wr_l'][0] - 8, P['wr_l'][1] + 60), (P['wr_l'][0] + 2, P['wr_l'][1] + 16), curve=8)
          + mk((P['el_r'][0], P['el_r'][1] - 18), 5) + mk((P['wr_l'][0] - 4, P['wr_l'][1] - 22), 6))
    s, P = draw(hi, 'front', 105, GK, s=sc)
    k3 = (fl + s + _dbs_draw(hi, 'front', 105, GK, sc) + cross(184, 62)
          + guide((P['sh_r'][0] - 40, P['sh_r'][1]), (P['sh_l'][0] + 40, P['sh_l'][1]), col=ACC)
          + mk((P['wr_l'][0] + 2, P['wr_l'][1] - 20), '!10'))
    sw = body(dict(LR_DN, torso=102, head=-6, uarm=-60, uarm_ab=60, farm=-58, farm_ab=54), LR_ANK)
    s, P = draw(sw, 'side', 100, GK)
    k4 = (floor('side', 8, 202, GK) + s + _dbs_draw(sw, 'side', 100, GK) + cross(175, 62)
          + arrow((P['head'][0] + 8, P['head'][1] + 30), (P['head'][0] - 22, P['head'][1] + 34), curve=-6)
          + mk((P['pelvis'][0] - 26, P['pelvis'][1] - 6), '!12'))
    return sheet('侧平举', [('侧面', a1), ('正面', a2)],
                 [('正面：起始', k1), ('抬到手臂与地面平行', k2), ('错误：抬过肩膀', k3), ('错误：身体后仰、靠甩', k4)],
                 [('准备', [(1, '站直，双脚与髋同宽'), (2, '哑铃垂在大腿两侧稍前，掌心朝向身体'),
                          (3, '用轻哑铃——这个动作本来就该轻')]),
                  ('做法', [(4, '上身微微前倾，手肘保持微屈'), (5, '想象用手肘带着往两侧抬'),
                          (6, '抬到手臂与地面平行就停'), (7, '慢慢放下，全程控制')]),
                  ('要点', [(8, '练哪里：肩膀外侧（三角肌中部）'), (9, '自查：正前方录一组，抬到肩高时肩膀没往耳朵耸')]),
                  ('常见错误', [('!10', '抬过肩膀高度 → 手臂与地面平行就停'), ('!11', '耸肩 → 肩膀往下沉，离耳朵远一点'),
                            ('!12', '用得太重、靠甩 → 换轻的，别借身体的劲')]),
                  ('呼吸节奏', '呼气，抬起约 1 秒 → 吸气，慢慢放下约 2 秒；进阶时顶点停 1 秒，把气慢慢呼完再放（下放几秒以正文为准）；不憋气。')],
                 note='太难：换更轻的（两瓶装满水的矿泉水瓶，或空手），或一只手扶着立柱单臂做。进阶：顶点停 1 秒（要不要再放慢下放以正文为准）。'
                      '肩膀疼：只抬到比肩稍低，手臂稍往身体前面一点、拇指略朝上；还疼今天不做。')



# =====================================================================
# 补图（动作库扩充）：换了支撑的难度级，分级小图（figures/levels.py，样式照俯卧撑难度阶梯）
# 文字来自 content/adult/moves.{bw,home}.md 对应动作的"难度阶梯"。
# =====================================================================
from levels import level_cell, levels_sheet   # noqa: E402


# ---------- 椅上臂屈伸第 2、3 级：双腿伸直（脚跟着地，腿一直伸直） ----------
DS_ANK = ((CX + 6 + 77.3, 4, 13), (CX + 6 + 77.3, 4, -13))       # 骨盆在上面时腿正好伸直
DS_UP_PEL = ('pelvis', (CX + 6, 46, 0))
DS_DN_PEL = ('pelvis', (CX + 6 - 7.1, 29, 0))                    # 往下时背贴着椅子边，骨盆稍往后，腿照样伸直


def ds_fix(q, anc):
    J = dp_fix(q, anc, DS_ANK)
    for sd in ('_r', '_l'):                    # 脚跟着地、脚尖朝上
        a = J['ankle' + sd]
        J['toe' + sd] = (a[0] + 12, a[1] + 8, a[2])
    return J


def chair_dip_straight():
    fr, tot = timeline([(DP_UP, DS_UP_PEL, 2.0, 0.5, '吸气', '自然呼吸'), (DP_DN, DS_DN_PEL, 1.0, 0.3, '呼气')])
    Js = frames_to_J(fr, ds_fix)
    ch = [chair3d(CX, seat_h=46, depth=40, half_w=24, facing=1), wall3d(CX - 43, h=150, half_w=50)]
    cell = level_cell('chair-dip-straight', Js, tot, 'q34', ch, light2=True)
    return levels_sheet('椅上臂屈伸：其他难度级', [
        ('双腿伸直', cell, [(1, '双腿往前伸直，脚跟着地'), (2, '和椅上臂屈伸一样：沉肩，背贴着椅子边上下'),
                       (3, '呼吸节奏照正文；"下放 3 秒"那一级吸气数满 3 秒')])], '椅上臂屈伸')


# ---------- 派克俯卧撑第 4 级：脚抬高派克（双脚搭在椅子上） ----------
PF_HANDS = ((60, 3, 24), (60, 3, -24))
PF_FEET = ((-18, 50, 10), (-18, 50, -10))   # 脚背搭在椅面上
PF_UP = dict(torso=-72, head=-12, thigh_ab=0, shin_ab=0, foot=-20, foot_out=0, uarm=-90, farm=-90)
PF_DN = dict(PF_UP, torso=-80, head=-8)
# 腿一直伸直：骨盆到脚的距离保持一条腿长（88），往下时骨盆沿弧线往手的方向走，头落在双手连线稍前方
PF_UP_PEL = ('pelvis', (-18 + math.sqrt(88 ** 2 - 70 ** 2), 120, 0))
PF_DN_PEL = ('pelvis', (-18 + math.sqrt(88 ** 2 - 53 ** 2), 103, 0))


def pf_fix(q, anc):
    J = body(q, anc)
    J = arms_to(J, PF_HANDS[0], PF_HANDS[1])
    J = ik(J, 'leg_r', PF_FEET[0], (0.2, 1, 0))
    J = ik(J, 'leg_l', PF_FEET[1], (0.2, 1, 0))
    for sd in ('_r', '_l'):
        a = J['ankle' + sd]
        J['toe' + sd] = (a[0] - 14, a[1] - 2, a[2])
    return J


def pike_pushup_levels():
    fr, tot = timeline([(PF_UP, PF_UP_PEL, 2.0, 0.5, '吸气', '自然呼吸'), (PF_DN, PF_DN_PEL, 1.0, 0.3, '呼气')])
    Js = frames_to_J(fr, pf_fix)
    head = min(J['head'][1] for J in Js) - SEG['head']
    if not 2 < head < 16:
        raise SystemExit('脚抬高派克：头最低离地 %.1f，要接近地面（枕头）' % head)
    ch = [chair3d(-4, seat_h=46, depth=40, half_w=24, facing=1), pillow3d(min(J['head'][0] for J in Js) + 2)]
    cell = level_cell('pike-pushup-feet-up', Js, tot, 'top', ch, title2='俯视')
    return levels_sheet('派克俯卧撑：其他难度级', [
        ('脚抬高派克', cell, [(1, '双脚搭在椅子上，屁股抬高，身体更接近倒立'), (2, '和派克俯卧撑一样：头顶落向双手连线稍前方；第一次做时在头下面垫个枕头'),
                        (3, '吸气，屈肘让头慢慢往下落约 2 秒 → 呼气，推回倒 V 约 1 秒')])], '派克俯卧撑')


FIGS = {
    'pushup': ('俯卧撑', pushup),
    'pushup-ladder': ('俯卧撑难度阶梯', pushup_ladder),
    'pike-pushup': ('派克俯卧撑', pike_pushup),
    'chair-dip': ('椅上臂屈伸', chair_dip),
    'wall-angel': ('墙面天使', wall_angel),
    'shoulder-tap': ('平板肩点', shoulder_tap),
    'db-shoulder-press': ('哑铃肩推', db_shoulder_press),
    'lateral-raise': ('侧平举', lateral_raise),
    'chair-dip-straight': ('椅上臂屈伸：其他难度级', chair_dip_straight),
    'pike-pushup-levels': ('派克俯卧撑：其他难度级', pike_pushup_levels),
}
