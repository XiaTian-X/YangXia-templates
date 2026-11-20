"""lower 组（v1.8）：下肢 + 核心动作示意图，3D 火柴人 + 两个视角动图。
多份模板共用（平板支撑、死虫式也用于健身房的模板）；图里文字不出现版本名，各版说法不同处写"以正文为准"。
只用 Python 标准库（兼容 Python 3.9）。"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from figures3d import *   # noqa: F401,F403
from figures3d import (_add, _sub, _len, _norm, _cross, _dot, _rot, _order, _color, _w, _near,  # noqa: F401
                       CHAINS, SHADED, SEG, HIP_W, project)
from figures import arrow, cross, label, OK, ACC, INK, FAR, PROP, GROUND   # noqa: F401

GA, GK = 250, 232          # 动图面板地面 y（面板高 270）/ 关键帧面板地面 y（面板高 250）
PEL0 = ('pelvis', (0, 0, 0))


# =====================================================================
# 本组小工具
# =====================================================================
def mid3(a, b, k=0.5):
    return tuple(a[i] + (b[i] - a[i]) * k for i in range(3))


def off(p, dx, dy):
    return (p[0] + dx, p[1] + dy)


def foot_back(toe, ang, z=None):
    """给脚尖位置和脚的矢状角（踝→脚尖），返回踝的位置。"""
    a = math.radians(ang)
    return (toe[0] - SEG['foot'] * math.cos(a), toe[1] - SEG['foot'] * math.sin(a), toe[2] if z is None else z)


def leg_to(J, side, ankle, pole, toe=None):
    """把一条腿的踝放到 ankle（膝朝 pole 方向弯）；给了 toe 就把脚尖也钉在那里。"""
    J = ik(J, 'leg' + side, ankle, pole)
    if toe is not None:
        J['toe' + side] = toe
    return J


def arm_to(J, side, wrist, pole):
    return ik(J, 'arm' + side, wrist, pole)


def hands_on_hips(J):
    """双手叉腰：手腕放在髋两侧稍上，手肘朝外、略朝后。"""
    for sd, sg in (('_r', 1), ('_l', -1)):
        p = J['pelvis']
        w = (p[0] + 3, p[1] + 9, p[2] + sg * (HIP_W + 7))
        J = arm_to(J, sd, w, (-0.35, 0.1, sg))
    return J


def bisect(f, lo, hi, it=30):
    """单调函数 f 的零点。"""
    flo = f(lo)
    for _ in range(it):
        m = (lo + hi) / 2
        fm = f(m)
        if (fm > 0) == (flo > 0):
            lo, flo = m, fm
        else:
            hi = m
    return (lo + hi) / 2


def draw2(J, view, X0, GY, s=1.0, ghost=False, near=None, bend=None):
    """和库里的 draw() 一样，只是可以让躯干中段鼓出去（bend = 3D 偏移向量），
    用来画"弓背 / 塌腰 / 拱腰"这类错误姿势。"""
    if not bend:
        return draw(J, view, X0, GY, s, ghost=ghost, near=near)
    J = dict(J)
    J['_bk'] = _add(mid3(J['pelvis'], J['chest'], 0.5), bend)
    P = project(J, view, X0, GY, s)
    near = near or _near(view, J)
    op = ' opacity="0.28"' if ghost else ''
    o = ['<g%s fill="none" stroke-linecap="round" stroke-linejoin="round">' % op]
    for c in _order(view, near):
        names = CHAINS[c] if c != 'trunk' else ['pelvis', '_bk', 'chest', 'neck']
        pts = ' '.join('%.1f,%.1f' % P[n] for n in names)
        if c == 'trunk':
            a, b, e = P['pelvis'], P['_bk'], P['chest']
            cx, cy = 2 * b[0] - (a[0] + e[0]) / 2, 2 * b[1] - (a[1] + e[1]) / 2
            o.append('<path d="M%.1f,%.1f Q%.1f,%.1f %.1f,%.1f L%.1f,%.1f" stroke="%s" stroke-width="%.1f"/>'
                     % (a[0], a[1], cx, cy, e[0], e[1], P['neck'][0], P['neck'][1], _color(c, view, near), _w(c, s)))
        else:
            o.append('<polyline points="%s" stroke="%s" stroke-width="%.1f"/>' % (pts, _color(c, view, near), _w(c, s)))
    for w in ('wr_l', 'wr_r'):
        col = FAR if (view in SHADED and not w.endswith(near)) else INK
        o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="%s" stroke="none"/>' % (P[w][0], P[w][1], 4.5 * min(s, 1), col))
    h, f = P['head'], P['face']
    o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="#fff" stroke="%s" stroke-width="5"/>' % (h[0], h[1], SEG['head'] * s, INK))
    o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="%s" stroke="none"/>' % (f[0], f[1], 2.6 * min(s, 1), INK))
    o.append('</g>')
    return '\n'.join(o), P


def pt(J, name, view, X0, GY, s=1.0):
    """单个关节（或任意 3D 点）投影到面板坐标。"""
    v = J[name] if isinstance(name, str) else name
    return project({'a': v}, view, X0, GY, s)['a']


def gap_mark(top, bot, text, col=OK, dx=0):
    """竖直小尺子：从 top 到 bot（面板坐标），旁边写字（如"一拳"）。"""
    x = top[0] + dx
    return ('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="2"/>' % (x, top[1], x, bot[1], col)
            + '<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="2"/>' % (x - 5, top[1], x + 5, top[1], col)
            + '<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="2"/>' % (x - 5, bot[1], x + 5, bot[1], col)
            + label(x + 8, (top[1] + bot[1]) / 2 + 4, text, col, 12))


def zwall3d(z, x1, x2, h=170):
    """身体侧面的一面墙（平面 z = z），边框 + 几条斜纹。"""
    s = [((x1, 0, z), (x1, h, z)), ((x2, 0, z), (x2, h, z)), ((x1, h, z), (x2, h, z)), ((x1, 0, z), (x2, 0, z))]
    for k in range(1, 5):
        x = x1 + (x2 - x1) * k / 5
        s.append(((x, h * 0.55, z), (x - 14, h * 0.55 - 14, z)))
    return s


def xwall3d(x, h=190, half_w=60, zc=0):
    """面前或身后的墙（平面 x = x），边框 + 几条斜纹（侧面看是一条竖线）。"""
    s = [((x, 0, zc - half_w), (x, h, zc - half_w)), ((x, 0, zc + half_w), (x, h, zc + half_w)),
         ((x, h, zc - half_w), (x, h, zc + half_w)), ((x, 0, zc - half_w), (x, 0, zc + half_w))]
    for k in range(1, 4):
        z = zc - half_w + 2 * half_w * k / 4
        s.append(((x, h * 0.6, z), (x, h * 0.6 - 16, z - 16)))
    return s


def sofa3d(front_x, seat_h=42, depth=56, half_w=46, back_h=78, zc=0):
    """沙发：座面前沿在 x = front_x，人背对沙发（沙发在 -x 方向）。"""
    fx, bx = front_x, front_x - depth
    s = box3d(bx, fx, 0, seat_h, zc - half_w, zc + half_w)
    s += box3d(bx - 14, bx, 0, back_h, zc - half_w, zc + half_w)
    return s


def side_wall_svg(view, X0, GY, x, top=40):
    """侧面图里身前/身后的墙：一条竖线 + 斜纹（和 v1.7 一样的画法）。"""
    P = project({'a': (x, 0, 0)}, view, X0, GY)['a']
    o = '<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="4"/>' % (P[0], top, P[0], GY, PROP)
    sgn = 1 if view == 'side' else -1
    for y in range(int(top) + 10, int(GY), 14):
        o += '<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="%s" stroke-width="2"/>' % (P[0], y, P[0] + sgn * 8, y - 8, GROUND)
    return o


def anim_panel(Js, tot, view, X0, props=(), s=1.0, near=None, fl=True, extra='', GY=GA, fnear=40, ffar=-60, breath=None):
    """上排动图面板：地面 + 道具 + 动画 + 角标。props = [(线段, 颜色)]。"""
    o = ''
    if fl:
        o += floor(view, 20, 400, GY, X0=X0, s=s, near=fnear, far=ffar) if view != 'side' else floor('side', 20, 400, GY)
    for segs, col in props:
        o += prop3d(segs, view, X0, GY, s=s, col=col)
    o += animate(Js, tot, view, X0, GY, s=s, near=near, breath_at=breath) + extra + play_badge(355, 26)
    return o


def kfloor(view, X0, s=1.0, x1=8, x2=202, fnear=40, ffar=-60, GY=GK):
    if view == 'top':
        return ''
    return floor(view, x1, x2, GY, X0=X0, s=s, near=fnear, far=ffar) if view != 'side' else floor('side', x1, x2, GY)


def clip(inner, cid, x=6, y=36, w=198, h=206):
    """把关键帧内容裁在面板里（放大局部时用）。cid 要在整页唯一（同一页可能内嵌多张图）。"""
    return ('<clipPath id="%s"><rect x="%s" y="%s" width="%s" height="%s"/></clipPath>' % (cid, x, y, w, h)
            + '<g clip-path="url(#%s)">%s</g>' % (cid, inner))


def mirx(J):
    """前后镜像（x → -x）：用来换个方向看（比如侧撑"从头这边看"）。火柴人左右对称，镜像后看起来一样。"""
    return {k: (-v[0], v[1], v[2]) for k, v in J.items()}


# =====================================================================
# 1 徒手深蹲（直接沿用用户认可的参考实现）
# =====================================================================
STANCE = 19
ANK = ('ankle_r', (0, 4, STANCE))
SQ_UP = plant(dict(torso=90, uarm=0, farm=0, uarm_ab=4, farm_ab=0, thigh=-90, thigh_ab=6, shin=-90, foot_out=15), 'shin_ab', STANCE)
SQ_DN = plant(dict(torso=50, head=-14, uarm=-2, farm=-2, uarm_ab=4, farm_ab=0, thigh=-12, thigh_ab=16, shin=-116, foot_out=15),
              'shin_ab', STANCE)


def squat_build():
    fr, tot = timeline([(SQ_UP, ANK, 2.0, 0.6, '吸气', '自然呼吸'), (SQ_DN, ANK, 1.0, 0.4, '呼气')])   # 下蹲 2 秒，底部停一下，站起 1 秒
    Js = frames_to_J(fr)
    a1 = floor('side', 20, 400, GA) + animate(Js, tot, 'side', 205, GA, breath_at=(14, 38)) + play_badge(355, 26)
    a2 = floor('front', 20, 400, GA, X0=210) + animate(Js, tot, 'front', 210, GA) + play_badge(355, 26)
    up, dn = body(SQ_UP, ANK), body(SQ_DN, ANK)
    g, _ = draw(up, 'side', 120, GK, ghost=True)
    s, P = draw(dn, 'side', 120, GK)
    k1 = (floor('side', 10, 200, GK) + g + s + arrow((190, 80), (190, 150))
          + mk((P['pelvis'][0] - 18, P['pelvis'][1] + 4), 3) + mk((P['knee_r'][0] + 4, P['knee_r'][1] - 24), 5)
          + mk((P['toe_r'][0] + 20, GK - 14), 7))
    s, P = draw(dn, 'front', 105, GK)
    k2 = (floor('front', 10, 200, GK, X0=105) + s + guide(P['knee_r'], P['toe_r']) + guide(P['knee_l'], P['toe_l'])
          + mk((P['knee_l'][0] + 22, P['knee_l'][1] - 6), 4) + mk((P['ankle_l'][0] + 20, P['ankle_l'][1] + 2), 1))
    bad = plant(dict(SQ_DN, thigh_ab=-9), 'shin_ab', STANCE, lo=-10, hi=70)
    s, P = draw(body(bad, ANK), 'front', 105, GK)
    k3 = floor('front', 10, 200, GK, X0=105) + s + cross(175, 62) + mk((P['knee_l'][0] + 22, P['knee_l'][1] - 10), '!10')
    heel = body(dict(SQ_DN, foot=-38, torso=40, head=-24), ('toe_r', dn['toe_r']))
    s, P = draw(heel, 'side', 106, GK)
    k4 = floor('side', 10, 200, GK) + s + cross(175, 62) + mk((P['ankle_r'][0] - 16, P['ankle_r'][1] + 2), '!11')
    svg = sheet('徒手深蹲', [('侧面', a1), ('正面', a2)],
                [('侧面：蹲到大腿接近水平', k1), ('正面：膝盖对着脚尖', k2), ('错误：膝盖往里扣', k3), ('错误：脚跟离地', k4)],
                [('准备', [(1, '双脚比肩略宽，脚尖稍向外'), (2, '双手往前平伸（或在胸前轻握拳），帮助平衡')]),
                 ('做法', [(3, '屁股向后下坐，像要坐到身后的椅子上'), (4, '膝盖顺着脚尖的方向推出去'),
                         (5, '蹲到大腿接近与地面平行'), (6, '全脚掌踩稳，脚跟发力站起来，站直')]),
                 ('要点', [(7, '整只脚踩实，重心在脚掌中间偏脚跟'), (8, '胸口朝前，背挺直，不弯腰低头'),
                         (9, '膝盖稍微超过脚尖没关系，只要脚跟不离地、膝盖对着脚尖')]),
                 ('常见错误', [('!10', '膝盖往里扣 → 站起时想着膝盖往小脚趾方向推'),
                           ('!11', '脚跟离地 → 重心放回脚掌中间，先蹲浅一点'),
                           ('!12', '蹲得太浅 → 身后放把椅子当目标，屁股碰到椅面再起')]),
                 ('呼吸节奏', '吸气，下蹲约 2 秒 → 呼气，站起约 1 秒；不憋气。下放放慢到 3 秒的那一级，吸气数满 3 秒；底部停住时自然呼吸（什么时候用哪一级，以正文为准）。')],
                note='太难：先做坐椅深蹲——身后放一把椅背靠墙的椅子，屁股轻轻碰到椅面就站起来，不坐实。膝盖前面疼：只蹲到不疼的深度。')
    return svg, [(Js, ['side', 'front'])]


# =====================================================================
# 2 原地分腿蹲（右腿在前 = 近侧；左腿在后）
# =====================================================================
SS_FA = (0, 4, 11)                 # 前脚踝（钉住）
SS_BT = (-84, 1.5, -11)            # 后脚脚尖（钉住）


def ss_fix(q, anc):
    """骨盆按参数放好，前腿踝、后脚脚尖钉在地上；后脚跟抬起的角度 _bf。"""
    J = body(q, ('pelvis', (q['_px'], q['_py'], 0)))
    J = leg_to(J, '_r', SS_FA, (1, 0.05, 0.08))
    bt = q.get('_bt', SS_BT)
    J = leg_to(J, '_l', foot_back(bt, q['_bf']), (0.35, -1, -0.05), toe=bt)
    if q.get('_hips', 1):
        J = hands_on_hips(J)
    return J


SS_TOP = dict(torso=86, head=-2, _px=-38, _py=78, _bf=-42, foot_out=6, foot_out_l=4)


def _ss_bottom():
    def f(py):
        J = ss_fix(full(dict(SS_TOP, torso=82, _py=py, _bf=-64)), None)
        return J['knee_l'][1] - 11          # 后膝离地约一拳
    py = bisect(f, 40, 75)
    return dict(SS_TOP, torso=82, head=-4, _py=py, _bf=-64)


SS_BOT = _ss_bottom()


def split_squat_build():
    fr, tot = timeline([(SS_TOP, PEL0, 2.0, 0.5, '吸气', '自然呼吸'), (SS_BOT, PEL0, 1.0, 0.3, '呼气')])   # 下放 2 秒，站起 1 秒
    Js = frames_to_J(fr, ss_fix)
    a1 = anim_panel(Js, tot, 'side', 250, breath=(14, 38))
    a2 = anim_panel(Js, tot, 'front', 210)
    top, bot = ss_fix(full(SS_TOP), None), ss_fix(full(SS_BOT), None)
    X = 135
    g, _ = draw(top, 'side', X, GK, ghost=True)
    s, P = draw(bot, 'side', X, GK)
    kb = P['knee_l']
    k1 = (kfloor('side', X) + g + s + arrow((196, 70), (196, 130))
          + gap_mark((kb[0], kb[1] + 5), (kb[0], GK - 2), '', dx=0) + label(kb[0] - 46, kb[1] - 8, '一拳', OK, 12)
          + mk((P['pelvis'][0] + 2, P['pelvis'][1] - 26), 4) + mk((kb[0] - 14, kb[1] - 26), 5)
          + mk((P['neck'][0] + 22, P['neck'][1] + 14), 9))
    X = 105
    s, P = draw(bot, 'front', X, GK)
    k2 = (kfloor('front', X) + s + guide(P['knee_r'], P['toe_r'])
          + guide((P['ankle_r'][0], GK + 2), (P['ankle_r'][0], 150), col=GROUND)
          + guide((P['toe_l'][0], GK + 2), (P['toe_l'][0], 150), col=GROUND)
          + mk((P['knee_r'][0] - 22, P['knee_r'][1] - 4), 8) + mk(((P['ankle_r'][0] + P['toe_l'][0]) / 2, GK + 8), 2))
    # 错误 1：两脚踩在一条线上（正面看两脚重叠、身体晃）
    narrow = dict(SS_BOT, lean=-6, _bt=(SS_BT[0], SS_BT[1], 1))
    J = ss_fix(full(narrow), None)
    J = leg_to(J, '_r', (0, 4, -1), (1, 0.05, 0.0))
    s, P = draw(J, 'front', X, GK)
    k3 = (kfloor('front', X) + s + cross(175, 62)
          + guide((P['ankle_r'][0], GK + 4), (P['ankle_r'][0], GK - 34), col=ACC)
          + mk((P['ankle_r'][0] + 24, GK - 30), '!11'))
    # 错误 2：前脚跟抬起（步子太小，膝盖冲到脚尖前面）
    ft = (SS_FA[0] - 22, 1.5, 11)
    J = body(full(dict(SS_BOT, torso=80, head=-6)), ('pelvis', (SS_BOT['_px'] - 2, SS_BOT['_py'] + 12, 0)))
    J = leg_to(J, '_r', foot_back(ft, -34), (1, 0.05, 0.08), toe=ft)
    J = leg_to(J, '_l', foot_back(SS_BT, -64), (0.35, -1, -0.05), toe=SS_BT)
    J = hands_on_hips(J)
    s, P = draw(J, 'side', 140, GK)
    k4 = kfloor('side', 140) + s + cross(175, 62) + mk((P['ankle_r'][0] + 14, P['ankle_r'][1] - 18), '!12')
    svg = sheet('原地分腿蹲', [('侧面', a1), ('正面', a2)],
                [('侧面：后膝离地约一拳', k1), ('正面：两脚左右分开', k2), ('错误：两脚踩在一条线上', k3), ('错误：前脚跟抬起', k4)],
                [('准备', [(1, '站直，一只脚往前迈一大步，后脚脚跟抬起、前脚掌踩地'),
                         (2, '两脚左右分开约一拳宽，像站在两条铁轨上'),
                         (3, '手叉腰；站不稳就一只手扶墙或椅背')]),
                 ('做法', [(4, '吸气，身体垂直往下沉，后膝朝地面落'), (5, '落到后膝离地约一拳就停，轻轻落，不砸地'),
                         (6, '呼气，前脚整只脚踩实，发力站回（前膝不用伸直）'), (7, '做完这一侧，再换腿')]),
                 ('要点', [(8, '前膝对着前脚尖的方向，别往里倒'), (9, '重心偏前腿；上身基本直立（允许一点点自然前倾），别弯腰、别往前扑'),
                         (10, '练哪里：大腿前侧和臀部，前腿出大部分力')]),
                 ('常见错误', [('!11', '两脚踩在一条线上、站不稳 → 左右再分开一点'),
                           ('!12', '前脚跟抬起来 → 步子再迈大一点'),
                           ('!13', '后膝"砸"地 → 放慢，后膝下可垫条毛巾'),
                           ('!14', '前膝往里倒 → 想着前膝往小脚趾方向推')]),
                 ('呼吸节奏', '吸气，身体往下沉约 2 秒（第 3 周起放慢到 3 秒）→ 呼气，发力站回约 1 秒；不憋气。')],
                note='太难：扶着墙或椅背做，或者只蹲一半深度。前膝疼：步子迈大一点、蹲浅一点；还疼就按正文换动作。穿鞋或光脚踩垫子，只穿袜子会滑。')
    return svg, [(Js, ['side', 'front'])]


# =====================================================================
# 3 分腿蹲第 2 级：后脚搭矮凳（左手扶左侧的墙）
# =====================================================================
ST_H = 26                                   # 矮凳高（20–30cm）
ST_X = (-92, -62)                           # 凳面前后范围
ST_FA = (0, 4, 11)
ST_BA = (-72, ST_H + 5, -11)                # 后脚踝（脚背搭在凳面上）
ST_BT = (-86, ST_H + 2, -11)                # 后脚脚尖（朝后）
ST_WZ = -48                                 # 左侧的墙
ST_HAND = (2, 108, ST_WZ + 3)             # 左手扶墙的位置


def st_fix(q, anc):
    J = body(q, ('pelvis', (q['_px'], q['_py'], 0)))
    J = leg_to(J, '_r', ST_FA, (1, 0.05, 0.08))
    J = leg_to(J, '_l', (q['_lax'], q['_lay'], -11), (q['_pole'], -1, -0.05))
    a = math.radians(q['foot_l'])
    J['toe_l'] = _add(J['ankle_l'], (math.cos(a), math.sin(a), 0), SEG['foot'])
    J = arm_to(J, '_l', ST_HAND, (-0.3, -1, -0.3))
    return J


ST_STAND = dict(torso=90, uarm=-90, farm=-90, uarm_ab=6, _px=-1, _py=91, _lax=-2, _lay=4, foot_l=0, _pole=1, foot_out=6)
ST_LIFT = dict(ST_STAND, torso=86, _px=-18, _py=84, _lax=-48, _lay=44, foot_l=200, _pole=1)
ST_ON = dict(ST_STAND, torso=84, head=-2, _px=-30, _py=82, _lax=ST_BA[0], _lay=ST_BA[1], foot_l=192, _pole=0.4)
ST_DN = dict(ST_ON, torso=80, head=-4, _py=56, _pole=0.2)
ST_DOWN1 = dict(ST_LIFT)


def stool_build():
    keys = [(ST_STAND, PEL0, 1.2, 0.6, '自然呼吸', '自然呼吸'), (ST_LIFT, PEL0, 0.8, 0.0, '自然呼吸'),
            (ST_ON, PEL0, 2.0, 0.4, '吸气', '自然呼吸'), (ST_DN, PEL0, 1.0, 0.3, '呼气'),
            (ST_ON, PEL0, 0.8, 0.4, '自然呼吸', '自然呼吸'), (ST_DOWN1, PEL0, 1.0, 0.0, '自然呼吸')]
    fr, tot = timeline(keys)
    Js = frames_to_J(fr, st_fix)
    stool = box3d(ST_X[0], ST_X[1], 0, ST_H, -27, 5)
    wall = zwall3d(ST_WZ, -106, 44, 150)
    a1 = anim_panel(Js, tot, 'side', 250, props=[(wall, PROP_LIGHT), (stool, PROP)], breath=(14, 38))
    a2 = anim_panel(Js, tot, 'q34', 215, props=[(wall, PROP_LIGHT), (stool, PROP)])
    st, lift, on, dn = [st_fix(full(k), None) for k in (ST_STAND, ST_LIFT, ST_ON, ST_DN)]
    X = 140
    pr = prop3d(wall, 'side', X, GK, col=PROP_LIGHT) + prop3d(stool, 'side', X, GK)
    g, _ = draw(lift, 'side', X, GK, ghost=True)
    s, P = draw(on, 'side', X, GK)
    hp = pt(on, 'wr_l', 'side', X, GK)
    k1 = (kfloor('side', X) + pr + g + s
          + arrow(off(pt(lift, 'ankle_l', 'side', X, GK), -6, -16), off(P['toe_l'], 4, -14), curve=10)
          + mk(off(hp, 16, -16), 3) + mk(off(P['ankle_l'], -2, -34), 4)
          + mk((P['ankle_r'][0] - 40, GK - 14), 2))
    g, _ = draw(on, 'side', X, GK, ghost=True)
    s, P = draw(dn, 'side', X, GK)
    k2 = (kfloor('side', X) + pr + g + s + arrow((196, 70), (196, 130))
          + mk((P['pelvis'][0] + 4, P['pelvis'][1] - 28), 5) + mk((P['knee_r'][0] + 18, P['knee_r'][1] - 14), 7))
    g, _ = draw(on, 'side', X, GK, ghost=True)
    s, P = draw(lift, 'side', X, GK)
    k3 = (kfloor('side', X) + pr + g + s
          + arrow(off(pt(on, 'ankle_l', 'side', X, GK), 0, -14), off(pt(st, 'ankle_l', 'side', X, GK), -6, -16), curve=-12)
          + mk(off(P['knee_l'], -22, -14), 6))
    svg = sheet('分腿蹲第 2 级：后脚搭矮凳', [('侧面', a1), ('斜前方', a2)],
                [('上凳：先站好前脚，扶墙', k1), ('下蹲：和原地分腿蹲一样', k2), ('下凳：先放后脚，再站直', k3)],
                [('准备', [(1, '矮凳 20–30cm 高，放稳在身后；身边有墙可扶'), (2, '前脚离矮凳约一大步')]),
                 ('做法', [(3, '上凳：先站好前脚的位置，一只手扶墙'), (4, '再把后脚往后抬起，脚背搭在矮凳上'),
                         (5, '往下蹲、站起来，做法和原地分腿蹲一样'), (6, '下凳：先把后脚放回地面，再站直')]),
                 ('要点', [(7, '前膝对着前脚尖，后膝轻轻往下落'), (8, '重心在前腿，后脚只是搭着'),
                         (9, '站不稳就一直扶着墙做，稳了再松手')]),
                 ('常见错误', [('!10', '后脚搭着的时候转身 → 先把后脚放回地面再转'),
                           ('!11', '后膝"砸"地 → 放慢，落到后膝离地约一拳就停')]),
                 ('呼吸节奏', '和原地分腿蹲一样——吸气，往下约 2 秒 → 呼气，站起约 1 秒；上凳、下凳时自然呼吸，站稳了再开始；不憋气。做完这一侧再换腿。')],
                note='什么时候换这一级，看正文的周次表；第 1 周不要直接做后脚抬高的版本。前膝疼：蹲浅一点；还疼按正文换动作。')
    return svg, [(Js, ['side', 'q34'])]


# =====================================================================
# 4 保加利亚分腿蹲（后脚脚背搭在沙发上）
# =====================================================================
BS_SEAT = 42
BS_FX = -70                                 # 沙发座面前沿
BS_FA = (0, 4, 11)
BS_BA = (BS_FX - 6, BS_SEAT + 5, -11)
BS_BT = (BS_FX - 20, BS_SEAT + 2, -11)


def bs_fix(q, anc):
    J = body(q, ('pelvis', (q['_px'], q['_py'], 0)))
    fa = q.get('_fa', BS_FA)
    J = leg_to(J, '_r', fa, (1, 0.05, 0.08))
    J = leg_to(J, '_l', BS_BA, (0.15, -1, -0.05), toe=BS_BT)
    return J


BS_TOP = dict(torso=82, head=-4, uarm=-96, farm=-88, uarm_ab=10, farm_ab=0, _px=-30, _py=84, foot_out=6)


def _bs_bottom():
    def f(py):
        J = bs_fix(full(dict(BS_TOP, torso=74, _py=py)), None)
        return J['knee_l'][1] - 12
    py = bisect(f, 30, 80)
    return dict(BS_TOP, torso=74, head=-8, _py=py)


BS_BOT = _bs_bottom()


def bss_build():
    fr, tot = timeline([(BS_TOP, PEL0, 2.0, 0.5, '吸气', '自然呼吸'), (BS_BOT, PEL0, 1.0, 0.3, '呼气')])
    Js = frames_to_J(fr, bs_fix)
    so = sofa3d(BS_FX, BS_SEAT, half_w=38, zc=-8)
    a1 = anim_panel(Js, tot, 'side', 260, props=[(so, PROP)], breath=(14, 38))
    a2 = anim_panel(Js, tot, 'q34', 215, props=[(so, PROP)])
    top, bot = bs_fix(full(BS_TOP), None), bs_fix(full(BS_BOT), None)
    X = 150
    pr = prop3d(so, 'side', X, GK)
    s, P = draw(top, 'side', X, GK)
    k1 = (kfloor('side', X) + pr + s
          + mk(off(P['toe_l'], 4, -26), 3)
          + mk(((P['ankle_r'][0] + pt(top, (BS_FX, 0, 0), 'side', X, GK)[0]) / 2, GK - 14), 2))
    g, _ = draw(top, 'side', X, GK, ghost=True)
    s, P = draw(bot, 'side', X, GK)
    k2 = (kfloor('side', X) + pr + g + s + arrow((198, 70), (198, 130))
          + mk(off(P['chest'], 22, 10), 4) + mk(off(P['knee_l'], 14, 0), 5)
          + mk((P['ankle_r'][0] + 16, GK - 14), 7))
    # 错误：站太近（前脚离沙发太近，前膝远远超过脚尖）
    near_fa = (BS_FA[0] - 26, 4, 11)
    bad = dict(BS_BOT, torso=80, head=-6, _fa=near_fa, _px=near_fa[0] - 12, _py=BS_BOT['_py'] + 2)
    J = bs_fix(full(bad), None)
    s, P = draw(J, 'side', X, GK)
    k3 = (kfloor('side', X) + pr + s + cross(185, 62)
          + guide((P['toe_r'][0], GK - 2), (P['toe_r'][0], P['knee_r'][1] - 14), col=ACC)
          + mk(off(P['knee_r'], 16, -18), '!9'))
    # 错误：上身完全直立
    J = bs_fix(full(dict(BS_BOT, torso=92, head=0)), None)
    s, P = draw(J, 'side', X, GK)
    k4 = (kfloor('side', X) + pr + s + cross(185, 62)
          + guide(off(P['pelvis'], 0, 6), (P['pelvis'][0], P['head'][1] - 16), col=ACC)
          + mk(off(P['chest'], 20, 4), '!10'))
    svg = sheet('保加利亚分腿蹲', [('侧面', a1), ('斜前方', a2)],
                [('起始：后脚搭在沙发上', k1), ('下蹲：后膝接近地面', k2), ('错误：站太近', k3), ('错误：上身完全直立', k4)],
                [('准备', [(1, '一张沙发，或稳固、不带轮子的椅子'), (2, '背对沙发，站开约一大步'),
                         (3, '后脚脚背搭在沙发上')]),
                 ('做法', [(4, '上身微微前倾'), (5, '前腿屈膝往下蹲，蹲到后膝接近地面'),
                         (6, '前脚跟发力站起来；做完这一侧再换腿')]),
                 ('要点', [(7, '全程重心在前腿，后腿只负责平衡'), (8, '练哪里：主要是前腿和臀部')]),
                 ('常见错误', [('!9', '站太近：膝盖超过脚尖很多、前侧膝盖疼 → 往前多站半步'),
                           ('!10', '上身完全直立 → 比原地分腿蹲多前倾一点，更能练到臀'),
                           ('!11', '用后腿蹬地借力 → 后腿只搭着，靠前腿站起来')]),
                 ('呼吸节奏', '吸气，前腿屈膝往下约 2 秒 → 呼气，前脚跟发力站起约 1 秒；"下放 3 秒"那一级，吸气数满 3 秒；不憋气。')],
                note='这是分腿蹲第 3 级，什么时候用见正文；没到这一级先做原地分腿蹲、后脚搭矮凳。前侧膝盖疼多半是站太近，往前多站半步。')
    return svg, [(Js, ['side', 'q34'])]


# =====================================================================
# 5 臀桥（仰卧，头朝 -x，脚朝 +x）
# =====================================================================
GB_C = (-62, 10, 0)                       # 胸口（肩）贴地的位置：整个动作不动
GB_ANK = 44                               # 踝的 x


def gb_body(q):
    """按骨盆高度 _h 摆身体：肩着地不动，骨盆在以肩为圆心、躯干长为半径的圆上。"""
    h = q['_h']
    dy = h - GB_C[1]
    dx = math.sqrt(max(SEG['torso'] ** 2 - dy * dy, 1))
    t = 180 + math.degrees(math.atan2(dy, dx))
    qq = dict(q, torso=t, head=176 - t)
    return body(qq, ('pelvis', (GB_C[0] + dx, h, 0)))


def gb_fix(q, anc):
    J = gb_body(q)
    ko = q.get('_ko', 0)
    for sd, sg in (('_r', 1), ('_l', -1)):
        J = leg_to(J, sd, (GB_ANK, 4, sg * 10), (0.6, 1, sg * ko))
    return J


GB_DN = dict(uarm=-5, farm=-2, uarm_ab=10, farm_ab=2, foot=0, foot_out=4, _h=11)


def _gb_top():
    def f(h):
        J = gb_body(full(dict(GB_DN, _h=h)))
        d = _norm(_sub(J['pelvis'], J['chest']))
        kn = _add(J['hip_r'], d, SEG['thigh'])
        return _len(_sub(kn, (GB_ANK, 4, 10))) - SEG['shin']
    return dict(GB_DN, _h=bisect(f, 20, 70))


GB_UP = _gb_top()


def glute_bridge_build():
    fr, tot = timeline([(GB_DN, PEL0, 1.0, 0.6, '呼气'), (GB_UP, PEL0, 2.0, 2.0, '吸气', '自然呼吸')])   # 顶上去，停 2 秒，慢慢放下
    Js = frames_to_J(fr, gb_fix)
    a1 = anim_panel(Js, tot, 'side', 185, s=1.4, breath=(14, 38))
    a2 = anim_panel(Js, tot, 'q34', 215, s=1.4, fnear=70, ffar=-90, GY=212)
    dn, up = gb_fix(full(GB_DN), None), gb_fix(full(GB_UP), None)
    X, S = 112, 1.0
    s, P = draw(dn, 'side', X, GK, s=S)
    k1 = (kfloor('side', X) + s
          + guide((P['pelvis'][0] + 4, GK - 22), (P['ankle_r'][0] - 2, GK - 22))
          + mk((P['ankle_r'][0] + 12, GK - 40), 1) + mk(off(P['wr_r'], -10, -18), 2))
    g, _ = draw(dn, 'side', X, GK, s=S, ghost=True)
    s, P = draw(up, 'side', X, GK, s=S)
    sh, kn = P['chest'], P['knee_r']
    ext = (kn[0] + (kn[0] - sh[0]) * 0.12, kn[1] + (kn[1] - sh[1]) * 0.12)
    k2 = (kfloor('side', X) + g + s + guide(sh, ext) + arrow((P['pelvis'][0], 196), (P['pelvis'][0], 160))
          + mk(off(P['pelvis'], -26, 24), 3) + mk(off(P['knee_r'], 6, -22), 4))
    # 错误：靠腰往上拱
    bad = gb_fix(full(dict(GB_UP, _h=GB_UP['_h'] + 14)), None)
    s, P = draw2(bad, 'side', X, GK, s=S, bend=(0, 8, 0))
    k3 = (kfloor('side', X) + guide(sh, ext, col=ACC) + s + cross(185, 62)
          + mk(off(P['pelvis'], -40, -6), '!9'))
    # 错误：膝盖往两边倒（从脚那头看）
    bad = gb_fix(full(dict(GB_UP, _ko=2.2)), None)
    X2 = 105
    s, P = draw(bad, 'front', X2, GK - 22, s=S)
    k4 = (kfloor('front', X2, s=S, fnear=70, GY=GK - 22) + s + cross(185, 62)
          + arrow(off(P['knee_r'], -6, -10), off(P['knee_r'], -30, -2), w=2.5)
          + arrow(off(P['knee_l'], 6, -10), off(P['knee_l'], 30, -2), w=2.5)
          + mk((X2 + 52, P['knee_r'][1] - 40), '!12'))
    svg = sheet('臀桥', [('侧面', a1), ('斜前方', a2)],
                [('起始：仰卧屈膝', k1), ('顶到肩—髋—膝一条直线', k2), ('错误：靠腰往上拱', k3), ('错误：膝盖往两边倒', k4)],
                [('准备', [(1, '仰卧屈膝，双脚与髋同宽踩地，脚跟离屁股约一个脚掌远（顶到最高时小腿大致垂直地面）'),
                         (2, '双手放在身体两侧，手心朝下')]),
                 ('做法', [(3, '先收紧屁股，再把髋往上顶'), (4, '顶到肩膀到膝盖一条直线就停'),
                         (5, '在最高点停 2 秒'), (6, '慢慢放下，屁股轻轻碰到地面（不坐实、不放松）就顶下一次')]),
                 ('要点', [(7, '脚跟踩实；下巴微收，别用后脑勺顶地'), (8, '练哪里：臀部，其次是大腿后侧')]),
                 ('常见错误', [('!9', '靠腰往上拱 → 屁股夹紧发力，顶到一条线就停'),
                           ('!10', '顶得不够高 → 顶到肩、髋、膝一条直线'),
                           ('!11', '大腿后侧抽筋 → 脚往屁股方向挪近一点'),
                           ('!12', '膝盖往两边倒 → 两膝保持和脚一样宽')]),
                 ('呼吸节奏', '呼气，往上顶约 1 秒 → 顶点停 2 秒，停住时自然呼吸 → 吸气，慢慢放下约 2 秒；"顶点停 3 秒"那几级照写的秒数停；不憋气。')],
                note='太难：顶低一点、不停顿，先找到屁股发力的感觉。腰酸、腰疼：说明在拱腰，顶低一点，只顶到屁股还夹得住的高度。自查：顶上去时摸一下屁股，是硬的。')
    return svg, [(Js, ['side', 'q34'])]


# =====================================================================
# 6 先学屈髋（背对墙站）
# =====================================================================
HH_WALL = -27                              # 墙（平面 x），脚跟离墙约一个脚掌长


def hh_fix(q, anc):
    J = body(q, ('pelvis', (q['_px'], q['_py'], 0)))
    for sd, sg in (('_r', 1), ('_l', -1)):
        J = leg_to(J, sd, (0, 4, sg * 11), (1, 0.05, sg * 0.1))
    for sd, sg in (('_r', 1), ('_l', -1)):
        hp, kn = J['hip' + sd], J['knee' + sd]
        d = _norm(_sub(kn, hp))
        n = (-d[1], d[0], 0)                  # 大腿前面
        w = _add(_add(mid3(hp, kn, q['_k']), n, 6), (0, 0, sg * 3))
        J = arm_to(J, sd, w, (-0.6, -0.2, sg * 0.8))
    return J


HH_UP = dict(torso=90, head=0, _px=-2, _py=91, _k=0.42, foot_out=8)
HH_DN = dict(torso=40, head=-4, _px=-17, _py=79, _k=0.92, foot_out=8)


def hip_hinge_build():
    fr, tot = timeline([(HH_UP, PEL0, 2.0, 0.6, '吸气', '自然呼吸'), (HH_DN, PEL0, 1.0, 0.4, '呼气')])   # 往后推约 2 秒，夹臀站直约 1 秒
    Js = frames_to_J(fr, hh_fix)
    wall = xwall3d(HH_WALL, 170, 55)
    a1 = side_wall_svg('side', 225, GA, HH_WALL, top=60) + anim_panel(Js, tot, 'side', 225, breath=(30, 38))
    a2 = anim_panel(Js, tot, 'q34', 205, props=[(wall, PROP)])
    up, dn = hh_fix(full(HH_UP), None), hh_fix(full(HH_DN), None)
    X = 120
    wl = side_wall_svg('side', X, GK, HH_WALL, top=52)
    s, P = draw(up, 'side', X, GK)
    wx = pt(up, (HH_WALL, 0, 0), 'side', X, GK)[0]
    k1 = (kfloor('side', X) + wl + s + guide((wx + 2, GK - 8), (P['ankle_r'][0], GK - 8))
          + mk((wx + 13, GK - 24), 1) + mk(off(P['wr_r'], 20, -2), 2))
    g, _ = draw(up, 'side', X, GK, ghost=True)
    s, P = draw(dn, 'side', X, GK)
    k2 = (kfloor('side', X) + wl + g + s
          + arrow(off(P['pelvis'], 24, 18), off(P['pelvis'], 2, 18))
          + guide(P['pelvis'], P['neck'])
          + mk(off(P['pelvis'], 10, 40), 3) + mk(off(P['chest'], -4, -26), 5) + mk(off(P['wr_r'], 18, 6), 4))
    bad = hh_fix(full(dict(torso=30, head=-26, _px=-1, _py=86, _k=0.85, foot_out=8)), None)
    s, P = draw2(bad, 'side', X, GK, bend=(-4, 10, 0))
    k3 = (kfloor('side', X) + wl + s + cross(185, 62)
          + guide((wx + 4, P['pelvis'][1]), (P['pelvis'][0] - 8, P['pelvis'][1]), col=ACC)
          + mk(off(P['chest'], -18, -28), '!8'))
    svg = sheet('先学屈髋（背对墙）', [('侧面', a1), ('斜前方', a2)],
                [('起始：背对墙站', k1), ('屁股往后推，去碰墙', k2), ('错误：弯腰，屁股没往后', k3)],
                [('准备', [(1, '背对墙站，脚跟离墙约一个脚掌长'), (2, '膝盖微弯，双手贴在大腿前面')]),
                 ('做法', [(3, '屁股往后推，去碰墙'), (4, '手顺着大腿滑到膝盖附近'),
                         (5, '背保持平'), (6, '屁股碰到墙，就夹臀站直')]),
                 ('要点', [(7, '动的是髋，不是腰：这就是单腿硬拉的那个"鞠躬"')]),
                 ('常见错误', [('!8', '弯腰：屁股没往后、只是上身往下弯 → 屁股往后推去找墙，背保持平')]),
                 ('呼吸节奏', '吸气，屁股往后推约 2 秒 → 呼气，夹臀站直约 1 秒（和单腿罗马尼亚硬拉的呼吸一样）；不憋气。')],
                note='第 1 周先练这个，单腿站不稳的一直练到稳。能轻松碰到墙了，脚再往前挪一点。')
    return svg, [(Js, ['side', 'q34'])]


# =====================================================================
# 7 单腿罗马尼亚硬拉（右腿支撑 = 近侧，左腿往后抬）
# =====================================================================
RD_ANK = ('ankle_r', (0, 4, 8))
RD_UP = dict(torso=88, head=-2, uarm=-90, farm=-90, uarm_ab=8, farm_ab=0, thigh=-84, shin=-99, thigh_ab=0, shin_ab=-2,
             thigh_l=255, shin_l=248, foot_l=330, thigh_ab_l=2, shin_ab_l=2, foot_out=8)
def rd_fix(q, anc):
    """双手叉腰（原文：双手前伸或叉腰）。"""
    return hands_on_hips(body(q, anc))


RD_DN = dict(RD_UP, torso=18, head=0, thigh=-72, shin=-87, thigh_l=198, shin_l=198, foot_l=270, foot_out_l=0)


def sl_rdl_build():
    fr, tot = timeline([(RD_UP, RD_ANK, 2.0, 0.6, '吸气', '自然呼吸'), (RD_DN, RD_ANK, 1.0, 0.4, '呼气')])
    Js = frames_to_J(fr, rd_fix)
    a1 = anim_panel(Js, tot, 'side', 215, breath=(14, 38))
    a2 = anim_panel(Js, tot, 'q34', 215, fnear=60, ffar=-110)
    up, dn = rd_fix(full(RD_UP), RD_ANK), rd_fix(full(RD_DN), RD_ANK)
    X = 118
    g, _ = draw(up, 'side', X, GK, ghost=True)
    s, P = draw(dn, 'side', X, GK)
    k1 = (kfloor('side', X) + g + s + guide(off(P['head'], 4, -16), off(P['ankle_l'], 4, -16))
          + mk(off(P['knee_r'], 20, 0), 7) + mk(off(P['pelvis'], -22, 14), 3) + mk(off(P['chest'], 6, -26), 4))
    X2 = 112
    s, P = draw(dn, 'q34', X2, GK)
    hl, hr = P['hip_l'], P['hip_r']
    dx, dy = hr[0] - hl[0], hr[1] - hl[1]
    k2 = (kfloor('q34', X2, ffar=-110) + s + guide((hl[0] - dx * 2, hl[1] - dy * 2), (hr[0] + dx * 2, hr[1] + dy * 2))
          + mk(off(hr, dx * 2 + 12, dy * 2 - 10), 9) + mk(off(P['toe_l'], 0, 22), 9))
    sq = rd_fix(dict(RD_DN, torso=36, head=-6, thigh=-30, shin=-112, thigh_l=200, shin_l=230, foot_l=290), RD_ANK)
    s, P = draw(sq, 'side', X, GK)
    k3 = kfloor('side', X) + s + cross(185, 62) + mk(off(P['knee_r'], 20, -14), '!11')
    rb = rd_fix(full(dict(RD_DN, torso=8, head=-30)), RD_ANK)
    s, P = draw2(rb, 'side', X, GK, bend=(0, 11, 0))
    k4 = kfloor('side', X) + s + cross(185, 62) + mk(off(P['chest'], -20, -34), '!12')
    svg = sheet('单腿罗马尼亚硬拉', [('侧面', a1), ('斜前方', a2)],
                [('像跷跷板一样往下压', k1), ('斜前方：两边髋一样高', k2), ('错误：弯成深蹲', k3), ('错误：弓背', k4)],
                [('准备', [(1, '单腿站稳，另一条腿往后伸'), (2, '双手前伸或叉腰；拿哑铃的用对侧手拿，贴着腿下滑（以正文为准）')]),
                 ('做法', [(3, '屁股向后推，上身像鞠躬一样往下压'), (4, '后腿同时往后抬，上身和后腿像跷跷板一起动'),
                         (5, '感到支撑腿大腿后侧被拉紧就停'), (6, '臀部发力站直；做完这一侧再换另一侧')]),
                 ('要点', [(7, '支撑腿膝盖微屈，角度全程不变'), (8, '背保持平，动的是髋不是腰'),
                         (9, '后腿脚尖朝下，两边髋骨一样高'), (10, '练哪里：大腿后侧、臀部，顺带练平衡')]),
                 ('常见错误', [('!11', '弯成深蹲 → 膝盖角度不变，屁股往后推'),
                           ('!12', '弓背 → 只下到背还能保持平的深度'),
                           ('!13', '后腿那侧的髋往上翻开 → 后脚尖朝下'),
                           ('!14', '站不稳 → 扶着墙做完全可以，先练动作')]),
                 ('呼吸节奏', '吸气，屁股往后推、上身往下压约 2 秒 → 呼气，臀部发力站直约 1 秒；"下放 3 秒"那一级，吸气数满 3 秒；不憋气。')],
                note='先把上一张图的"背对墙学屈髋"练熟。腰疼：只下到背还能保持平的深度；还疼换臀桥。')
    return svg, [(Js, ['side', 'q34'])]


# =====================================================================
# 8 靠墙静蹲
# =====================================================================
WS_WALL = -12
WS_ANK = 45


def ws_fix(q, anc):
    J = body(q, ('pelvis', (0, q['_py'], 0)))
    ax = q.get('_ax', WS_ANK)
    ko = q.get('_ko', 0.1)
    for sd, sg in (('_r', 1), ('_l', -1)):
        J = leg_to(J, sd, (ax, 4, sg * 11), (1, 0.05, sg * ko))
    return J


WS_UP = dict(torso=90, head=0, uarm=-90, farm=-90, uarm_ab=8, farm_ab=2, foot_out=8, _py=80)
WS_DN = dict(WS_UP, _py=48)


def wall_sit_build():
    fr, tot = timeline([(WS_UP, PEL0, 2.0, 0.8, '吸气', '自然呼吸'), (WS_DN, PEL0, 1.5, 3.0, '呼气', '自然呼吸')])   # 滑下去，撑住
    Js = frames_to_J(fr, ws_fix)
    wall = xwall3d(WS_WALL, 170, 55)
    a1 = side_wall_svg('side', 175, GA, WS_WALL, top=60) + anim_panel(Js, tot, 'side', 175, breath=(14, 38))
    a2 = anim_panel(Js, tot, 'front', 210, props=[(wall, PROP_LIGHT)], GY=232, fnear=75)
    up, dn = ws_fix(full(WS_UP), None), ws_fix(full(WS_DN), None)
    X = 80
    wl = side_wall_svg('side', X, GK, WS_WALL, top=52)
    s, P = draw(up, 'side', X, GK)
    k1 = (kfloor('side', X) + wl + s + arrow((X + 6, GK - 14), (P['ankle_r'][0] - 2, GK - 14), col=OK, w=2.5)
          + mk(off(P['head'], 26, 0), 1) + mk((P['toe_r'][0] + 18, GK - 14), 2))
    g, _ = draw(up, 'side', X, GK, ghost=True)
    s, P = draw(dn, 'side', X, GK)
    k2 = (kfloor('side', X) + wl + g + s + arrow((X + 30, 70), (X + 30, 120))
          + guide(P['knee_r'], (P['knee_r'][0], GK - 2)) + guide(P['pelvis'], P['knee_r'])
          + mk(off(P['pelvis'], 22, -26), 4) + mk(off(P['knee_r'], 22, 2), 6))
    X2 = 105
    s, P = draw(dn, 'front', X2, GK - 16)
    k3 = (kfloor('front', X2, GY=GK - 16, fnear=70) + prop3d(wall, 'front', X2, GK - 16, col=PROP_LIGHT) + s
          + guide(P['knee_r'], P['toe_r']) + guide(P['knee_l'], P['toe_l']) + mk(off(P['knee_l'], 24, -6), 7))
    bad = ws_fix(full(dict(WS_DN, _ax=24, _py=50)), None)
    s, P = draw(bad, 'side', X, GK)
    k4 = (kfloor('side', X) + wl + s + cross(185, 62)
          + guide((P['toe_r'][0], GK - 2), (P['toe_r'][0], P['knee_r'][1] - 18), col=ACC)
          + mk(off(P['knee_r'], 22, -14), '!9'))
    svg = sheet('靠墙静蹲', [('侧面', a1), ('正面', a2)],
                [('起始：背贴墙，脚往前走', k1), ('滑到大腿与地面平行', k2), ('正面：膝盖对着脚尖', k3), ('错误：膝盖超出脚尖', k4)],
                [('准备', [(1, '背和后脑勺贴墙，双脚与髋同宽'), (2, '双脚往前走出去，走到滑下去后膝盖正好在脚踝上方')]),
                 ('做法', [(3, '背贴着墙往下滑'), (4, '滑到大腿与地面平行，膝盖约 90°'), (5, '撑住不动，边撑边小声数数')]),
                 ('要点', [(6, '膝盖在脚踝正上方，没有超出脚尖'), (7, '正面看：膝盖对着脚尖'), (8, '练哪里：大腿前侧')]),
                 ('常见错误', [('!9', '膝盖超出脚尖 → 脚再往前走出去一点'),
                           ('!10', '大腿抖得厉害、屁股往下滑、膝盖往里倒 → 姿势快保持不住了，马上停')]),
                 ('呼吸节奏', '吸气，背贴墙往下滑约 2 秒 → 撑住时自然呼吸，吸约 2 秒、呼约 2 秒，小声数"吸、二，呼、二"，数得出声就没憋气 → 呼气，滑回站直（约 1–2 秒）。撑多久以正文为准。')],
                note='膝盖前侧不适就蹲浅一点（膝盖约 120–135°），不要死守 90°；有膝前痛的人不适合 90° 静蹲。')
    return svg, [(Js, ['side', 'front'])]


# =====================================================================
# 9 提踵（前脚掌踩台阶边缘，右手扶面前的墙）
# =====================================================================
CR_EDGE = 0
CR_STEP = 16
CR_TOE = ('toe_r', (CR_EDGE + 4, CR_STEP + 1, 10))
CR_WALL = 40


def cr_fix(q, anc):
    J = body(q, anc)
    J = arm_to(J, "_r", (CR_WALL - 1, 150, 24), (-0.2, -1, 0.4))
    return J


CR_LO = dict(torso=90, head=0, uarm=-90, farm=-90, uarm_ab=6, farm_ab=2, thigh=-90, shin=-90, thigh_ab=0, shin_ab=0,
             foot=24, foot_out=0)
CR_HI = dict(CR_LO, foot=-52)
CR_HALF = dict(CR_LO, foot=-12)


def calf_raise_build():
    fr, tot = timeline([(CR_LO, CR_TOE, 2.0, 0.5, '呼气'), (CR_HI, CR_TOE, 2.0, 1.0, '吸气', '把气呼完')])   # 上下都慢，最高点停 1 秒
    Js = frames_to_J(fr, cr_fix)
    stepb = step3d(CR_EDGE, CR_WALL, CR_STEP, 40)
    wall = xwall3d(CR_WALL, 180, 55)
    S = 0.9
    a1 = (floor('side', 20, 400, GA) + prop3d(stepb, 'side', 200, GA, s=S) + side_wall_svg('side', 200 + (CR_WALL - 0) * S - CR_WALL, GA, CR_WALL, top=60)
          + animate(Js, tot, 'side', 200, GA, s=S, breath_at=(14, 38)) + play_badge(355, 26))
    a2 = anim_panel(Js, tot, 'back', 210, props=[(wall, PROP), (stepb, PROP)], s=S)
    lo, hi, half = [cr_fix(full(k), CR_TOE) for k in (CR_LO, CR_HI, CR_HALF)]
    # 关键帧放大到小腿和脚（裁在面板里）
    X, S, GZ = 120, 2.0, 222

    def zoom(J, ghost=None):
        o = floor('side', 0, 220, GZ) + prop3d(stepb, 'side', X, GZ, s=S, w=5)
        if ghost is not None:
            o += draw(ghost, 'side', X, GZ, s=S, ghost=True)[0]
        sv, P = draw(J, 'side', X, GZ, s=S)
        return o + sv, P
    sv, P = zoom(lo)
    edge = pt(lo, (CR_EDGE, CR_STEP, 10), 'side', X, GZ, S)
    k1 = (clip(sv, 'lw-cr-1') + guide((edge[0], edge[1] - 4), (edge[0], 60), col=GROUND)
          + arrow(off(P['ankle_r'], -26, -40), off(P['ankle_r'], -26, 6))
          + mk(off(P['toe_r'], 18, -16), 1) + mk(off(P['ankle_r'], -48, -18), 4))
    sv, P = zoom(hi, lo)
    k2 = (clip(sv, 'lw-cr-2') + arrow(off(P['ankle_r'], -26, 44), off(P['ankle_r'], -26, -4))
          + mk(off(P['ankle_r'], -48, 14), 5))
    X2, S2 = 105, 0.8
    s, P = draw(hi, 'back', X2, GK, s=S2)
    k3 = (kfloor('back', X2, s=S2) + prop3d(wall, 'back', X2, GK, s=S2) + prop3d(stepb, 'back', X2, GK, s=S2) + s
          + guide(P['knee_r'], off(P['ankle_r'], 0, 6)) + guide(P['knee_l'], off(P['ankle_l'], 0, 6))
          + mk(off(P['ankle_l'], 24, -10), 7) + mk((P['wr_r'][0] + 16, P['wr_r'][1] - 14), 3))
    sv, P = zoom(half, hi)
    k4 = clip(sv, 'lw-cr-4') + cross(185, 62) + mk(off(P['ankle_r'], -40, 0), '!10')
    svg = sheet('提踵', [('侧面', a1), ('背面', a2)],
                [('放大：脚跟慢慢下沉', k1), ('放大：踮到最高，停 1 秒', k2), ('背面：别往小脚趾那边歪', k3), ('错误：只踮一半', k4)],
                [('准备', [(1, '前脚掌踩在最低一级台阶的边缘，脚跟悬空'), (2, '没有台阶，就用平放在不滑地面上的厚书'),
                         (3, '一只手扶墙或扶栏杆')]),
                 ('做法', [(4, '脚跟慢慢往下沉，感到小腿被拉开'), (5, '踮到最高，停 1 秒'), (6, '慢慢放下，再往下沉')]),
                 ('要点', [(7, '往上踮时重心压在大脚趾那一侧'), (8, '上下都慢，不弹'), (9, '练哪里：小腿')]),
                 ('常见错误', [('!10', '只踮一半 → 每次都踮到最高'), ('!11', '弹着做 → 上下都慢'),
                           ('!12', '往小脚趾那边歪 → 重心压回大脚趾一侧')]),
                 ('呼吸节奏', '呼气，慢慢踮起约 2 秒 → 最高点停 1 秒，把气慢慢呼完 → 吸气，慢慢下沉约 2 秒；不要弹，不憋气。')],
                note='太难：站在平地上做，不下沉。进阶：单腿做，另一只脚勾在支撑腿后面。脚跟或跟腱疼：换成平地做、不下沉；还疼今天不做。')
    return svg, [(Js, ['side', 'back'])]


# =====================================================================
# 10 平板支撑（小臂撑地，头朝 +x）
# =====================================================================
PL_EL = (0, 3, SEG['torso'] * 0 + 19)        # 右手肘钉在地上（肩膀正下方）


def _ankle_from(H, T, up=True):
    """矢状面里：踝离髋 88（腿伸直）、离脚尖 15，取上面那个解。"""
    L1, L2 = SEG['thigh'] + SEG['shin'], SEG['foot']
    dx, dy = T[0] - H[0], T[1] - H[1]
    d = min(max(math.hypot(dx, dy), L1 - L2 + 0.01), L1 + L2 - 0.01)
    a = (L1 * L1 - L2 * L2 + d * d) / (2 * d)
    h = math.sqrt(max(L1 * L1 - a * a, 0))
    ux, uy = dx / d, dy / d
    p1 = (H[0] + ux * a - uy * h, H[1] + uy * a + ux * h)
    p2 = (H[0] + ux * a + uy * h, H[1] + uy * a - ux * h)
    return p1 if (p1[1] > p2[1]) == up else p2


def pl_body(q, toes):
    """骨盆高度 _h：肩在手肘正上方不动；腿伸直，脚尖钉在 toes。"""
    J0 = body(dict(q, torso=10), ('el_r', PL_EL))
    C = J0['chest']
    h = q['_h']
    dy = C[1] - h
    dx = math.sqrt(max(SEG['torso'] ** 2 - dy * dy, 1))
    t = math.degrees(math.atan2(dy, dx))
    J = body(dict(q, torso=t), ('el_r', PL_EL))
    for sd in ('_r', '_l'):
        H, T = J['hip' + sd], toes[sd]
        A = _ankle_from((H[0], H[1]), (T[0], T[1]))
        A3 = (A[0], A[1], T[2])
        J['knee' + sd] = mid3(H, A3, SEG['thigh'] / (SEG['thigh'] + SEG['shin']))
        J['ankle' + sd], J['toe' + sd] = A3, T
    return J


PL_BASE = dict(head=-6, uarm=-90, uarm_ab=0, farm=0, farm_ab=-12, thigh=190, shin=190, foot=280, thigh_ab=1, shin_ab=0,
               foot_out=0)


def _pl_plank():
    def toe_y(t):
        J = body(dict(PL_BASE, torso=t, thigh=180 + t, shin=180 + t, thigh_l=180 + t, shin_l=180 + t), ('el_r', PL_EL))
        return J['toe_r'][1] - 1
    t = bisect(toe_y, -20, 40)
    J = body(dict(PL_BASE, torso=t, thigh=180 + t, shin=180 + t, thigh_l=180 + t, shin_l=180 + t), ('el_r', PL_EL))
    return J['pelvis'][1], {'_r': J['toe_r'], '_l': J['toe_l']}


PL_H, PL_TOES = _pl_plank()
PL_UP = dict(PL_BASE, _h=PL_H)
PL_DN = dict(PL_BASE, _h=11, head=-2)


def pl_fix(q, anc):
    return pl_body(q, PL_TOES)


def plank_build():
    fr, tot = timeline([(PL_DN, PEL0, 1.0, 0.6, '呼气'), (PL_UP, PEL0, 1.0, 3.0, '吸气', '自然呼吸')])   # 撑起来 → 撑住 → 放下
    Js = frames_to_J(fr, pl_fix)
    S = 1.3
    a1 = anim_panel(Js, tot, 'side', 255, s=S, breath=(14, 38))
    a2 = anim_panel(Js, tot, 'q34', 245, s=S, GY=222, fnear=60, ffar=-120)
    up = pl_fix(full(PL_UP), None)
    X, S = 160, 0.95
    s, P = draw(up, 'side', X, GK, s=S)
    k1 = (kfloor('side', X) + s + guide(off(P['head'], 6, -20), off(P['ankle_r'], -2, -20))
          + guide(P['sh_r'], (P['sh_r'][0], GK - 2), col=GROUND)
          + mk(off(P['el_r'], -18, -26), 1) + mk(off(P['pelvis'], 0, -40), 3) + mk(off(P['toe_r'], 0, -22), 2))
    # 降阶：膝盖着地
    C = up['chest']
    kx = C[0] - math.sqrt(max((SEG['torso'] + SEG['thigh']) ** 2 - (C[1] - 4) ** 2, 1))
    t = math.degrees(math.atan2(C[1] - 4, C[0] - kx))
    kn = body(dict(PL_BASE, torso=t, thigh=180 + t, thigh_l=180 + t, shin=181, shin_l=181, foot=182, foot_l=182),
              ('el_r', PL_EL))
    s, P = draw(kn, 'side', X, GK, s=S)
    k2 = (kfloor('side', X) + s + guide(off(P['head'], 4, -18), off(P['knee_r'], -2, -18))
          + mk(off(P['knee_r'], 0, 18), 8))
    pike = pl_body(full(dict(PL_UP, _h=PL_H + 20, head=-14)), PL_TOES)
    s, P = draw(pike, 'side', X, GK, s=S)
    k3 = kfloor('side', X) + s + cross(185, 62) + mk(off(P['pelvis'], 0, -26), '!9')
    sag = pl_body(full(dict(PL_UP, _h=PL_H - 13, head=4)), PL_TOES)
    s, P = draw2(sag, 'side', X, GK, s=S, bend=(0, -5, 0))
    k4 = kfloor('side', X) + s + cross(185, 62) + mk(off(P['pelvis'], 0, 22), '!10')
    svg = sheet('平板支撑', [('侧面', a1), ('斜前方', a2)],
                [('头到脚跟一条直线', k1), ('太难：膝盖着地', k2), ('错误：撅屁股', k3), ('错误：塌腰', k4)],
                [('准备', [(1, '趴在垫子上，小臂贴地，手肘在肩膀正下方'), (2, '双脚并拢或稍分开，脚尖踩地')]),
                 ('做法', [(3, '把身体撑起来，头到脚跟一条直线'), (4, '保持不动，正常呼吸，可以小声数数')]),
                 ('要点', [(5, '屁股夹紧、肚子收紧'), (6, '头跟身体一条线，眼睛看两手之间的地面'),
                         (7, '练哪里：腹部和整个躯干'), (8, '太难：膝盖着地做，从膝到头一条直线')]),
                 ('常见错误', [('!9', '撅屁股 → 屁股往下放到和肩一样高'), ('!10', '塌腰 → 收紧屁股、肚子往里收；不行就膝盖着地做'),
                           ('!11', '耸肩 → 两手肘往下推地，肩膀离开耳朵'), ('!12', '憋气 → 正常呼吸，边撑边小声数数')]),
                 ('呼吸节奏', '呼气，把身体撑起来（约 1 秒）→ 撑住时自然呼吸，吸约 2 秒、呼约 2 秒，小声数"吸、二，呼、二"，数得出声就没憋气 → 吸气，慢慢放下。撑多久以正文为准。')],
                note='腰开始往下掉、屁股开始晃，马上停，不管撑到了几秒。也可以手撑在桌沿、长凳这类高处做斜板（身体还是一条直线）。腰酸多半是塌腰了；手肘硌得疼，下面垫毛巾。')
    return svg, [(Js, ['side', 'q34'])]


# =====================================================================
# 11 侧撑（右侧在下；侧面图正好是"从正前方看"——人的胸口朝着镜头）
# =====================================================================
SP_EL = (0, 3, 10)
SP_BASE = dict(pitch=-90, roll=90, head=0, uarm=0, uarm_ab=90, farm=0, farm_ab=0,
               thigh=-90, shin=-90, thigh_l=-84, shin_l=-86, foot=0, foot_l=0, foot_out=0)


def sp_raw(lean, legab):
    return dict(SP_BASE, lean=-lean, thigh_ab=legab, shin_ab=legab, thigh_ab_l=-legab, shin_ab_l=-legab)


def _sp_up():
    a = bisect(lambda x: body(sp_raw(x, x), ('el_r', SP_EL))['ankle_r'][1] - 5, 0, 40)
    J = body(sp_raw(a, a), ('el_r', SP_EL))
    return a, {'_r': J['ankle_r'], '_l': J['ankle_l']}


SP_A, SP_ANK = _sp_up()


def sp_fix(q, anc):
    J = body(q, ('el_r', SP_EL))
    for sd in ('_r', '_l'):
        J = leg_to(J, sd, SP_ANK[sd], (0, 0.15, 1))
    hp = J['hip_l']
    J = arm_to(J, '_l', (hp[0] - 2, hp[1] + 6, hp[2] + 3), (-0.4, 1, 0.2))
    return J


SP_UP = sp_raw(SP_A, SP_A)
SP_DN = sp_raw(SP_A + 9, 0)


def sp_dress(J):
    """上面那只手叉在髋上。"""
    hp = J['hip_l']
    return arm_to(J, '_l', (hp[0] - 2, hp[1] + 6, hp[2] + 3), (-0.4, 1, 0.2))


def sp_links(J):
    """侧面看侧撑时，肩宽、髋宽变成了上下方向，库里不画这两段；补上撑地那一侧的肩、髋，免得手臂和腿看着是断开的。"""
    return [(J['chest'], J['sh_r'], INK, 6), (J['pelvis'], J['hip_r'], INK, 6)]


def sp_links_svg(J, X, GY, s):
    o = ''
    for a, b, col, w in sp_links(J):
        P = project({'a': a, 'b': b}, 'side', X, GY, s)
        o += '<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="%s" stroke-linecap="round"/>' % (
            P['a'][0], P['a'][1], P['b'][0], P['b'][1], col, w)
    return o


def sp_kneel():
    """降阶：两膝弯成直角着地，小腿往身后放；肩—髋—膝一条线。"""
    def q(x):
        return dict(SP_BASE, lean=-x, thigh_ab=x, shin_ab=0, thigh_ab_l=-x, shin_ab_l=0, thigh_l=-90, shin=180, shin_l=180,
                    foot=-90, foot_l=-90)
    x = bisect(lambda v: body(q(v), ('el_r', SP_EL))['knee_r'][1] - 6, 0, 60)
    return sp_dress(body(q(x), ('el_r', SP_EL)))


def side_plank_build():
    fr, tot = timeline([(SP_DN, ('el_r', SP_EL), 1.0, 0.6, '呼气'), (SP_UP, ('el_r', SP_EL), 1.0, 3.0, '吸气', '自然呼吸')])
    Js = frames_to_J(fr, sp_fix)
    S = 1.25
    a1 = anim_panel(Js, tot, 'side', 105, s=S, near='_r', extra='', breath=(14, 38))
    a1 = a1.replace('<g fill="none"', animate_prop(Js, tot, 'side', 105, GA, sp_links, s=S) + '<g fill="none"', 1)
    a2 = anim_panel([mirx(J) for J in Js], tot, 'q34', 285, s=S, near='_r', GY=226, fnear=60, ffar=-150)
    up = sp_fix(full(SP_UP), None)
    X, S = 44, 0.85
    s, P = draw(up, 'side', X, GK, s=S, near='_r')
    k1 = (kfloor('side', X) + sp_links_svg(up, X, GK, S) + s + guide(off(P['head'], -2, -20), off(P['ankle_r'], 0, -20))
          + guide(P['sh_r'], (P['sh_r'][0], GK - 2), col=GROUND)
          + mk(off(P['el_r'], 16, -2), 1) + mk(off(P['pelvis'], 0, -36), 4))
    kn = sp_kneel()
    s, P = draw(kn, 'side', X, GK, s=S, near='_r')
    k2 = (kfloor('side', X) + sp_links_svg(kn, X, GK, S) + s + guide(off(P['head'], -2, -18), off(P['knee_r'], 2, -18)) + mk(off(P['knee_r'], 4, -36), 9))
    sag = sp_dress(body(dict(SP_UP, lean=-(SP_A + 10)), ('el_r', SP_EL)))
    for sd in ('_r', '_l'):
        sag = leg_to(sag, sd, SP_ANK[sd], (0, 0.15, 1))
    s, P = draw(sag, 'side', X, GK, s=S, near='_r')
    g = guide(pt(up, 'head', 'side', X, GK, S), pt(up, 'ankle_r', 'side', X, GK, S), col=ACC)
    k3 = kfloor('side', X) + g + sp_links_svg(sag, X, GK, S) + s + cross(185, 62) + mk(off(P['pelvis'], 0, 24), '!10')
    # 错误：屁股往后坐（俯视：髋明显跑到头—脚那条线的后面）
    back = dict(up)
    for k in ('pelvis', 'hip_r', 'hip_l'):
        back[k] = _add(back[k], (-4, 0, -30))
    for sd in ('_r', '_l'):
        back = leg_to(back, sd, SP_ANK[sd], (0, 0.15, 1))
    back = sp_dress(back)
    X2, S2, GT = 40, 0.85, 150
    s, P = draw(back, 'top', X2, GT, s=S2, near='_r')
    gl = guide(off(pt(up, 'head', 'top', X2, GT, S2), -6, 0), off(pt(up, 'ankle_r', 'top', X2, GT, S2), 8, 0), col=ACC)
    k4 = (gl + s + cross(185, 62) + arrow(off(P['pelvis'], 0, 34), off(P['pelvis'], 0, 6), w=2.5)
          + mk(off(P['pelvis'], 22, -14), '!11') + small(14, 236, '俯视：红虚线是头到脚的直线', size=11))
    svg = sheet('侧撑', [('正面（胸口朝着你）', a1), ('斜前方（从头这边看）', a2)],
                [('头、髋、脚一条斜线', k1), ('太难：膝盖着地', k2), ('错误：屁股往下掉', k3), ('错误：屁股往后坐（俯视）', k4)],
                [('准备', [(1, '侧躺，下面那只手的手肘在肩膀正下方，小臂朝前平放'),
                         (2, '两腿伸直，上面那只脚放在下面那只脚前面（更稳）')]),
                 ('做法', [(3, '呼气，把髋顶起来'), (4, '头、肩、髋、脚踝成一条斜直线，撑住'),
                         (5, '边撑边小声数数；时间到了慢慢放下髋，换另一边')]),
                 ('要点', [(6, '髋别往下掉，也别往后坐'), (7, '肩膀离开耳朵'), (8, '练哪里：腰两侧'),
                         (9, '太难：下面那条腿屈膝、膝盖着地，从膝到头一条直线')]),
                 ('常见错误', [('!10', '屁股往下掉 → 快掉的时候就停，不硬撑'),
                           ('!11', '屁股往后坐、身体往前趴或往后倒 → 想着后背贴着一面看不见的墙'),
                           ('!12', '手肘不在肩膀下面 → 重新摆好，肩膀疼多半是这里')]),
                 ('呼吸节奏', '呼气，把髋顶起来（约 1 秒）→ 撑住时自然呼吸，吸约 2 秒、呼约 2 秒，小声数"吸、二，呼、二" → 吸气，慢慢放下髋。撑多久以正文为准。')],
                note='撑地的肩膀或手肘疼：换成膝盖着地的做法（第 9 条）；还疼今天不做。自查：手机放在你正前方，看头、髋、脚是不是一条线。')
    return svg, [(Js, ['side']), ([mirx(J) for J in Js], ['q34'])]


# =====================================================================
# 12 死虫式（仰卧，头朝 -x）
# =====================================================================
DB_PEL = ('pelvis', (0, 9, 0))
DB_0 = dict(torso=180, head=-4, uarm=90, farm=90, uarm_ab=6, farm_ab=0, thigh=90, shin=0, foot=40, thigh_ab=4, shin_ab=2,
            foot_out=0)
DB_A = dict(DB_0, thigh=10, shin=10, foot=30, thigh_l=90, shin_l=0, foot_l=40, uarm_l=160, farm_l=160)     # 右腿 + 左手伸出去
DB_B = dict(DB_0, thigh_l=10, shin_l=10, foot_l=30, uarm=160, farm=160, uarm_l=90, farm_l=90)   # 左腿 + 右手伸出去


def dead_bug_build():
    fr, tot = timeline([(DB_0, DB_PEL, 2.0, 0.4, '呼气'), (DB_A, DB_PEL, 2.0, 0.3, '吸气'), (DB_0, DB_PEL, 2.0, 0.4, '呼气'), (DB_B, DB_PEL, 2.0, 0.3, '吸气')])
    Js = frames_to_J(fr)
    mat = mat3d(-130, 75, 32)
    a1 = anim_panel(Js, tot, 'side', 240, s=1.3, breath=(14, 38))
    a2 = (prop3d(mat, 'top', 230, 150, s=1.2, col=PROP_LIGHT) + animate(Js, tot, 'top', 230, 150, s=1.2)
          + small(240, 252, '人的右手在下方', size=11) + play_badge(355, 26))
    st, ea = body(DB_0, DB_PEL), body(DB_A, DB_PEL)
    X, S = 100, 0.86
    s, P = draw(st, 'side', X, GK, s=S)
    k1 = (kfloor('side', X) + s + mk(off(P['wr_r'], -18, -6), 1) + mk(off(P['knee_r'], 18, -6), 2)
          + mk(off(P['pelvis'], -30, 18), 3))
    g, _ = draw(st, 'side', X, GK, s=S, ghost=True)
    s, P = draw(ea, 'side', X, GK, s=S)
    k2 = (kfloor('side', X) + g + s + mk(off(P['wr_l'], 4, -20), 4) + mk(off(P['ankle_r'], 4, -22), 4)
          + mk(off(P['pelvis'], -30, 18), 7))
    s, P = draw(ea, 'top', 112, 140, s=0.75)
    k3 = (prop3d(mat, 'top', 112, 140, s=0.75, col=PROP_LIGHT) + s
          + mk(off(P['wr_l'], 0, -18), 8) + mk(off(P['ankle_r'], 0, 20), 8)
          + small(14, 236, '俯视：右手在下方', size=11))
    bad = body(dict(DB_A, thigh=-3, shin=-3, foot=10, uarm_l=178, farm_l=178, head=-12), DB_PEL)
    s, P = draw2(bad, 'side', X, GK, s=S, bend=(0, 7, 0))
    k4 = (kfloor('side', X) + s + cross(185, 62)
          + mk(off(P['pelvis'], -30, -26), '!10'))
    svg = sheet('死虫式', [('侧面', a1), ('俯视（从上往下看）', a2)],
                [('起始：双手指天，髋膝 90°', k1), ('对侧手脚慢慢伸出去', k2), ('右手配左腿，左手配右腿', k3), ('错误：腰拱起来离地', k4)],
                [('准备', [(1, '仰卧，双臂伸直指向天花板'), (2, '抬起双腿，髋、膝各弯成 90°，小腿和地面平行')]),
                 ('做法', [(3, '腰压住地面，全程不离开'), (4, '呼气，一只手往头顶方向伸，同时对侧的腿往前伸直'),
                         (5, '伸到腰快要离开地面之前就停'), (6, '吸气收回，换另一边的手脚，一左一右交替')]),
                 ('要点', [(7, '腰始终贴紧地面'), (8, '对侧手脚一起动：右手配左腿，左手配右腿'), (9, '练哪里：腹部（深层）')]),
                 ('常见错误', [('!10', '腰拱起来离地 → 伸得太远了，腿往高处伸一点，不用贴地'),
                           ('!11', '动作太快 → 数"一、二"伸，"一、二"收'),
                           ('!12', '同侧手脚一起动 → 记住"右手配左腿"')]),
                 ('呼吸节奏', '呼气，手脚慢慢伸出去约 2 秒 → 吸气，收回来约 2 秒 → 换另一边；不憋气。')],
                note='太难：手不动，只伸腿；还难，伸腿时脚跟轻轻点地。腰疼说明腰已经拱起来了，换简单的做法；还疼就按正文换动作。自查：腰下垫一只手或折起的毛巾，全程都要压住。')
    return svg, [(Js, ['side', 'top'])]


# =====================================================================
# 13 超人式（俯卧，头朝 +x）
# =====================================================================
SM_PEL = ('pelvis', (0, 8, 0))
SM_0 = dict(torso=1, head=8, uarm=-4, farm=-4, uarm_ab=2, farm_ab=2, thigh=182, shin=181, foot=182, thigh_ab=3, shin_ab=0,
            foot_out=0)
SM_UP = dict(SM_0, torso=4, head=4, uarm=5, farm=5, thigh=175, shin=175, foot=176)


def superman_build():
    fr, tot = timeline([(SM_0, SM_PEL, 1.0, 0.6, '呼气'), (SM_UP, SM_PEL, 1.5, 2.0, '吸气', '自然呼吸')])   # 抬起，停 2 秒，慢慢放下
    Js = frames_to_J(fr)
    a1 = anim_panel(Js, tot, 'side', 175, s=1.35, breath=(14, 38))
    a2 = anim_panel([mirx(J) for J in Js], tot, 'q34', 230, s=1.3, GY=215, fnear=110, ffar=-90)
    lo, up = body(SM_0, SM_PEL), body(SM_UP, SM_PEL)
    X, S = 92, 0.78
    s, P = draw(lo, 'side', X, GK, s=S)
    k1 = kfloor('side', X) + s + mk(off(P['wr_r'], -6, -20), 1) + mk(off(P['head'], 0, -24), 2) + mk(off(P['toe_r'], 4, -20), 2)
    g, _ = draw(lo, 'side', X, GK, s=S, ghost=True)
    s, P = draw(up, 'side', X, GK, s=S)
    k2 = (kfloor('side', X) + g + s
          + arrow(off(P['wr_r'], -34, -22), off(P['wr_r'], -4, -22), col=OK, w=2.5)
          + arrow(off(P['toe_r'], 34, -22), off(P['toe_r'], 4, -22), col=OK, w=2.5)
          + mk(off(P['pelvis'], 0, -24), 3) + mk(off(P['head'], -30, -30), 7) + mk((X + 4, P['pelvis'][1] - 52), 8))
    hi = body(dict(SM_0, torso=14, head=22, uarm=24, farm=26, thigh=164, shin=163, foot=164), SM_PEL)
    s, P = draw2(hi, 'side', X, GK, s=S, bend=(0, -3, 0))
    k3 = kfloor('side', X) + s + cross(185, 62) + mk(off(P['pelvis'], 0, -30), '!11')
    kb = body(dict(SM_UP, shin=120, foot=110, shin_l=124, foot_l=114), SM_PEL)
    s, P = draw(kb, 'side', X, GK, s=S)
    k4 = kfloor('side', X) + s + cross(185, 62) + mk(off(P['knee_r'], 0, -26), '!13')
    svg = sheet('超人式', [('侧面', a1), ('斜后方（从脚这边看）', a2)],
                [('起始：趴下，双臂往前伸', k1), ('抬离地面几厘米，停 2 秒', k2), ('错误：抬太高、腰往后折', k3), ('错误：膝盖弯', k4)],
                [('准备', [(1, '趴在垫子上，双臂向前伸直'), (2, '额头朝下轻触垫子，脚背贴地')]),
                 ('做法', [(3, '先夹紧屁股'), (4, '呼气，手臂和双腿同时抬离地面几厘米（一拳以内）'),
                         (5, '停 2 秒'), (6, '吸气，慢慢放下')]),
                 ('要点', [(7, '眼睛看地面，脖子别往上仰'), (8, '手和脚往两头"伸长"，不是往上"抬高"'),
                         (9, '靠背部和臀部发力，不是用力往后仰'), (10, '练哪里：腰背和臀部')]),
                 ('常见错误', [('!11', '抬得太高、腰往后折 → 只抬几厘米，眼睛看地'),
                           ('!12', '甩上去、砸下来 → 慢慢抬、慢慢放'),
                           ('!13', '膝盖弯 → 腿伸直，用屁股把腿抬起来')]),
                 ('呼吸节奏', '呼气，手臂和双腿抬起约 1 秒 → 停 2 秒，停住时自然呼吸 → 吸气，慢慢放下约 1–2 秒；不憋气。')],
                note='太难：先只抬手，再只抬腿，再交替抬对侧的手和脚。腰不舒服：换成鸟狗式（见下一张图）。')
    return svg, [(Js, ['side']), ([mirx(J) for J in Js], ['q34'])]


# =====================================================================
# 14 鸟狗式（四足跪姿，头朝 +x）
# =====================================================================
BD_PEL = ('pelvis', (0, 49, 0))
BD_T = math.degrees(math.asin((60 - 45) / SEG['torso']))
BD_0 = dict(torso=BD_T, head=-BD_T - 4, uarm=-90, farm=-90, uarm_ab=0, farm_ab=0, thigh=270, shin=180, foot=180,
            thigh_ab=0, shin_ab=0, foot_out=0)
BD_A = dict(BD_0, uarm=4, farm=4, uarm_l=-90, farm_l=-90, thigh_l=186, shin_l=186, foot_l=265)       # 右手 + 左腿
BD_B = dict(BD_0, uarm_l=4, farm_l=4, thigh=186, shin=186, foot=265, thigh_l=270, shin_l=180, foot_l=180)         # 左手 + 右腿


def bird_dog_build():
    fr, tot = timeline([(BD_0, BD_PEL, 1.5, 0.4, '呼气'), (BD_A, BD_PEL, 1.5, 2.0, '吸气', '自然呼吸'), (BD_0, BD_PEL, 1.5, 0.4, '呼气'), (BD_B, BD_PEL, 1.5, 2.0, '吸气', '自然呼吸')])
    Js = frames_to_J(fr)
    mat = mat3d(-100, 110, 34)
    a1 = anim_panel(Js, tot, 'side', 200, s=1.15, breath=(14, 38))
    a2 = (prop3d(mat, 'top', 200, 150, s=1.15, col=PROP_LIGHT) + animate(Js, tot, 'top', 200, 150, s=1.15)
          + small(240, 252, '人的右手在下方', size=11) + play_badge(355, 26))
    st, ea = body(BD_0, BD_PEL), body(BD_A, BD_PEL)
    X, S = 92, 0.9
    s, P = draw(st, 'side', X, GK, s=S)
    k1 = (kfloor('side', X) + s + guide(P['sh_r'], (P['sh_r'][0], GK - 2), col=GROUND)
          + guide(P['hip_r'], (P['hip_r'][0], GK - 2), col=GROUND)
          + guide(off(P['pelvis'], -10, -16), off(P['neck'], 6, -16))
          + mk(off(P['wr_r'], 18, -12), 1) + mk(off(P['knee_r'], -18, -12), 2) + mk(off(P['chest'], -20, -36), 3))
    g, _ = draw(st, 'side', X, GK, s=S, ghost=True)
    s, P = draw(ea, 'side', X, GK, s=S)
    k2 = (kfloor('side', X) + g + s + mk(off(P['wr_r'], 4, -20), 4) + mk(off(P['toe_l'], -8, -24), 4)
          + mk(off(P['pelvis'], 6, -26), 7))
    s, P = draw(ea, 'top', 98, 140, s=0.8)
    k3 = (prop3d(mat, 'top', 98, 140, s=0.8, col=PROP_LIGHT) + s
          + mk(off(P['wr_r'], 0, 20), 8) + mk(off(P['toe_l'], 0, -20), 8) + small(14, 236, '俯视：右手在下方', size=11))
    sag = body(dict(BD_A, head=-BD_T + 4), BD_PEL)
    s, P = draw2(sag, 'side', X, GK, s=S, bend=(0, -9, 0))
    k4 = kfloor('side', X) + s + cross(185, 62) + mk(off(P['pelvis'], 26, 24), '!9')
    svg = sheet('鸟狗式', [('侧面', a1), ('俯视（从上往下看）', a2)],
                [('起始：四足跪姿', k1), ('对侧手脚伸直，停 2 秒', k2), ('俯视：右手配左腿', k3), ('错误：塌腰', k4)],
                [('准备', [(1, '双手撑地，手在肩膀正下方'), (2, '双膝跪地，膝盖在髋部正下方（膝下可垫毛巾）'),
                         (3, '背平得像一张桌面')]),
                 ('做法', [(4, '一只手往前、对侧的腿往后，同时慢慢伸直'), (5, '停 2 秒'),
                         (6, '收回，换另一边的手脚，左右交替')]),
                 ('要点', [(7, '背始终平，不塌腰'), (8, '对侧手脚一起动：右手配左腿，左手配右腿')]),
                 ('常见错误', [('!9', '塌腰 → 背保持平，像一张桌面，不塌腰')]),
                 ('呼吸节奏', '呼气，对侧手脚慢慢伸直约 1–2 秒 → 停 2 秒，停住时自然呼吸 → 吸气，收回约 1–2 秒 → 换边；不憋气。')],
                note='腰不舒服做不了超人式时，用它代替。跪着膝盖疼：膝盖下垫折叠的毛巾。自查：让家人在你腰上放一个半瓶水的塑料瓶，瓶子不晃、不掉，背就是平的。')
    return svg, [(Js, ['side', 'top'])]


def _svg(fn):
    return lambda: fn()[0]



# =====================================================================
# 补图（动作库扩充）：换了支撑、负重的难度级，分级小图（figures/levels.py，样式照俯卧撑难度阶梯）
# 文字来自 content/adult/moves.{bw,home}.md、content/teen/moves.md 对应动作的"难度阶梯"。
# =====================================================================
from levels import level_cell, levels_sheet   # noqa: E402

BAG = '#b45309'            # 装书的背包


def body_axes(J):
    """躯干方向 t（骨盆→胸口）和身体正前方 f（侧面里朝 +x）。"""
    t = _norm(_sub(J['chest'], J['pelvis']))
    return t, _norm((t[1], -t[0], 0))


def box_edges(c, t, f, ht, dp, wd):
    """以 c 为中心、沿 t 高 2ht、沿 f 厚 2dp、沿 z 宽 2wd 的盒子：12 条棱。"""
    z = (0, 0, 1)
    pts = {}
    for a in (-1, 1):
        for b in (-1, 1):
            for d in (-1, 1):
                pts[(a, b, d)] = _add(_add(_add(c, t, a * ht), f, b * dp), z, d * wd)
    out = []
    for k, p in pts.items():
        for i in range(3):
            if k[i] == -1:
                q = list(k)
                q[i] = 1
                out.append((p, pts[tuple(q)]))
    return out


def bag_center(J):
    t, f = body_axes(J)
    return _add(_add(J['chest'], t, -12), f, 12)


def bag_lines(J):
    t, f = body_axes(J)
    return [(a, b, BAG, 3) for a, b in box_edges(bag_center(J), t, f, 12, 6, 12)]


def hug_bag(J):
    """双手从两侧把背包抱在胸前。"""
    c = bag_center(J)
    for sd, sg in (('_r', 1), ('_l', -1)):
        J = arm_to(J, sd, _add(c, (0, 0, 1), sg * 14), (0, -1, sg * 0.6))
    return J


# ---------- 深蹲：抱装书的背包在胸前（成人居家第 4 级、纯徒手第 5 级） ----------
def squat_load():
    fr, tot = timeline([(SQ_UP, ANK, 2.0, 0.6, '吸气', '自然呼吸'), (SQ_DN, ANK, 1.0, 0.4, '呼气')])
    Js = frames_to_J(fr, lambda q, anc: hug_bag(body(q, anc)))
    cell = level_cell('squat-load', Js, tot, 'front', moving=bag_lines, title2='正面')
    return levels_sheet('深蹲：其他难度级', [
        ('抱装书的背包在胸前', cell,
         [(1, '双手从两侧把装书的背包抱在胸前，贴着身体（纯徒手版正文没写抱在哪，图上画在胸前）'), (2, '和徒手深蹲一样：屁股向后下坐，膝盖对着脚尖'),
          (3, '吸气，下蹲约 2 秒 → 呼气，站起约 1 秒')])], '徒手深蹲')


# ---------- 13–17 岁深蹲第 1 级：坐椅深蹲 ----------
CH_FRONT = -18             # 椅面前沿 x：蹲到底时屁股正好在椅面上方
CH_SEAT = 44


def squat_chair():
    fr, tot = timeline([(SQ_UP, ANK, 2.0, 0.6, '吸气', '自然呼吸'), (SQ_DN, ANK, 1.0, 0.4, '呼气')])
    Js = frames_to_J(fr)
    gap = min(J['pelvis'][1] for J in Js) - CH_SEAT
    if not 0 < gap < 14:
        raise SystemExit('坐椅深蹲：蹲到底时骨盆离椅面 %.1f，要正好轻轻碰到' % gap)
    chair = [chair3d(CH_FRONT, seat_h=CH_SEAT, depth=40, half_w=22, facing=1), wall3d(CH_FRONT - 42, h=150, half_w=50)]
    cell = level_cell('a13-squat-chair', Js, tot, 'q34', chair, light2=True)
    return levels_sheet('深蹲：坐椅深蹲', [
        ('坐椅深蹲', cell,
         [(1, '身后放一把椅背靠墙的椅子'), (2, '屁股往后下坐，轻轻碰到椅面就站起来，不坐实'),
          (3, '呼吸节奏和徒手深蹲一样，照正文')])], '徒手深蹲')


# ---------- 臀桥第 3 级：胯骨上横放一个哑铃，双手扶住（成人居家） ----------
def gb_bell_center(J):
    return _add(J['pelvis'], (0, 1, 0), 9)


def gb_bell(J):
    return [(a, b, PROP, 4) for a, b in dumbbell3d(gb_bell_center(J), axis=(0, 0, 1), half=15)]


def gb_db_fix(q, anc):
    J = gb_fix(q, anc)
    c = gb_bell_center(J)
    for sd, sg in (('_r', 1), ('_l', -1)):
        J = arm_to(J, sd, _add(c, (0, 0, 1), sg * 11), (0.2, 0.4, sg))
    return J


def glute_bridge_db():
    fr, tot = timeline([(GB_DN, PEL0, 1.0, 0.6, '呼气'), (GB_UP, PEL0, 2.0, 2.0, '吸气', '自然呼吸')])
    Js = frames_to_J(fr, gb_db_fix)
    cell = level_cell('glute-bridge-db', Js, tot, 'q34', moving=gb_bell)
    return levels_sheet('臀桥：其他难度级', [
        ('胯骨上横放一个哑铃', cell,
         [(1, '哑铃横放在胯骨上，双手扶住，别让它滚'), (2, '和臀桥一样：先夹屁股，再把髋顶到最高'),
          (3, '呼气，往上顶约 1 秒 → 顶点停 2 秒，停住时自然呼吸 → 吸气，慢慢放下约 2 秒')])], '臀桥')


# ---------- 单腿罗马尼亚硬拉：扶墙（左脚靠墙站，左手扶墙，右腿往后抬） ----------
WL_Z = -46                                  # 墙面 z（人的左边）
WL_ANK = ('ankle_l', (0, 4, -11))           # 左脚（靠墙一侧）站着不动
WL_HAND = (16, 116, WL_Z + 3)               # 左手扶墙的位置（不动）
WL_UP = dict(torso=90, head=0, uarm=-90, farm=-90, uarm_ab=4, thigh_l=-82, shin_l=-97, thigh_ab_l=2, shin_ab_l=2,
             foot_out_l=6, foot_l=0, thigh=-104, shin=-124, foot=-24, foot_out=6, thigh_ab=3)
# 扶墙这一级：大腿后侧拉紧就停，背保持平（正文"感到大腿后侧被拉紧就停""只下到背还能保持平的深度"），不压到水平
WL_DN = dict(WL_UP, torso=34, head=-4, thigh_l=-80, shin_l=-95, thigh=-146, shin=-146, foot=-100, foot_out=0)


def wl_fix(q, anc):
    J = body(q, anc)
    return ik(J, 'arm_l', WL_HAND, (-0.5, -1, 0))      # 肘尖朝下、朝后，回程不翻肘


def wl_wall():
    z = WL_Z
    return [[((-70, 0, z), (-70, 175, z)), ((110, 0, z), (110, 175, z)), ((-70, 175, z), (110, 175, z)), ((-70, 0, z), (110, 0, z))]]


GRIP = 10                  # 握把中心在手腕外约一掌（顺着前臂）


def grip_of(J, side):
    return _add(J['wr' + side], _norm(_sub(J['wr' + side], J['el' + side])), GRIP)


def bell_in_hand(side):
    def make(J):
        return [(a, b, PROP, 4) for a, b in dumbbell3d(grip_of(J, side), axis=(0, 0, 1), half=8)]
    return make


def hip_hand(J, side, sg):
    """一只手叉腰（照单腿罗马尼亚硬拉原图）。"""
    p = J['pelvis']
    return arm_to(J, side, (p[0] + 3, p[1] + 9, p[2] + sg * (HIP_W + 7)), (-0.35, 0.1, sg))


def slide_target(J, leg, u, hand):
    """持铃手贴着支撑腿前侧往下滑（正文"哑铃贴着腿下滑"）：沿"髋前 → 膝下一点"这条线，u=0 在髋前，u=1 最低点；
    手臂够不到的地方不去，停在够得着的最低处（离腿前侧不变）。"""
    sh = J['sh' + hand]
    reach = SEG['uarm'] + SEG['farm'] - 2 + GRIP
    top = mid3(J['hip' + leg], J['knee' + leg], 0.05)
    low = mid3(J['knee' + leg], J['ankle' + leg], 0.2)
    k = u
    while True:
        p = mid3(mid3(top, J['knee' + leg], min(1.0, k * 2)), low, max(0.0, k * 2 - 1))
        t = (p[0] + 7, p[1], p[2])
        if _len(_sub(t, sh)) <= reach:
            return t
        if k <= 0:            # 站直时手臂垂下够不到髋前：手停在朝髋前方向、手臂伸直的地方（离腿最近）
            return _add(sh, _norm(_sub(t, sh)), reach)
        k -= 0.02


def _u(q, up, dn):
    return max(0.0, min(1.0, (up['torso'] - q['torso']) / (up['torso'] - dn['torso'])))


def bell_slide(J, hand, leg, u, sg):
    """握把中心对准支撑腿前侧那一点：手腕放在它往肩膀方向退一掌的地方。"""
    t = slide_target(J, leg, u, hand)
    sh = J['sh' + hand]
    J = arm_to(J, hand, _add(t, _norm(_sub(sh, t)), GRIP), (-0.2, 0.2, sg))
    miss = _len(_sub(grip_of(J, hand), t))
    if u > 0.95 and miss > 4:
        raise SystemExit('单腿硬拉拿哑铃：最低点哑铃离支撑腿前侧太远（差 %.1f）' % miss)
    return J


# 拿哑铃的两格：髋再往后推一点（支撑膝角照样 165° 不变），哑铃才能贴着大腿往下滑
RD_DB_DN = dict(RD_DN, thigh=-68, shin=-83)
WLB_DN = dict(WL_DN, thigh_l=-68, shin_l=-83)


def _wl_cell(name, fix, moving=None, dn=None):
    fr, tot = timeline([(WL_UP, WL_ANK, 2.0, 0.6, '吸气', '自然呼吸'), (dn or WL_DN, WL_ANK, 1.0, 0.4, '呼气')])
    Js = frames_to_J(fr, fix)
    return level_cell(name, Js, tot, 'q34', wl_wall(), moving=moving, light1=True, light2=True, title1='侧面（墙在人的另一侧）')


RDL_BREATH = '吸气，屁股往后推、上身往下压约 2 秒 → 呼气，臀部发力站直约 1 秒'


def rd_bag_fix(q, anc):
    return hug_bag(body(q, anc))


def rd_bell_fix(q, anc):
    """右腿站，左手拿哑铃（对侧手持）贴着右腿前侧往下滑，右手叉腰。"""
    J = hip_hand(body(q, anc), '_r', 1)
    return bell_slide(J, '_l', '_r', _u(q, RD_UP, RD_DB_DN), -1)


def wl_hip_fix(q, anc):
    """扶墙、空手：左手扶墙，右手叉腰。"""
    return hip_hand(wl_fix(q, anc), '_r', 1)


def wl_bell_fix(q, anc):
    """扶墙、拿哑铃：左腿站、左手扶墙。髋往后推以后，固定一个扶墙点，起点和最低点没法同时舒服（不是够不着就是折得很紧），
    所以手跟着肩顺墙往前、往下滑（和"扶墙、空手"那一格钉住不动不同，侧面看手臂保持同样的弯度），
    右手拿哑铃（对侧手持）贴着左腿前侧往下滑。"""
    J = body(q, anc)
    sh = J['sh_l']
    J = ik(J, 'arm_l', (sh[0] + 22, sh[1] - 30, WL_Z + 3), (-0.5, -1, 0))
    return bell_slide(J, '_r', '_l', _u(q, WL_UP, WLB_DN), 1)


def sl_rdl_bw_levels():
    wall = _wl_cell('sl-rdl-wall', wl_hip_fix)
    fr, tot = timeline([(RD_UP, RD_ANK, 2.0, 0.6, '吸气', '自然呼吸'), (RD_DN, RD_ANK, 1.0, 0.4, '呼气')])
    bag = level_cell('sl-rdl-bag', frames_to_J(fr, rd_bag_fix), tot, 'q34', moving=bag_lines)
    return levels_sheet('单腿罗马尼亚硬拉：扶墙、抱在胸前', [
        ('扶墙', wall, [(1, '侧身站在墙边，一只手扶墙，另一只手叉腰'), (2, '大腿后侧拉紧就停，背保持平'), (3, RDL_BREATH)]),
        ('双手抱背包', bag, [(4, '双手把背包抱在胸前（正文没写抱在哪，这里画在胸前）'), (5, '和不扶时一样：上身和后腿像跷跷板一起动'),
                       (6, RDL_BREATH)])], '单腿罗马尼亚硬拉')


def sl_rdl_home_levels():
    wall = _wl_cell('sl-rdl-wall-home', wl_hip_fix)
    wall_db = _wl_cell('sl-rdl-wall-db', wl_bell_fix, moving=bell_in_hand('_r'), dn=WLB_DN)
    fr, tot = timeline([(RD_UP, RD_ANK, 2.0, 0.6, '吸气', '自然呼吸'), (RD_DB_DN, RD_ANK, 1.0, 0.4, '呼气')])
    free = level_cell('sl-rdl-db', frames_to_J(fr, rd_bell_fix), tot, 'q34', moving=bell_in_hand('_l'))
    return levels_sheet('单腿罗马尼亚硬拉：扶墙、拿哑铃', [
        ('扶墙、空手', wall, [(1, '侧身站在墙边，一只手扶墙，另一只手叉腰'), (2, '大腿后侧拉紧就停，背保持平'), (3, RDL_BREATH)]),
        ('扶墙、拿哑铃', wall_db, [(4, '哑铃拿在站立腿的对侧手里，贴着腿往下滑'), (5, '另一只手扶墙'), (6, RDL_BREATH)]),
        ('不扶（拿哑铃）', free, [(7, '哑铃拿在站立腿的对侧手里，贴着腿往下滑，另一只手叉腰'), (8, '"下放 3 秒"那一级做法相同，呼吸节奏照正文')])],
        '单腿罗马尼亚硬拉')



# ---------- 13–17 岁原地分腿蹲第 1 级：扶墙（墙在左边，左手扶墙） ----------
SW_Z = -44
SW_HAND = (-30, 100, SW_Z + 3)


def ss_wall_fix(q, anc):
    """左手扶墙，跟着身体上下顺着墙滑（手在肩下方约一个前臂长），手臂不折死。"""
    J = ss_fix(q, anc)
    return arm_to(J, '_l', (J['pelvis'][0] + 8, J['sh_l'][1] - 40, SW_Z + 3), (-0.3, -1, -0.2))


def split_squat_wall():
    fr, tot = timeline([(SS_TOP, PEL0, 2.0, 0.5, '吸气', '自然呼吸'), (SS_BOT, PEL0, 1.0, 0.3, '呼气')])
    Js = frames_to_J(fr, ss_wall_fix)
    z = SW_Z
    wall = [[((-120, 0, z), (-120, 170, z)), ((40, 0, z), (40, 170, z)), ((-120, 170, z), (40, 170, z)), ((-120, 0, z), (40, 0, z))]]
    cell = level_cell('a13-split-squat-wall', Js, tot, 'q34', wall, light1=True, light2=True, title1='侧面（墙在人的另一侧）')
    return levels_sheet('原地分腿蹲：扶墙', [
        ('扶墙', cell, [(1, '侧身站在墙边，一只手扶墙帮助站稳'), (2, '和原地分腿蹲一样：上身直立，原地往下，后膝接近地面再起来'),
                      (3, '呼吸节奏和原地分腿蹲一样，照正文')])], '原地分腿蹲')


# ---------- 13–17 岁扶墙单腿硬拉第 2 级：一根手指点墙 ----------
FG_TIP = (22, 112, WL_Z + 1)                 # 指尖点在墙上的位置（不动）
FG_DN = dict(WL_UP, torso=16, head=-6, thigh_l=-80, shin_l=-95, thigh=-164, shin=-164, foot=-92, foot_out=0)   # 照扶墙单腿硬拉那张图


def fg_fix(q, anc):
    """手腕离墙一指远，只用一根手指点着墙。"""
    J = body(q, anc)
    return ik(J, 'arm_l', (FG_TIP[0], FG_TIP[1], FG_TIP[2] + 7), (-0.5, -1, 0))


def finger_line(J):
    return [(J['wr_l'], FG_TIP, INK, 2)]


def sl_rdl_finger():
    fr, tot = timeline([(WL_UP, WL_ANK, 2.0, 0.6, '吸气', '自然呼吸'), (FG_DN, WL_ANK, 1.0, 0.4, '呼气')])
    Js = frames_to_J(fr, fg_fix)
    cell = level_cell('a13-sl-rdl-finger', Js, tot, 'q34', wl_wall(), moving=finger_line, light1=True, light2=True, title1='侧面（墙在人的另一侧）')
    return levels_sheet('扶墙单腿硬拉：一根手指点墙', [
        ('一根手指点墙', cell, [(1, '侧身站在墙边，靠墙那只手只用一根手指点着墙，不靠墙撑'), (2, '和扶墙时一样：从头到后脚跟像一块木板绕着髋转'),
                          (3, '吸气，慢慢前倾约 2 秒 → 呼气，回来约 1 秒')])], '扶墙单腿硬拉')


FIGS = {
    'squat': ('徒手深蹲', _svg(squat_build)),
    'split-squat': ('原地分腿蹲', _svg(split_squat_build)),
    'split-squat-stool': ('分腿蹲第 2 级：后脚搭矮凳', _svg(stool_build)),
    'bss': ('保加利亚分腿蹲', _svg(bss_build)),
    'glute-bridge': ('臀桥', _svg(glute_bridge_build)),
    'hip-hinge-wall': ('先学屈髋', _svg(hip_hinge_build)),
    'sl-rdl': ('单腿罗马尼亚硬拉', _svg(sl_rdl_build)),
    'wall-sit': ('靠墙静蹲', _svg(wall_sit_build)),
    'calf-raise': ('提踵', _svg(calf_raise_build)),
    'plank': ('平板支撑', _svg(plank_build)),
    'side-plank': ('侧撑', _svg(side_plank_build)),
    'dead-bug': ('死虫式', _svg(dead_bug_build)),
    'superman': ('超人式', _svg(superman_build)),
    'bird-dog': ('鸟狗式', _svg(bird_dog_build)),
    'squat-load': ('深蹲：其他难度级', squat_load),
    'glute-bridge-db': ('臀桥：其他难度级', glute_bridge_db),
    'sl-rdl-bw-levels': ('单腿罗马尼亚硬拉：扶墙、抱在胸前', sl_rdl_bw_levels),
    'sl-rdl-home-levels': ('单腿罗马尼亚硬拉：扶墙、拿哑铃', sl_rdl_home_levels),
    'a13-squat-chair': ('深蹲：坐椅深蹲', squat_chair),
    'a13-split-squat-wall': ('原地分腿蹲：扶墙', split_squat_wall),
    'a13-sl-rdl-finger': ('扶墙单腿硬拉：一根手指点墙', sl_rdl_finger),
}
