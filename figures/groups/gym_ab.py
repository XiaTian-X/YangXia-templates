"""gym_ab 组（v1.8 时叫 gym）：健身房版 content/adult/moves.gym.md 的 A1–A5、B1–B3、B5 动作示意图。
3D 火柴人 + 器械简图（两个视角都画），上排两格动图，下排关键帧，文字全部来自原文。
本地函数（库里没有的）：pad3d 斜放的垫子、db_segs 按视角画哑铃、draw_c 弯背的躯干、still 静态画动道具。"""
import os
import sys
import math

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from figures3d import *   # noqa: F401,F403
from figures3d import _add, _sub, _norm, _len, _dot, _order, _color, _near, _w, _pts, CHAINS, SHADED, SEG  # noqa: F401
from figures3d import _shadows, _shadow_ry, SHADOW, face_visible  # noqa: F401
from figures import arrow, cross, OK, ACC, INK, FAR, PROP, label   # noqa: F401

GA, GK = 250, 232            # 动图面板地面 y / 关键帧面板地面 y
DBC = '#4b5563'              # 哑铃、杠
PADC = '#9ca3af'             # 滚垫
REG = {}                     # 自检用：图号 → 动画数据


# ================================================================ 本地小工具
def P2(p, view, X0, GY, s=1.0):
    """投影一个 3D 点。"""
    return project({'a': p}, view, X0, GY, s)['a']


def pad3d(p0, p1, hw, nrm, th=6):
    """斜放的垫子：表面从 p0 到 p1（沿 z 宽 ±hw），nrm 是表面朝外的方向，厚 th（往 -nrm 方向）。"""
    n = _norm(nrm)
    top = [(p0[0], p0[1], -hw), (p1[0], p1[1], -hw), (p1[0], p1[1], hw), (p0[0], p0[1], hw)]
    bot = [_add(c, n, -th) for c in top]
    e = []
    for i in range(4):
        e.append((top[i], top[(i + 1) % 4]))
        e.append((bot[i], bot[(i + 1) % 4]))
        e.append((top[i], bot[i]))
    return e


def tdir(J):
    return _norm(_sub(J['chest'], J['pelvis']))


def fdir(J):
    """胸口朝向（躯干矢状面内的前方）。"""
    t = tdir(J)
    return (t[1], -t[0], 0.0)


def along(J, d, front=0.0, z=0.0):
    """躯干坐标里的点：从骨盆沿躯干 d，向胸前 front，z 直接给。"""
    t, f = tdir(J), fdir(J)
    p = _add(_add(J['pelvis'], t, d), f, front)
    return (p[0], p[1], z)


def db_segs(p, axis, view, half=9, r=7):
    """手里的哑铃（按视角画）：握把沿视线方向时画成一个圆盘，否则画握把 + 两端铃片。"""
    a = _norm(axis)
    if (view in ('side', 'lside') and abs(a[2]) > 0.9) or (view == 'top' and abs(a[1]) > 0.9):
        return [(p, _add(p, (0.01, 0, 0.01)), DBC, 17)]
    e1, e2 = _add(p, a, -half), _add(p, a, half)
    up = (0, 1, 0) if abs(a[1]) < 0.9 else (1, 0, 0)
    u = _norm(_sub(up, tuple(a[i] * _dot(up, a) for i in range(3))))
    s = [(e1, e2, DBC, 4)]
    for e in (e1, e2):
        s.append((_add(e, u, -r), _add(e, u, r), DBC, 7))
    return s


def still(segs, view, X0, GY, s=1.0, ghost=False):
    """静态画一组 (a, b, 颜色, 线宽)（动道具在关键帧里用）。"""
    o = ['<g stroke-linecap="round"%s>' % (' opacity="0.28"' if ghost else '')]
    for a, b, col, w in segs:
        P = project({'a': a, 'b': b}, view, X0, GY, s)
        o.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="%s"/>'
                 % (P['a'][0], P['a'][1], P['b'][0], P['b'][1], col, w))
    o.append('</g>')
    return ''.join(o)


def draw_c(J, view, X0, GY, s=1.0, ghost=False, bulge=0.0):
    """同 draw()，但躯干画成弧线：bulge>0 向背后拱（弓背），<0 向前凹（腰往前挺）。只用于侧面。"""
    if not bulge:
        return draw(J, view, X0, GY, s, ghost)
    P = project(J, view, X0, GY, s)
    near = _near(view, J)
    t = tdir(J)
    back = (-t[1], t[0], 0.0)
    m = tuple((J['chest'][i] + J['pelvis'][i]) / 2 for i in range(3))
    Q = project({'a': m, 'b': _add(m, back, 10)}, view, X0, GY, s)
    dx, dy = Q['b'][0] - Q['a'][0], Q['b'][1] - Q['a'][1]
    dl = math.hypot(dx, dy) or 1
    cx, cy = Q['a'][0] + dx / dl * bulge * 2, Q['a'][1] + dy / dl * bulge * 2
    op = ' opacity="0.28"' if ghost else ''
    o = ['<g%s fill="none" stroke-linecap="round" stroke-linejoin="round">' % op]
    if not ghost:
        for sx, sy, rx in _shadows(J, view, X0, GY, s):
            if rx:
                o.append('<ellipse cx="%.1f" cy="%.1f" rx="%.1f" ry="%.1f" fill="%s" stroke="none"/>' % (sx, sy, rx, _shadow_ry(view, s), SHADOW))
    for c in _order(view, near):
        if c == 'trunk':
            pv, ch, nk = P['pelvis'], P['chest'], P['neck']
            o.append('<path d="M%.1f,%.1f Q%.1f,%.1f %.1f,%.1f L%.1f,%.1f" stroke="%s" stroke-width="%.1f"/>'
                     % (pv[0], pv[1], cx, cy, ch[0], ch[1], nk[0], nk[1], INK, _w(c, s)))
        else:
            o.append('<polyline points="%s" stroke="%s" stroke-width="%.1f"/>' % (_pts(P, CHAINS[c]), _color(c, view, near), _w(c, s)))
    for w in ('wr_l', 'wr_r'):
        col = FAR if (view in SHADED and not w.endswith(near)) else INK
        o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="%s" stroke="none"/>' % (P[w][0], P[w][1], 4.5 * min(s, 1), col))
    h, f = P['head'], P['face']
    o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="#fff" stroke="%s" stroke-width="5"/>' % (h[0], h[1], SEG['head'] * s, INK))
    if face_visible(J, view):
        o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="%s" stroke="none"/>' % (f[0], f[1], 2.6 * min(s, 1), INK))
    o.append('</g>')
    return '\n'.join(o), P


def pivot_mark(c, r=8):
    """器械转轴（绿色虚线圈）。"""
    return ('<circle cx="%.1f" cy="%.1f" r="%s" fill="none" stroke="%s" stroke-width="2.5" stroke-dasharray="3 2"/>'
            '<circle cx="%.1f" cy="%.1f" r="2.2" fill="%s"/>' % (c[0], c[1], r, OK, c[0], c[1], OK))


def legs_to(J, ank_r, ank_l, pole=(1, 0.6, 0)):
    """坐着时双脚踩到给定点（膝盖朝 pole 方向）。"""
    J = ik(J, 'leg_r', ank_r, (pole[0], pole[1], 0.15))
    return ik(J, 'leg_l', ank_l, (pole[0], pole[1], -0.15))


def arms_to(J, hr, hl, pole):
    """双手放到 hr / hl（pole 给右侧；左侧 z 取反）。"""
    J = ik(J, 'arm_r', hr, pole)
    return ik(J, 'arm_l', hl, (pole[0], pole[1], -pole[2]))


def register(fid, Js, tot, views, scenes, contacts=None):
    REG[fid] = dict(Js=Js, tot=tot, views=views, scenes=scenes, contacts=contacts)


def anim_panel(Js, tot, view, X0, back='', front='', moving=None, moving_front=None, s=1.0, gy=GA, near=40,
               breath_at=None):
    """一格动图：back（人后面的静态道具）+ moving（跟人动的道具，make(J)）+ 人 + moving_front + front。"""
    return (floor(view, 20, 400, gy, X0=X0, near=near, s=s) + back
            + (animate_prop(Js, tot, view, X0, gy, moving, s) if moving else '')
            + animate(Js, tot, view, X0, gy, s, breath_at=breath_at)
            + (animate_prop(Js, tot, view, X0, gy, moving_front, s) if moving_front else '')
            + front + play_badge(355, 26))


# ================================================================ A1 深蹲（史密斯机）
SM_Z = 19                                  # 踝离中线：双脚比肩略宽
SM_ANK = ('ankle_r', (0, 4, SM_Z))
SM_BX = 4.0                                # 杠的 x（史密斯机的杠只能上下走）
SM_GRIP = 40                               # 双手比肩稍宽
SM_UP = plant(dict(torso=84, head=-4, thigh=-90, thigh_ab=6, shin=-90, foot_out=15), 'shin_ab', SM_Z)
SM_DN = plant(dict(torso=58, head=-12, thigh=-10, thigh_ab=16, shin=-114, foot_out=15), 'shin_ab', SM_Z)
RAIL_Z, RAIL_H = 64, 196


def sm_bar(J):
    """杠在斜方肌上：胸点往背后 7、往上 2。"""
    t, f = tdir(J), fdir(J)
    c = J['chest']
    return (c[0] - f[0] * 7 + t[0] * 2, c[1] - f[1] * 7 + t[1] * 2, 0.0)


def sm_hands(J, b=None):
    b = b or sm_bar(J)
    return arms_to(J, (b[0] + 1, b[1] + 1, SM_GRIP), (b[0] + 1, b[1] + 1, -SM_GRIP), (-0.5, -1, 0.5))


def sm_fix(q, anc):
    q = fit(q, anc, 'torso', lambda J: sm_bar(J)[0], SM_BX, 20, 100, it=16)
    return sm_hands(body(q, anc))


def sm_bar_make(view):
    def make(J):
        b = sm_bar(J)
        if view in ('side', 'lside'):
            return [(b, _add(b, (0.01, 0, 0)), DBC, 13)]
        return [((b[0], b[1], -76), (b[0], b[1], 76), DBC, 6), ((b[0], b[1] - 12, -70), (b[0], b[1] + 12, -70), DBC, 6),
                ((b[0], b[1] - 12, 70), (b[0], b[1] + 12, 70), DBC, 6)]
    return make


def sm_rig(stop_y):
    """两根立柱 + 顶梁 + 底座；安全挡单独返回（深色粗线）。"""
    s = []
    for z in (-RAIL_Z, RAIL_Z):
        s += [((SM_BX, 0, z), (SM_BX, RAIL_H, z)), ((SM_BX - 26, 0, z), (SM_BX + 26, 0, z))]
    s.append(((SM_BX, RAIL_H, -RAIL_Z), (SM_BX, RAIL_H, RAIL_Z)))
    stops = [((SM_BX - 10, stop_y, z), (SM_BX + 10, stop_y, z)) for z in (-RAIL_Z, RAIL_Z)]
    return s, stops


