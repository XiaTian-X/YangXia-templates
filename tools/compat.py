"""动作库的兼容检查与新发版时的标签核对。

基线是当前提交能到达的最近正式版标签里的 dist/manifest.json、dist/data/plans.json：
  1. 已发布的动作不能删，ID、短名、计量、每侧、图号不能改；
     已发布的阶梯不能删，已有级的级号、名称、对应动作、起始级不能改，只能在末尾加级；
  2. 训练单一行的动作计量要一致：同一行的选项、阶梯各级，计次 / 计时、每侧相同，和这一行的单位相符；
  3. 比基线新增的动作，条目要写全（做法、呼吸节奏、常见错误、疼了怎么办）；
  4. 比基线新增的动作和级，名字不能让跟练画面出问题；
  5. 已发布的入口筛查按年龄段逐题核对，题型不变，新题只能追加。

普通副本没有 Git 或标签时跳过 1、3、4、5。提交前检查和新发版预检都需要基线。
"""
import json
import os
import re
import subprocess
from pathlib import Path

from build import DIST, ROOT
import exercises
import template_release
from template_release import ReleaseError

REQUIRE_ENV = "YANGXIA_REQUIRE_BASELINE"

# 跟练画面标题区宽 424 像素、22.5 像素字，放不下时整条被压窄。按"动作 6/6 · 名字 (第 4/4 组 · 右侧 · 计时)"
# 在 Chromium 里实测，下面的字数压缩后不低于原宽的 93%（现有的长名字在 90%–98%，看得清）。
SHORT_MAX = {(False, False): 9, (True, False): 8, (False, True): 8, (True, True): 5}   # (每侧, 计时) → 短名最多几个字
FULL_NAME_MAX = 24             # 超过 24 个字，课程只显示短名，级名丢失（核心库 plan.ts 的 exName）
LABEL_CHARS = 2                # 编排器的进度标签只取名字前两个字（核心库 timeline.ts）

# 条目必备项：写法不统一，同义的都认
ENTRY_FIELDS = {
    "做法": ("做法",),
    "呼吸节奏": ("呼吸节奏",),
    "常见错误": ("常见错误", "常见错误和纠正"),
    "疼了怎么办": ("疼了", "疼了怎么办"),
}
LABEL = re.compile(r"^(?:[-*]\s*|>\s*-?\s*)?(?:⚠️\s*)?\*\*([^*：:]{1,14})\*\*[^：:]{0,10}[：:]")
CIRCUIT_KIND = 5               # "1. 徒手深蹲 × 15"：循环清单里的一行，不是完整条目
HEADING = re.compile(r"^#{2,4} ")


def _git(*args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}   # 提交时 git 会带 GIT_DIR 等，不能让它们改变查询的仓库
    try:
        r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, env=env)
    except FileNotFoundError:
        return None
    return r.stdout if r.returncode == 0 else None


def _in_template_repo():
    top = _git("rev-parse", "--show-toplevel")
    return bool(top) and Path(top.strip()).resolve() == ROOT.resolve()


def _release_tag():
    # 草案和候选不参与正式版兼容比对。
    tag = _git("describe", "--tags", "--abbrev=0", "--match", "v[0-9]*", "--exclude", "*-*")
    return tag.strip() if tag else None


def check_new_release():
    """只在新发版时检查当天和本地历史，不拉取或创建标签。"""
    import build

    records, pending = template_release.read(ROOT)
    version, stamp = records[0]
    if (version, stamp, pending) != (build.VERSION, build.TODAY, build.PENDING):
        raise ReleaseError("检查期间发布记录已变更，请重新核对")
    if pending or records[0] == template_release.LAST_LEGACY:
        raise ReleaseError("CHANGELOG.md 尚未准备新正式版。日常校验请用 python3 tpl.py check")
    if stamp != template_release.beijing_today().isoformat():
        raise ReleaseError(f"{version} 不是北京时间今天的版本，请按首次完整交付日重新核对")
    previous = records[1][0]
    try:
        if not _in_template_repo() or _git("rev-parse", "--is-shallow-repository") != "false\n":
            raise ReleaseError("新发版预检需要模板仓的完整 Git 历史和标签")
        # 所有本地正式日期标签都要对得上，不能只看待发布的更新记录自报的上一版。
        output = _git("tag", "--list", "--format=%(refname:strip=2)", "v*")
        if output is None:
            raise ReleaseError("无法核对本地版本标签")
        tags = {tag for tag in output.splitlines() if template_release.DATE_TAG.fullmatch(tag)}
        if version in tags:
            raise ReleaseError(f"本地标签 {version} 已占用，不得改绑。复验已有版本请用 check")
        recorded = {tag for tag, _ in records[1:] if template_release.DATE_TAG.fullmatch(tag)}
        if tags != recorded:
            diff = "、".join(sorted(tags ^ recorded))
            raise ReleaseError(f"本地日期标签与既有版本记录不一致：{diff}")
        if _release_tag() != previous:
            raise ReleaseError(f"当前历史的最近正式版与上一版 {previous} 不符，请核对模板仓和标签")
        prior = _git("show", f"refs/tags/{previous}:CHANGELOG.md")
    except (OSError, UnicodeError) as exc:
        raise ReleaseError(f"无法读取模板仓的 Git 历史：{exc}") from exc
    if not prior or template_release.parse(prior, template_release.beijing_today()) != (records[1:], False):
        raise ReleaseError(f"既有版本记录与上一版 {previous} 的 CHANGELOG.md 不一致")


