"""成人稳定期的目标（v4 阶段 4）：content/rules/目标.md。

- load()：读规则表，检查写法；
- check()：参数和台阶齐全；原句逐字在同一家族稳定期成品的《目标：保持、减脂、增肌》里；
  和官方参数对得上（18.5、24、28、90 / 85、150、250、1 kg、5 天）；设计值 ID 都登记过、没有原句的数字在设计值的取值里；
- data()：放进 dist/data/rules.json 的 "goals"。

判断逻辑（谁能选、有氧这一周多少、中途退回、周期末怎么换）写在主仓库课程核心库，这里只放参数和出处。只用 Python 标准库。
"""
import re

from build import CONTENT, BuildError, md_tables

PATH = CONTENT / "rules" / "目标.md"
SECTION = "目标：保持、减脂、增肌"
QUOTE = re.compile(r"《([^》]+)》「([^」]+)」")
DESIGN_ID = re.compile(r"[A-Z][A-Z0-9_]{3,}")

P_COLS = ["参数", "成品", "值", "来源", "解读"]
S_COLS = ["台阶", "成品", "每周分钟", "来源", "解读"]

# 参数 → 在哪些场地必须有（None = 六个家族都要有）
PARAMS = {
    "身体数据有效天数": None, "低体重 BMI": None, "超重 BMI": None, "肥胖 BMI": None, "减脂腰围": None, "增肌腰围": None,
    "连着减脂周期": None, "减脂每天少": None, "增肌每天多": None, "全天下限": None, "掉太快每周公斤": None,
    "掉太快称重次数": None, "掉太快从第几周": None, "增肌体重涨百分比": None, "增肌腰围涨": None, "有氧每周最少天数": None,
    "有氧每段最少分钟": None, "有氧每档至少几周": None, "有氧升档要连着做到几周": None, "有氧减半的中断天数": None,
    "有氧回第一档的中断天数": None, "健身房训练日有氧上限": ("gym",), "有氧医生同意有效天数": None,
    "第几轮起生效（直接进入）": ("bw", "home"),
    "肥胖可减脂 BMI 上限": None, "减重医生同意有效天数": None, "不做跳跃的 BMI": ("a18·bw", "a18·home"), "重度肥胖 BMI": ("bw", "home"),
}
# 参数 → (官方参数 ID, 取值里要出现的数字)；数字要和参数值一样
OFFICIAL = {
    "低体重 BMI": ("WEIGHT_LOW_CN", "18.5"), "超重 BMI": ("BMI_CN", "24.0"), "肥胖 BMI": ("BMI_CN", "28.0"),
    "减脂腰围": ("WAIST_CN", "90"), "增肌腰围": ("WAIST_CN", "85"), "掉太快每周公斤": ("LOSS_REF", "1kg"),
    "有氧每周最少天数": ("WM_AEROBIC_LONG", "5~7"),
    "肥胖可减脂 BMI 上限": ("WM_GRADE", "32.5"), "重度肥胖 BMI": ("WM_EX_GRADE", "37.5"),
}
STEP_OFFICIAL = {2: ("WM_AEROBIC_START", "150"), 4: ("WM_AEROBIC_LONG", "250")}


def _split(text):
    return [x.strip() for x in text.split("、") if x.strip()]


def _quotes(text):
    return [{"section": a, "text": b} for a, b in QUOTE.findall(text)]


def _num(text, where):
    try:
        return float(text) if "." in text else int(text)
    except ValueError:
        raise BuildError(f"{where}：值要写数字，写的是「{text}」")