def smith_squat():
    fr, tot = timeline([(SM_UP, SM_ANK, 2.0, 0.6, '吸气', '自然呼吸'), (SM_DN, SM_ANK, 1.0, 0.4, '呼气')])
    Js = frames_to_J(fr, sm_fix)
    up, dn = sm_fix(full(SM_UP), SM_ANK), sm_fix(full(SM_DN), SM_ANK)
    stop_y = sm_bar(dn)[1] - 9
    rails, stops = sm_rig(stop_y)

    def rig(view, X0, GY, s=1.0):
        col = PROP_LIGHT if view in ('side', 'lside') else PROP
        return prop3d(rails, view, X0, GY, s, col=col, w=4) + prop3d(stops, view, X0, GY, s, col=DBC, w=6)
    XS, XF = 200, 210
    a1 = anim_panel(Js, tot, 'side', XS, back=rig('side', XS, GA), moving_front=sm_bar_make('side'), breath_at=(14, 38))
    a2 = anim_panel(Js, tot, 'front', XF, back=rig('front', XF, GA), moving=sm_bar_make('front'))
    X = 100
    s, P = draw(up, 'side', X, GK)
    b = P2(sm_bar(up), 'side', X, GK)
    k1 = (floor('side', 8, 202, GK) + rig('side', X, GK) + s + still(sm_bar_make('side')(up), 'side', X, GK)
          + guide((b[0], b[1] + 8), (b[0], GK - 2)) + mk((b[0] - 22, b[1] - 6), 2)
          + mk((P['toe_r'][0] + 18, GK - 14), 3) + mk((b[0] + 26, P2((0, stop_y, 0), 'side', X, GK)[1]), 1))
    g, _ = draw(up, 'side', X, GK, ghost=True)
    s, P = draw(dn, 'side', X, GK)
    k2 = (floor('side', 8, 202, GK) + rig('side', X, GK) + g + s + still(sm_bar_make('side')(dn), 'side', X, GK)
          + arrow((185, 80), (185, 150)) + mk((P['pelvis'][0] - 18, P['pelvis'][1] + 6), 5)
          + mk((P['knee_r'][0] + 6, P['knee_r'][1] - 22), 7) + mk((P['ankle_r'][0] + 30, GK - 14), 10))
    bad = sm_fix(full(plant(dict(SM_DN, thigh_ab=-9), 'shin_ab', SM_Z, lo=-10, hi=70)), SM_ANK)
    s, P = draw(bad, 'front', 105, GK)
    k3 = (floor('front', 8, 202, GK, X0=105) + rig('front', 105, GK) + still(sm_bar_make('front')(bad), 'front', 105, GK) + s
          + cross(175, 62) + mk((P['knee_l'][0] + 22, P['knee_l'][1] - 6), '!12'))
    hp = plant(dict(SM_DN, thigh=-36, shin=-104, torso=30, head=-24), 'shin_ab', SM_Z)
    J = body(hp, SM_ANK)
    bb = sm_bar(J)
    J = sm_hands(J, bb)
    s, P = draw(J, 'side', X - 10, GK)
    k4 = (floor('side', 8, 202, GK) + s + still(sm_bar_make('side')(J), 'side', X - 10, GK) + cross(175, 62)
          + arrow((P['pelvis'][0] - 14, P['pelvis'][1] + 30), (P['pelvis'][0] - 14, P['pelvis'][1] + 2), w=2.5)
          + mk((P['pelvis'][0] - 30, P['pelvis'][1] - 12), '!13'))
    register('gym-smith-squat', Js, tot, ['side', 'front'],
             {v: (lambda J, v, X0, GY, s: rig(v, X0, GY, s) + still(sm_bar_make(v)(J), v, X0, GY, s)) for v in ('side', 'front')},
             contacts=lambda J: [('wr_r', J['wr_r'], (sm_bar(J)[0] + 1, sm_bar(J)[1] + 1, SM_GRIP)),
                                 ('wr_l', J['wr_l'], (sm_bar(J)[0] + 1, sm_bar(J)[1] + 1, -SM_GRIP))])
    return sheet('深蹲（史密斯机）', [('侧面', a1), ('正面', a2)],
                 [('站直：杠在斜方肌上', k1), ('蹲到大腿接近水平', k2), ('错误：膝盖往里扣', k3), ('错误：先抬屁股、上身趴下', k4)],
                 [('准备', [(1, '安全挡调到比蹲到最低时的横杠略低一点'), (2, '杠放在斜方肌上（不是脖子），双手比肩稍宽握杠'),
                          (3, '双脚比肩略宽、脚尖外展约 15°，脚掌在杠正下方稍偏前'),
                          (4, '挂钩调到比站直时肩膀略低；手腕往后一转摘杆')]),
                  ('做法', [(5, '收紧核心，屁股向后下坐'), (6, '膝盖顺着脚尖方向推出去'),
                          (7, '蹲到大腿接近与地面平行'), (8, '脚跟发力站起，顶端不要锁死膝盖'),
                          (9, '做完站直，手腕往前一转挂杆，确认挂住再出来')]),
                  ('要点', [(10, '侧面看脚跟不离地；正面看膝盖一直对着脚尖'), (11, '练到：大腿前侧、臀')]),
                  ('常见错误', [('!12', '膝盖往里扣 → 想着"膝盖往外顶"'),
                            ('!13', '起身先抬屁股、上身趴下 → 说明重量大了，减片'),
                            ('!14', '蹲得太浅、只弯一点 → 蹲到能控制的深度，每周往下多蹲一点')]),
                  ('呼吸节奏', '吸气，下蹲约 2 秒 → 呼气，站起约 1 秒（过了最吃力的那一段把气呼完）→ 站直后换一口气，再蹲下一次。每一下都换气，不要整组憋着。')],
                 note='蹲不起来了：别硬顶，直接往下蹲，让杠落在安全挡上，再从杠下钻出来。做不了先做高脚杯深蹲（D1）。'
                      '膝盖疼：蹲浅一点；腰疼：重量减半，还疼今天不蹲。第一次先空杆把流程走三遍。'), Js


# ================================================================ A2 罗马尼亚硬拉（哑铃）
RD_Z = 10                                  # 双脚与髋同宽（两脚之间大约一拳）
RD_ANK = ('ankle_r', (0, 4, RD_Z))
RD_UP = plant(dict(torso=88, head=-2, thigh=-84, thigh_ab=1, shin=-96, foot_out=6), 'shin_ab', RD_Z)
RD_DN = plant(dict(torso=14, head=6, thigh=-62, thigh_ab=1, shin=-97, foot_out=6), 'shin_ab', RD_Z)
RD_HZ = 13                                 # 手（哑铃中心）离中线


def leg_front_target(J, side, sh, reach=58.5, offs=7):
    """沿腿的前侧（大腿 → 小腿）找手能够到的最低一点：哑铃贴着腿。"""
    pts = [J['hip' + side], J['knee' + side], J['ankle' + side]]
    samples = []
    for a, b in zip(pts[:-1], pts[1:]):
        d = _norm((b[0] - a[0], b[1] - a[1], 0))
        n = (-d[1], d[0], 0)
        for k in range(12):
            u = k / 12.0
            samples.append((a[0] + (b[0] - a[0]) * u + n[0] * offs, a[1] + (b[1] - a[1]) * u + n[1] * offs))
    z = RD_HZ if side == '_r' else -RD_HZ
    best = None
    for p in samples:
        q = (p[0], p[1], z)
        if _len(_sub(q, sh)) <= reach:
            best = q
        elif best is not None:
            break
    if best is None:
        best = min(((p[0], p[1], z) for p in samples), key=lambda q: _len(_sub(q, sh)))
    return best


def rd_fix(q, anc):
    J = body(q, anc)
    J = ik(J, 'arm_r', leg_front_target(J, '_r', J['sh_r']), (-0.3, 0, 1))
    return ik(J, 'arm_l', leg_front_target(J, '_l', J['sh_l']), (-0.3, 0, -1))


def rd_db(view):
    return lambda J: db_segs(J['wr_r'], (0, 0, 1), view) + db_segs(J['wr_l'], (0, 0, 1), view)


def rdl():
    fr, tot = timeline([(RD_UP, RD_ANK, 2.0, 0.5, '吸气', '自然呼吸'), (RD_DN, RD_ANK, 1.0, 0.4, '呼气')])
    Js = frames_to_J(fr, rd_fix)
    up, dn = rd_fix(full(RD_UP), RD_ANK), rd_fix(full(RD_DN), RD_ANK)
    a1 = anim_panel(Js, tot, 'side', 205, moving=rd_db('side'), breath_at=(14, 38))
    a2 = anim_panel(Js, tot, 'q34', 215, moving=rd_db('q34'))
    X = 110
    s, P = draw(up, 'side', X, GK)
    k1 = (floor('side', 8, 202, GK) + still(rd_db('side')(up), 'side', X, GK) + s
          + mk((P['wr_r'][0] + 22, P['wr_r'][1]), 2) + mk((P['knee_r'][0] + 22, P['knee_r'][1] - 4), 3)
          + mk((P['toe_r'][0] + 20, GK - 14), 1))
    g, _ = draw(up, 'side', X, GK, ghost=True)
    s, P = draw(dn, 'side', X, GK)
    k2 = (floor('side', 8, 202, GK) + g + still(rd_db('side')(dn), 'side', X, GK) + s
          + guide(P['pelvis'], P['head']) + arrow((P['pelvis'][0] + 2, P['pelvis'][1] - 34), (P['pelvis'][0] - 26, P['pelvis'][1] - 22), curve=-8)
          + mk((P['pelvis'][0] - 16, P['pelvis'][1] + 16), 4) + mk((P['wr_r'][0] + 22, P['wr_r'][1] + 4), 6)
          + mk((P['chest'][0] - 12, P['chest'][1] - 28), 8))
    bq = dict(RD_DN, torso=22, head=-30, thigh=-62)
    J = body(bq, RD_ANK)
    J = arms_to(J, (J['sh_r'][0] + 4, J['sh_r'][1] - 58, RD_HZ + 4), (J['sh_l'][0] + 4, J['sh_l'][1] - 58, -RD_HZ - 4), (0, 0, 1))
    s, P = draw_c(J, 'side', X, GK, bulge=13)
    k3 = (floor('side', 8, 202, GK) + still(rd_db('side')(J), 'side', X, GK) + s + cross(175, 62)
          + mk((P['chest'][0] - 18, P['chest'][1] - 34), '!11') + mk((P['wr_r'][0] + 22, P['wr_r'][1] + 6), '!12'))
    sq = plant(dict(torso=52, head=-6, thigh=-20, thigh_ab=6, shin=-118, foot_out=6), 'shin_ab', RD_Z)
    J = rd_fix(full(sq), RD_ANK)
    s, P = draw(J, 'side', X + 6, GK)
    k4 = (floor('side', 8, 202, GK) + still(rd_db('side')(J), 'side', X + 6, GK) + s + cross(175, 62)
          + mk((P['knee_r'][0] + 10, P['knee_r'][1] - 22), '!10'))
    register('gym-rdl', Js, tot, ['side', 'q34'],
             {v: (lambda J, v, X0, GY, s: still(rd_db(v)(J), v, X0, GY, s)) for v in ('side', 'q34')},
             contacts=lambda J: [('wr_r', J['wr_r'], leg_front_target(J, '_r', J['sh_r']))])
    return sheet('罗马尼亚硬拉（哑铃）', [('侧面', a1), ('斜前方', a2)],
                 [('站直，哑铃贴大腿前', k1), ('屁股后推，停在膝盖下方', k2), ('错误：弓背、哑铃离身体远', k3), ('错误：弯成深蹲', k4)],
                 [('准备', [(1, '双脚与髋同宽（两脚之间大约一拳）'),
                          (2, '掌心朝身体握住哑铃，站直，哑铃贴在大腿前'),
                          (3, '膝盖微屈，之后全程保持不动')]),
                  ('做法', [(4, '屁股向后推，上身像鞠躬一样往下压'), (5, '哑铃贴着腿往下滑'),
                          (6, '感觉大腿后侧被拉紧（大约到膝盖下方）就停'), (7, '臀部收紧发力，站直')]),
                  ('要点', [(8, '背全程挺直：从头到屁股一条直线，像背上贴着一根棍子'),
                          (9, '练到大腿后侧、臀：感觉在大腿后侧"拉紧"，腰不酸')]),
                  ('常见错误', [('!10', '弯成深蹲 → 这个动作膝盖角度基本不变，是屁股往后推'),
                            ('!11', '弓背 → 背必须全程挺直，宁可下放浅一点'),
                            ('!12', '哑铃离身体太远 → 哑铃贴着腿上下')]),
                  ('呼吸节奏', '吸气，屁股往后推、往下约 2 秒（进阶时数 3 秒）→ 呼气，臀部发力站直约 1 秒；不憋气。')],
                 note='从地上拿哑铃：像深蹲一样蹲下去、背挺直提起来，不要弯腰一甩。背挺不直：只下放到膝盖上方就停，或换轻一档。'
                      '腰酸腰疼：幅度减半、重量减半；还疼今天不做，换腿弯举 + 哑铃臀桥。医生说过骨量低的，先换哑铃臀桥，问过医生再做。'), Js


