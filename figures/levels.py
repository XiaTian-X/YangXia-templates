"""分级小图（动作库扩充·补图批次）：一张图里每个难度级一格，样式照俯卧撑难度阶梯。

每一格：左半侧面、右半第二视角，都动起来；下面 2–3 条要点（collection 排版）。
跟练动图只取左半侧面：侧面整个包在 <g class="side" data-ground data-scale> 里，tools/motions.py 只取这一组，
地面高度和放大倍数也从这里读。跟着人动的道具（哑铃、背包）用 moving 传进来，侧面那一份放进这一组，
漏在组外 motions.py 会报错。

俯卧撑难度阶梯（upper_push.py 的 _cell）保持原来的画法不变，图逐字节不变。
"""
from figures3d import *   # noqa: F401,F403
from figures3d import project, SEG   # noqa: F401

GC = 200                  # 格内地面 y（格高 230）
SIDE_SCALE = 1.5          # 跟练里把左半放大到整个画面的倍数（和俯卧撑阶梯一样）
HALF = 210                # 左右两半的分界 x


def _bbox(Js, view, X0, GY, s=1.0, segs=()):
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


def _flat(segs_list):
    return [seg for sg in segs_list for seg in sg]


def _moving_segs(Js, moving):
    if not moving:
        return []
    return [(a, b) for J in Js for a, b, _c, _w in moving(J)]


def cx_for(Js, view, cx, GY, s=1.0, segs=()):
    x1, x2, _, _ = _bbox(Js, view, 0, GY, s, segs)
    return cx - (x1 + x2) / 2


def cy_for(Js, cy, s=1.0, segs=()):
    _, _, y1, y2 = _bbox(Js, 'top', 0, 0, s, segs)
    return cy - (y1 + y2) / 2


def inside(name, Js, view, X0, GY, s, box, segs=()):
    """人和道具要在格子里；超出直接报错（不留到审图才发现）。"""
    x1, x2, y1, y2 = _bbox(Js, view, X0, GY, s, segs)
    if x1 < box[0] or x2 > box[1] or y1 < box[2] or y2 > box[3]:
        raise SystemExit('%s %s 超出格子：x %.0f..%.0f y %.0f..%.0f（允许 %s）' % (name, view, x1, x2, y1, y2, box))


def props(segs_list, view, X0, GY, s=1.0, col=PROP, w=3):
    return ''.join(prop3d(sg, view, X0, GY, s, col=col, w=w) for sg in segs_list)