def baseline():
    """(标签, manifest, plans)；不是模板仓库本身、没有标签、标签里没有这两个文件时返回 None。"""
    if not _in_template_repo():
        return None
    tag = _release_tag()
    if not tag:
        return None
    manifest = _git("show", f"refs/tags/{tag}:dist/manifest.json")
    plans = _git("show", f"refs/tags/{tag}:dist/data/plans.json")
    if not manifest or not plans:
        return None
    return tag, json.loads(manifest), json.loads(plans)


def _by_id(manifest):
    return {e["id"]: e for e in manifest["exercises"]}


def _is_placeholder(move):
    return move.startswith("（")


def check_screening(base_m, cur_m):
    """逐类对照最近发布物。legacyCount 仅用于更早的迁移，不代表已发布题数。"""
    previous = base_m.get("intake", {}).get("screening", [])
    current = cur_m.get("intake", {}).get("screening", [])
    out = []
    for row in previous:
        age, old = row["age"], row["items"]
        matches = [s for s in current if s["age"] == age]
        if len(matches) != 1 or matches[0]["items"][:len(old)] != old:
            out.append(("入口问卷.md", f"{age} 已发布筛查题被删除、改写或换序，请核实旧档迁移，新增题在末尾追加"))
        elif matches[0]["kind"] != row["kind"]:
            out.append(("入口问卷.md", f"{age} 已发布的筛查判定类型改变，须先核实迁移"))
    return out


def compare_release(base_m, base_p, cur_m, cur_p):
    """和上一发布版比：档案、课程里存着的东西都不能变。"""
    out = []
    old, new = _by_id(base_m), _by_id(cur_m)
    labels = {"short": "短名", "mode": "计次 / 计时", "per_side": "每侧", "figure": "图号"}
    for eid, e in old.items():
        if eid not in new:
            out.append(("动作索引.md", f"已发布的动作 {eid}（{e['name']}）不能删"))
            continue
        for k, what in labels.items():
            if e[k] != new[eid][k]:
                out.append(("动作索引.md", f"已发布的动作 {eid} 的{what}不能改（{e[k]} → {new[eid][k]}）"))
    for name, bp in base_p["products"].items():
        cp = cur_p["products"].get(name)
        if cp is None:
            out.append((name, "已发布的成品不能从训练单里消失"))
            continue
        for lid, levels in bp.get("ladders", {}).items():
            now = {lv["level"]: lv for lv in cp.get("ladders", {}).get(lid, [])}
            if not now:
                out.append((name, f"已发布的阶梯 {lid} 不能删"))
                continue
            for lv in levels:
                c = now.get(lv["level"])
                if c is None:
                    out.append((name, f"阶梯 {lid} 第 {lv['level']} 级不能删"))
                    continue
                for k, what in (("name", "名称"), ("exercise", "对应动作"), ("start", "起始级")):
                    if lv[k] != c[k]:
                        out.append((name, f"阶梯 {lid} 第 {lv['level']} 级的{what}不能改（{lv[k]} → {c[k]}）：档案只存级号，只能在末尾加级"))
    return out


def _row_exercises(product, row, move):
    """这一行的这个动作实际可能导出成哪些动作 ID：有阶梯、这一行写了级的，看各级；否则就是它自己。"""
    ladder = product.get("ladders", {}).get(move)
    if ladder and row.get("levels"):
        return [lv["exercise"] for lv in ladder if lv["export"]["ok"]]
    return [move]


def check_units(cur_m, cur_p):
    """可导出的行：所有选项、各级的计量和每侧一致，并且和这一行的单位相符。"""
    out, index = [], _by_id(cur_m)
    for name, p in cur_p["products"].items():
        for r in p["rows"]:
            if not r["export"]["ok"]:
                continue
            ids = [x for mv in r["moves"] if not _is_placeholder(mv) for x in _row_exercises(p, r, mv)]
            known = [index[x] for x in ids if x in index]
            where = f"第 {r['weeks'][0]} 周 {r['day']} 日 {'/'.join(r['moves'])}"
            if len({e["mode"] for e in known}) > 1:
                out.append((name, f"{where}：这一行混了计次和计时的动作（{'、'.join(sorted({e['id'] for e in known}))}），共用同一组数字会导出错"))
            if len({e["per_side"] for e in known}) > 1:
                out.append((name, f"{where}：这一行混了分左右和不分左右的动作"))
            if r.get("reps"):
                want = "reps" if r["reps"]["unit"] == "reps" else "timed"
                for e in known:
                    if e["mode"] != want:
                        out.append((name, f"{where}：这一行的单位是{'次' if want == 'reps' else '秒'}，{e['id']} 是{'计次' if e['mode'] == 'reps' else '计时'}动作"))
    return out