# ================================================================ A3 腿举机（45°）
LP_HP = (0.0, 52.0, 0.0)                   # 骨盆（坐在座垫上，不动）
LP_R = (math.cos(math.radians(45)), math.sin(math.radians(45)), 0.0)    # 滑轨方向
LP_N = (-LP_R[1], LP_R[0], 0.0)            # 垂直滑轨、朝人的上方（也是脚掌在踏板上的方向）
LP_FZ = 19                                 # 双脚与肩同宽
LP_TOP, LP_BOT, LP_DEEP = 84.0, 59.0, 40.0
LP_T = 140                                 # 躯干（靠背）角度
LP_HAND = (-6.0, 56.0, 30.0)               # 座椅两侧的把手
LP_BASE = dict(torso=LP_T, head=-16, thigh=60, shin=-40, foot=135, foot_out=0, thigh_ab=8, shin_ab=0)


def lp_ankle(sd, z):
    p = _add(_add(LP_HP, LP_R, sd), LP_N, -12)
    return (p[0], p[1], z)


def lp_legs(J, sd):
    J = ik(J, 'leg_r', lp_ankle(sd, LP_FZ), (LP_N[0], LP_N[1], 0.3))
    J = ik(J, 'leg_l', lp_ankle(sd, -LP_FZ), (LP_N[0], LP_N[1], -0.3))
    return arms_to(J, LP_HAND, (LP_HAND[0], LP_HAND[1], -LP_HAND[2]), (-0.4, -1, 0.6))


def lp_fix(q, anc):
    return lp_legs(body(q, ('pelvis', LP_HP)), q['sd'])


def lp_plat(view, light=False):
    col = PROP_LIGHT if light else DBC

    def make(J):
        sd = _dot(_sub(J['ankle_r'], LP_HP), LP_R)
        c = _add(_add(LP_HP, LP_R, sd + 5), LP_N, -5)
        a, b = _add(c, LP_N, -30), _add(c, LP_N, 30)
        A = [(a[0], a[1], -30), (b[0], b[1], -30), (b[0], b[1], 30), (a[0], a[1], 30)]
        segs = [(A[i], A[(i + 1) % 4], col, 4) for i in range(4)]
        bk = _add(c, LP_R, 12)
        segs.append(((c[0], c[1], 0), (bk[0], bk[1], 0), col, 5))
        return segs
    return make


def lp_machine():
    """静态部分：(座椅与靠垫, 滑轨与支架, 两侧把手)。"""
    t = (math.cos(math.radians(LP_T)), math.sin(math.radians(LP_T)), 0)
    bk = (-t[1], t[0], 0)
    p0 = _add(_add(LP_HP, bk, 9), t, -6)
    p1 = _add(_add(LP_HP, bk, 9), t, 86)
    back = pad3d(p0, p1, 17, (-bk[0], -bk[1], 0), 7)
    back += pad3d(_add(LP_HP, (-14, -10, 0)), _add(LP_HP, (22, -10, 0)), 18, (0.2, 1, 0), 7)
    pb = _add(p0, bk, 7)
    back += [((0, LP_HP[1] - 17, 0), (0, 0, 0)), ((-60, 0, 0), (130, 0, 0)), ((pb[0], pb[1], 0), (-30, 0, 0))]
    rails = []
    r0 = _add(_add(LP_HP, LP_R, 30), LP_N, -24)
    r1 = _add(_add(LP_HP, LP_R, 140), LP_N, -24)
    rm = _add(_add(LP_HP, LP_R, 70), LP_N, -24)
    for z in (-24, 24):
        rails.append(((r0[0], r0[1], z), (r1[0], r1[1], z)))
    rails += [((r1[0], r1[1], 0), (r1[0], 0, 0)), ((rm[0], rm[1], 0), (rm[0], 0, 0)), ((r1[0], r1[1], -24), (r1[0], r1[1], 24))]
    hands = []
    for z in (-LP_HAND[2], LP_HAND[2]):
        hands += [((LP_HAND[0] - 6, LP_HAND[1], z), (LP_HAND[0] + 8, LP_HAND[1], z)),
                  ((LP_HAND[0] + 8, LP_HAND[1], z), (LP_HAND[0] + 8, LP_HP[1] - 14, z))]
    return back, rails, hands


def leg_press():
    keys = [(dict(LP_BASE, sd=LP_TOP), ('pelvis', LP_HP), 2.0, 0.5, '吸气', '自然呼吸'),
            (dict(LP_BASE, sd=LP_BOT), ('pelvis', LP_HP), 1.0, 0.4, '呼气')]
    fr, tot = timeline(keys)
    Js = frames_to_J(fr, lp_fix)
    back, rails, hands = lp_machine()

    def mach(view, X0, GY, s=1.0):
        lt = view != 'side'
        return (prop3d(back, view, X0, GY, s, col=PROP, w=3) + prop3d(rails, view, X0, GY, s, col=PROP_LIGHT if lt else PROP, w=4)
                + prop3d(hands, view, X0, GY, s, col=DBC, w=4))
    XS, XQ, SQ, GQ = 175, 215, 0.75, 222
    a1 = anim_panel(Js, tot, 'side', XS, back=mach('side', XS, GA), moving=lp_plat('side'), breath_at=(14, 38))
    a2 = anim_panel(Js, tot, 'q34', XQ, back=mach('q34', XQ, GQ, SQ), moving=lp_plat('q34', light=True), s=SQ, gy=GQ, near=150)
    top, bot = lp_fix(full(dict(LP_BASE, sd=LP_TOP)), None), lp_fix(full(dict(LP_BASE, sd=LP_BOT)), None)
    X, S = 92, 0.95
    g, _ = draw(top, 'side', X, GK, S, ghost=True)
    s, P = draw(bot, 'side', X, GK, S)
    k1 = (floor('side', 8, 272, GK) + mach('side', X, GK, S) + still(lp_plat('side')(bot), 'side', X, GK, S) + g + s
          + arrow((236, 70), (210, 96)) + mk(((P['chest'][0] + P['pelvis'][0]) / 2 - 22, (P['chest'][1] + P['pelvis'][1]) / 2 + 6), 1)
          + mk((P['toe_r'][0] + 18, P['toe_r'][1] - 6), 3) + mk((P['knee_r'][0] - 2, P['knee_r'][1] - 22), 5))
    g, _ = draw(bot, 'side', X, GK, S, ghost=True)
    s, P = draw(top, 'side', X, GK, S)
    k2 = (floor('side', 8, 272, GK) + mach('side', X, GK, S) + still(lp_plat('side')(top), 'side', X, GK, S) + g + s
          + arrow((210, 96), (236, 70)) + mk((P['knee_r'][0] - 4, P['knee_r'][1] - 22), 6)
          + mk((P['pelvis'][0] + 4, P['pelvis'][1] + 26), 8))
    hp2 = _add(LP_HP, (7, 9, 0))
    J = lp_legs(body(full(dict(LP_BASE, torso=152, head=-24)), ('pelvis', hp2)), LP_DEEP)
    s, P = draw_c(J, 'side', X, GK, S, bulge=9)
    k3 = (floor('side', 8, 272, GK) + mach('side', X, GK, S) + still(lp_plat('side')(J), 'side', X, GK, S) + s + cross(245, 62)
          + arrow((P['pelvis'][0] + 2, P['pelvis'][1] + 22), (P['pelvis'][0] + 2, P['pelvis'][1] + 4), w=2.5)
          + mk((P['pelvis'][0] + 22, P['pelvis'][1] + 22), '!11'))
    register('gym-leg-press', Js, tot, ['side', 'q34'],
             {'side': lambda J, v, X0, GY, s: mach(v, X0, GY, s) + still(lp_plat(v)(J), v, X0, GY, s),
              'q34': lambda J, v, X0, GY, s: mach(v, X0, GY, s) + still(lp_plat(v, True)(J), v, X0, GY, s)},
             contacts=lambda J: [('wr_r', J['wr_r'], LP_HAND),
                                 ('ankle_r', J['ankle_r'], lp_ankle(_dot(_sub(J['ankle_r'], LP_HP), LP_R), LP_FZ))])
    return sheet('腿举机', [('侧面', a1), ('斜前方', a2)],
                 [('下放：大腿与小腿约 90°', k1), ('推起：膝盖不完全锁死', k2), ('错误：下放太深，屁股离开座垫', k3)],
                 [('准备', [(1, '靠背调到坐进去背和腰能完全贴住'), (2, '两手抓住座椅两侧的把手'),
                          (3, '双脚与肩同宽，踩在踏板中部'), (4, '先把踏板往上推一点，再把两侧安全把手转开（解锁）')]),
                  ('做法', [(5, '慢慢屈膝，把踏板降到大腿与小腿约 90°'), (6, '脚跟发力推起，膝盖不要完全锁死'),
                          (7, '最后一次推到顶，先转回安全把手锁住，确认锁上再拿下脚')]),
                  ('要点', [(8, '屁股和腰一直贴着垫子；一离开就是太深了'),
                          (9, '空踏板本身就很重（机器上一般有标），第一次先不加片'), (10, '练到：大腿前侧、臀')]),
                  ('常见错误', [('!11', '下放太深，屁股离开座垫、腰拱起来 → 下放浅一点（这是伤腰的主要原因）'),
                            ('!12', '只推一小段距离 → 降到约 90° 再推起'),
                            ('!13', '没锁安全把手就把脚拿开 → 先锁上、确认，再拿脚')]),
                  ('呼吸节奏', '吸气，屈膝下放约 2 秒 → 呼气，推起约 1 秒；不憋气。')],
                 note='做不了：减片，下放浅一点。膝盖疼：双脚往踏板上方挪一点、下放浅一点；还疼换腿弯举。'
                      '腰疼：下放更浅；还疼今天不做。'), Js