def load(codes=None):
    """{"params": [...], "steps": [...]}；没有规则表时 None。codes：认得的家族代码（a18·bw）。"""
    if not PATH.exists():
        return None
    out = {"params": [], "steps": []}
    for head, rs in md_tables(PATH):
        for i, r in enumerate(rs, 1):
            if head == P_COLS:
                where = f"目标.md 目标参数第 {i} 行"
                if r["参数"] not in PARAMS:
                    raise BuildError(f"{where}：参数「{r['参数']}」不认识（可用：{'、'.join(PARAMS)}）")
                prods = _split(r["成品"])
                if codes is not None and any(c not in codes for c in prods):
                    raise BuildError(f"{where}：成品代码要是稳定期家族（{'、'.join(sorted(codes))}）")
                q = _quotes(r["来源"])
                if not q and not DESIGN_ID.search(r["解读"]):
                    raise BuildError(f"{where}：来源要写原句；没有原句的，解读写设计值 ID")
                out["params"].append({"name": r["参数"], "products": prods, "number": _num(r["值"], where),
                                      "quotes": q, "note": r["解读"], "where": where})
            elif head == S_COLS:
                where = f"目标.md 有氧台阶第 {i} 行"
                if not r["台阶"].isdigit():
                    raise BuildError(f"{where}：台阶写 1、2、3……")
                out["steps"].append({"step": int(r["台阶"]), "products": _split(r["成品"]), "minutes": _num(r["每周分钟"], where),
                                     "quotes": _quotes(r["来源"]), "note": r["解读"], "where": where})
    return out


def _fmt(n):
    return f"{n:g}"


CN_NUM = {1: "一", 2: "两|二", 3: "三", 4: "四", 5: "五"}
# 参数 → 原句里数字后面跟的单位（一句里有好几个数时，连同单位一起认）
UNITS = {
    "身体数据有效天数": "天", "减脂腰围": "cm", "增肌腰围": "cm", "连着减脂周期": "个", "减脂每天少": "kcal", "增肌每天多": "kcal",
    "全天下限": "kcal", "掉太快每周公斤": "kg", "掉太快称重次数": "次", "掉太快从第几周": "周", "增肌体重涨百分比": "%",
    "增肌腰围涨": "cm", "有氧每周最少天数": "天", "有氧每段最少分钟": "分钟", "有氧每档至少几周": "周", "有氧升档要连着做到几周": "周",
    "有氧减半的中断天数": "天", "健身房训练日有氧上限": "分钟", "第几轮起生效（直接进入）": "轮",
}


def _num_in(n, texts, unit=None):
    """值 n 在原句里：阿拉伯数字（前后不连着别的数字）、带一位小数的写法、小的整数写汉字，28 写"四周"。
    给了单位的，数字后面要跟着这个单位（"连着 4 次称重……1 kg"里改成 1 次也认得出来）。"""
    u = rf"\s*{re.escape(unit)}" if unit else ""
    pats = [rf"(?<![\d.]){re.escape(_fmt(n))}(?![\d]){u}"]
    if float(n).is_integer():
        pats.append(rf"(?<![\d.]){int(n)}\.0(?![\d]){u}")
        if int(n) in CN_NUM:
            pats.append(rf"(?:{CN_NUM[int(n)]})(?:{re.escape(unit) if unit else '个|周|次|轮'})")
        if int(n) == 28:
            pats.append("四周")
    return any(re.search(p, t) for p in pats for t in texts)