def _entry_labels(lines, start, end):
    labels = set()
    for s in lines[start:end]:
        s = s.strip()
        if HEADING.match(s):
            break
        m = LABEL.match(s)
        if m:
            labels.add(m.group(1).strip())
    return labels


def missing_fields(labels):
    return [k for k, names in ENTRY_FIELDS.items() if not any(x in labels for x in names)]


def check_new_entries(new_ids, cur_m, read_product):
    """新增动作：每份用到它的成品里，至少有一处完整条目（循环清单那一行不算）。"""
    out, index = [], _by_id(cur_m)
    products = {u["product"] for eid in new_ids for u in index[eid]["used_in"]}
    for product in sorted(products):
        text = read_product(product)
        lines = text.split("\n")
        moves = exercises.parse_moves(text)
        for eid in sorted(new_ids):
            e = index[eid]
            if not any(u["product"] == product for u in e["used_in"]):
                continue
            names = {e["name"], *e["aliases"]}
            gaps = []
            for k, mv in enumerate(moves):
                if mv["name"] not in names or mv["kind"] == CIRCUIT_KIND:
                    continue
                end = moves[k + 1]["line"] - 1 if k + 1 < len(moves) else len(lines)
                gaps.append(missing_fields(_entry_labels(lines, mv["line"], end)))
            if gaps and all(gaps):
                out.append((product, f"新动作 {eid}（{e['name']}）的条目没写全，缺：{'、'.join(min(gaps, key=len))}"))
            elif not gaps:
                out.append((product, f"新动作 {eid}（{e['name']}）只出现在循环清单里，没有完整条目"))
    return out


def check_new_names(new_ids, base_p, cur_m, cur_p):
    """新增动作的短名不超宽、同一块里前两个字不撞；新增的级不能让"短名·级名"超长而丢掉级名。"""
    out, index = [], _by_id(cur_m)
    for eid in sorted(new_ids):
        e = index[eid]
        limit = SHORT_MAX[(e["per_side"], e["mode"] == "timed")]
        if len(e["short"]) > limit:
            out.append(("动作索引.md", f"新动作 {eid} 的短名「{e['short']}」超过 {limit} 个字，跟练画面的标题会被压窄"))
    for name, p in cur_p["products"].items():
        old = base_p["products"].get(name, {}).get("ladders", {})
        for lid, levels in p.get("ladders", {}).items():
            known = {lv["level"] for lv in old.get(lid, [])}
            for lv in levels:
                e = index.get(lv["exercise"])
                same = sum(1 for x in levels if x["exercise"] == lv["exercise"])
                if not e or lv["start"] or same <= 1 or (lv["level"] in known and lv["exercise"] not in new_ids):
                    continue
                full = f"{e['short']}·{lv['name']}"
                if len(full) > FULL_NAME_MAX:
                    out.append((name, f"阶梯 {lid} 第 {lv['level']} 级：「{full}」超过 {FULL_NAME_MAX} 个字，课程会丢掉级名"))
        if new_ids:
            out += _label_clashes(name, p, new_ids, index)
    return out


def _level_ids(product, row, move):
    """这个位置可能用到的动作 ID：阶梯取各级，否则就是它自己。"""
    ladder = product.get("ladders", {}).get(move)
    return [lv["exercise"] for lv in ladder] if ladder else [move]


def _label_clashes(name, p, new_ids, index):
    """同一天同一块里，新动作和别的动作的短名前两个字相同（同一行的选项不会同时出现，不算）。"""
    out, seen, rows = [], set(), p["rows"]
    for r in rows:
        for mv in r["moves"]:
            if _is_placeholder(mv):
                continue
            for eid in set(_level_ids(p, r, mv)) & new_ids:
                short = index[eid]["short"]
                for o in rows:
                    if o is r or o["day"] != r["day"] or o["block"] != r["block"]:
                        continue
                    if not (set(o["segments"]) & set(r["segments"]) and set(o["weeks"]) & set(r["weeks"])):
                        continue
                    for other in o["moves"]:
                        if _is_placeholder(other) or other == mv:
                            continue
                        for oid in _level_ids(p, o, other):
                            s = index[oid]["short"] if oid in index else None
                            key = (r["day"], short, s)
                            if s and s != short and s[:LABEL_CHARS] == short[:LABEL_CHARS] and key not in seen:
                                seen.add(key)
                                out.append((name, f"{r['day']} 日：新动作「{short}」和「{s}」前 {LABEL_CHARS} 个字相同，跟练的进度标签分不清"))
    return out


def run_with(base_m, base_p, cur_m, cur_p, read_product):
    """基线和当前都给定时的全部检查（check.py 和自检共用）。"""
    new_ids = set(_by_id(cur_m)) - set(_by_id(base_m))
    return (check_screening(base_m, cur_m)
            + compare_release(base_m, base_p, cur_m, cur_p)
            + check_new_entries(new_ids, cur_m, read_product)
            + check_new_names(new_ids, base_p, cur_m, cur_p))


def current():
    return (json.loads((DIST / "manifest.json").read_text(encoding="utf-8")),
            json.loads((DIST / "data" / "plans.json").read_text(encoding="utf-8")))