# ================================================================ A4 腿弯举（坐姿动图 + 俯卧关键帧）
LC_HP = (0.0, 54.0, 0.0)
LC_T = 100
LC_KNEE = (LC_HP[0] + SEG['thigh'], LC_HP[1], 0.0)      # 大腿水平：膝 = 转轴
LC_HAND = (12.0, 64.0, 30.0)
LC_ST = dict(torso=LC_T, head=-4, thigh=0, thigh_ab=4, shin=-14, shin_ab=0, foot=76, foot_out=4)
LC_UP = dict(LC_ST, shin=-124, foot=-34)


def lc_fix(q, anc):
    J = body(q, ('pelvis', LC_HP))
    return arms_to(J, LC_HAND, (LC_HAND[0], LC_HAND[1], -LC_HAND[2]), (-0.3, -1, 0.6))


def roller_pt(J, side='_r', d=35, back=9):
    k, a = J['knee' + side], J['ankle' + side]
    u = _norm((a[0] - k[0], a[1] - k[1], 0))
    post = (u[1], -u[0], 0)
    p = _add(_add(k, u, d), post, back)
    return (p[0], p[1], 0.0)


def lc_roll(view, light=False):
    def make(J):
        r = roller_pt(J)
        kz = (J['knee_r'][0], J['knee_r'][1], 30)
        arm = [(kz, (r[0], r[1], 30), DBC, 4)]
        if view in ('side', 'lside'):
            return arm + [(r, _add(r, (0.01, 0, 0)), PADC, 15)]
        return arm + [((r[0], r[1], -26), (r[0], r[1], 30), PROP_LIGHT if light else PADC, 11)]
    return make


def lc_machine():
    k = LC_KNEE
    t = (math.cos(math.radians(LC_T)), math.sin(math.radians(LC_T)), 0)
    bk = (-t[1], t[0], 0)
    back = pad3d(_add(_add(LC_HP, bk, 9), t, -4), _add(_add(LC_HP, bk, 9), t, 72), 17, (-bk[0], -bk[1], 0), 7)
    back += pad3d((LC_HP[0] - 18, LC_HP[1] - 9, 0), (k[0] - 6, k[1] - 9, 0), 18, (0, 1, 0), 7)
    back += [((0, LC_HP[1] - 16, 0), (0, 0, 0)), ((k[0] - 10, k[1] - 16, 0), (k[0] - 10, 0, 0)), ((-40, 0, 0), (k[0] + 20, 0, 0)),
             ((k[0], k[1], 30), (k[0], 0, 30)), ((k[0] - 20, 0, 30), (k[0] + 20, 0, 30))]
    front = pad3d((k[0] - 26, k[1] + 9, 0), (k[0] - 4, k[1] + 9, 0), 20, (0, -1, 0), 7)     # 大腿压垫
    front += [((k[0] - 15, k[1] + 16, 20), (k[0] - 15, k[1] + 16, 30)), ((k[0] - 15, k[1] + 16, 30), (k[0], k[1], 30))]
    hands = []
    for z in (-LC_HAND[2], LC_HAND[2]):
        hands += [((LC_HAND[0] - 8, LC_HAND[1], z), (LC_HAND[0] + 6, LC_HAND[1], z)),
                  ((LC_HAND[0], LC_HAND[1], z), (LC_HAND[0], LC_HP[1] - 12, z))]
    return back, front, hands


def prone_pose(shin, hip_up=0.0, X=0.0):
    """俯卧腿弯举：凳面高 46，膝盖在凳头（转轴）。hip_up>0 屁股翘起。"""
    knee = (X, 54.0)
    hp = (X + SEG['thigh'], 54.0 + hip_up)
    d = math.hypot(hp[0] - knee[0], hp[1] - knee[1])
    hp = (knee[0] + (hp[0] - knee[0]) * SEG['thigh'] / d, knee[1] + (hp[1] - knee[1]) * SEG['thigh'] / d)
    th = math.degrees(math.atan2(knee[1] - hp[1], knee[0] - hp[0]))
    tor = -math.degrees(math.asin(min(hip_up * 0.8, 40) / SEG['torso']))
    q = dict(torso=tor, head=14 + hip_up, thigh=th, thigh_ab=3, shin=shin, shin_ab=0, foot=shin + 90, foot_out=0)
    J = body(q, ('pelvis', (hp[0], hp[1], 0.0)))
    return arms_to(J, (J['sh_r'][0] + 10, 30, 24), (J['sh_l'][0] + 10, 30, -24), (-0.2, 0.3, 1))


def prone_machine(X):
    s = pad3d((X + 2, 46, 0), (X + 150, 46, 0), 17, (0, 1, 0), 7)
    s += [((X + 14, 39, 0), (X + 14, 0, 0)), ((X + 130, 39, 0), (X + 130, 0, 0)), ((X - 6, 0, 0), (X + 150, 0, 0)),
          ((X + 112, 39, 24), (X + 112, 26, 24)), ((X + 104, 30, 24), (X + 120, 30, 24))]
    return s


def leg_curl():
    fr, tot = timeline([(LC_ST, ('pelvis', LC_HP), 1.0, 0.4, '呼气'), (LC_UP, ('pelvis', LC_HP), 2.0, 0.5, '吸气', '把气呼完')])
    Js = frames_to_J(fr, lc_fix)
    back, front, hands = lc_machine()

    def mach(view, X0, GY, s=1.0):
        return prop3d(back, view, X0, GY, s, col=PROP, w=3) + prop3d(hands, view, X0, GY, s, col=DBC, w=4)

    def mach_front(view, X0, GY, s=1.0):
        return prop3d(front, view, X0, GY, s, col=PADC if view == 'side' else PROP_LIGHT, w=3)
    XS, XQ = 165, 205
    piv = P2((LC_KNEE[0], LC_KNEE[1], 30), 'side', XS, GA)
    a1 = anim_panel(Js, tot, 'side', XS, back=mach('side', XS, GA), moving=lc_roll('side'),
                    front=mach_front('side', XS, GA) + pivot_mark(piv), breath_at=(14, 38))
    a2 = anim_panel(Js, tot, 'q34', XQ, back=mach('q34', XQ, 238, 0.88), moving=lc_roll('q34', True),
                    front=mach_front('q34', XQ, 238, 0.88), s=0.88, gy=238, near=75)
    st, up = lc_fix(full(LC_ST), None), lc_fix(full(LC_UP), None)
    X = 70
    s, P = draw(st, 'side', X, GK)
    pv = P2((LC_KNEE[0], LC_KNEE[1], 30), 'side', X, GK)
    r = P2(roller_pt(st), 'side', X, GK)
    k1 = (floor('side', 8, 202, GK) + mach('side', X, GK) + still(lc_roll('side')(st), 'side', X, GK) + s
          + mach_front('side', X, GK) + pivot_mark(pv) + mk((pv[0] + 2, pv[1] + 26), 1) + mk((r[0] + 18, r[1] + 10), 2)
          + mk((pv[0] - 16, pv[1] - 30), 3))
    g, _ = draw(st, 'side', X, GK, ghost=True)
    s, P = draw(up, 'side', X, GK)
    r2 = P2(roller_pt(up), 'side', X, GK)
    k2 = (floor('side', 8, 202, GK) + mach('side', X, GK) + g + still(lc_roll('side')(up), 'side', X, GK) + s
          + mach_front('side', X, GK) + pivot_mark(pv)
          + arrow((r[0] + 6, r[1] + 16), (r2[0] + 18, r2[1] + 6), curve=-22) + mk((r2[0] + 26, r2[1] - 10), 5))
    S, XP = 0.8, 30
    pr = prone_pose(100)
    s, P = draw(pr, 'side', XP, GK, S)
    pm = prone_machine(0)
    pvp = P2(pr['knee_r'], 'side', XP, GK, S)
    padt = P2((0, 46, 0), 'side', XP, GK, S)[1]

    def proll(J):
        rr = roller_pt(J, d=34, back=8)
        return [((J['knee_r'][0], J['knee_r'][1], 24), (rr[0], rr[1], 24), DBC, 4), (rr, _add(rr, (0.01, 0, 0)), PADC, 13)]
    k3 = (floor('side', 8, 202, GK) + prop3d(pm, 'side', XP, GK, S, w=3) + still(proll(pr), 'side', XP, GK, S) + s
          + pivot_mark(pvp, 7) + mk((P['pelvis'][0] + 4, P['pelvis'][1] + 28), 3)
          + guide((P['hip_r'][0] - 20, padt - 1), (P['hip_r'][0] + 24, padt - 1)))
    bad = prone_pose(96, hip_up=20)
    s, P = draw(bad, 'side', XP, GK, S)
    k4 = (floor('side', 8, 202, GK) + prop3d(pm, 'side', XP, GK, S, w=3) + still(proll(bad), 'side', XP, GK, S) + s + cross(175, 62)
          + arrow((P['pelvis'][0], P['pelvis'][1] + 30), (P['pelvis'][0], P['pelvis'][1] + 8), w=2.5)
          + mk((P['pelvis'][0] + 20, P['pelvis'][1] - 18), '!12'))
    register('gym-leg-curl', Js, tot, ['side', 'q34'],
             {'side': lambda J, v, X0, GY, s: mach(v, X0, GY, s) + still(lc_roll(v)(J), v, X0, GY, s),
              'q34': lambda J, v, X0, GY, s: mach(v, X0, GY, s) + still(lc_roll(v, True)(J), v, X0, GY, s)},
             contacts=lambda J: [('wr_r', J['wr_r'], LC_HAND), ('knee_r', J['knee_r'], LC_KNEE)])
    return sheet('腿弯举（坐姿 / 俯卧）', [('侧面（坐姿）', a1), ('斜前方（坐姿）', a2)],
                 [('坐姿：膝盖对准转轴', k1), ('把小腿卷向屁股', k2), ('俯卧：胯骨贴住垫子', k3), ('错误：俯卧时屁股翘起来', k4)],
                 [('准备', [(1, '先对准：膝盖弯的地方对准器械侧面的转轴（圆形轴心）'),
                          (2, '滚垫调到跟腱上方一点，不压在脚踝骨上'),
                          (3, '坐姿：大腿上方的压垫压紧大腿；俯卧：趴下后胯骨贴住垫子'),
                          (4, '双手抓住两侧把手；重量从最轻的开始试')]),
                  ('做法', [(5, '大腿后侧发力，把小腿卷向屁股'), (6, '顶点停半秒'),
                          (7, '慢慢放回，不要让配重片砸下去')]),
                  ('要点', [(8, '坐姿：大腿不离开座垫；俯卧：屁股不翘起来'), (9, '练到：大腿后侧')]),
                  ('常见错误', [('!10', '靠甩动身体借力 → 减片，只做到你能控制的幅度'),
                            ('!11', '放回时松劲，让重量自由落体 → 慢慢放回'),
                            ('!12', '俯卧时屁股翘起来 → 胯骨一直贴住垫子')]),
                  ('呼吸节奏', '呼气，卷起约 1 秒 → 顶点停半秒（进阶停 1 秒），把气慢慢呼完 → 吸气，放回约 2 秒；不憋气。')],
                 note='膝盖后面疼、小腿抽筋：减片、放慢；还疼换哑铃臀桥。换插销前等配重片完全落稳，手指别伸进配重片之间。'), Js


