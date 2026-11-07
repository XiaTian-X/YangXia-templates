"""65 岁以上-椅子辅助版（v1.8，3D 火柴人 + 动图）：content/senior/moves.md 1–10 号动作 + content/senior/warmup.md 热身、整理。
图号前缀 a65-。平衡动作（6–9 号、热身 4–5、整理小腿）每一帧手都用 ik 钉在椅背 / 台面上；台阶全程扶扶手。

道具摆放（与 content/senior/prep.md 一致）：
  A 椅（扶的）：座面朝墙、前腿顶住墙，人站在椅背后面约一小步；
  B 椅（坐的）：平时椅背靠墙；站着做 2、3、6、7 号时搬到身后。
本地补充函数：wall()（带斜线的墙）、run()/stand_J()（按骨盆 + 脚 + 手目标逐帧生成，走路类动作用）、
footprints()（俯视脚印，静态 / 动图）、tag()（道具名小字）。"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from figures3d import *   # noqa: F401,F403
from figures3d import _add, _sub, _norm, _len, _ease   # noqa: F401
from figures import arrow, cross, check, label, OK, ACC, PROP, INK, FAR, GROUND   # noqa: F401

GA, GK = 250, 232          # 动图面板地面 y（高 270）/ 关键帧面板地面 y（高 250）
GB, GBK = 226, 224         # 背面视角：近处的 B 椅在画面更低，地面上移
SEAT = 46
# A 椅：座面朝墙、前腿顶住墙；人在椅背后面
AX, ATOP = 22, 108         # 椅背 x、椅背顶 y（约到腰）
A_WALL = AX + 40           # 墙
FAINT = '#dfe4ea'           # 挡在人前面的 B 椅（背面视角）画得更淡
HZ = 17                    # 双手在椅背上的左右位置
BX = -22                   # B 椅（身后）座面前沿
DEBUG = {}                 # 自检用：图号 → [(名字, Js, 视角, contacts)]

BANNED = ['kcal', '千卡', '大卡', '卡路里', '热量', '赤字', '减重', '减肥', '减脂', '节食', '断食', '称重', '体重', '上秤',
          '腰围', 'BMI', '力竭', '极限', '排名', '酒', '咖啡', '跳跃', '开合跳', '跳绳', '蹦', '闭眼', '屏息', '憋气', 'kg']


# ======================================================================= 小工具
def chairA():
    return chair3d(A_WALL, back_h=ATOP - SEAT)


def chairB(front=BX):
    return chair3d(front)


def wall(x, view, X0, GY, s=1.0, h=170, half_w=70, away=1, col=PROP):
    """墙：侧面画竖线 + 墙后斜线；俯视画一条线；正面 / 背面 / 斜前方画浅色边框。away=+1 表示墙后在 +x 一侧。"""
    if view in ('side', 'lside'):
        sg = away * (1 if view == 'side' else -1)
        px = X0 + (x if view == 'side' else -x) * s
        o = ['<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="4" stroke-linecap="round"/>'
             % (px, GY, px, GY - h * s, col)]
        y = GY - 4 * s
        while y > GY - h * s + 4:
            o.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="1.5"/>'
                     % (px, y, px + sg * 7 * s, y - 7 * s, col))
            y -= 12 * s
        return "".join(o)
    if view == 'top':
        a = (X0 + x * s, GY - half_w * s)
        o = ['<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="4"/>' % (a[0], a[1], a[0], GY + half_w * s, col)]
        y = GY - half_w * s + 4
        while y < GY + half_w * s:
            o.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="1.5"/>' % (a[0], y, a[0] + away * 7 * s, y + 7 * s, col))
            y += 12 * s
        return "".join(o)
    segs = wall3d(x, h, half_w)
    P4 = project({'a': (x, 0, -half_w), 'b': (x, h, -half_w), 'c': (x, h, half_w), 'd': (x, 0, half_w)}, view, X0, GY, s)
    o = '<polygon points="%s" fill="#f1f5f9" stroke="none"/>' % " ".join("%.1f,%.1f" % P4[k] for k in 'abcd')
    o += prop3d(segs, view, X0, GY, s, col=PROP_LIGHT, w=3)
    P = project({'a': (x, h - 14, -half_w + 6)}, view, X0, GY, s)['a']
    o += label(P[0] + (6 if view != 'front' else -6), P[1], '墙', '#9ca3af', 11, 'start' if view != 'front' else 'end')
    return o


def tag(view, X0, GY, pt, text, s=1.0):
    P = project({'a': pt}, view, X0, GY, s)['a']
    return label(P[0], P[1], text, '#6b7280', 11 if s >= 0.9 else 10, 'middle')


def scene_A(view, X0, GY, s=1.0, bchair=True, tags=True):
    """A 椅在前（前腿顶墙），B 椅在身后。"""
    lightA = view in ('front', 'q34')
    o = wall(A_WALL, view, X0, GY, s, half_w=34 if view == 'top' else 70)
    o += prop3d(chairA(), view, X0, GY, s, col=PROP_LIGHT if lightA else PROP)
    if bchair:
        o += prop3d(chairB(), view, X0, GY, s, col=FAINT if view in ('back', 'q34') else PROP, w=3 if view in ('back', 'q34') else 4)
    if tags and view == 'side':
        o += tag(view, X0, GY, ((AX + A_WALL) / 2, 22, 0), 'A 椅', s)
        if bchair:
            o += tag(view, X0, GY, (BX - 20, 22, 0), 'B 椅', s)
    return o


def scene_B(view, X0, GY, s=1.0, front=30, tags=True):
    """B 椅椅背靠墙（坐着的动作）。"""
    o = wall(front - 47, view, X0, GY, s, away=-1, half_w=36)
    o += prop3d(chairB(front), view, X0, GY, s, col=PROP_LIGHT if view in ('front', 'q34') else PROP)
    if tags and view == 'side':
        o += tag(view, X0, GY, (front - 20, 22, 0), 'B 椅', s)
    return o


def fl(view, x1, x2, GY, X0, s=1.0):
    if view == 'back':
        return floor(view, x1, x2, GY, X0=X0, near=45, far=-60, s=s)
    if view in ('front', 'q34'):
        return floor(view, x1, x2, GY, X0=X0, near=45, far=-80, s=s)
    return floor(view, x1, x2, GY, s=s)


def grip_A(J, sides='rl'):
    """手钉在 A 椅椅背顶上。"""
    for sd in sides:
        sg = 1 if sd == 'r' else -1
        J = ik(J, 'arm_' + sd, (AX, ATOP + 1, sg * HZ), (-0.6, -1, sg * 0.6))
    return J


def contacts_A(sides='rl'):
    return [('wr_' + sd, (AX, ATOP + 1, (1 if sd == 'r' else -1) * HZ), 1.0) for sd in sides]


def lerp(a, b, u):
    if isinstance(a, tuple):
        return tuple(lerp(x, y, u) for x, y in zip(a, b))
    return a + (b - a) * u


def run(keys, fps=FPS):
    """keys: [(状态 dict, 过渡到下一个的秒数, 停留秒数)]，循环。状态里的数 / 元组按缓动插值；
    状态可带 'lift': {'ar': 高度}，表示从这个状态过渡到下一个时这只脚走一个抬起的弧线。返回 (状态列表, 总秒数)。"""
    out, total = [], 0.0
    n = len(keys)
    for i in range(n):
        a, move, hold = keys[i]
        b = keys[(i + 1) % n][0]
        for _ in range(int(round(hold * fps))):
            out.append(dict(a))
        steps = max(1, int(round(move * fps)))
        for k in range(1, steps + 1):
            u0 = k / steps
            u = _ease(u0)
            st = {key: lerp(a[key], b[key], u) for key in a if key != 'lift'}
            for key, h in a.get('lift', {}).items():
                x, y, z = st[key]
                st[key] = (x, y + h * math.sin(math.pi * u0), z)
            out.append(st)
        total += hold + move
    return out, total


STAND = dict(torso=89, head=0, uarm=-90, farm=-90, uarm_ab=6, farm_ab=4, thigh=-90, shin=-90, thigh_ab=3, shin_ab=3,
             foot=0, foot_out=0)


def stand_J(st, hands, base=STAND):
    """骨盆钉在 st['pel']，两脚用 ik 放到 st['ar'] / st['al']（踝），hands(J, st) 负责手。"""
    q = dict(base)
    for k, v in st.items():
        if k not in ('pel', 'ar', 'al', 'lift', 'u'):
            q[k] = v
    J = body(q, ('pelvis', st['pel']))
    J = ik(J, 'leg_r', st['ar'], (1, 0, 0.15))
    J = ik(J, 'leg_l', st['al'], (1, 0, -0.15))
    return hands(J, st) if hands else J


def S(**kw):
    """站姿状态的简写：pel、ar、al 必填。"""
    return kw


def badge():
    return play_badge(355, 26)


def vlabel(x, y, text):
    return label(x, y, text, '#6b7280', 11, 'middle')


# ---------- 俯视脚印 ----------
def _fp(J, sd):
    a, t = J['ankle' + sd], J['toe' + sd]
    d = _norm((t[0] - a[0], 0, t[2] - a[2]))
    heel = _add(a, d, -5)
    toe = _add(a, d, SEG['foot'])
    return heel, toe


def footprints(J, X0, GY, s, ghost=False, only=None):
    """静态：俯视两只脚的脚印（右脚深色在画面下方，左脚浅灰）。ghost=True 画成虚线轮廓（挪动前的位置）。"""
    o = []
    for sd, col in (('_l', FAR), ('_r', INK)):
        if only and sd != only:
            continue
        h, t = _fp(J, sd)
        cx, cy = X0 + (h[0] + t[0]) / 2 * s, GY + (h[2] + t[2]) / 2 * s
        ang = math.degrees(math.atan2(t[2] - h[2], t[0] - h[0]))
        rx = (_len(_sub(t, h)) / 2 + 1) * s
        style = ('fill="none" stroke="%s" stroke-width="2" stroke-dasharray="4 3"' % col) if ghost else ('fill="%s"' % col)
        o.append('<ellipse cx="%.1f" cy="%.1f" rx="%.1f" ry="%.1f" %s transform="rotate(%.1f %.1f %.1f)"/>'
                 % (cx, cy, rx, 4.6 * s, style, ang, cx, cy))
    return "".join(o)


def footprints_anim(Js, tot, X0, GY, s):
    """动图：俯视脚印跟着踝走；脚抬起来时变淡。脚尖朝前（foot_out=0）时脚印不转。"""
    dur = "%.2fs" % tot
    o = []
    for sd, col in (('_l', FAR), ('_r', INK)):
        cx, cy, op = [], [], []
        for J in Js + Js[:1]:
            h, t = _fp(J, sd)
            cx.append("%.1f" % (X0 + (h[0] + t[0]) / 2 * s))
            cy.append("%.1f" % (GY + (h[2] + t[2]) / 2 * s))
            op.append("0.35" if J['ankle' + sd][1] > 6.5 else "1")
        o.append('<ellipse cx="%s" cy="%s" rx="%.1f" ry="%.1f" fill="%s">'
                 '<animate attributeName="cx" dur="%s" repeatCount="indefinite" values="%s"/>'
                 '<animate attributeName="cy" dur="%s" repeatCount="indefinite" values="%s"/>'
                 '<animate attributeName="opacity" dur="%s" repeatCount="indefinite" values="%s" calcMode="discrete"/></ellipse>'
                 % (cx[0], cy[0], 11 * s, 4.6 * s, col, dur, ";".join(cx), dur, ";".join(cy), dur, ";".join(op[:-1])))
    return "".join(o)


def hand_dots_anim(Js, tot, X0, GY, s, sides=('_r', '_l')):
    dur = "%.2fs" % tot
    o = []
    for sd in sides:
        xs = ";".join("%.1f" % (X0 + J['wr' + sd][0] * s) for J in Js + Js[:1])
        ys = ";".join("%.1f" % (GY + J['wr' + sd][2] * s) for J in Js + Js[:1])
        J0 = Js[0]['wr' + sd]
        o.append('<circle cx="%.1f" cy="%.1f" r="5" fill="%s"><animate attributeName="cx" dur="%s" repeatCount="indefinite" values="%s"/>'
                 '<animate attributeName="cy" dur="%s" repeatCount="indefinite" values="%s"/></circle>'
                 % (X0 + J0[0] * s, GY + J0[2] * s, INK if sd == '_r' else FAR, dur, xs, dur, ys))
    return "".join(o)


def fade(svg, tot, sh, fin=0.35, fout=0.45, back=0.35):
    """走路类动图回到起点那一下：先淡出、回位、再淡入，看不到"往后一闪"。
    帧序列已经往后转了 sh 秒（第 0 帧 = 人站稳、完全不透明的时刻），所以淡出 / 淡入落在循环中间，
    第 0 帧 opacity = 1（静态显示、打印都清楚）。"""
    kt = [0, (tot - back - fout - sh) / tot, (tot - back - sh) / tot, (tot - sh) / tot, (tot - sh + fin) / tot, 1]
    return ('<g><animate attributeName="opacity" dur="%.2fs" repeatCount="indefinite" keyTimes="%s" values="1;1;0;0;1;1"/>%s</g>'
            % (tot, ";".join("%.4f" % k for k in kt), svg))


def fwd(x, y):
    return arrow((x, y), (x + 40, y), col=PROP, w=2) + label(x + 46, y + 4, '前', '#6b7280', 11)


def legend_feet(x, y):
    return (label(x, y, '深色：右脚', INK, 11) + label(x + 72, y, '浅色：左脚', '#6b7280', 11))


def finish(fid, svg):
    for w in BANNED:
        if w in svg:
            raise SystemExit('%s：图里出现了禁用词"%s"' % (fid, w))
    return svg


# ======================================================================= 1. 坐站起（参考实现 sit2stand，加墙）
CH_X = 30                                    # B 椅座面前沿；椅背靠墙（墙在 x = -12）
ST_SIT = dict(torso=82, uarm=-75, farm=-8, uarm_ab=10, farm_ab=-4, thigh=-4, thigh_ab=5, shin=-96, foot_out=12)
ANK3 = ('ankle_r', body(ST_SIT, ('pelvis', (CH_X - 8, SEAT + 6, 0)))['ankle_r'])   # 坐在前半部分
ST_LEAN = dict(ST_SIT, torso=56, head=-6, uarm=-60, farm=-20)
ST_UP = dict(torso=90, uarm=-90, farm=-90, uarm_ab=6, farm_ab=4, thigh=-90, thigh_ab=5, shin=-90, foot_out=12)


def thigh_hands(J):
    """双手撑在大腿上（第 1–3 周的默认做法）：沿大腿找肩膀够得着的最远一点，手放在大腿上面；站直时够不到就自然垂在大腿前。"""
    for sd, sg in (('r', 1), ('l', -1)):
        hip, kn, sh = J['hip_' + sd], J['knee_' + sd], J['sh_' + sd]
        d = _norm(_sub(kn, hip))
        nrm = (-d[1], d[0], 0)                       # 大腿上面（矢状面里垂直于大腿、朝上 / 朝前）
        best = None
        for i in range(11):
            f = 0.6 - i * 0.06
            t = _add(_add(_add(hip, _sub(kn, hip), f), nrm, 5), (0, 0, sg * 3))
            if _len(_sub(t, sh)) <= 58:
                best = t
                break
        if best is None:
            best = _add(_add(hip, nrm, 6), (0, 0, sg * 3))
        J = ik(J, 'arm_' + sd, best, (-1, -0.2, sg * 0.5))
    return J


def st_fix(q, anc):
    return thigh_hands(body(q, anc))


def f01():
    # 前倾 1.2 秒 + 站起 1.6 秒；坐下：站直 → 前倾 1.8 秒 + 坐回 1.2 秒 = 约 3 秒（"一千零一……一千零三"）
    fr, tot = timeline([(ST_SIT, ANK3, 1.2, 0.6), (ST_LEAN, ANK3, 1.6, 0.2), (ST_UP, ANK3, 1.8, 0.8), (ST_LEAN, ANK3, 1.2, 0.0)])
    Js = frames_to_J(fr, st_fix)
    DEBUG['a65-01-sit-to-stand'] = [('坐站起', Js, ['side', 'q34'], [])]
    ch = chairB(CH_X)
    a1 = (fl('side', 20, 400, GA, 190) + scene_B('side', 190, GA, front=CH_X) + animate(Js, tot, 'side', 190, GA) + badge())
    GQ = GA - 16
    a2 = (fl('q34', 20, 400, GQ, 210) + scene_B('q34', 210, GQ, front=CH_X) + animate(Js, tot, 'q34', 210, GQ) + badge())
    js, jl, ju = st_fix(ST_SIT, ANK3), st_fix(ST_LEAN, ANK3), st_fix(ST_UP, ANK3)
    X = 100
    bg = fl('side', 8, 202, GK, X) + scene_B('side', X, GK, front=CH_X, tags=False)
    s, P = draw(js, 'side', X, GK)
    k1 = bg + s + mk((P['pelvis'][0] - 4, P['pelvis'][1] - 26), 1) + mk((P['ankle_r'][0] + 24, GK - 14), 2)
    s, P = draw(jl, 'side', X, GK)
    k2 = bg + s + mk((P['head'][0] + 8, P['head'][1] - 26), 3)
    g, _ = draw(js, 'side', X, GK, ghost=True)
    s, P = draw(ju, 'side', X, GK)
    k3 = (bg + g + s + arrow((185, 170), (185, 105))
          + mk((P['pelvis'][0] + 24, P['pelvis'][1] - 6), 4)
          + arrow((P['pelvis'][0] - 8, P['pelvis'][1] + 22), (P['pelvis'][0] - 36, P['pelvis'][1] + 32), curve=8)
          + mk((P['pelvis'][0] - 30, P['pelvis'][1] + 4), 5))
    bad = plant(dict(ST_LEAN, torso=70, thigh=-30, shin=-100, thigh_ab=-8), 'shin_ab',
                body(ST_SIT, ('pelvis', (0, 0, 0)))['ankle_r'][2], lo=-10, hi=60)
    GF = GK - 16
    s, P = draw(st_fix(bad, ANK3), 'front', 105, GF)
    k4 = (fl('front', 8, 202, GF, 105) + wall(CH_X - 47, 'front', 105, GF, half_w=36) + prop3d(ch, 'front', 105, GF, col=PROP_LIGHT) + s
          + cross(178, 62) + mk((P['knee_l'][0] + 20, P['knee_l'][1] - 6), '!9'))
    svg = sheet('坐站起', [('侧面', a1), ('斜前方', a2)],
                [('坐在椅子前半部分', k1), ('身体前倾', k2), ('站直；坐下时慢慢坐', k3), ('错误：膝盖往里扣', k4)],
                [('准备', [(1, '坐在 B 椅前半部分，椅背靠墙放稳'), (2, '双脚与肩同宽、踩实，脚往回收到膝盖正下方')]),
                 ('做法', [(3, '身体往前倾，鼻子差不多到脚尖上方'), (4, '双腿用力站起来，站直'),
                         (5, '再慢慢坐回去：屁股先往后找椅子')]),
                 ('要点', [(6, '第 1–3 周需要时双手撑在大腿上帮忙（椅子有扶手的也可以撑扶手）'), (7, '第 4 周尽量不用手，双手交叉放胸前，撑不住随时扶'),
                         (8, '坐下时没有"咚"的一声，才算慢慢坐下')]),
                 ('常见错误', [('!9', '膝盖往里扣 → 站起时想着膝盖往小脚趾方向轻轻推'),
                           ('!10', '往后"一屁股"坐下 → 屁股先往后找椅子，数着慢慢坐')]),
                 ('呼吸与节奏', '站起时呼气，坐下时吸气。动图节奏：前倾、站起来；再慢慢坐回去，屁股先往后找椅子。'
                           '第 3 周起坐下时数"一千零一、一千零二、一千零三"，数完正好坐到椅子上（约 3 秒）。')],
                note='太难：在椅子上加一个硬坐垫，坐高一点更容易站起来。膝盖不舒服：先加坐垫坐高一点，还疼今天就不做。'
                     '家人站在前侧方，伸手就能扶到；也可以把手机放在前面录，看膝盖是不是对着脚尖。',
                sub='65 岁以上 · 扶椅版')
    return finish('a65-01', svg)


# ======================================================================= 2. 扶椅踮脚
HR_FLAT = dict(STAND, torso=89, thigh_ab=2, shin_ab=2, foot_out=4)
HR_TOE = body(HR_FLAT, ('ankle_r', (0, 4, 9)))['toe_r']
HR_ANC = ('toe_r', HR_TOE)
HR_UP = dict(HR_FLAT, foot=-46)


def hr_fix(q, anc):
    return grip_A(body(q, anc))


def f02():
    fr, tot = timeline([(HR_FLAT, HR_ANC, 1.5, 0.6), (HR_UP, HR_ANC, 3.0, 1.0)])   # 慢慢踮起，停 1 秒，放下约 3 秒
    Js = frames_to_J(fr, hr_fix)
    DEBUG['a65-02-heel-raise'] = [('踮脚', Js, ['side', 'back'], contacts_A())]
    a1 = fl('side', 20, 400, GA, 190) + scene_A('side', 190, GA) + animate(Js, tot, 'side', 190, GA) + badge()
    a2 = fl('back', 20, 400, GB, 210) + scene_A('back', 210, GB) + animate(Js, tot, 'back', 210, GB) + badge()
    jf, ju = hr_fix(HR_FLAT, HR_ANC), hr_fix(HR_UP, HR_ANC)
    X = 102
    s, P = draw(jf, 'side', X, GK)
    k1 = (fl('side', 8, 202, GK, X) + scene_A('side', X, GK) + s + mk((P['wr_r'][0] + 2, P['wr_r'][1] - 22), 2)
          + mk((P['ankle_r'][0] - 20, GK - 16), 1) + mk((X + BX - 20, GK - 64), 3))
    g, _ = draw(jf, 'side', X, GK, ghost=True)
    s, P = draw(ju, 'side', X, GK)
    k2 = (fl('side', 8, 202, GK, X) + scene_A('side', X, GK, tags=False) + g + s
          + arrow((P['ankle_r'][0] - 16, GK - 4), (P['ankle_r'][0] - 16, GK - 34))
          + mk((P['ankle_r'][0] - 32, GK - 22), 4) + mk((P['head'][0] - 28, P['head'][1] + 4), 5))
    XB = 105
    s, P = draw(ju, 'back', XB, GBK)
    k3 = (fl('back', 8, 202, GBK, XB) + scene_A('back', XB, GBK) + s
          + guide(P['knee_r'], (P['ankle_r'][0] + (P['ankle_r'][0] - P['knee_r'][0]) * 0.3, P['ankle_r'][1] + 12))
          + guide(P['knee_l'], (P['ankle_l'][0] + (P['ankle_l'][0] - P['knee_l'][0]) * 0.3, P['ankle_l'][1] + 12))
          + mk((P['ankle_r'][0] + 22, P['ankle_r'][1] - 10), 7) + check(178, 64))
    bad = hr_fix(dict(HR_UP, foot_out=-22, shin_ab=11, thigh_ab=-2), HR_ANC)
    s, P = draw(bad, 'back', XB, GBK)
    k4 = (fl('back', 8, 202, GBK, XB) + scene_A('back', XB, GBK) + s + cross(178, 64)
          + mk((P['ankle_r'][0] + 20, P['ankle_r'][1] - 12), '!12'))
    svg = sheet('扶椅踮脚', [('侧面', a1), ('背面（家人从后面看）', a2)],
                [('双手扶椅背站好', k1), ('慢慢踮起，停 1 秒', k2), ('背面：脚踝是直的', k3), ('错误：脚踝往外歪', k4)],
                [('准备', [(1, 'A 椅前腿顶住墙，站在椅背后面约一小步'), (2, '双手扶椅背，两脚与髋同宽、脚尖朝前'),
                         (3, 'B 椅放在身后，累了随时坐（先用小腿碰到椅子再坐）')]),
                 ('做法', [(4, '慢慢踮起脚跟，从大脚趾根部往上顶'), (5, '踮到最高停 1 秒'),
                         (6, '再慢慢放下；第 3 周起数到"一千零三"正好放平')]),
                 ('要点', [(7, '从后面看，两只脚踝是直的，不往外歪'), (8, '身体站直，手扶稳'), (9, '练的是小腿和脚踝')]),
                 ('常见错误', [('!10', '身体前后晃 → 站直，手扶稳，踮得低一点'), ('!11', '放下太快 → 按"一千零一……"数着放'),
                           ('!12', '脚踝往外歪 → 从大脚趾根部往上顶')]),
                 ('呼吸与节奏', '踮起时呼气，放下时吸气。动图节奏：慢慢踮起，停 1 秒，再慢慢放下；第 3 周起放下时数'
                           '"一千零一、一千零二、一千零三"，数完正好放平（约 3 秒）。')],
                note='太难：坐在 B 椅上，双脚踩地，抬起脚跟再放下。小腿抽筋：停下坐下，脚尖往自己这边勾、轻轻揉，当天不再做。'
                     '跟腱疼改成坐着做；脚底发麻、踩地没感觉的，先坐着做，问过医生再站着做。家人站在 B 椅旁边、离半步远。',
                sub='65 岁以上 · 扶椅版')
    return finish('a65-02', svg)


# ======================================================================= 3. 扶椅侧抬腿
SL0 = dict(STAND, thigh=-88, shin=-92, thigh_ab=3, shin_ab=3, thigh_l=-88, shin_l=-93, thigh_ab_l=3, shin_ab_l=3, foot_l=0, foot_out_l=0)
SL_ANC = ('ankle_l', (0, 4, -9))
SL1 = dict(SL0, thigh=-90, shin=-90, thigh_ab=19, shin_ab=19)


def sl_fix(q, anc):
    return grip_A(body(q, anc))


def f03():
    fr, tot = timeline([(SL0, SL_ANC, 2.0, 0.6), (SL1, SL_ANC, 2.0, 0.5)])
    Js = frames_to_J(fr, sl_fix)
    DEBUG['a65-03-side-leg-raise'] = [('侧抬腿', Js, ['side', 'back'], contacts_A())]
    a1 = fl('side', 20, 400, GA, 190) + scene_A('side', 190, GA) + animate(Js, tot, 'side', 190, GA) + badge()
    a2 = fl('back', 20, 400, GB, 200) + scene_A('back', 200, GB) + animate(Js, tot, 'back', 200, GB) + badge()
    j0, j1 = sl_fix(SL0, SL_ANC), sl_fix(SL1, SL_ANC)
    XB = 100
    g, P0 = draw(j0, 'back', XB, GBK, ghost=True)
    s, P = draw(j1, 'back', XB, GBK)
    k1 = (fl('back', 8, 202, GBK, XB) + scene_A('back', XB, GBK) + g + s
          + guide((P['sh_l'][0] - 16, P['sh_l'][1]), (P['sh_r'][0] + 16, P['sh_r'][1]))
          + arrow((P0['knee_r'][0] + 8, P0['knee_r'][1] + 4), (P['knee_r'][0] + 14, P['knee_r'][1] + 2), curve=-6)
          + mk((P['ankle_r'][0] + 26, P['ankle_r'][1] - 16), 3) + mk((P['sh_r'][0] + 30, P['sh_r'][1] - 4), 6))
    X = 102
    s, P = draw(j0, 'side', X, GK)
    k2 = (fl('side', 8, 202, GK, X) + scene_A('side', X, GK) + s + mk((P['wr_r'][0] + 2, P['wr_r'][1] - 22), 1)
          + mk((P['knee_r'][0] + 20, P['knee_r'][1] - 4), 2))
    bad = sl_fix(dict(SL1, thigh_ab=46, shin_ab=46, lean=-12), SL_ANC)
    s, P = draw(bad, 'back', XB, GBK)
    k3 = (fl('back', 8, 202, GBK, XB) + scene_A('back', XB, GBK) + s + cross(178, 64)
          + guide((P['sh_l'][0] - 14, P['sh_l'][1] + (P['sh_l'][1] - P['sh_r'][1]) * 0.4),
                  (P['sh_r'][0] + 14, P['sh_r'][1] - (P['sh_l'][1] - P['sh_r'][1]) * 0.4), col=ACC)
          + mk((P['sh_r'][0] + 28, P['sh_r'][1] - 18), '!9') + mk((P['ankle_r'][0] + 6, P['ankle_r'][1] - 22), '!10'))
    bad2 = sl_fix(dict(SL1, foot_out=85, foot=50), SL_ANC)
    s, P = draw(bad2, 'back', XB, GBK)
    k4 = (fl('back', 8, 202, GBK, XB) + scene_A('back', XB, GBK) + s + cross(178, 64)
          + mk((P['toe_r'][0] + 14, P['toe_r'][1] - 16), '!11'))
    svg = sheet('扶椅侧抬腿', [('侧面', a1), ('背面', a2)],
                [('背面：抬起一点，脚尖朝前', k1), ('侧面：站着的膝盖别绷死', k2), ('错误：身体歪、抬太高', k3), ('错误：脚尖朝上翻', k4)],
                [('准备', [(1, '双手扶 A 椅椅背，B 椅放在身后'), (2, '身体站直，站着的那条腿膝盖别绷死')]),
                 ('做法', [(3, '一条腿向侧面慢慢抬起一点，脚尖朝前'), (4, '再慢慢放回原位，不越过另一条腿'), (5, '做完换另一侧')]),
                 ('要点', [(6, '两边肩膀保持一样高，身体不往一边歪'), (7, '抬起一点就够了'), (8, '练髋部外侧，帮助站稳')]),
                 ('常见错误', [('!9', '身体往另一边歪 → 两边肩膀一样高，抬低一点'), ('!10', '抬得太高 → 抬起一点就够了'),
                           ('!11', '脚尖朝上翻 → 脚尖一直朝前')]),
                 ('呼吸与节奏', '抬腿时呼气，放下时吸气。动图节奏：慢慢抬起，再慢慢放回原位。')],
                note='太难：脚不离地，只把脚往旁边滑一点再滑回来。髋部、大腿根疼：抬得更低，还疼今天就不做；换过髋关节的，'
                     '按安全须知和医生说的做。自查：请家人从身后看（或把手机放在身后录）两边肩膀是不是一样高。',
                sub='65 岁以上 · 扶椅版')
    return finish('a65-03', svg)


# ======================================================================= 4. 扶墙俯卧撑
WP_TOE = ('toe_r', (0, 1, 10))
WP_BASE = dict(STAND, head=0, foot=-18, foot_out=0, thigh_ab=3, shin_ab=0)


WP_T0, WP_T1 = 88, 75          # 起始（几乎站直）/ 胸口靠近墙 时的躯干角


def wp_body(t, legs=None, head=None):
    lg = (t - 180) if legs is None else legs
    hd = max(0.0, (WP_T0 - t) * 1.0) if head is None else head      # 越靠近墙，头越往后仰一点，不撞墙
    ft = -16 * min(1.0, max(0.0, (WP_T0 - t) / (WP_T0 - WP_T1)))       # 往前靠时脚跟慢慢抬起
    q = dict(WP_BASE, torso=t, thigh=lg, shin=lg, head=hd, foot=ft)
    return body(q, WP_TOE)


_J0 = wp_body(WP_T0)
WP_ANK = _J0['ankle_r'][0]
WP_X = round(WP_ANK + SEG['uarm'] + SEG['farm'])   # 墙：脚踝到墙正好一臂（肩到手腕）
WP_Y = round(_J0['sh_r'][1] - 2)                 # 双手与肩同高
WP_HZ = 21


def wp_hands(J):
    for sd, sg in (('r', 1), ('l', -1)):
        J = ik(J, 'arm_' + sd, (WP_X - 2, WP_Y, sg * WP_HZ), (-0.3, -1, sg * 0.55))
    return J


def wp_fix(q, anc):
    return wp_hands(wp_body(q['torso']))


def f04():
    up, dn = dict(WP_BASE, torso=WP_T0), dict(WP_BASE, torso=WP_T1)
    fr, tot = timeline([(up, WP_TOE, 2.0, 0.6), (dn, WP_TOE, 1.6, 0.3)])
    Js = frames_to_J(fr, wp_fix)
    con = [('wr_r', (WP_X - 2, WP_Y, WP_HZ), 1.0), ('wr_l', (WP_X - 2, WP_Y, -WP_HZ), 1.0), ('toe_r', WP_TOE[1], 0.5)]
    DEBUG['a65-04-wall-pushup'] = [('扶墙俯卧撑', Js, ['side', 'back'], con)]
    X0 = 185
    a1 = fl('side', 20, 400, GA, X0) + wall(WP_X, 'side', X0, GA) + animate(Js, tot, 'side', X0, GA) + badge()
    a2 = fl('back', 20, 400, GB, 210) + wall(WP_X, 'back', 210, GB) + animate(Js, tot, 'back', 210, GB) + badge()
    ju, jd = wp_fix(up, None), wp_fix(dn, None)
    X = 85
    s, P = draw(ju, 'side', X, GK)
    k1 = (fl('side', 8, 202, GK, X) + wall(WP_X, 'side', X, GK) + s
          + '<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="%s" stroke-width="2"/>' % (X + WP_ANK, GK + 9, X + WP_X, GK + 9, OK)
          + '<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="%s" stroke-width="2"/>' % (X + WP_ANK, GK + 4, X + WP_ANK, GK + 13, OK)
          + '<line x1="%.1f" y1="%d" x2="%.1f" y2="%d" stroke="%s" stroke-width="2"/>' % (X + WP_X, GK + 4, X + WP_X, GK + 13, OK)
          + label(X + WP_X + 8, GK + 13, '一臂', OK, 11)
          + mk((X + WP_ANK - 18, GK - 20), 3) + mk((P['wr_r'][0] - 14, P['wr_r'][1] - 22), 4))
    g, _ = draw(ju, 'side', X, GK, ghost=True)
    s, P = draw(jd, 'side', X, GK)
    k2 = (fl('side', 8, 202, GK, X) + wall(WP_X, 'side', X, GK) + g + s + guide(P['head'], P['ankle_r'])
          + arrow((P['chest'][0] - 6, P['chest'][1] - 34), (P['chest'][0] + 16, P['chest'][1] - 44))
          + mk((P['pelvis'][0] + 14, P['pelvis'][1] + 22), 5) + mk((P['el_r'][0] - 2, P['el_r'][1] + 22), 6)
          + mk((P['ankle_r'][0] - 16, GK - 22), 8))
    XB = 105
    s, P = draw(ju, 'back', XB, GBK)
    k3 = (fl('back', 8, 202, GBK, XB) + wall(WP_X, 'back', XB, GBK) + s
          + guide((P['wr_l'][0], P['wr_l'][1]), (P['wr_r'][0], P['wr_r'][1]))
          + mk((P['wr_r'][0] + 18, P['wr_r'][1] - 14), 4) + mk((P['sh_r'][0] + 26, P['sh_r'][1] + 10), 9))
    # 错误：屁股往后撅——腿接近竖直，上身往前折
    bad = wp_hands(wp_body(60, legs=-96, head=22))
    s, P = draw(bad, 'side', X, GK)
    k4 = (fl('side', 8, 202, GK, X) + wall(WP_X, 'side', X, GK) + s + cross(180, 62)
          + mk((P['pelvis'][0] - 22, P['pelvis'][1] - 8), '!11'))
    svg = sheet('扶墙俯卧撑', [('侧面', a1), ('背面', a2)],
                [('站好：离墙约一臂远', k1), ('胸口靠近墙，身体一块板', k2), ('背面：手与肩同高同宽', k3), ('错误：屁股往后撅', k4)],
                [('准备', [(1, '穿防滑鞋，地面干、没有地垫'), (2, '找一面干燥的实墙，不撑门、窗户、镜子'),
                         (3, '面对墙站，离墙大约一臂远，不超过一臂'), (4, '双手与肩同高、同宽撑在墙上，手指朝上')]),
                 ('做法', [(5, '身体从头到脚跟像一块木板'), (6, '弯曲手肘，让胸口靠近墙'), (7, '再推回来，回到起始姿势'),
                         (8, '脚跟可以抬起来')]),
                 ('要点', [(9, '推的时候肩膀往下沉，离开耳朵'), (10, '脚踩稳，不往后滑')]),
                 ('常见错误', [('!11', '屁股往后撅、身体折成一个角 → 收肚子、夹臀，头、屁股、脚跟一条线'),
                           ('!12', '塌腰、肚子往墙那边掉 → 收紧肚子，屁股不往下沉'), ('!13', '耸肩 → 推的时候肩膀往下沉'),
                           ('!14', '离墙太远 → 不超过一臂，越远脚越容易打滑')]),
                 ('呼吸与节奏', '靠近墙时吸气，推开时呼气。动图节奏：慢慢靠近墙，再推回来。')],
                note='太难：离墙近一点。太轻松：推回来时慢慢数 3 下，不要再往后站。手腕疼：整个手掌贴墙、手指朝上，还疼今天就不做；'
                     '肩膀疼：胸口只靠近墙一半。自查：请家人从侧面看头、屁股、脚跟是不是一条线。',
                sub='65 岁以上')
    return finish('a65-04', svg)


# ======================================================================= 5. 坐姿夹背划船
RW_PEL = (CH_X - 6, SEAT + 6, 0)       # 前半部分，背离开椅背
RW_BASE = dict(torso=90, head=0, thigh=-4, thigh_ab=5, shin=-96, shin_ab=3, foot_out=10, uarm=-90, farm=-90, u=0)
RW_ANC = ('ankle_r', body(RW_BASE, ('pelvis', RW_PEL))['ankle_r'])
RW_START = (57, -10, 15)       # 手相对肩：胸口高度往前平伸，拳心相对
RW_END = (5, -34, 22)          # 手在腰旁边


def rw_fix(q, anc):
    J = body(q, anc)
    u = q.get('u', 0)
    J = dict(J)
    for sd in ('_r', '_l'):           # 夹背：肩膀往后、往下一点
        J['sh' + sd] = _add(J['sh' + sd], (-3 * u, -2 * u, 0))
    for sd, sg in (('r', 1), ('l', -1)):
        sh = J['sh_' + sd]
        rel = lerp(RW_START, RW_END, u)
        J = ik(J, 'arm_' + sd, (sh[0] + rel[0], sh[1] + rel[1], sg * rel[2]), (-0.8, -1, sg * 0.25))
    return J


def bottle(J):
    out = []
    for sd in ('_r', '_l'):
        w = J['wr' + sd]
        out.append((_add(w, (0, -9, 0)), _add(w, (0, 10, 0)), '#60a5fa', 7))
    return out


def f05():
    k0, k1_ = dict(RW_BASE, u=0), dict(RW_BASE, u=1)
    fr, tot = timeline([(k0, RW_ANC, 1.5, 0.6), (k1_, RW_ANC, 2.0, 2.0)])      # 往后拉，夹住停 2 秒，慢慢伸回去
    Js = frames_to_J(fr, rw_fix)
    DEBUG['a65-05-seated-row'] = [('划船', Js, ['side', 'q34'], [])]
    a1 = (fl('side', 20, 400, GA, 170) + scene_B('side', 170, GA, front=CH_X) + animate(Js, tot, 'side', 170, GA)
          + animate_prop(Js, tot, 'side', 170, GA, bottle) + badge())
    GQ = GA - 16          # 斜前方：人坐得靠前，脚在画面更低，地面上移
    a2 = (fl('q34', 20, 400, GQ, 205) + scene_B('q34', 205, GQ, front=CH_X) + animate(Js, tot, 'q34', 205, GQ)
          + animate_prop(Js, tot, 'q34', 205, GQ, bottle) + badge())
    js, je = rw_fix(k0, RW_ANC), rw_fix(k1_, RW_ANC)
    X = 82

    def bot(J, view, x0, gy):
        return "".join('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="%s" stroke-linecap="round"/>'
                       % (project({'a': a}, view, x0, gy)['a'] + project({'b': b}, view, x0, gy)['b'] + (c, w)) for a, b, c, w in bottle(J))
    bg = fl('side', 8, 202, GK, X) + scene_B('side', X, GK, front=CH_X, tags=False)
    s, P = draw(js, 'side', X, GK)
    k1 = (bg + s + bot(js, 'side', X, GK) + mk((P['pelvis'][0] - 26, P['pelvis'][1] - 30), 1)
          + mk((P['wr_r'][0] + 6, P['wr_r'][1] - 24), 2) + mk((P['wr_r'][0] + 22, P['wr_r'][1] + 4), 3))
    g, _ = draw(js, 'side', X, GK, ghost=True)
    s, P = draw(je, 'side', X, GK)
    k2 = (bg + g + s + bot(je, 'side', X, GK) + arrow((P['wr_r'][0] + 44, P['wr_r'][1] - 22), (P['wr_r'][0] + 12, P['wr_r'][1] - 14))
          + mk((P['el_r'][0] - 16, P['el_r'][1] + 6), 4) + mk((P['sh_r'][0] - 22, P['sh_r'][1] - 6), 5))
    XQ, GQK = 92, GK - 18
    s, P = draw(je, 'q34', XQ, GQK)
    k3 = (fl('q34', 8, 202, GQK, XQ) + scene_B('q34', XQ, GQK, front=CH_X) + s + bot(je, 'q34', XQ, GQK)
          + mk((P['el_r'][0] + 4, P['el_r'][1] + 22), 4) + mk((P['head'][0] + 26, P['head'][1] + 6), 8))
    bad = rw_fix(dict(k1_, torso=106, head=-6), RW_ANC)
    s, P = draw(bad, 'side', X, GK)
    k4 = (bg + s + bot(bad, 'side', X, GK) + cross(180, 62) + mk((P['neck'][0] - 26, P['neck'][1] - 6), '!11'))
    svg = sheet('坐姿夹背划船', [('侧面', a1), ('斜前方', a2)],
                [('起始：手臂平伸', k1), ('往后拉，夹背停 2 秒', k2), ('斜前方：手拉到腰旁边', k3), ('错误：身体往后仰', k4)],
                [('准备', [(1, '坐在 B 椅前半部分，背离开椅背、坐直'), (2, '双臂向前平伸到胸口高度，拳心相对'),
                         (3, '第 2 周起手里各握一瓶矿泉水，瓶子竖着拿')]),
                 ('做法', [(4, '手肘贴着身体两侧往后拉，拉到手在腰旁边'), (5, '两侧肩胛骨往中间、往下夹，停 2 秒'),
                         (6, '再慢慢伸回去')]),
                 ('要点', [(7, '肩胛骨：后背上、肩膀下面那两块骨头'), (8, '身体不动，只动手臂'),
                         (9, '夹背时两块肩胛骨中间发紧，就是做对了')]),
                 ('常见错误', [('!10', '耸肩 → 拉之前先把肩膀往下放'), ('!11', '身体往后仰 → 坐在前半部分，身体不动')]),
                 ('呼吸与节奏', '往后拉、夹背时呼气，伸回去时吸气。动图节奏：往后拉，夹住停 2 秒，再慢慢伸回去。')],
                note='想让后背多用点力：双手握住毛巾两端放在胸前，往两边拉开、同时夹背，停 2 秒再放松。'
                     '肩膀疼：手臂只伸到肚子的高度，或者不拿水瓶。',
                sub='65 岁以上')
    return finish('a65-05', svg)


# ======================================================================= 6. 扶椅前后脚站
PEL_Y = 89.5


def tandem_states(front_r, pel):
    return S(pel=pel, ar=front_r, al=(0, 4, -9))


def hands_A(J, st):
    return grip_A(J)


def f06():
    TX = -13                      # 往后站一点：前脚脚尖不伸到椅背下面
    side = S(pel=(TX, PEL_Y, 0), ar=(TX, 4, 9), al=(TX, 4, -9))
    semi = S(pel=(TX + 7, 91.2, -4), ar=(TX + 17, 4, 0), al=(TX, 4, -9))
    side_l = dict(side, lift={'ar': 7})
    semi_l = dict(semi, lift={'ar': 7})
    sts, tot = run([(side_l, 1.0, 0.8), (semi_l, 1.0, 3.0)])
    Js = [stand_J(st, hands_A) for st in sts]
    DEBUG['a65-06-tandem-stand'] = [('前后脚站', Js, ['side', 'back'], contacts_A())]
    a1 = fl('side', 20, 400, GA, 190) + scene_A('side', 190, GA) + animate(Js, tot, 'side', 190, GA) + badge()
    XT, YT, ST = 150, 150, 2.1
    a2 = (scene_A('top', XT, YT, s=ST, tags=False) + footprints_anim(Js, tot, XT, YT, ST)
          + hand_dots_anim(Js, tot, XT, YT, ST) + fwd(40, 236) + legend_feet(230, 240) + badge()
          + label(XT + (AX + A_WALL) / 2 * ST, YT - 52, 'A 椅', '#6b7280', 11, 'middle')
          + label(XT + (BX - 20) * ST, YT - 52, 'B 椅', '#6b7280', 11, 'middle'))
    # 关键帧
    js = stand_J(dict(semi), hands_A)
    line = stand_J(S(pel=(TX + 10, PEL_Y - 0.5, -9), ar=(TX + 21, 4, -9), al=(TX, 4, -9)), hands_A)
    XK, YK, SK = 60 - TX * 3.2, 140, 3.2      # 脚印在格子里的位置与站位无关
    j_side = stand_J(dict(side), hands_A)
    fp1 = footprints(j_side, XK, YK, SK, ghost=True, only='_r') + footprints(js, XK, YK, SK)
    h, t = _fp(js, '_l')
    hs, ts = _fp(j_side, '_r')
    k1 = (fp1 + fwd(30, 228)
          + arrow((XK + (hs[0] + ts[0]) / 2 * SK + 10, YK + hs[2] * SK - 2), (XK + (TX + 14) * SK, YK + 4 * SK), curve=-8)
          + mk((XK + TX * SK - 18, YK + 9 * SK), 4)
          + guide((XK + t[0] * SK, YK + t[2] * SK - 2), (XK + t[0] * SK, YK + 4 * SK), col=OK)
          + mk((XK + t[0] * SK + 18, YK + 22), 5) + legend_feet(16, 52))
    h2, t2 = _fp(line, '_l')
    k2 = (footprints(line, XK, YK, SK) + fwd(30, 228)
          + guide((XK + t2[0] * SK, YK - 40), (XK + t2[0] * SK, YK + 4)) + mk((XK + t2[0] * SK + 18, YK - 34), 6)
          + legend_feet(16, 52))
    X = 102
    s, P = draw(js, 'side', X, GK)
    k3 = (fl('side', 8, 202, GK, X) + scene_A('side', X, GK) + s
          + guide((P['face'][0] + 4, P['face'][1]), (X + A_WALL, P['face'][1])) + mk((P['face'][0] + 30, P['face'][1] - 14), 3)
          + mk((P['pelvis'][0] - 22, P['pelvis'][1] + 4), 9))
    bad = stand_J(dict(semi, pel=(TX - 9, PEL_Y - 7, -4), torso=66, head=12), hands_A)
    s, P = draw(bad, 'side', X, GK)
    k4 = (fl('side', 8, 202, GK, X) + scene_A('side', X, GK, tags=False) + s + cross(180, 62)
          + mk((P['pelvis'][0] - 22, P['pelvis'][1] - 6), '!12'))
    svg = sheet('扶椅前后脚站', [('侧面', a1), ('俯视：脚怎么放', a2)],
                [('第 1–2 周：半前后脚', k1), ('第 3 周起：一条线', k2), ('扶稳，眼睛看前方', k3), ('错误：屁股往后撅', k4)],
                [('准备', [(1, '扶 A 椅椅背站好（A 椅不稳就扶厨房台面）'), (2, 'B 椅放在身后，累了随时坐'),
                         (3, '眼睛看前方，不低头看脚')]),
                 ('做法', [(4, '半前后脚：两脚并排站好，把一只脚往前挪'), (5, '挪到它的脚跟内侧贴着另一只脚的大脚趾旁边'),
                         (6, '一条线：前脚的脚跟贴着后脚的脚尖'), (7, '站好保持住，再换另一只脚在前')]),
                 ('要点', [(8, '刚改成一条线的那一周仍然两只手扶，第 4 周再改一只手'), (9, '身体站直，重心放在两脚之间'),
                         (10, '全程自然呼吸，可以小声数秒')]),
                 ('常见错误', [('!11', '手死死攥着椅背、手指发白 → 太难了，退回上一周的站法'),
                           ('!12', '屁股往后撅、上身往前趴到椅背上 → 站直，重心放在两脚之间'),
                           ('!13', '身体往后仰 → 稍微往前一点，重心回到脚掌中间，不靠脚跟撑着'),
                           ('!14', '低头看脚 → 眼睛看前方墙上的一个点')]),
                 ('呼吸与节奏', '全程自然呼吸，可以小声数秒。动图节奏：慢慢把脚挪到位，站稳保持住，再挪回来。')],
                note='头晕、眼前发黑：马上两只手扶住，慢慢坐到身后的 B 椅上，歇好了再说，当天不再做平衡动作。'
                     '家人站在 B 椅旁边，离半步远；一只手扶时站在没扶椅背的那一侧。',
                sub='65 岁以上 · 平衡（全程扶着）')
    return finish('a65-06', svg)


# ======================================================================= 7. 扶椅单腿站
def f07():
    two = S(pel=(0, PEL_Y, 0), ar=(0, 4, 9), al=(0, 4, -9), foot=0, foot_l=0)
    lift = S(pel=(1, PEL_Y - 0.5, -6), ar=(-16, 15, 9), al=(0, 4, -9), foot=-28, foot_l=0)
    sts, tot = run([(two, 1.2, 0.8), (lift, 1.0, 3.0)])
    Js = [stand_J(st, hands_A) for st in sts]
    DEBUG['a65-07-single-leg'] = [('单腿站', Js, ['side', 'back'], contacts_A() + [('ankle_l', (0, 4, -9), 0.5)])]
    a1 = fl('side', 20, 400, GA, 190) + scene_A('side', 190, GA) + animate(Js, tot, 'side', 190, GA) + badge()
    a2 = fl('back', 20, 400, GB, 210) + scene_A('back', 210, GB) + animate(Js, tot, 'back', 210, GB) + badge()
    jl = stand_J(dict(lift), hands_A)
    X = 102
    s, P = draw(jl, 'side', X, GK)
    k1 = (fl('side', 8, 202, GK, X) + scene_A('side', X, GK, tags=False) + s
          + guide((P['face'][0] + 4, P['face'][1]), (X + A_WALL, P['face'][1])) + mk((P['face'][0] + 30, P['face'][1] - 14), 2)
          + mk((P['ankle_r'][0] - 8, P['ankle_r'][1] - 26), 3) + mk((P['knee_l'][0] + 22, P['knee_l'][1] - 2), 4))

    def one_hand(J, st):          # 第 3 周起：一只手扶（左手），右臂自然下垂
        return grip_A(J, 'l')
    jo = stand_J(dict(lift), one_hand)
    XB = 105
    s, P = draw(jo, 'back', XB, GBK)
    k2 = (fl('back', 8, 202, GBK, XB) + scene_A('back', XB, GBK) + s + mk((P['wr_l'][0] - 18, P['wr_l'][1] - 12), 7)
          + mk((P['ankle_l'][0] - 20, P['ankle_l'][1] - 8), 8))
    bad = stand_J(dict(lift, pel=(-9, PEL_Y - 7, -6), torso=66, head=12), hands_A)
    s, P = draw(bad, 'side', X, GK)
    k3 = (fl('side', 8, 202, GK, X) + scene_A('side', X, GK, tags=False) + s + cross(180, 62)
          + mk((P['pelvis'][0] - 22, P['pelvis'][1] - 6), '!11'))
    bad2 = stand_J(dict(lift, head=-80, torso=84), hands_A)
    s, P = draw(bad2, 'side', X, GK)
    k4 = (fl('side', 8, 202, GK, X) + scene_A('side', X, GK, tags=False) + s + cross(180, 62)
          + guide(P['face'], (P['toe_l'][0] + 4, GK - 2), col=ACC) + mk((P['head'][0] - 6, P['head'][1] - 26), '!13'))
    svg = sheet('扶椅单腿站', [('侧面', a1), ('背面', a2)],
                [('一只脚往后轻轻勾起', k1), ('第 3 周起：一只手扶', k2), ('错误：屁股往后撅', k3), ('错误：低头看脚', k4)],
                [('准备', [(1, '扶着 A 椅椅背站好，B 椅放在身后'), (2, '眼睛看前方墙上的一个点')]),
                 ('做法', [(3, '一只脚往后轻轻勾起，离地一点点就够'), (4, '站着那条腿的膝盖别绷死'),
                         (5, '在晃之前放下，换另一只脚')]),
                 ('要点', [(6, '始终扶着，不松手'), (7, '按训练单从两只手减到一只手、一根手指'),
                         (8, '重心放在站着那只脚的脚掌中间'), (9, '全程自然呼吸，可以小声数秒')]),
                 ('常见错误', [('!10', '手死死攥着椅背、手指发白 → 太难了，退回上一周的站法'),
                           ('!11', '屁股往后撅、上身往前趴到椅背上 → 站直，重心在站着那只脚的脚掌中间'),
                           ('!12', '身体往后仰 → 稍微往前一点，重心回到脚掌中间，不靠脚跟撑着'),
                           ('!13', '低头看脚 → 眼睛看前方墙上的一个点')]),
                 ('呼吸与节奏', '全程自然呼吸，可以小声数秒。动图节奏：慢慢勾起脚，站稳保持住，再慢慢放下。')],
                note='站不住就在晃之前放下，慢慢加。头晕、眼前发黑：马上两只手扶住，慢慢坐到身后的 B 椅上，当天不再做平衡动作。'
                     '家人站在 B 椅旁边，离半步远；一只手扶时站在没扶椅背的那一侧。',
                sub='65 岁以上 · 平衡（全程扶着）')
    return finish('a65-07', svg)


# ======================================================================= 8. 扶台面侧向走
CT_X, CT_H = 20, 98          # 台面前沿 x、高度


def counter_front(view, X0, GY, s=1.0, col=PROP, half_w=110):
    return prop3d(counter3d(CT_X, CT_X + 60, CT_H, half_w), view, X0, GY, s, col=col)


def hands_counter(J, st):
    pz = st['pel'][2]
    for sd, sg in (('r', 1), ('l', -1)):
        J = ik(J, 'arm_' + sd, (CT_X + 4, CT_H + 1, pz + sg * 17), (-0.6, -1, sg * 0.6))
    return J


def f08():
    W = 12              # 一步只挪一脚宽
    st = []
    pr, plz = 9, -9
    keys = []
    pz = 0
    seq = [('ar', W), ('al', W), ('ar', W), ('al', W), ('al', -W), ('ar', -W), ('al', -W), ('ar', -W)]
    cur = S(pel=(0, PEL_Y, 0), ar=(0, 4, 9), al=(0, 4, -9))
    for foot, dz in seq:
        a = dict(cur, lift={foot: 6})
        keys.append((a, 0.7, 0.35))
        x, y, z = cur[foot]
        cur = dict(cur)
        cur[foot] = (x, y, z + dz)
        cur['pel'] = (0, PEL_Y, (cur['ar'][2] + cur['al'][2]) / 2)
    keys[0] = (keys[0][0], 0.7, 0.8)
    keys[4] = (keys[4][0], 0.7, 0.8)
    sts, tot = run(keys)
    Js = [stand_J(s_, hands_counter) for s_ in sts]
    DEBUG['a65-08-side-step'] = [('侧向走', Js, ['side', 'back'], [])]
    a1 = fl('side', 20, 400, GA, 170) + counter_front('side', 170, GA) + animate(Js, tot, 'side', 170, GA) + badge()
    a2 = fl('back', 20, 400, GB, 195) + counter_front('back', 195, GB) + animate(Js, tot, 'back', 195, GB) + badge()
    start = stand_J(S(pel=(0, PEL_Y, 0), ar=(0, 4, 9), al=(0, 4, -9)), hands_counter)
    mid = stand_J(S(pel=(0, PEL_Y - 1, 3), ar=(0, 10, 15), al=(0, 4, -9)), hands_counter)
    XB = 100
    s, P = draw(start, 'back', XB, GBK)
    k1 = (fl('back', 8, 202, GBK, XB) + counter_front('back', XB, GBK, half_w=80) + s
          + mk((P['wr_r'][0] + 20, P['wr_r'][1] - 14), 3) + mk((P['ankle_r'][0] + 22, P['ankle_r'][1] - 4), 7))
    g, _ = draw(start, 'back', XB, GBK, ghost=True)
    s, P = draw(mid, 'back', XB, GBK)
    k2 = (fl('back', 8, 202, GBK, XB) + counter_front('back', XB, GBK, half_w=80) + g + s
          + arrow((P['ankle_r'][0] + 4, P['ankle_r'][1] - 30), (P['ankle_r'][0] + 30, P['ankle_r'][1] - 30))
          + mk((P['ankle_r'][0] + 26, P['ankle_r'][1] - 6), 5) + mk((P['knee_r'][0] + 34, P['knee_r'][1] - 30), 8))
    bad = stand_J(S(pel=(0, PEL_Y - 6, 14), ar=(0, 4, 40), al=(0, 4, -9), lean=-10), hands_counter)
    s, P = draw(bad, 'back', XB, GBK)
    k3 = (fl('back', 8, 202, GBK, XB) + counter_front('back', XB, GBK, half_w=80) + s + cross(180, 64)
          + mk((P['ankle_r'][0] + 6, P['ankle_r'][1] - 30), '!11'))
    X = 92
    bad2 = stand_J(S(pel=(-20, PEL_Y - 6, 0), ar=(-22, 4, 9), al=(-22, 4, -9), torso=68, head=10), hands_counter)
    s, P = draw(bad2, 'side', X, GK)
    k4 = (fl('side', 8, 202, GK, X) + counter_front('side', X, GK) + s + cross(180, 62)
          + mk((P['pelvis'][0] - 20, P['pelvis'][1] - 8), '!12'))
    svg = sheet('扶台面侧向走', [('侧面', a1), ('背面', a2)],
                [('面对台面，双手扶着', k1), ('抬起脚，小步横着走', k2), ('错误：步子太大、身体歪', k3), ('错误：离台面越来越远', k4)],
                [('准备', [(1, '先关火，台面上的刀和热水挪开'), (2, '地面擦干、撤掉地垫'), (3, '面对厨房台面站，双手扶着')]),
                 ('做法', [(4, '横着往一边小步走，再走回来'), (5, '每一步把脚抬起来再放下，不拖着地走'),
                         (6, '小步走，两脚不交叉'), (7, '脚尖一直朝前')]),
                 ('要点', [(8, '一步只挪一脚宽'), (9, '身体一直直着、贴近台面，不左右晃'),
                         (10, '第 3 周起一只手扶，第 4 周站稳后可只用一根手指，但不松手')]),
                 ('常见错误', [('!11', '步子迈太大、身体跟着歪 → 一步只挪一脚宽'),
                           ('!12', '越走离台面越远 → 走几步就看一下，身体贴近台面')]),
                 ('呼吸与节奏', '自然呼吸，可以边走边数出声。动图节奏：每一步抬脚、放稳，再迈下一步。')],
                note='台面有多长就走多长，不够就走到头为止，身后不放椅子。家里没有别人时，保持两只手扶。'
                     '自查：家人在旁边看，身体是不是一直直着、没有左右晃。',
                sub='65 岁以上 · 平衡（全程扶着）')
    return finish('a65-08', svg)


# ======================================================================= 9. 扶台面脚跟脚尖走
C9_Z1, C9_Z2 = 30, 90          # 台面在人的右边（z 方向）


def counter_right(view, X0, GY, s=1.0, col=PROP, x1=-40, x2=150):
    if view == 'top':      # 俯视只画台面靠人的那一条边（台面往画面下方延伸）
        a = project({'a': (x1, 0, C9_Z1), 'b': (x2, 0, C9_Z1 + 16)}, 'top', X0, GY, s)
        return ('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="#eef0f3" stroke="%s" stroke-width="3"/>'
                % (a['a'][0], a['a'][1], a['b'][0] - a['a'][0], a['b'][1] - a['a'][1], col))
    return prop3d(box3d(x1, x2, 0, CT_H, C9_Z1, C9_Z2), view, X0, GY, s, col=col)


def hand_right_counter(J, st):
    px = st['pel'][0]
    J = ik(J, 'arm_r', (px + 12, CT_H + 1, C9_Z1 + 3), (-0.6, -1, 0.5))
    return J


def f09():
    STEP = 21
    keys = []
    al, ar = (0, 4, -1.5), (STEP, 4, 1.5)
    base = dict(uarm_l=-90, uarm_ab_l=8)
    cur = S(pel=(STEP / 2, PEL_Y - 0.5, 0), ar=ar, al=al, **base)
    for i, foot in enumerate(['al', 'ar', 'al']):
        a = dict(cur, lift={foot: 7})
        keys.append((a, 1.0, 0.6 if i else 0.9))
        x, y, z = cur[foot]
        cur = dict(cur)
        cur[foot] = (x + 2 * STEP, y, z)
        cur['pel'] = ((cur['ar'][0] + cur['al'][0]) / 2, PEL_Y - 0.5, 0)
    keys.append((cur, 0.15, 1.0))          # 站定 → 淡出 → 回到开头（淡入）重新演示
    sts, tot = run(keys)
    Js = [stand_J(s_, hand_right_counter) for s_ in sts]
    k0 = int(round(0.5 * FPS))             # 循环起点挪到开头站稳的停顿里（淡入已结束、完全不透明）
    Js = Js[k0:] + Js[:k0]
    SH = k0 / FPS
    DEBUG['a65-09-heel-toe-walk'] = [('脚跟脚尖走', Js, ['side', 'top'], [])]
    a1 = (fl('side', 20, 400, GA, 120) + counter_right('side', 120, GA, col=PROP_LIGHT)
          + tag('side', 120, GA, (130, 50, 0), '台面') + fade(animate(Js, tot, 'side', 120, GA), tot, SH) + badge())
    XT, YT, ST = 70, 125, 2.2
    a2 = (counter_right('top', XT, YT, ST, x1=-25, x2=150) + label(XT + 120 * ST, YT + 38 * ST + 4, '台面', '#6b7280', 11, 'middle')
          + fade(footprints_anim(Js, tot, XT, YT, ST) + hand_dots_anim(Js, tot, XT, YT, ST, sides=('_r',)), tot, SH)
          + fwd(40, 240) + legend_feet(230, 244) + badge())
    # 关键帧 1：俯视脚印
    XK, YK, SK = 22, 108, 2.1
    o = []
    for i in range(4):
        x = i * STEP
        sd = '_l' if i % 2 == 0 else '_r'
        col = FAR if sd == '_l' else INK
        cx = XK + (x - 5 + 15) / 2 * SK + 1
        o.append('<ellipse cx="%.1f" cy="%.1f" rx="%.1f" ry="%.1f" fill="%s"/>' % (XK + (x + 5) * SK, YK + (-1.5 if sd == '_l' else 1.5) * SK, 11 * SK, 4.6 * SK, col))
    k1 = (counter_right('top', XK, YK, SK, x1=-8, x2=88) + label(XK + 40 * SK, YK + 38 * SK + 4, '台面', '#6b7280', 11, 'middle')
          + "".join(o) + fwd(30, 228)
          + mk((XK + 15 * SK, YK - 26), 5) + mk((XK + 58 * SK, YK - 26), 6) + legend_feet(16, 52))
    j0 = stand_J(dict(keys[0][0]), hand_right_counter)
    X = 70
    s, P = draw(j0, 'side', X, GK)
    k2 = (fl('side', 8, 202, GK, X) + counter_right('side', X, GK, col=PROP_LIGHT, x2=125) + s
          + guide((P['face'][0] + 4, P['face'][1]), (200, P['face'][1])) + mk((P['head'][0] + 4, P['head'][1] - 28), 4)
          + mk((P['wr_r'][0] + 18, P['wr_r'][1] - 18), 3))
    # 走到头：转过来面对台面，双手扶住（台面在前）
    face = stand_J(S(pel=(0, PEL_Y, 0), ar=(0, 4, 9), al=(0, 4, -9)), hands_counter)
    X3 = 92
    s, P = draw(face, 'side', X3, GK)
    k3 = (fl('side', 8, 202, GK, X3) + counter_front('side', X3, GK) + s + mk((P['wr_r'][0] - 6, P['wr_r'][1] - 24), 7))
    bad = stand_J(dict(keys[0][0], head=-50), hand_right_counter)
    s, P = draw(bad, 'side', X, GK)
    k4 = (fl('side', 8, 202, GK, X) + counter_right('side', X, GK, col=PROP_LIGHT, x2=125) + s + cross(180, 62)
          + guide(P['face'], (P['toe_r'][0], GK - 2), col=ACC) + mk((P['head'][0] - 8, P['head'][1] - 26), '!10'))
    svg = sheet('扶台面脚跟脚尖走', [('侧面', a1), ('俯视：脚跟接脚尖', a2)],
                [('俯视：脚跟放到脚尖前面', k1), ('一只手扶台面，看前方', k2), ('走到头：面对台面双手扶', k3), ('错误：低头看脚', k4)],
                [('准备', [(1, '第 3 周开始做；家里没有别人时不做'), (2, '关火，挪开刀和热水，地面擦干、撤掉地垫'),
                         (3, '侧身站在厨房台面旁，一只手扶着台面')]),
                 ('做法', [(4, '眼睛看前方，往前走'), (5, '每一步的脚跟放到另一只脚的脚尖前面'), (6, '两脚之间可以先留一点空隙'),
                         (7, '走到头先站定，转过来面对台面、双手扶住，再小步转身'), (8, '换另一只手扶着走回来')]),
                 ('要点', [(9, '练站稳、走稳，减少摔跤；手一直扶着台面')]),
                 ('常见错误', [('!10', '低头看脚 → 看前方墙上一个点'), ('!11', '走得太快 → 每一步站稳了再迈下一步'),
                           ('!12', '晃得厉害 → 两脚之间留大一点的空隙')]),
                 ('呼吸与节奏', '自然呼吸，可以边走边数出声。动图节奏：每一步站稳了再迈下一步。')],
                note='第 1–2 周不做这个动作。台面有多长就走多长，不够就走到头为止。最好有家人站在身边。',
                sub='65 岁以上 · 平衡（全程扶着）')
    return finish('a65-09', svg)


# ======================================================================= 10. 扶扶手上下一级台阶
STEP_X1, STEP_X2, STEP_H = 15, 45, 18
RAIL_Z = 34


def rail_y(x):
    return 92 + 0.6 * (x + 15)


def stairs(view, X0, GY, s=1.0, rail_col=PROP):
    o = prop3d(step3d(STEP_X1, STEP_X2, STEP_H, 40) + box3d(STEP_X2, STEP_X2 + 30, 0, 2 * STEP_H, -40, 40), view, X0, GY, s,
               col=PROP_LIGHT if view == 'back' else PROP)    # 背面：台阶在人前方远处，浅色，不像栅栏挡在腿上
    rail = [((-15, 0, RAIL_Z), (-15, rail_y(-15), RAIL_Z)), ((-15, rail_y(-15), RAIL_Z), (75, rail_y(75), RAIL_Z)),
            ((75, 2 * STEP_H, RAIL_Z), (75, rail_y(75), RAIL_Z))]
    o += prop3d(rail, view, X0, GY, s, col=rail_col, w=5)
    return o


def hand_rail(J, st):
    x = st['pel'][0] + 14
    return ik(J, 'arm_r', (x, rail_y(x) + 1, RAIL_Z), (-0.6, -1, 0.3))


def f10():
    floor_ = S(pel=(0, PEL_Y, 0), ar=(0, 4, 9), al=(0, 4, -9), foot=0, foot_l=0)
    r_up = S(pel=(10, PEL_Y + 2, 0), ar=(28, 4 + STEP_H, 9), al=(0, 4, -9), foot=0, foot_l=0)
    shift = S(pel=(22, PEL_Y + 14, 0), ar=(28, 4 + STEP_H, 9), al=(0, 4, -9), foot=0, foot_l=0)
    on = S(pel=(28, PEL_Y + STEP_H, 0), ar=(28, 4 + STEP_H, 9), al=(28, 4 + STEP_H, -9), foot=0, foot_l=0)
    probe = S(pel=(18, PEL_Y + STEP_H - 8, 0), ar=(-1, 10, 9), al=(28, 4 + STEP_H, -9), foot=-30, foot_l=0)
    down_r = S(pel=(8, PEL_Y + 3, 0), ar=(0, 4, 9), al=(28, 4 + STEP_H, -9), foot=0, foot_l=0)
    keys = [(dict(floor_, lift={'ar': 14}), 1.2, 0.8), (r_up, 1.0, 0.3), (dict(shift, lift={'al': 16}), 1.0, 0.2),
            (on, 1.4, 0.9), (probe, 0.8, 0.5), (dict(down_r, lift={'al': 4}), 1.0, 0.3)]
    sts, tot = run(keys)
    Js = [stand_J(s_, hand_rail) for s_ in sts]
    DEBUG['a65-10-step'] = [('台阶', Js, ['side', 'back'], [])]
    a1 = fl('side', 20, 400, GA, 150) + stairs('side', 150, GA, rail_col=PROP_LIGHT) + animate(Js, tot, 'side', 150, GA) + badge()
    a2 = fl('back', 20, 400, GB, 200) + stairs('back', 200, GB) + animate(Js, tot, 'back', 200, GB) + badge()
    X = 70
    bg = fl('side', 8, 202, GK, X) + stairs('side', X, GK, rail_col=PROP_LIGHT)
    j1 = stand_J(dict(r_up), hand_rail)
    s, P = draw(j1, 'side', X, GK)
    k1 = bg + s + mk((P['toe_r'][0] + 10, P['toe_r'][1] - 26), 4) + mk((P['wr_r'][0] + 20, P['wr_r'][1] + 12), 3)
    j2 = stand_J(dict(on), hand_rail)
    s, P = draw(j2, 'side', X, GK)
    k2 = bg + s + mk((P['knee_r'][0] + 24, P['knee_r'][1]), 5)
    j3 = stand_J(dict(probe), hand_rail)
    g, _ = draw(j2, 'side', X, GK, ghost=True)
    s, P = draw(j3, 'side', X, GK)
    k3 = (bg + g + s + arrow((P['pelvis'][0] - 10, P['pelvis'][1] - 44), (P['pelvis'][0] - 40, P['pelvis'][1] - 44))
          + mk((P['head'][0] - 28, P['head'][1] - 10), 6) + mk((P['toe_r'][0] - 16, GK - 26), 7))
    # 错误：脚只踩了半只（脚跟悬在台阶外）
    half = stand_J(S(pel=(0, PEL_Y + 2, 0), ar=(STEP_X1 - 2, 6 + STEP_H, 9), al=(0, 4, -9), foot=-8, foot_l=0), hand_rail)
    s, P = draw(half, 'side', X, GK)
    ex = X + STEP_X1
    k4 = (bg + s + cross(180, 62) + guide((ex, GK - STEP_H - 2), (ex, GK - STEP_H - 34), col=ACC)
          + mk((P['ankle_r'][0] - 20, P['ankle_r'][1] - 6), '!12'))
    svg = sheet('扶扶手上下一级台阶', [('侧面', a1), ('背面（家人站的位置）', a2)],
                [('上：整只脚踩上去', k1), ('另一只脚跟上，站稳', k2), ('下：身体不转，往后退', k3), ('错误：脚只踩了半只', k4)],
                [('准备', [(1, '必须有家人在旁边才做，家人站在身后没有扶手的那一侧'), (2, '有扶手的一级台阶，边缘看得清，地面干'),
                         (3, '面对台阶，扶着扶手；膝盖疼、没有扶手就不做；扶手在哪侧就用哪侧的手扶，整组不换手、不转身')]),
                 ('做法', [(4, '一只脚整只脚踩上去，脚跟不悬在外面'), (5, '另一只脚跟上，两只脚都在台阶上站稳'),
                         (6, '下：身体不转，往后退着下'), (7, '先上的脚先往后探，脚尖碰地、踩实了再放重量'),
                         (8, '另一只脚再跟下来，两脚站稳'), (9, '做完换另一只脚先上（手不换，不转身）')]),
                 ('要点', [(10, '每上下一次，站稳了再做下一次，不赶'), (11, '往后退着下只用在这个练习上；平时下楼梯面朝前、一步一级')]),
                 ('常见错误', [('!12', '脚只踩了半只 → 上之前看一眼台阶，整只脚放上去'), ('!13', '没探到地就放重量 → 先脚尖探地，踩实再放'),
                           ('!14', '手松开扶手 → 全程扶着')]),
                 ('呼吸与节奏', '往上迈时呼气，往下退时吸气。动图节奏：每上一步、下一步都站稳了再动。')],
                note='第 3 周起选做；家里没有别人就不做。上下时膝盖疼，今天不再做；下次还疼就不做这个动作，告诉医生。',
                sub='65 岁以上 · 选做')
    return finish('a65-10', svg)


# ======================================================================= 热身（合集）
CS = 0.74                       # 合集格内缩放
GC = 214                        # 合集格内地面 y
CXL, CXR = 108, 318             # 左半格（侧面）/ 右半格（第二视角）的人的位置
SIT_PEL = (CH_X - 8, SEAT + 6, 0)      # 坐在前半部分
SIT = dict(torso=90, head=0, thigh=-4, thigh_ab=5, shin=-94, shin_ab=3, foot=0, foot_out=10, uarm=-80, farm=-20, uarm_ab=8, farm_ab=0)
for _k in SIDED:                 # 左侧写明静止值：full() 会让没写 _l 的参数跟着右侧变
    SIT[_k + '_l'] = SIT.get(_k, BASE[_k])
SIT_ANC = ('pelvis', SIT_PEL)


def cell(Js, tot, v2, scene, X1=CXL, X2=CXR, GY=GC, s=CS, extra=None, labels=('侧面', None)):
    names = {'front': '正面', 'back': '背面', 'q34': '斜前方', 'top': '俯视'}
    o = fl('side', 14, 206, GY, X1, s) + scene('side', X1, GY, s)
    o += animate(Js, tot, 'side', X1, GY, s)
    gy2 = GY - 10 if v2 == 'back' else GY - 16      # 正面 / 斜前方：人坐得靠前，脚在画面更低
    o += fl(v2, 214, 408, gy2, X2, s) + scene(v2, X2, gy2, s)
    o += animate(Js, tot, v2, X2, gy2, s)
    if extra:
        o += extra
    o += vlabel(X1 - 60, 50, labels[0]) + vlabel(X2 + 60, 50, labels[1] or names[v2]) + badge()
    return o


def scnB(view, X0, GY, s):
    return scene_B(view, X0, GY, s, front=CH_X, tags=False)


def scnA(view, X0, GY, s):
    return scene_A(view, X0, GY, s, bchair=False, tags=False)


def shift_z(segs, dz):
    return [((a[0], a[1], a[2] + dz), (b[0], b[1], b[2] + dz)) for a, b in segs]


def scnA_side(view, X0, GY, s):
    """小腿拉伸：A 椅在前；B 椅放在身旁（左边，后撤的右脚那边留空）。"""
    o = scene_A(view, X0, GY, s, bchair=False, tags=False)
    o += prop3d(shift_z(chair3d(12), -62), view, X0, GY, s, col=FAR if view == 'side' else PROP, w=3)
    return o


def seat_fix(q, anc):
    return body(q, anc)


def shoulder_roll(q, anc):
    """坐姿转肩：肩膀在矢状面里画圈（往前转 → 往后转），手放在大腿上。"""
    J = dict(body(q, anc))
    a = math.radians(q['ang'])
    d = (8 * math.cos(a), 7 * math.sin(a), 0)
    for sd in ('_r', '_l'):
        J['sh' + sd] = _add(J['sh' + sd], d)
    for sd, sg in (('r', 1), ('l', -1)):
        k = J['knee_' + sd]
        J = ik(J, 'arm_' + sd, (k[0] - 14, k[1] + 4, k[2]), (-0.4, -1, sg * 0.3))
    return J


def f_warm():
    cells = []
    # 1 坐姿原地踏步
    r_up = dict(SIT, thigh=18, shin=-80, uarm_l=-55, uarm=-115, farm=-50, farm_l=-10)
    l_up = dict(SIT, thigh_l=18, shin_l=-80, uarm=-55, uarm_l=-115, farm_l=-50, farm=-10, thigh=-4, shin=-94)
    mid = dict(SIT, uarm=-85, uarm_l=-85, farm=-40, farm_l=-40)
    fr, tot = timeline([(r_up, SIT_ANC, 0.4, 0.1), (mid, SIT_ANC, 0.4, 0), (l_up, SIT_ANC, 0.4, 0.1), (mid, SIT_ANC, 0.4, 0)])
    J1 = frames_to_J(fr)
    cells.append(('1 坐姿原地踏步', cell(J1, tot, 'front', scnB),
                  [(1, '坐在椅子前半部分，两条腿交替抬起、放下'), (2, '手臂跟着前后摆'), (3, '跟着抬腿自然呼吸，大约两步吸、两步呼')]))
    # 2 坐姿转肩
    sit_hands = dict(SIT, ang=0)
    keys = []
    for k, a in enumerate([0, -360, -720, -360]):
        keys.append((dict(sit_hands, ang=a), SIT_ANC, 1.4, 0.2 if k % 2 == 0 else 0))
    # 一圈约 2 秒：先往前转两圈，再往后转两圈
    fr, tot = timeline([(dict(sit_hands, ang=0), SIT_ANC, 2.0, 0.2), (dict(sit_hands, ang=-360), SIT_ANC, 2.0, 0.0),
                        (dict(sit_hands, ang=-720), SIT_ANC, 2.0, 0.2), (dict(sit_hands, ang=-360), SIT_ANC, 2.0, 0.0)])
    J2 = frames_to_J(fr, shoulder_roll)
    shp = project({'a': J2[0]['sh_r']}, 'side', CXL, GC, CS)['a']
    circ = ('<circle cx="%.1f" cy="%.1f" r="13" fill="none" stroke="%s" stroke-width="2" stroke-dasharray="4 3"/>' % (shp[0], shp[1], ACC)
            + arrow((shp[0] + 13, shp[1] + 4), (shp[0] + 11, shp[1] + 9), w=2))
    cells.append(('2 坐姿转肩', cell(J2, tot, 'front', scnB, extra=circ), [(4, '坐直，两肩往前转圈'), (5, '再往后转圈，动作放慢'),
                                                                       (6, '肩膀往上转时吸气、往下转时呼气，一圈约 2 秒，慢慢转')]))
    # 3 坐姿伸膝
    r_ext = dict(SIT, shin=-6, foot=20)
    l_ext = dict(SIT, shin_l=-6, foot_l=20, shin=-94, foot=0)
    rest = dict(SIT, foot=0, foot_l=0)
    r_ext['foot_l'] = 0
    fr, tot = timeline([(r_ext, SIT_ANC, 1.5, 0.5), (rest, SIT_ANC, 1.5, 0.4), (l_ext, SIT_ANC, 1.5, 0.5), (rest, SIT_ANC, 1.5, 0.4)])
    J3 = frames_to_J(fr)
    cells.append(('3 坐姿伸膝', cell(J3, tot, 'front', scnB), [(7, '一条腿慢慢伸直，再放下'), (8, '左右交替'),
                                                                (9, '呼气，慢慢伸直（约 1–2 秒）→ 吸气，放下（约 1–2 秒）')]))
    # 4 扶椅原地踏步
    MX = -10                      # 往后站半步：抬起的膝盖停在椅背立柱后面
    base = S(pel=(MX, PEL_Y, 0), ar=(MX, 4, 9), al=(MX, 4, -9))
    up_r = S(pel=(MX, PEL_Y, 0), ar=(MX - 2, 17, 9), al=(MX, 4, -9))
    up_l = S(pel=(MX, PEL_Y, 0), ar=(MX, 4, 9), al=(MX - 2, 17, -9))
    sts, tot = run([(up_r, 0.5, 0.1), (base, 0.5, 0.05), (up_l, 0.5, 0.1), (base, 0.5, 0.05)])
    J4 = [stand_J(st, hands_A) for st in sts]
    cells.append(('4 扶椅原地踏步', cell(J4, tot, 'back', scnA, X1=CXL - 10),
                  [(10, '站到 A 椅椅背后面，椅子前腿顶住墙'), (11, '双手扶椅背，原地踏步'), (12, '跟着步子自然呼吸，大约两步吸、两步呼')]))
    # 5 扶椅左右移重心
    wide_l = S(pel=(0, PEL_Y - 3, -9), ar=(0, 4, 17), al=(0, 4, -17))
    wide_r = S(pel=(0, PEL_Y - 3, 9), ar=(0, 4, 17), al=(0, 4, -17))
    sts, tot = run([(wide_l, 1.6, 0.6), (wide_r, 1.6, 0.6)])
    J5 = [stand_J(st, hands_A) for st in sts]
    cells.append(('5 扶椅左右移重心', cell(J5, tot, 'back', scnA, X1=CXL - 10),
                  [(13, '双手扶椅背，双脚分开站'), (14, '把重心慢慢移到左脚，再移到右脚'),
                   (15, '移过去时自然呼吸（约 1–2 秒），每边站稳一下，别把气停住')]))
    DEBUG['a65-warmup'] = [('踏步', J1, ['side', 'front'], []), ('转肩', J2, ['side', 'front'], []),
                           ('伸膝', J3, ['side', 'front'], []), ('扶椅踏步', J4, ['side', 'back'], contacts_A()),
                           ('移重心', J5, ['side', 'back'], contacts_A())]
    svg = collection('热身：先坐后站', cells,
                     note='前 3 个坐在 B 椅前半部分做（椅背靠墙），后 2 个站到 A 椅椅背后面、双手扶着做。'
                          '动作放慢，全程自然呼吸，用力时呼气；可以边做边数出声，能出声，气就是顺的。',
                     sub='65 岁以上')
    return finish('a65-warmup', svg)


# ======================================================================= 整理（合集）
def f_cool():
    cells = []
    # 1 大腿后侧：一条腿伸直脚跟着地，从髋部微微前倾
    prep = dict(SIT, uarm=-80, farm=-30, uarm_l=-80, farm_l=-30)
    ext = dict(prep, thigh=-33, shin=-33, foot=55, thigh_l=-4, shin_l=-94, foot_l=0)
    lean = dict(ext, torso=76, head=0)
    prep['foot'] = 0
    prep['foot_l'] = 0
    fr, tot = timeline([(lean, SIT_ANC, 2.0, 2.5), (prep, SIT_ANC, 1.5, 0.5), (ext, SIT_ANC, 2.0, 0.3)])
    C1 = frames_to_J(fr)
    cells.append(('1 大腿后侧', cell(C1, tot, 'q34', scnB),
                  [(1, '坐在椅子前半部分，一条腿伸直、脚跟着地'), (2, '腰背挺直，从髋部微微往前倾'),
                   (3, '不弯腰、不低头去够脚尖，大腿后侧发紧就停')]))
    # 2 小腿：双手扶 A 椅，一只脚后撤，后脚跟踩实，身体慢慢往椅子靠
    CX0 = -8                      # 往后站一点：前腿弯曲时膝盖不碰椅背
    st0 = S(pel=(CX0, PEL_Y, 0), ar=(CX0, 4, 9), al=(CX0, 4, -9), torso=89)
    st1 = S(pel=(CX0 - 8, PEL_Y - 3, 0), ar=(CX0 - 38, 4, 9), al=(CX0, 4, -9), torso=86)
    st2 = S(pel=(CX0 + 4, PEL_Y - 8, 0), ar=(CX0 - 38, 4, 9), al=(CX0, 4, -9), torso=80)
    sts, tot = run([(dict(st2, lift={'ar': 8}), 1.8, 2.5), (dict(st0, lift={'ar': 8}), 1.2, 0.5), (st1, 2.0, 0.3)])
    C2 = [stand_J(st, hands_A) for st in sts]
    cells.append(('2 小腿', cell(C2, tot, 'back', scnA_side, X1=CXL),
                  [(4, '双手扶 A 椅椅背，B 椅放身旁（后撤步那边留空）'), (5, '一只脚往后撤一步，后脚跟踩实、脚尖朝前'),
                   (6, '前腿微微弯曲，身体慢慢往椅子那边靠，后腿小腿肚发紧就停')]))
    # 3 胸口：坐直，双手在身后扶住椅背两侧，轻轻挺胸
    PEL3 = (CH_X - 22, SEAT + 6, 0)
    c0 = dict(SIT, torso=90, u=0)
    c1 = dict(SIT, torso=96, head=6, u=1)

    def chest_fix(q, anc):
        J = dict(body(q, ('pelvis', PEL3)))
        u = q['u']
        for sd in ('_r', '_l'):
            J['sh' + sd] = _add(J['sh' + sd], (-3 * u, -2 * u, 0))
        for sd, sg in (('r', 1), ('l', -1)):
            k = J['knee_' + sd]
            rest = (k[0] - 14, k[1] + 4, k[2])
            back = (CH_X - 40, SEAT + 30, sg * 22)
            tgt = lerp(rest, back, min(1, u * 3)) if u < 0.34 else back
            J = ik(J, 'arm_' + sd, tgt, (-1, 0.1, sg * 0.35))
        return J
    c_mid = dict(c0, u=0.34)
    fr, tot = timeline([(c1, SIT_ANC, 1.6, 2.5), (c0, SIT_ANC, 1.2, 0.5), (c_mid, SIT_ANC, 1.8, 0.0)])
    C3 = frames_to_J(fr, chest_fix)
    cells.append(('3 胸口', cell(C3, tot, 'front', scnB),
                  [(7, '坐直，双手放在身后扶住椅背两侧'), (8, '轻轻挺胸，肩膀往后下沉，胸口和肩膀前面发紧就停'),
                   (9, '肩膀疼的：改成双手叉腰、手肘往后')]))
    # 4 肩后侧：一只手臂横过胸前，另一只手在手肘上方轻压
    d0, d1 = dict(SIT, u=0), dict(SIT, u=1)

    def cross_fix(q, anc):
        J = body(q, anc)
        u = q['u']
        kr, kl = J['knee_r'], J['knee_l']
        rest_r, rest_l = (kr[0] - 14, kr[1] + 4, kr[2]), (kl[0] - 14, kl[1] + 4, kl[2])
        shl = J['sh_l']
        across = (shl[0] + 14, shl[1] - 6, shl[2] - 16)
        J = ik(J, 'arm_r', lerp(rest_r, across, u), (1, -0.2, 0.3))
        e = J['el_r']
        press = (e[0] + 3, e[1] + 3, e[2] - 1)
        J = ik(J, 'arm_l', lerp(rest_l, press, u), (0.1, -1, -0.6))
        return J
    fr, tot = timeline([(d1, SIT_ANC, 1.8, 2.5), (d0, SIT_ANC, 2.0, 0.5)])
    C4 = frames_to_J(fr, cross_fix)
    cells.append(('4 肩后侧', cell(C4, tot, 'front', scnB),
                  [(10, '坐着，一只手臂横过胸前'), (11, '另一只手在手肘上方轻轻压向胸口，肩膀后面发紧就停')]))
    # 5 数呼吸：靠在椅背上，一只手放在肚子上
    PEL5 = (CH_X - 22, SEAT + 6, 0)
    b0 = dict(SIT, torso=100, head=-20, u=0)
    b1 = dict(b0, u=1)

    def breath_fix(q, anc):
        J = body(q, ('pelvis', PEL5))
        u = q['u']
        p, c = J['pelvis'], J['chest']
        belly = _add(lerp(p, c, 0.35), (10 + 3 * u, 0, 2))
        J = ik(J, 'arm_r', belly, (-0.3, -1, 0.8))
        k = J['knee_l']
        J = ik(J, 'arm_l', (k[0] - 14, k[1] + 4, k[2]), (-0.4, -1, -0.3))
        return J
    fr, tot = timeline([(b0, SIT_ANC, 4.0, 0.0), (b1, SIT_ANC, 6.0, 0.0)])      # 吸气数 4 下，呼气数 6 下
    C5 = frames_to_J(fr, breath_fix)
    cells.append(('5 数呼吸', cell(C5, tot, 'front', scnB),
                  [(12, '靠在椅背上，一只手放在肚子上'), (13, '鼻子慢慢吸气，心里数 1、2、3、4，肚子鼓起来'),
                   (14, '慢慢呼气，数 1 到 6，肚子落下去；吸完就呼，中间不停')]))
    DEBUG['a65-cooldown'] = [('大腿后侧', C1, ['side', 'q34'], []), ('小腿', C2, ['side', 'back'], contacts_A()),
                             ('胸口', C3, ['side', 'front'], []), ('肩后侧', C4, ['side', 'front'], []),
                             ('数呼吸', C5, ['side', 'front'], [])]
    svg = collection('整理：拉伸与数呼吸', cells,
                     note='拉伸时：拉进去时慢慢呼气（约 2 秒）→ 停住时自然、均匀地呼吸，可以小声数到 20，每次呼气让发紧的地方再放松一点 → 回来时吸气。拉到有点紧就停，不要拉到疼，也不要一下一下地弹；一侧做完换另一侧。'
                          '坐着的动作用 B 椅（椅背靠墙）。',
                     sub='65 岁以上')
    return finish('a65-cooldown', svg)


FIGS = {
    'a65-01-sit-to-stand': ('坐站起', f01),
    'a65-02-heel-raise': ('扶椅踮脚', f02),
    'a65-03-side-leg-raise': ('扶椅侧抬腿', f03),
    'a65-04-wall-pushup': ('扶墙俯卧撑', f04),
    'a65-05-seated-row': ('坐姿夹背划船', f05),
    'a65-06-tandem-stand': ('扶椅前后脚站', f06),
    'a65-07-single-leg': ('扶椅单腿站', f07),
    'a65-08-side-step': ('扶台面侧向走', f08),
    'a65-09-heel-toe-walk': ('扶台面脚跟脚尖走', f09),
    'a65-10-step': ('扶扶手上下一级台阶', f10),
    'a65-warmup': ('热身：先坐后站', f_warm),
    'a65-cooldown': ('整理：拉伸与数呼吸', f_cool),
}