def check(families, read_product, st=None, design=None, official=None):
    """families：{家族代码: 稳定期成品文件名}。"""
    import plans
    st = st if st is not None else load(set(families))
    if st is None:
        return []
    design = design if design is not None else plans.load_design_ids()
    if official is None:
        official = {}
        for head, rs in md_tables(CONTENT / "params" / "官方参数.md"):
            if "ID" in head:
                official.update({r["ID"].strip("`"): r for r in rs})
    out = []
    err = lambda m: out.append(("目标规则", m))
    # 参数齐全：每个家族每个参数正好一行（只在指定场地的那几个只看那几个场地）
    for name, venues in PARAMS.items():
        for fam in families:
            if venues is not None and fam.split("·")[1] not in venues and fam not in venues:
                continue
            n = sum(1 for p in st["params"] if p["name"] == name and fam in p["products"])
            if n != 1:
                err(f"参数「{name}」在 {fam} 要正好一行，现在是 {n} 行")
    for p in st["params"]:
        venues = PARAMS.get(p["name"])
        if venues is not None:
            bad = [c for c in p["products"] if c.split("·")[1] not in venues and c not in venues]
            if bad:
                err(f"{p['where']}：「{p['name']}」只给 {'、'.join(venues)}，写了 {'、'.join(bad)}")
    # 台阶：每个家族 1、2、3……连续，分钟数往上走
    for fam in families:
        steps = sorted((s for s in st["steps"] if fam in s["products"]), key=lambda s: s["step"])
        if [s["step"] for s in steps] != list(range(1, len(steps) + 1)) or len(steps) < 2:
            err(f"有氧台阶在 {fam} 要从 1 起连续，至少两档")
        if any(a["minutes"] >= b["minutes"] for a, b in zip(steps, steps[1:])):
            err(f"有氧台阶在 {fam} 的分钟数要一档比一档多")
    # 官方参数对得上
    def official_has(pid, text, where):
        val = official.get(pid, {}).get("取值", "")
        if text not in val:
            err(f"{where}：和官方参数 {pid} 的取值「{val}」对不上（要有「{text}」）")
    for p in st["params"]:
        if p["name"] in OFFICIAL:
            pid, text = OFFICIAL[p["name"]]
            official_has(pid, text, p["where"])
            if text.rstrip("kg").split("~")[0] not in (_fmt(p["number"]), f"{p['number']:.1f}"):
                err(f"{p['where']}：值 {_fmt(p['number'])} 要和官方参数 {pid} 的「{text}」一样")
    for s in st["steps"]:
        if s["step"] in STEP_OFFICIAL:
            pid, text = STEP_OFFICIAL[s["step"]]
            official_has(pid, text, s["where"])
            if _fmt(s["minutes"]) != text:
                err(f"{s['where']}：第 {s['step']} 档要是官方参数 {pid} 的 {text} 分钟")
    # 有原句的：值要在原句里（阿拉伯数字、24.0 这样带一位小数的、两 / 四这样的汉字，"四周"按 28 天）
    for r in st["params"] + st["steps"]:
        if r["quotes"]:
            n = r.get("number", r.get("minutes"))
            if not _num_in(n, [q["text"] for q in r["quotes"]], UNITS.get(r.get("name"))):
                err(f"{r['where']}：值 {_fmt(n)} 不在原句里（{'；'.join(q['text'] for q in r['quotes'])[:60]}）")
    # 设计值、官方参数 ID 登记过；没有原句的数字在设计值的取值里
    for r in st["params"] + st["steps"]:
        for i in DESIGN_ID.findall(r["note"]):
            if i not in design and i not in official:
                err(f"{r['where']}：{i} 没有登记在 设计值.md 或 官方参数.md")
        if not r["quotes"]:
            n = _fmt(r.get("number", r.get("minutes")))
            texts = [design[i] for i in DESIGN_ID.findall(r["note"]) if i in design]
            if not any(re.search(rf"(?<![\d.]){re.escape(n)}(?![\d.])", t) for t in texts):
                err(f"{r['where']}：值 {n} 在设计值的取值里找不到")
    # 原句逐字在这一行适用的每个家族的稳定期成品里
    for r in st["params"] + st["steps"]:
        for fam in r["products"]:
            prod = families.get(fam)
            if not prod:
                continue
            text = read_product(prod)
            for q in r["quotes"]:
                try:
                    _, body = plans.find_section(text, q["section"], f"{r['where']}：")
                except BuildError as e:
                    out.append((prod, str(e)))
                    continue
                if plans.norm(q["text"]) not in plans.norm(body):
                    out.append((prod, f"{r['where']} 的原句不在《{q['section']}》里：「{q['text'][:40]}」"))
    return out


def data(codes=None):
    """放进 rules.json 的 "goals"（没有规则表时不放）。"""
    st = load(codes)
    if st is None:
        return {}
    clean = lambda rs: [{k: v for k, v in r.items() if k != "where"} for r in rs]
    return {"goals": {"params": clean(st["params"]), "steps": clean(sorted(st["steps"], key=lambda s: s["step"]))}}