# ================================================================ A5 站姿提踵（单手扶立柱 + 另一手拿哑铃）
CR_EX = 0.0                                 # 踏板后沿（前脚掌踩在这里，脚跟悬空在它后面）
CR_H = 20                                   # 踏板高
CR_TZ = 13
CR_POST = (24.0, 44.0)                      # 立柱 (x, z)：在人的右侧
CR_LO = dict(torso=90, head=-2, thigh=-90, thigh_ab=2, shin=-90, shin_ab=2, foot=24, foot_out=4,
             uarm_l=-90, farm_l=-90, uarm_ab_l=10, farm_ab_l=8)
CR_HI = dict(CR_LO, foot=-50)


def cr_anchor(foot):
    """前脚掌压在踏板后沿：脚的中线在边沿上方 4，脚尖在边沿前方 6。"""
    a = math.radians(foot)
    d = (math.cos(a), math.sin(a))
    n = (-d[1], d[0])
    ball = (CR_EX + n[0] * 4, CR_H + n[1] * 4)
    return ('toe_r', (ball[0] + d[0] * 6, ball[1] + d[1] * 6, CR_TZ))


def cr_fix(q, anc):
    J = body(q, cr_anchor(q['foot']))
    return ik(J, 'arm_r', (CR_POST[0], J['sh_r'][1] - 26, CR_POST[1] - 4), (-0.2, -1, 0.5))


def cr_db(view):
    return lambda J: db_segs(J['wr_l'], (1, 0, 0), view)


def calf_raise():
    fr, tot = timeline([(CR_LO, cr_anchor(24), 1.0, 0.5, '呼气'), (CR_HI, cr_anchor(-50), 2.0, 1.0, '吸气', '把气呼完')])
    Js = frames_to_J(fr, cr_fix)
    stp = box3d(CR_EX, CR_EX + 46, 0, CR_H, -32, 32)
    post = [((CR_POST[0], 0, CR_POST[1]), (CR_POST[0], 200, CR_POST[1])), ((CR_POST[0], 0, CR_POST[1] - 10), (CR_POST[0], 0, CR_POST[1] + 10))]

    def rig(view, X0, GY, s=1.0):
        return prop3d(stp, view, X0, GY, s, col=PROP, w=3) + prop3d(post, view, X0, GY, s, col=PROP, w=6)
    XS, XB = 205, 205
    a1 = anim_panel(Js, tot, 'side', XS, back=prop3d(stp, 'side', XS, GA, col=PROP, w=3), moving=cr_db('side'),
                    front=prop3d(post, 'side', XS, GA, col=PROP_LIGHT, w=6), breath_at=(14, 38))
    a2 = anim_panel(Js, tot, 'back', XB, back=rig('back', XB, GA), moving=cr_db('back'))
    lo, hi = cr_fix(full(CR_LO), None), cr_fix(full(CR_HI), None)
    half = cr_fix(full(dict(CR_LO, foot=-8)), None)
    X, S = 92, 0.9

    def scene(J, ghost_of=None):
        o = floor('side', 8, 272, GK) + prop3d(stp, 'side', X, GK, S, col=PROP, w=3)
        if ghost_of is not None:
            o += still(cr_db('side')(ghost_of), 'side', X, GK, S, ghost=True) + draw(ghost_of, 'side', X, GK, S, ghost=True)[0]
        s, P = draw(J, 'side', X, GK, S)
        return o + still(cr_db('side')(J), 'side', X, GK, S) + s + prop3d(post, 'side', X, GK, S, col=PROP_LIGHT, w=6), P
    o, P = scene(lo)
    e = P2((CR_EX, CR_H, 0), 'side', X, GK, S)
    k1 = (o + arrow((P['ankle_r'][0] - 16, P['ankle_r'][1] - 14), (P['ankle_r'][0] - 16, P['ankle_r'][1] + 8), w=2.5)
          + mk((e[0] + 24, e[1] - 22), 2) + mk((P['ankle_r'][0] - 30, P['ankle_r'][1] + 4), 5)
          + mk((P['wr_r'][0] + 24, P['wr_r'][1] - 12), 3))
    o, P = scene(hi, lo)
    k2 = (o + arrow((P['ankle_r'][0] - 18, P['ankle_r'][1] + 22), (P['ankle_r'][0] - 18, P['ankle_r'][1] - 2), w=2.5)
          + mk((P['ankle_r'][0] - 34, P['ankle_r'][1] - 6), 6)
          + guide((P['head'][0] - 30, P['head'][1] - 12), (P['head'][0] + 30, P['head'][1] - 12)))
    o, P = scene(half)
    top_y = P2(hi['head'], 'side', X, GK, S)[1] - 12
    k3 = (o + cross(245, 62) + guide((P['head'][0] - 30, top_y), (P['head'][0] + 30, top_y), col=ACC)
          + mk((P['ankle_r'][0] - 30, P['ankle_r'][1] - 4), '!11'))
    register('gym-calf-raise', Js, tot, ['side', 'back'],
             {v: (lambda J, v, X0, GY, s: rig(v, X0, GY, s) + still(cr_db(v)(J), v, X0, GY, s)) for v in ('side', 'back')},
             contacts=lambda J: [('wr_r', (J['wr_r'][0], 0, J['wr_r'][2]), (CR_POST[0], 0, CR_POST[1] - 4))])
    return sheet('站姿提踵', [('侧面', a1), ('背面（看脚跟）', a2)],
                 [('脚跟下沉，小腿拉长', k1), ('踮到最高点，停 1 秒', k2), ('错误：踮一半就下来', k3)],
                 [('准备', [(1, '脚下踩一块稳的踏板或台阶（杠铃片容易滑，不推荐）'),
                          (2, '前脚掌踩在踏板边缘，脚跟悬空'),
                          (3, '一只手扶住立柱或墙保持平衡；手持哑铃时另一只手拿'),
                          (4, '用史密斯机：像深蹲那样扛杠、双手握杠，安全挡调到脚跟最低时横杠位置下方一点')]),
                  ('做法', [(5, '脚跟尽量下沉，拉伸小腿'), (6, '踮到最高点，停 1 秒'), (7, '慢慢下放')]),
                  ('要点', [(8, '这个动作要慢；最高点能稳稳停住 1 秒，说明不是靠弹'), (9, '练到：小腿')]),
                  ('常见错误', [('!10', '弹跳式快速上下 → 放慢，顶点停住再下放'),
                            ('!11', '踮不到最高就下来 → 每一下都踮到最高点')]),
                  ('呼吸节奏', '呼气，踮起约 1 秒 → 最高点停 1 秒，把气慢慢呼完 → 吸气，下放约 2 秒；不憋气。')],
                 note='做不了：不负重，双脚站在平地上做。跟腱或脚底疼：脚跟不悬空、在平地上做；还疼今天不做。'), Js


# ================================================================ B1 器械推胸（坐姿）
CP_HP = (0.0, 50.0, 0.0)
CP_T = 98
CP_BASE = dict(torso=CP_T, head=-2, thigh=-6, shin=-92, foot_out=8)
CP_Y = 95.0                                 # 把手高度：乳头到胸线
CP_X0, CP_X1 = 6.0, 45.0                    # 收回 / 推出时把手 x
CP_R = 72.0
CP_PIV = ((CP_X0 + CP_X1) / 2, CP_Y + CP_R)


def cp_hand(u, z):
    a0 = math.asin((CP_X0 - CP_PIV[0]) / CP_R)
    a1 = math.asin((CP_X1 - CP_PIV[0]) / CP_R)
    a = a0 + (a1 - a0) * u
    return (CP_PIV[0] + CP_R * math.sin(a), CP_PIV[1] - CP_R * math.cos(a), z)


def cp_fix(q, anc, hp=CP_HP, hands=None):
    J = body(q, ('pelvis', hp))
    J = legs_to(J, (hp[0] + 40, 4, 17), (hp[0] + 40, 4, -17))
    if hands is None:
        u = q['u']
        z = 28 - 4 * u
        hands = (cp_hand(u, z), cp_hand(u, -z))
    return arms_to(J, hands[0], hands[1], (-0.55, -0.5, 0.7))


def cp_lever(view, light=False):
    col = PROP_LIGHT if light else PROP

    def make(J):
        o = []
        for w in ('wr_r', 'wr_l'):
            h = J[w]
            sg = 1 if h[2] > 0 else -1
            o += [((CP_PIV[0], CP_PIV[1], sg * 36), (h[0], h[1] + 2, sg * 36), col, 4),
                  ((h[0], h[1] + 2, sg * 36), (h[0], h[1] + 2, h[2]), col, 4),
                  ((h[0], h[1] - 8, h[2]), (h[0], h[1] + 8, h[2]), DBC, 5)]
        return o
    return make


def cp_machine(hp=CP_HP):
    t = (math.cos(math.radians(CP_T)), math.sin(math.radians(CP_T)), 0)
    bk = (-t[1], t[0], 0)
    s = pad3d(_add(_add(hp, bk, 9), t, -2), _add(_add(hp, bk, 9), t, 80), 18, (-bk[0], -bk[1], 0), 7)
    s += pad3d((hp[0] - 16, hp[1] - 8, 0), (hp[0] + 26, hp[1] - 8, 0), 18, (0, 1, 0), 7)
    s += [((hp[0] + 4, hp[1] - 15, 0), (hp[0] + 4, 0, 0)), ((-50, 0, 0), (60, 0, 0)),
          ((-40, 0, 0), (-40, CP_PIV[1] + 6, 0)), ((-40, CP_PIV[1] + 6, 0), (CP_PIV[0], CP_PIV[1] + 6, 0)),
          ((CP_PIV[0], CP_PIV[1] + 6, -36), (CP_PIV[0], CP_PIV[1] + 6, 36))]
    return s


