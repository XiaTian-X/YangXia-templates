"""图源覆盖。只核模板原件和使用位置，不给课程分配资源，不从示意图生成时长。"""
from collections import Counter, defaultdict
import hashlib
import json
import re
import xml.etree.ElementTree as ET

from build import BuildError, DIST, data_digest, product_digest
import motions

HOME = "18-39岁-居家版"
BW = "18-39岁-纯徒手版"
PREVIEW = ("dead-bug", "shoulder-tap", "ytw")
# 无自动片段的已知情形逐项分类。新增未分类项不得靠调整总数放过。
MANUAL = {
    "dead-bug": "交替，以实际第一侧为准",
    "shoulder-tap": "手动交替，碰肩停顿无固定秒数",
    "ytw": "另做，分字母",
    "towel-row": "按成品另做",
    "a13-jump": "跳跃组不随拍",
    "a13-towel-row-seated": "等长对抗",
    "a65-01-sit-to-stand": "坐站起自行换气、手动确认",
    "a65-06-tandem-stand": "按当周扶法",
    "a65-07-single-leg": "按当周扶法",
    "a65-08-side-step": "按当周扶法",
    "a65-09-heel-toe-walk": "按当周扶法",
    "a65-10-step": "按当周扶法",
}
# 一张合图中的正确演示面板，从 1 开始。错误图、文字、呼吸标签不是动作面板。
LOWER = ("股四头肌", "腘绳肌", "臀肌 · 仰卧 4 字", "髋屈肌 · 跪姿弓步", "小腿 · 弓步压墙")
PUSH = ("胸 · 门框拉伸", "后三角 · 横臂", "三头 · 举臂屈肘")
PULL = ("背阔肌", "二头 · 墙面", "胸椎旋转 · 穿针", "婴儿式")
ACTIVATE = ("颈部侧屈", "肩绕环", "扩胸 + 交叉")
MOBILITY = ("猫牛式", "髋绕环", "前后摆腿")
SHARED = "猫牛式和婴儿式"
PANELS = {
    "st-home-a": LOWER, "st-a": LOWER, "st-home-b": PUSH, "st-b": PUSH, "st-c": PULL, "st-home-c": PULL,
    "st-wrist": ("先让指尖朝前", "适应了：指尖朝向膝盖"), "st-neck": ("颈侧",),
    "wu-activate": ACTIVATE, "wu-mobility": MOBILITY,
    "wu-mobility-gym": ("躯干旋转", *MOBILITY, "侧向摆腿"),
    "wu-greatest": ("侧面", "斜前方"), "wu-standing-cat": ("站姿猫牛式",),
    "wu-home-extra": ("侧向摆腿", "空手肩外旋"), "wu-gym-extra": ("B 日 · 绳索外旋", "C 日 · 肩胛下拉"),
    "wu-a13-activate": ("手臂大绕环", "弓步转体", "徒手深蹲（慢）", "猫牛式", "A 日：落地练习",
                        "B、C 日：手腕准备（一）", "B、C 日：手腕准备（二）"),
    "st-a13-a": ("站姿股四头", "坐姿大腿后侧", "弓步拉髋前侧", "扶墙拉小腿"),
    "st-a13-b": ("门框拉胸", "横臂拉肩后侧", "举臂屈肘拉三头", "婴儿式收尾"),
    "st-a13-c": ("婴儿式", "穿针式", "靠墙拉二头", "猫牛式收尾"),
    "a65-warmup": ("坐姿原地踏步", "坐姿转肩", "坐姿伸膝", "扶椅原地踏步", "扶椅左右移重心"),
    "a65-cooldown": ("大腿后侧", "小腿", "胸口", "肩后侧", "数呼吸"),
    **{key: ("侧面", "俯视（从上往下看）") for key in PREVIEW},
}
# 固定预览图源和文字依据。改动后先比原件、逐图复核，不由构建命令刷新。
BASELINE = DIST.parent / "tools" / "motion_sources.json"
CHECK_ERRORS = (BuildError, OSError, KeyError, TypeError, ValueError, ET.ParseError)


def require(valid, why):
    if not valid:
        raise BuildError(why)


def digest(value):
    if not isinstance(value, bytes):
        value = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    return hashlib.sha256(value).hexdigest()


def unique(pairs):
    result = dict(pairs)
    require(len(pairs) == len(result), "图示材料存在重复键")
    return result


def load(dist=DIST):
    manifest = json.loads((dist / "manifest.json").read_text(encoding="utf-8"), object_pairs_hook=unique)
    files = unique([(item["file"], item) for item in manifest["data"]])

    def read(name):
        path = f"data/{name}.json"
        raw = (dist / path).read_text(encoding="utf-8")
        require(data_digest(raw) == files[path]["contentSha256"], f"{path} 与清单不符")
        return json.loads(raw, object_pairs_hook=unique)

    return manifest, read("plans")["products"], read("rules"), read("motions")["clips"]