def level_cell(name, Js, tot, view2, segs=(), segs2=None, moving=None, s=0.7, light1=False, light2=False, title1='侧面', title2='斜前方'):
    """一格。segs：固定道具（3D 线段组列表）；moving(J) -> [(3D 点a, 3D 点b, 颜色, 线宽)]：跟着人动的道具。
    Js 要带呼吸（timeline 关键帧写了呼吸），侧面画呼吸标签，跟练靠它对节拍。"""
    if not getattr(Js, 'breath', None):
        raise SystemExit('%s：分级小图的侧面要有呼吸标签（timeline 关键帧写上吸气、呼气）' % name)
    segs2 = segs if segs2 is None else segs2
    mv = _moving_segs(Js, moving)
    fs, fs2 = _flat(segs) + mv, _flat(segs2) + mv
    X1 = cx_for(Js, 'side', 106, GC, s, fs)
    side = [floor('side', 14, 204, GC), props(segs, 'side', X1, GC, s, col=PROP_LIGHT if light1 else PROP), animate(Js, tot, 'side', X1, GC, s, breath_at=(14, 38))]
    if moving:
        side.append(animate_prop(Js, tot, 'side', X1, GC, moving, s))
    inside(name, Js, 'side', X1, GC, s, (10, HALF - 2, 38, 212), fs)
    o = ['<g class="side" data-ground="%d" data-scale="%s">%s</g>' % (GC, SIDE_SCALE, ''.join(side))]
    if view2 == 'top':
        G2 = cy_for(Js, 130, s, fs2)
        X2 = cx_for(Js, 'top', 314, G2, s, fs2)
        o.append(props(segs2, 'top', X2, G2, s))
        o.append(animate(Js, tot, 'top', X2, G2, s))
        if moving:
            o.append(animate_prop(Js, tot, 'top', X2, G2, moving, s))
        inside(name, Js, 'top', X2, G2, s, (HALF + 4, 410, 38, 212), fs2)
    else:
        X2 = cx_for(Js, view2, 314, GC, s, fs2)
        G2 = GC - max(0, _bbox(Js, view2, X2, GC, s, fs2)[3] - 212)     # 斜着看时近处的脚、椅腿比地面线低：整体上移
        o.append(floor(view2, HALF + 4, 404, G2, X0=X2, s=s))
        o.append(props(segs2, view2, X2, G2, s, col=PROP_LIGHT if light2 else PROP))
        o.append(animate(Js, tot, view2, X2, G2, s))
        if moving:
            o.append(animate_prop(Js, tot, view2, X2, G2, moving, s))
        inside(name, Js, view2, X2, G2, s, (HALF + 4, 410, 38, 212), fs2)
    o.append('<line x1="%d" y1="44" x2="%d" y2="214" stroke="#e5e7eb" stroke-width="1"/>' % (HALF, HALF))
    o.append(small(106, 220, title1, anchor='middle') + small(314, 220, title2, anchor='middle'))
    o.append(play_badge(358, 26))
    return ''.join(o)


def levels_sheet(title, cells, base_title, sub=None):
    """cells = [(格子标题, level_cell 的结果, [(编号, 要点)])]。图下写明其余做法见哪张图。一格时图宽 420，两格以上每行两格。"""
    cols = min(len(cells), 2)
    if sub is None and not title.endswith('其他难度级'):
        sub = '其他难度级'
    return collection(title, cells, W=420 * cols, cols=cols, sub=sub,
                      note='其余做法、要点和常见错误见《%s》那张图；从哪一级开始、用到哪一级，以正文为准。' % base_title)


def demo_svg(prop_in_side=True, breath=True):
    """check.py 自检用：一张一格的分级小图，站姿上下蹲一点，手里拿一根"道具"。
    prop_in_side=False 时把侧面的道具故意放在侧面组外；breath=False 时去掉呼吸标签。"""
    up = dict(torso=90, uarm=-90, farm=-90, thigh=-90, shin=-90)
    down = dict(up, uarm=-40, farm=-40)
    anc = ('ankle_r', (0, 4, 8))
    keys = [(up, anc, 1.0, 0.3, '吸气'), (down, anc, 1.0, 0.3, '呼气')] if breath else [(up, anc, 1.0, 0.3), (down, anc, 1.0, 0.3)]
    fr, tot = timeline(keys)
    Js = frames_to_J(fr)
    if not breath:
        Js.breath = ['吸气'] * len(Js)       # 让 level_cell 画得出来，下面再把标签文字去掉

    def hold(J):
        return [(J['wr_r'], (J['wr_r'][0] + 12, J['wr_r'][1], J['wr_r'][2]), PROP, 4)]
    cell = level_cell('demo', Js, tot, 'top', moving=hold)
    if not prop_in_side:
        X1 = cx_for(Js, 'side', 106, GC, 0.7, _moving_segs(Js, hold))
        stray = animate_prop(Js, tot, 'side', X1, GC, hold, 0.7)
        cell = cell.replace(stray, '', 1).replace('</g><line', '</g>' + stray + '<line', 1) if stray in cell else cell
    svg = collection('自检', [('自检格', cell, [(1, '自检')])])
    if not breath:
        for word in ('吸气', '呼气'):
            svg = svg.replace('>' + word + '<', '><')
    return svg