def chest_press():
    keys = [(dict(CP_BASE, u=0.0), ('pelvis', CP_HP), 1.0, 0.4, '呼气'), (dict(CP_BASE, u=1.0), ('pelvis', CP_HP), 2.0, 0.3, '吸气')]
    fr, tot = timeline(keys)
    Js = frames_to_J(fr, cp_fix)
    m = cp_machine()
    XS, XQ = 185, 215
    a1 = anim_panel(Js, tot, 'side', XS, back=prop3d(m, 'side', XS, GA, w=3), moving=cp_lever('side'), breath_at=(14, 38))
    a2 = anim_panel(Js, tot, 'q34', XQ, back=prop3d(m, 'q34', XQ, GA, w=3), moving=cp_lever('q34', light=True), near=65)
    st, en = cp_fix(full(dict(CP_BASE, u=0.0)), None), cp_fix(full(dict(CP_BASE, u=1.0)), None)
    X = 90
    s, P = draw(st, 'side', X, GK)
    k1 = (floor('side', 8, 202, GK) + prop3d(m, 'side', X, GK, w=3) + still(cp_lever('side')(st), 'side', X, GK) + s
          + guide((P['wr_r'][0] - 34, P['wr_r'][1]), (P['wr_r'][0] + 30, P['wr_r'][1]))
          + mk((P['wr_r'][0] + 30, P['wr_r'][1] + 14), 1) + mk((P['chest'][0] - 26, P['chest'][1] + 10), 2)
          + mk((P['wr_r'][0] + 12, P['wr_r'][1] - 22), 3))
    g, _ = draw(st, 'side', X, GK, ghost=True)
    s, P = draw(en, 'side', X, GK)
    k2 = (floor('side', 8, 202, GK) + prop3d(m, 'side', X, GK, w=3) + g + still(cp_lever('side')(en), 'side', X, GK) + s
          + arrow((P['wr_r'][0] - 40, P['wr_r'][1] + 30), (P['wr_r'][0] - 4, P['wr_r'][1] + 30)) + mk((P['wr_r'][0] + 16, P['wr_r'][1] - 18), 5))
    bad = body(full(CP_BASE), ('pelvis', CP_HP))
    bad = legs_to(bad, (40, 4, 17), (40, 4, -17))
    bad = arms_to(bad, (-12.0, CP_Y + 4, 32.0), (-12.0, CP_Y + 4, -32.0), (-1, -0.35, 0.3))
    s, P = draw(bad, 'side', X, GK)
    k3 = (floor('side', 8, 202, GK) + prop3d(m, 'side', X, GK, w=3) + still(cp_lever('side')(bad), 'side', X, GK) + s + cross(175, 62)
          + mk((P['el_r'][0] - 20, P['el_r'][1] + 6), '!11'))
    hp2 = (0.0, 34.0, 0.0)
    low = cp_fix(full(dict(CP_BASE, u=0.0)), None, hp=hp2, hands=(cp_hand(0, 28), cp_hand(0, -28)))
    s, P = draw(low, 'side', X, GK)
    k4 = (floor('side', 8, 202, GK) + prop3d(cp_machine(hp2), 'side', X, GK, w=3) + still(cp_lever('side')(low), 'side', X, GK) + s
          + cross(175, 62) + arrow((P['wr_r'][0] + 10, P['wr_r'][1] - 4), (P['wr_r'][0] + 46, P['wr_r'][1] - 34), w=2.5)
          + mk((P['pelvis'][0] + 30, P['pelvis'][1] - 4), '!9'))
    register('gym-chest-press', Js, tot, ['side', 'q34'],
             {'side': lambda J, v, X0, GY, s: prop3d(m, v, X0, GY, s, w=3) + still(cp_lever(v)(J), v, X0, GY, s),
              'q34': lambda J, v, X0, GY, s: prop3d(m, v, X0, GY, s, w=3) + still(cp_lever(v, True)(J), v, X0, GY, s)},
             contacts=lambda J: [('wr_r', (J['wr_r'][0], 0, 0), (J['wr_r'][0], 0, 0))])
    return sheet('器械推胸（坐姿）', [('侧面', a1), ('斜前方', a2)],
                 [('起始：把手在胸侧', k1), ('推到手臂接近伸直', k2), ('错误：手肘往身后拉太多', k3), ('错误：座椅太低', k4)],
                 [('准备', [(1, '调座椅高度：把手大致在乳头到胸线的水平（太高会变成练肩）'),
                          (2, '背贴紧靠垫，沉肩 + 夹肩胛'),
                          (3, '握住把手，手腕保持直、不往后折'),
                          (4, '重量从最轻的开始试；插销插到底')]),
                  ('做法', [(5, '推到手臂接近伸直（不锁死）'), (6, '慢慢收回到胸侧，稍微感觉胸被拉开就停')]),
                  ('要点', [(7, '推的时候肩膀别耸起来（照镜子看）'), (8, '练到：胸、三头')]),
                  ('常见错误', [('!9', '座椅太低，往斜上方推 → 调座椅，把手到胸线高度'),
                            ('!10', '含胸耸肩 → 背贴靠垫，沉肩夹肩胛'),
                            ('!11', '收回时手肘往身后拉太多 → 收回浅一点（肩膀容易疼）')]),
                  ('呼吸节奏', '呼气，推出约 1 秒 → 吸气，收回约 2 秒；不憋气。')],
                 note='做不了：减片，收回幅度浅一点。肩前侧疼：手肘往身体收一点、收回得浅一点；还疼减片或今天不做推的动作。'), Js


# ================================================================ B2 上斜哑铃卧推
IP_INC = 38
IP_H = (0.0, 44.0, 0.0)                     # 凳子折叶处（座垫和靠背相接）
IP_T = 180 - IP_INC
_t = (math.cos(math.radians(IP_T)), math.sin(math.radians(IP_T)), 0.0)
_f = (_t[1], -_t[0], 0.0)
IP_HP = _add(_add(IP_H, _f, 9), _t, -4)
IP_BASE = dict(torso=IP_T, head=4, thigh=0, shin=-80, foot_out=8)


def ip_targets(J, u, deep=False):
    sh_r, sh_l = J['sh_r'], J['sh_l']
    bot_r = along(J, 46, -14 if deep else 5, 31)
    bot_l = along(J, 46, -14 if deep else 5, -31)
    top_r = (sh_r[0] + 2, sh_r[1] + 57, 14)
    top_l = (sh_l[0] + 2, sh_l[1] + 57, -14)
    lerp = lambda a, b: tuple(a[i] + (b[i] - a[i]) * u for i in range(3))   # noqa: E731
    return lerp(bot_r, top_r), lerp(bot_l, top_l)


def ip_pole(J, flare=False):
    t, f = tdir(J), fdir(J)
    if flare:
        return (-f[0] * 0.3, -f[1] * 0.3, 1.0)
    return (-t[0] * 0.6 - f[0] * 0.6, -t[1] * 0.6 - f[1] * 0.6, 0.75)


def ip_arms45(J, u):
    """按角度驱动上臂：底部（u=0）手肘在身体两侧、低于胸口约 45° 内收；
    中途经过"上臂朝前方（脚那头）"的位置，再转到顶端接近竖直（u=1）。
    这样从正面看，推起 / 下放的每一帧手肘都不会向两侧张成水平一线。小臂基本竖直，到顶端顺直。"""
    J = dict(J)
    t, f = tdir(J), fdir(J)
    for sd, sg in (('_r', 1), ('_l', -1)):
        lat = (0.0, 0.0, float(sg))
        w = _norm((-t[0], -t[1], float(sg)))
        a0, a1 = math.radians(-35), math.radians(85)
        d0 = _norm(_add(tuple(w[i] * math.cos(a0) for i in range(3)), f, math.sin(a0)))
        d1 = _norm(_add(tuple(w[i] * math.cos(a1) for i in range(3)), f, math.sin(a1)))
        dm = _norm(tuple(-t[i] * 0.6 + f[i] * 0.66 + lat[i] * 0.25 for i in range(3)))
        if u < 0.5:
            k = u / 0.5
            d = _norm(tuple(d0[i] * (1 - k) + dm[i] * k for i in range(3)))
        else:
            k = (u - 0.5) / 0.5
            d = _norm(tuple(dm[i] * (1 - k) + d1[i] * k for i in range(3)))
        el = _add(J['sh' + sd], d, SEG['uarm'])
        up = _norm((0, 1, -0.3 * sg * u))
        e = _norm(_add(tuple(up[i] * (1 - 0.6 * u) for i in range(3)), d, 0.6 * u))
        J['el' + sd], J['wr' + sd] = el, _add(el, e, SEG['farm'])
    return J


def ip_fix(q, anc, flare=False, deep=False):
    J = body(q, ('pelvis', IP_HP))
    J = legs_to(J, (IP_HP[0] + 46, 4, 22), (IP_HP[0] + 46, 4, -22), pole=(1, 1, 0))
    if not flare and not deep:
        return ip_arms45(J, q['u'])
    hr, hl = ip_targets(J, q['u'], deep)
    return arms_to(J, hr, hl, ip_pole(J, flare))


def ip_db(view):
    return lambda J: db_segs(J['wr_r'], (0, 0, 1), view) + db_segs(J['wr_l'], (0, 0, 1), view)


def ip_bench():
    a = math.radians(IP_INC)
    tip = (IP_H[0] - 96 * math.cos(a), IP_H[1] + 96 * math.sin(a), 0)
    s = pad3d(IP_H, tip, 14, (math.sin(a), math.cos(a), 0), 7)
    s += pad3d((IP_H[0] + 2, IP_H[1], 0), (IP_H[0] + 36, IP_H[1], 0), 14, (0, 1, 0), 7)
    mid = (IP_H[0] - 46 * math.cos(a), IP_H[1] + 46 * math.sin(a) - 7)
    s += [((IP_H[0] + 24, IP_H[1] - 7, 0), (IP_H[0] + 24, 0, 0)), ((IP_H[0] - 6, IP_H[1] - 7, 0), (IP_H[0] - 6, 0, 0)),
          ((mid[0], mid[1], 0), (mid[0] + 10, 0, 0)), ((IP_H[0] - 80, 0, 0), (IP_H[0] + 40, 0, 0)),
          ((IP_H[0] - 80, 0, -22), (IP_H[0] - 80, 0, 22)), ((IP_H[0] + 40, 0, -22), (IP_H[0] + 40, 0, 22))]
    return s


def flat_press():
    """平凳与上斜共用双臂轨迹。肩、髋和头由同一水平面支撑。"""
    hp = ('pelvis', (0, 53, 0))
    base = dict(IP_BASE, torso=180, head=0)
    bench = pad3d((-92, 44, 0), (30, 44, 0), 15, (0, 1, 0), 6)
    for x in (-74, 20):
        bench.extend([((x, 38, 0), (x, 0, 0)), ((x, 0, -21), (x, 0, 21))])

    def pose(q, anchor):
        J = legs_to(body(q, anchor), (47, 4, 26), (47, 4, -26))
        return ip_arms45(J, q['u'])

    def back(view, x, y, scale=1):
        return prop3d(bench, view, x, y, scale, col=PROP if view == 'side' else PROP_LIGHT, w=3)

    down, up = dict(base, u=0), dict(base, u=1)
    fr, tot = timeline([(down, hp, 1, 0, '呼气'), (up, hp, 2, 0, '吸气')])
    Js = frames_to_J(fr, pose)
    a1 = anim_panel(Js, tot, 'side', 220, back=back('side', 220, GA, 1.45), s=1.45,
                    moving=ip_db('side'), breath_at=(14, 38))
    a2 = anim_panel(Js, tot, 'front', 210, gy=223, near=76, s=1.3,
                    back=back('front', 210, 223, 1.3), moving=ip_db('front'))

    def panel(J, view):
        side = view == 'side'
        x, y, scale = (117, GK, 1) if side else (105, 213, 1.12)
        s, points = draw(J, view, x, y, scale)
        return (floor(view, 8, 202, y, X0=x, near=76, s=scale) + back(view, x, y, scale)
                + still(ip_db(view)(J), view, x, y, scale) + s), points

    lo, hi = pose(full(down), hp), pose(full(up), hp)
    k1, _ = panel(lo, 'side')
    k2, _ = panel(hi, 'front')
    k2 += arrow((30, 143), (30, 95)) + arrow((180, 143), (180, 95))
    # 错误姿势也保持前臂竖直，用肩部外展和肘的高度区分。
    def bad(flare):
        J = dict(lo)
        for sd, sign in (('_r', 1), ('_l', -1)):
            d = (0, 0, sign) if flare else _norm((0.3, -1, 0.3 * sign))
            J['el' + sd] = _add(J['sh' + sd], d, SEG['uarm'])
            J['wr' + sd] = _add(J['el' + sd], (0, 1, 0), SEG['farm'])
        return J

    k3, points = panel(bad(True), 'front')
    k3 += cross(178, 62) + guide(points['el_r'], points['el_l'], col=ACC)
    k4, _ = panel(bad(False), 'side')
    k4 += cross(178, 62)
    return sheet('哑铃平板卧推', [('侧面', a1), ('从脚那头看', a2)],
                 [('平凳支撑头、背、臀', k1), ('推起时哑铃靠近不碰', k2),
                  ('错误：手肘完全外展', k3), ('错误：下放太深', k4)],
                 [('准备', [(1, '只在 B2 可调凳被占且现场条件通过时使用。重新从轻选重，两侧留空，需要协助时有人在旁'),
                          (2, '坐在凳端，哑铃立在大腿上。边躺下边用膝盖把铃送到胸口两侧，双脚踩实')]),
                  ('做法', [(3, '肩胛骨往后往下收，手肘约 45° 张开。双手同时推起，再慢慢下放到胸口高度'),
                          (4, '不练到力竭。做完收回胸口，抬膝让铃落回大腿，借势坐起')]),
                  ('呼吸节奏', '呼气，推起约 1 秒 → 吸气，下放约 2 秒，不憋气。')],
                 note='组次、现场核对和停练条件见本版第七章。')