def source_panels(fid, svg):
    """保留原图层次，只定位真正含动画的面板。双视角单动作不当成两侧。"""
    labels = []
    for group in ET.fromstring(svg).findall("{*}g"):
        if group.find(".//{*}animate") is None:
            continue
        label = group.find("{*}text")
        require(label is not None and label.text, f"{fid} 动画缺标题")
        labels.append(re.sub(r"^\d+ ", "", label.text))
    require(tuple(labels) == PANELS[fid], f"{fid} 视角或面板变化：{labels}")
    return labels


def sources(dist, manifest, baseline):
    files = unique([(x["id"], x) for x in manifest["figures"]])
    used = defaultdict(list)
    sheets = {}
    for entry in manifest["products"]:
        name = entry["name"]
        text = (dist / entry["file"]).read_text(encoding="utf-8")
        require(product_digest(text) == entry["contentSha256"], f"{name} 正文与清单不符")
        ids = list(dict.fromkeys(re.findall(r"!\[[^\]]*\]\(img/([a-z0-9-]+)\.svg\)", text)))
        require(ids == entry["figures"], f"{name} 图号或顺序与清单不符")
        for fid in ids:
            used[fid].append(name)
    require(set(used) == set(files), "原图与成品引用不齐")
    for fid, entry in files.items():
        require(entry["file"] == f"img/{fid}.svg" and used[fid] == entry["used_by"], f"{fid} 来源或适用成品变化")
        path = dist / entry["file"]
        require(path.is_file(), f"{fid} 缺 SVG 原件")
        if fid in PANELS:
            svg = path.read_bytes()
            labels = source_panels(fid, svg)
            require(digest(svg) == baseline[fid], f"{fid} 图源已变，请复核支撑、侧别、视角与静帧")
            sheets[fid] = dict(panels=labels, sha256=baseline[fid])
    require(set(sheets) == set(baseline) == set(PANELS), "缺少已登记的示意图")
    require(used["wu-standing-cat"] == [HOME], "站姿猫牛式专图超出本次试点")
    return sheets


def exercise_rows(manifest, clips, rules):
    figures = {x["id"] for x in manifest["figures"]}
    index = unique([(x["id"], x) for x in manifest["exercises"]])
    linked = defaultdict(list)
    for cid, clip in clips.items():
        require(cid.split("#")[0] in figures, f"{cid} 找不到源图")
        require(clip["exercises"], f"{cid} 缺动作关联")
        for move in clip["exercises"]:
            require(move in index and cid not in linked[move], f"{cid} 动作关联不明：{move}")
            linked[move].append(cid)
    require(set(rules["skip"]) == {"pushup", "a13-jump"} and
            rules["hide"] == [{"family": "a13·bw", "exercise": "table-row"}], "不生成或禁显范围变化")
    require(set(index) - linked.keys() == set(MANUAL),
            f"未分类的缺图或手动项误接片段：{sorted((set(index) - linked.keys()) ^ set(MANUAL))}")
    rows = []
    for key, move in index.items():
        require(move["figure"] in figures, f"{key} 缺阅读图")
        rows.append(dict(id=key, figure=move["figure"], clips=linked.get(key, []),
                         use=MANUAL.get(key, "按级别、家族与条件核对")))
    return rows


def level_rows(plans, clips, motion):
    """和 motions.needed 一样包括以后轮次，不把本周行的 levels 当作全部可达级。"""
    registered = unique([((x["family"], x["ladder"], x["level"]), x) for x in motion["levels"]])
    auto, taps = {}, {}
    for plan in plans.values():
        family = plan["code"]
        for row in plan["rows"]:
            if not row.get("levels"):
                continue
            for key in row["moves"]:
                if not row["export"]["ok"] and key != "shoulder-tap":
                    continue
                levels = plan["ladders"].get(key, [])
                counts = Counter(lv["exercise"] for lv in levels)
                for lv in levels:
                    if not lv["export"]["ok"] or not (lv["usable"] or family in lv["later"]):
                        continue
                    move, level = lv["exercise"], lv["level"]
                    pos = family, key, level
                    item = dict(family=family, ladder=key, level=level, name=lv["name"], exercise=move)
                    if key == "shoulder-tap":
                        require(move == key and row.get("manualAlternate") is True and not row["export"]["ok"],
                                f"{pos} 肩点必须手动交替")
                        require(level in ((1, 2) if family == "a13·bw" else (1, 2, 3))
                                and lv["name"] == ("跪姿", "标准", "双脚并拢")[level - 1], f"{pos} 肩点姿势变更")
                        item["matchesStandard"] = level == 2
                        target = taps
                    else:
                        reg = registered.get(pos)
                        require(counts[move] == 1 or reg is not None, f"{pos} 缺共用图登记")
                        require(not reg or reg["name"] == lv["name"], f"{pos} 级名变化")
                        clip = reg["clip"] if reg else move
                        require(clip in clips and move in clips[clip]["exercises"], f"{pos} 缺对应片段 {clip}")
                        item.update(clip=clip, registered=bool(reg))
                        target = auto
                    require(target.setdefault(pos, item) == item, f"{pos} 同级图示不一致")
    require(registered.keys() <= auto.keys(), "共用图登记没有对应的可达级")
    return list(auto.values()), list(taps.values())