def incline_press():
    keys = [(dict(IP_BASE, u=0.0), ('pelvis', IP_HP), 1.0, 0.4, '呼气'), (dict(IP_BASE, u=1.0), ('pelvis', IP_HP), 2.0, 0.3, '吸气')]
    fr, tot = timeline(keys)
    Js = frames_to_J(fr, ip_fix)
    bench = ip_bench()
    XS, XF = 230, 210

    def bench_v(view, X0, GY, s=1.0):
        return prop3d(bench, view, X0, GY, s, col=PROP if view == 'side' else PROP_LIGHT, w=3)
    a1 = anim_panel(Js, tot, 'side', XS, back=bench_v('side', XS, GA), moving=ip_db('side'), breath_at=(14, 38))
    GF = 228
    a2 = anim_panel(Js, tot, 'front', XF, back=bench_v('front', XF, GF), moving=ip_db('front'), gy=GF, near=72)
    lo, hi = ip_fix(full(dict(IP_BASE, u=0.0)), None), ip_fix(full(dict(IP_BASE, u=1.0)), None)
    X, S = 128, 0.9
    s, P = draw(lo, 'side', X, GK, S)
    c = P2(along(lo, 46, 9, 0), 'side', X, GK, S)
    k1 = (floor('side', 8, 202, GK) + bench_v('side', X, GK, S) + still(ip_db('side')(lo), 'side', X, GK, S) + s
          + guide((c[0] - 6, c[1]), (c[0] + 40, c[1])) + mk((P['pelvis'][0] + 2, P['pelvis'][1] + 30), 2)
          + mk((P['wr_r'][0] + 24, P['wr_r'][1] - 4), 5))
    XF2, GKF = 105, 216
    g, _ = draw(lo, 'front', XF2, GKF, S, ghost=True)
    s, P = draw(hi, 'front', XF2, GKF, S)
    k2 = (floor('front', 8, 202, GKF, X0=XF2, near=72, s=S) + bench_v('front', XF2, GKF, S)
          + still(ip_db('front')(lo), 'front', XF2, GKF, S, ghost=True) + g + still(ip_db('front')(hi), 'front', XF2, GKF, S) + s
          + arrow((30, 150), (30, 100)) + arrow((180, 150), (180, 100)) + mk((P['wr_l'][0] + 26, P['wr_l'][1] - 6), 4))
    bad = ip_fix(full(dict(IP_BASE, u=0.0)), None, flare=True)
    s, P = draw(bad, 'front', XF2, GKF, S)
    k3 = (floor('front', 8, 202, GKF, X0=XF2, near=72, s=S) + bench_v('front', XF2, GKF, S) + still(ip_db('front')(bad), 'front', XF2, GKF, S) + s
          + cross(175, 62) + guide(P['el_r'], P['el_l'], col=ACC) + mk((P['el_l'][0] + 4, P['el_l'][1] + 24), '!10'))
    deep = ip_fix(full(dict(IP_BASE, u=0.0)), None, deep=True)
    s, P = draw(deep, 'side', X, GK, S)
    k4 = (floor('side', 8, 202, GK) + bench_v('side', X, GK, S) + still(ip_db('side')(deep), 'side', X, GK, S) + s + cross(175, 62)
          + guide((c[0] - 6, c[1]), (c[0] + 40, c[1]), col=ACC) + mk((P['wr_r'][0] + 24, P['wr_r'][1] + 8), '!11'))
    register('gym-incline-press', Js, tot, ['side', 'front'],
             {v: (lambda J, v, X0, GY, s: bench_v(v, X0, GY, s) + still(ip_db(v)(J), v, X0, GY, s)) for v in ('side', 'front')})
    return sheet('上斜哑铃卧推', [('侧面', a1), ('正面（从脚那头看）', a2)],
                 [('下放：哑铃和胸口一样高', k1), ('推起：两个哑铃靠近', k2), ('错误：手肘张成一条直线', k3), ('错误：下放太深', k4)],
                 [('准备', [(1, '凳子调到 30–45°；按"卧推上铃"躺下：哑铃立在大腿上，边躺边用膝盖顶到胸口两侧'),
                          (2, '背和屁股贴住凳子，双脚踩实地面'),
                          (3, '肩胛骨往后往下收')]),
                  ('做法', [(4, '向上推，两个哑铃靠近但不相撞'),
                          (5, '慢慢下放到哑铃大约和胸口一样高就停，感觉胸口被拉开'),
                          (6, '手肘约 45° 张开，哑铃在胸部两侧（不要 90° 平举）'),
                          (7, '做完按"卧推下铃"：哑铃收到胸口，抬膝让哑铃落回大腿，借势坐起')]),
                  ('要点', [(8, '两个哑铃同时上下、一样高（请人从头顶方向看或录像）'), (9, '练到：上胸、前肩')]),
                  ('常见错误', [('!10', '手肘完全外展成一条直线（伤肩） → 手肘往身体收到约 45°'),
                            ('!11', '下放太深，哑铃低过胸口很多 → 到胸口高度就停'),
                            ('!12', '靠背调太陡 → 超过 45° 就成肩推了，调回 30–45°')]),
                  ('呼吸节奏', '呼气，推起约 1 秒 → 吸气，下放到胸口高度约 2 秒；不憋气。')],
                 note='不要练到推不动；万一推不动，把哑铃向身体两侧松手落地，不要往胸口放，松手前先看一眼旁边有没有人。'
                      '肩前侧疼：手肘再往身体收、下放浅一点；还疼换器械推胸用轻重量。'), Js


# ================================================================ B3 坐姿哑铃肩推
SP_HP = (0.0, 54.0, 0.0)
SP_T = 92
SP_BASE = dict(torso=SP_T, head=0, thigh=-4, shin=-94, foot_out=8)


def sp_targets(J, u, low=False):
    sh_r, sh_l = J['sh_r'], J['sh_l']
    ey = J['head'][1] - 2 if not low else sh_r[1] - 16
    bot_r, bot_l = (sh_r[0] + 7, ey, 36), (sh_l[0] + 7, ey, -36)
    top_r, top_l = (sh_r[0] + 9, sh_r[1] + 57, 17), (sh_l[0] + 9, sh_l[1] + 57, -17)
    lerp = lambda a, b: tuple(a[i] + (b[i] - a[i]) * u for i in range(3))   # noqa: E731
    return lerp(bot_r, top_r), lerp(bot_l, top_l)


def sp_fix(q, anc, hp=SP_HP, low=False):
    J = body(q, ('pelvis', hp))
    J = legs_to(J, (hp[0] + 42, 4, 20), (hp[0] + 42, 4, -20))
    hr, hl = sp_targets(J, q['u'], low)
    return arms_to(J, hr, hl, (0.4, -1, 0.9))


def sp_db(view):
    return lambda J: db_segs(J['wr_r'], (0, 0, 1), view) + db_segs(J['wr_l'], (0, 0, 1), view)


def sp_bench():
    t = (math.cos(math.radians(96)), math.sin(math.radians(96)), 0)
    bk = (-t[1], t[0], 0)
    p0 = _add(_add(SP_HP, bk, 9), t, -4)
    s = pad3d(p0, _add(p0, t, 96), 16, (-bk[0], -bk[1], 0), 7)
    s += pad3d((SP_HP[0] - 16, SP_HP[1] - 9, 0), (SP_HP[0] + 22, SP_HP[1] - 9, 0), 16, (0, 1, 0), 7)
    s += [((SP_HP[0] + 14, SP_HP[1] - 16, 0), (SP_HP[0] + 14, 0, 0)), ((SP_HP[0] - 12, SP_HP[1] - 16, 0), (SP_HP[0] - 18, 0, 0)),
          ((-50, 0, 0), (40, 0, 0)), ((-50, 0, -22), (-50, 0, 22)), ((40, 0, -22), (40, 0, 22))]
    return s