# 只从本次成品已用的图中选面板。双侧的两个视角始终只代表一个示例。
TEXT = {"升温": "按场地核对本次的升温文字", "关节绕环": "不借单项肩绕环",
        "空蹲": "不借正课图与组数", "臀桥": "不借正课图与组数", "收尾深呼吸": "原呼吸提示",
        "原地快步踏步": "按原升温文字", "高抬膝踏步": "按原升温文字", "侧点步开合": "按原升温文字"}
# 命名不同或一项需要多个面板时单独指定。这里不选实际级别、侧别或播放帧。
TEEN_LABELS = {"落地练习": ("A 日：落地练习",),
               "手腕准备": ("B、C 日：手腕准备（一）", "B、C 日：手腕准备（二）")}
EXTRA = {"侧向摆腿": ("wu-home-extra", 1), "空手肩外旋": ("wu-home-extra", 2),
         "徒手 YTW": ("ytw", 1, 2), "绳索外旋": ("wu-gym-extra", 1), "肩胛下拉": ("wu-gym-extra", 2)}


def panels_for(plan, section, day, name):
    """返回阅读图候选。无可核画面时列明理由，新增位置不能自动继承同名图。"""
    warm = section == "warmups"
    if name in TEXT:
        return [], TEXT[name]
    labels = (name,)
    gym = plan["venue"] == "gym"
    mobility = "wu-mobility-gym" if gym else "wu-mobility"
    prefix = "st-" if gym else "st-home-"
    if plan["age"] == "a65":
        sheets = ("a65-warmup" if warm else "a65-cooldown",)
    elif plan["age"] == "a13":
        sheets = ("wu-a13-activate" if warm else "st-a13-" + day.lower(),)
        if warm:
            labels = TEEN_LABELS.get(name, labels)
        elif name == "婴儿式" and day == "B":
            labels = ("婴儿式收尾",)
    elif warm:
        if name == "世界最伟大的拉伸":
            return [("wu-greatest", 1, 2)], "原多步示例，排除错误分栏"
        sheets = ("wu-activate", mobility)
    elif name == SHARED and day == "rest":
        return [(mobility, PANELS[mobility].index("猫牛式") + 1), (prefix + "c", 4)], "共用原时段，不自动切换"
    elif name == "手腕" and not gym:
        return [("st-wrist", 1, 2)], "两个方向分别核对，不轮播"
    else:
        sheets = tuple(prefix + key for key in "abc") + (("st-neck",) if gym else ())
    matches = [(fid, *(PANELS[fid].index(label) + 1 for label in labels))
               for fid in sheets if all(label in PANELS[fid] for label in labels)]
    require(len(matches) == 1, f"{plan['code']} {day} {name} 缺唯一图源分类")
    return matches, "仅阅读图，实际支撑与方向另核"


def guide_rows(products, plans, specs, references):
    rows, extras = [], []
    require(set(plans) == set(specs), "训练单和热身整理成品不匹配")
    require(set(references) == {f"{section}/{day}" for section in ("warmups", "stretches")
                                for day in specs[HOME][section]}, "试点原表缺失或新增")
    for name, spec in specs.items():
        plan = plans[name]
        product = products[name]
        require(all(product[k] == plan[k] == spec[k] for k in ("age", "venue")) and
                product["phase"] == plan["phase"], f"{name} 成品范围不符")
        for section in ("warmups", "stretches"):
            for day, guide in spec[section].items():
                where = f"{name}/{section}/{day}"
                if name == HOME:
                    require(digest(guide) == references.get(f"{section}/{day}"),
                            f"{where} 原文、顺序、条件或用量变化，请复核配图")
                if section == "warmups":
                    for label, panel in EXTRA.items():
                        if any(label in note for note in guide["notes"]):
                            require(panel[0] in product["figures"], f"{where} 加项缺原图 {label}")
                            extras.append(dict(product=name, day=day, name=label, source=panel))
                for i, step in enumerate(guide["steps"], 1):
                    label = step["name"]
                    panels, reason = panels_for(plan, section, day, label)
                    for panel in panels:
                        require(panel[0] in product["figures"], f"{where} {label} 不能借用其他成品图")
                    rows.append(dict(product=name, section=section, day=day, position=i, name=label,
                                     perSide=step["perSide"], seconds=step.get("seconds"), sources=panels,
                                     reason=reason, pilot=name == HOME))
    return rows, extras


def preview_rows(products, plans):
    cases = []
    for name, plan in plans.items():
        for i, row in enumerate(plan["rows"], 1):
            for key in PREVIEW:
                if key not in row["moves"]:
                    continue
                where = f"{name} 第 {i} 行 {key}"
                require(key in products[name]["figures"] and row["export"]["ok"] is False,
                        f"{where} 缺源图或导出路径已变")
                first = None
                if key == "dead-bug":
                    first = "leftLeg" if plan["age"] == "a13" else "rightLeg"
                    require(row["day"] == "A" and row.get("alternate", {}).get("first") == first,
                            f"{where} 交替起侧改变")
                    use = "右腿配左手先" if first == "rightLeg" else "左腿先，不直接播原环"
                elif key == "shoulder-tap":
                    require(plan["venue"] == "bw" and row["day"] == "B" and row.get("manualAlternate") is True,
                            f"{where} 不是纯徒手手动交替")
                    use = "实收标准级另核，跪姿与并脚不适用"
                else:
                    require(row["day"] in ("C", "B+C") and "Y、T、W" in row["export"]["reason"],
                            f"{where} 俯卧 YTW 另做规则变化")
                    use = "逐字母核实，不用图示循环计组"
                cases.append(dict(product=name, row=i, day=row["day"], move=key, first=first, reason=use,
                                  pilot=name == (BW if key == "shoulder-tap" else HOME)))
    return cases


def audit(dist=DIST):
    manifest, plans, rules, clips = load(dist)
    basis = json.loads(BASELINE.read_text(encoding="utf-8"), object_pairs_hook=unique)
    products = unique([(p["name"], p) for p in manifest["products"]])
    sheets = sources(dist, manifest, basis["figures"])
    specs = rules["readiness"]["byProduct"]
    settings = rules["motion"]
    require(settings == motions.rules_data()["motion"], "片段、共用级、变体或禁显与原登记不一致")
    exercises = exercise_rows(manifest, clips, settings)
    levels, manual = level_rows(plans, clips, settings)
    steps, notes = guide_rows(products, plans, specs, basis["guides"])
    previews = preview_rows(products, plans)
    return dict(summary=dict(figures=len(manifest["figures"]), references=sum(len(p["figures"]) for p in products.values()),
                             exercises=len(exercises), withClips=sum(bool(x["clips"]) for x in exercises),
                             clips=len(clips), automaticLevels=len(levels), manualLevels=len(manual),
                             warmups=sum(x["section"] == "warmups" for x in steps),
                             cooldowns=sum(x["section"] == "stretches" and x["day"] != "rest" for x in steps),
                             rest=sum(x["day"] == "rest" for x in steps)),
                sheets=sheets, exercises=exercises, levels=levels, manualLevels=manual,
                variants=settings["variants"], hide=settings["hide"], skip=settings["skip"],
                steps=steps, warmupNotes=notes, previews=previews,
                alternatives={"站姿弓步": "仅文字，手位、支撑及回位待核", "站姿穿针": "仅文字，支撑转换待核",
                              "站姿猫牛式": "wu-standing-cat 仅供试点查看，不随计时",
                              "婴儿式替代": "背阔肌，单项与共用收尾分开，不加时"},
                stillCandidates={"st-home-c": {"背阔肌": [1, 0], "婴儿式": [4, 0]}},
                scope="仅核模板图源。面板从 1、帧从 0 开始。实际资格、侧别、步骤、计时和各端显示另验。")


def summary(report):
    return ("图源 {figures} 张，成品引用 {references} 处。动作 {exercises} 个，关联片段的动作 {withClips} 个，"
            "共 {clips} 段。自动级 {automaticLevels} 项，手动肩点 {manualLevels} 项。"
            "热身 {warmups}、随课整理 {cooldowns}、非训练日 {rest} 个原位置。").format(**report["summary"])


def main(args):
    if args not in ([], ["--json"]):
        print("用法：python3 tpl.py coverage [--json]")
        return 2
    try:
        report = audit()
    except CHECK_ERRORS as exc:
        print(f"[错误] 图源覆盖检查失败：{exc}")
        return 1
    if args:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(summary(report))
        print(report["scope"])
        for label, note in report["alternatives"].items():
            print(f"{label}　{note}")
    return 0