def seated_press():
    keys = [(dict(SP_BASE, u=0.0), ('pelvis', SP_HP), 1.0, 0.4, '呼气'), (dict(SP_BASE, u=1.0), ('pelvis', SP_HP), 2.0, 0.3, '吸气')]
    fr, tot = timeline(keys)
    Js = frames_to_J(fr, sp_fix)
    bench = sp_bench()

    def bench_v(view, X0, GY, s=1.0):
        return prop3d(bench, view, X0, GY, s, col=PROP, w=3)
    XS, XF = 205, 210
    a1 = anim_panel(Js, tot, 'side', XS, back=bench_v('side', XS, GA), moving_front=sp_db('side'), breath_at=(14, 38))
    a2 = anim_panel(Js, tot, 'front', XF, back=bench_v('front', XF, GA), moving=sp_db('front'))
    lo, hi = sp_fix(full(dict(SP_BASE, u=0.0)), None), sp_fix(full(dict(SP_BASE, u=1.0)), None)
    XF2, S = 105, 0.85
    s, P = draw(lo, 'front', XF2, GK, S)
    k1 = (floor('front', 8, 202, GK, X0=XF2, s=S) + bench_v('front', XF2, GK, S) + still(sp_db('front')(lo), 'front', XF2, GK, S) + s
          + guide((P['head'][0] - 52, P['head'][1]), (P['head'][0] + 52, P['head'][1]))
          + mk((P['wr_l'][0] + 22, P['wr_l'][1] - 14), 4) + mk((P['pelvis'][0] + 30, P['pelvis'][1] - 30), 3))
    X = 92
    g, _ = draw(lo, 'side', X, GK, S, ghost=True)
    s, P = draw(hi, 'side', X, GK, S)
    k2 = (floor('side', 8, 202, GK) + bench_v('side', X, GK, S) + g + still(sp_db('side')(lo), 'side', X, GK, S, ghost=True)
          + s + still(sp_db('side')(hi), 'side', X, GK, S)
          + arrow((P['wr_r'][0] + 26, P['wr_r'][1] + 52), (P['wr_r'][0] + 26, P['wr_r'][1] + 4)) + mk((P['wr_r'][0] + 26, P['wr_r'][1] - 12), 5)
          + mk((P['pelvis'][0] - 28, P['pelvis'][1] - 20), 7))
    hp2 = (20.0, 52.0, 0.0)
    J = body(full(dict(SP_BASE, u=1.0, torso=110, head=-6)), ('pelvis', hp2))
    J = legs_to(J, (hp2[0] + 44, 4, 20), (hp2[0] + 44, 4, -20))
    J = arms_to(J, (J['sh_r'][0] + 22, J['sh_r'][1] + 53, 17), (J['sh_l'][0] + 22, J['sh_l'][1] + 53, -17), (0.4, -1, 0.9))
    s, P = draw_c(J, 'side', X, GK, S, bulge=-7)
    gap = P2(along(J, 18, -10, 0), 'side', X, GK, S)
    k3 = (floor('side', 8, 202, GK) + bench_v('side', X, GK, S) + s + still(sp_db('side')(J), 'side', X, GK, S) + cross(175, 62)
          + mk((gap[0] - 22, gap[1] + 4), '!9'))
    low = sp_fix(full(dict(SP_BASE, u=0.0)), None, low=True)
    s, P = draw(low, 'front', XF2, GK, S)
    shy = P['sh_r'][1]
    k4 = (floor('front', 8, 202, GK, X0=XF2, s=S) + bench_v('front', XF2, GK, S) + still(sp_db('front')(low), 'front', XF2, GK, S) + s
          + cross(175, 62) + guide((P['head'][0] - 56, shy), (P['head'][0] + 56, shy), col=ACC)
          + mk((P['wr_l'][0] + 22, P['wr_l'][1] + 10), '!10'))
    register('gym-seated-press', Js, tot, ['side', 'front'],
             {v: (lambda J, v, X0, GY, s: bench_v(v, X0, GY, s) + still(sp_db(v)(J), v, X0, GY, s)) for v in ('side', 'front')})
    return sheet('坐姿哑铃肩推', [('侧面', a1), ('正面', a2)],
                 [('起始：哑铃在耳朵两侧', k1), ('推到头顶稍前方', k2), ('错误：仰躺借力推', k3), ('错误：哑铃低过肩膀', k4)],
                 [('准备', [(1, '靠背调到接近垂直（一般是最高一档或倒数第二档）'),
                          (2, '按"肩推上铃"：哑铃立在大腿上，用膝盖一顶，一次送一个到肩膀高度'),
                          (3, '坐直、背贴靠垫，掌心朝前'),
                          (4, '哑铃在耳朵两侧，手肘略微前倾（不要完全打开成一条线）')]),
                  ('做法', [(5, '向上推到手臂伸直，哑铃在头顶稍前方'), (6, '慢慢降回耳侧（哑铃大约和耳朵、下巴差不多高）')]),
                  ('要点', [(7, '腰和靠背之间不能有大空隙（塞得进一个拳头就是往后仰了）'), (8, '练到：肩')]),
                  ('常见错误', [('!9', '仰躺借力推（变成上斜卧推） → 坐直，背贴靠垫'),
                            ('!10', '下放时手肘掉到身后、哑铃低过肩膀 → 手肘在哑铃正下方，降到耳侧就停'),
                            ('!11', '耸肩 → 肩膀往下沉，离耳朵远一点')]),
                  ('呼吸节奏', '呼气，推起约 1 秒 → 吸气，降回耳侧约 2 秒；不憋气。')],
                 note='这个动作比想象中重，从轻的开始。做不了：换轻一档，或两只手交替推。'
                      '肩疼：掌心改成相对（像端着两杯水）、只下放到额头高度就停（幅度缩短）；还疼换侧平举用轻重量，或今天不做。'), Js


# ================================================================ B5 绳索下压
PD_Z = 19
PD_ANK = ('ankle_r', (0, 4, PD_Z))
PD_TX = 94.0                                # 龙门架配重塔
PD_PUL = (PD_TX - 14, 176.0, 0.0)           # 最高处的滑轮
PD_ST = plant(dict(torso=82, head=-6, thigh=-88, thigh_ab=4, shin=-92, foot_out=10,
                   uarm=-96, uarm_ab=3, farm=22, farm_ab=-16), 'shin_ab', PD_Z)
PD_EN = dict(PD_ST, farm=-90, farm_ab=-16)


def pd_bar(J):
    wr, wl = J['wr_r'], J['wr_l']
    return ((wr[0], wr[1], wr[2] + 8), (wl[0], wl[1], wl[2] - 8))


def pd_make(view):
    def make(J):
        a, b = pd_bar(J)
        m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 0.0)
        cable = [(PD_PUL, m, PROP, 2)]
        if view in ('side', 'lside'):
            return cable + [(a, _add(a, (0.01, 0, 0)), DBC, 9)]
        return cable + [(a, b, DBC, 5)]
    return make


def pd_tower(view, X0, GY, s=1.0):
    col = PROP if view == 'side' else PROP_LIGHT
    t = stack3d(PD_TX, h=188, half_w=18, depth=22)
    t += [((PD_TX - 11, 182, 0), (PD_PUL[0], 182, 0)), ((PD_PUL[0], 182, 0), (PD_PUL[0], PD_PUL[1] + 6, 0))]
    o = prop3d(t, view, X0, GY, s, col=col, w=3)
    p = P2(PD_PUL, view, X0, GY, s)
    o += '<circle cx="%.1f" cy="%.1f" r="%.1f" fill="#fff" stroke="%s" stroke-width="3"/>' % (p[0], p[1], 6 * s, col)
    return o


def pushdown():
    fr, tot = timeline([(PD_ST, PD_ANK, 1.0, 0.4, '呼气'), (PD_EN, PD_ANK, 2.0, 0.5, '吸气', '把气呼完')])
    Js = frames_to_J(fr)
    XS, XQ, SQ, GQ = 160, 195, 0.85, 228
    a1 = anim_panel(Js, tot, 'side', XS, back=pd_tower('side', XS, GA), moving=pd_make('side'), breath_at=(14, 38))
    a2 = anim_panel(Js, tot, 'q34', XQ, back=pd_tower('q34', XQ, GQ, SQ), moving=pd_make('q34'), s=SQ, gy=GQ, near=110)
    st, en = body(PD_ST, PD_ANK), body(PD_EN, PD_ANK)
    X = 70
    s, P = draw(st, 'side', X, GK)
    k1 = (floor('side', 8, 202, GK) + pd_tower('side', X, GK) + still(pd_make('side')(st), 'side', X, GK) + s
          + mk((P['toe_r'][0] + 20, GK - 14), 2) + mk((P['el_r'][0] - 22, P['el_r'][1] + 2), 5)
          + mk((P['wr_r'][0] - 6, P['wr_r'][1] - 22), 4))
    g, _ = draw(st, 'side', X, GK, ghost=True)
    s, P = draw(en, 'side', X, GK)
    w0 = P2(st['wr_r'], 'side', X, GK)
    k2 = (floor('side', 8, 202, GK) + pd_tower('side', X, GK) + g + still(pd_make('side')(en), 'side', X, GK) + s
          + arrow((w0[0] + 12, w0[1] + 4), (P['wr_r'][0] + 14, P['wr_r'][1] - 2), curve=-14)
          + mk((P['wr_r'][0] + 22, P['wr_r'][1] + 6), 6) + guide(P['sh_r'], P['el_r']))
    sw = body(dict(PD_ST, uarm=-58, farm=-40), PD_ANK)
    s, P = draw(sw, 'side', X, GK)
    e = P['el_r']
    k3 = (floor('side', 8, 202, GK) + pd_tower('side', X, GK) + draw(en, 'side', X, GK, ghost=True)[0]
          + still(pd_make('side')(sw), 'side', X, GK) + s + cross(40, 62)
          + arrow((e[0] - 6, e[1] + 16), (e[0] + 16, e[1] + 4), w=2.5) + arrow((e[0] + 16, e[1] + 4), (e[0] - 6, e[1] + 16), w=2.5)
          + mk((e[0] - 24, e[1] + 2), '!11'))
    ln = body(plant(dict(PD_ST, torso=50, head=-14, thigh=-78, shin=-100, uarm=-118, farm=-84), 'shin_ab', PD_Z), PD_ANK)
    XL = X - 16
    s, P = draw(ln, 'side', XL, GK)
    k4 = (floor('side', 8, 202, GK) + pd_tower('side', XL, GK) + still(pd_make('side')(ln), 'side', XL, GK) + s + cross(40, 62)
          + mk((P['chest'][0] - 6, P['chest'][1] - 30), '!12'))
    register('gym-pushdown', Js, tot, ['side', 'q34'],
             {v: (lambda J, v, X0, GY, s: pd_tower(v, X0, GY, s) + still(pd_make(v)(J), v, X0, GY, s)) for v in ('side', 'q34')})
    return sheet('绳索下压', [('侧面', a1), ('斜前方', a2)],
                 [('起始：双手握把在胸前', k1), ('只用小臂压到大腿前', k2), ('错误：大臂前后晃动', k3), ('错误：上身前倾往下压', k4)],
                 [('准备', [(1, '龙门架滑轮调到最高，挂直杆或绳索把手'),
                          (2, '面向器械，站在离它一小步的地方，双脚与肩同宽（或一前一后站稳）'),
                          (3, '上身微微前倾就够了'), (4, '双手握把在胸前，手腕保持直')]),
                  ('做法', [(5, '大臂夹紧身体两侧，全程不动'), (6, '只用小臂把把手压到大腿前'),
                          (7, '底部停半秒，感受上臂后侧（三头）收紧'), (8, '慢慢回到胸前')]),
                  ('要点', [(9, '侧面录像看：大臂一直贴着身体，没有前后动'), (10, '练到：三头（拜拜肉）')]),
                  ('常见错误', [('!11', '大臂前后晃动借力 → 大臂夹住身体，只动小臂'),
                            ('!12', '上身前倾、用身体的重量往下压 → 上身只微微前倾，减片')]),
                  ('呼吸节奏', '呼气，往下压约 1 秒 → 压到底停半秒，把气呼完 → 吸气，回到胸前约 2 秒；不憋气。')],
                 note='做不了：减片（龙门架的数字只看手感）。手肘疼：换绳索把手（掌心相对）、减片；还疼今天不做。'), Js


def _only_svg(fn):
    return lambda: fn()[0]


FIGS = {
    'gym-smith-squat': ('深蹲（史密斯机）', _only_svg(smith_squat)),
    'gym-rdl': ('罗马尼亚硬拉（哑铃）', _only_svg(rdl)),
    'gym-leg-press': ('腿举机', _only_svg(leg_press)),
    'gym-leg-curl': ('腿弯举', _only_svg(leg_curl)),
    'gym-calf-raise': ('站姿提踵', _only_svg(calf_raise)),
    'gym-chest-press': ('器械推胸（坐姿）', _only_svg(chest_press)),
    'gym-flat-press': ('哑铃平板卧推', flat_press),
    'gym-incline-press': ('上斜哑铃卧推', _only_svg(incline_press)),
    'gym-seated-press': ('坐姿哑铃肩推', _only_svg(seated_press)),
    'gym-pushdown': ('绳索下压', _only_svg(pushdown)),
}
