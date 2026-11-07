"""红线词：从 content/params/红线词.md 读取禁用词、否定语境白名单、必备内容和校验样例。

check.py（校验成品）和 build.py（写进 manifest 的 redlines）都用这里；
养夏课程核心库读 manifest 里的同一份规则、跑同一批样例。只用 Python 标准库。
"""
from build import CONTENT, BuildError, md_tables

PATH = CONTENT / "params" / "红线词.md"
AGES = ("a06", "a13", "a18", "a40", "a65", "fam")
SCOPES = {"正文": True, "字幕和图": False}       # 范围 → 是否用白名单
EXPECT = {"通过": False, "拦下": True}          # 应该 → 是否命中


def _ages(cell, where):
    out = [a.strip() for a in cell.split("、") if a.strip()]
    bad = [a for a in out if a not in AGES]
    if bad or not out:
        raise BuildError(f"红线词.md {where}：不认识的年龄段「{cell}」（可用：{'、'.join(AGES)}）")
    return out


def load():
    """返回 {"banned": {年龄段: [词…]}, "whitelist": {年龄段: [原句…]},
    "required_all": [内容…], "required": {年龄段: [内容…]}, "cases": [样例…]}，保持表里的顺序。"""
    banned, whitelist, required_all, required, cases = {}, {}, [], {}, []
    for head, rows in md_tables(PATH):
        if head == ["适用", "词"]:
            for r in rows:
                for age in _ages(r["适用"], f"禁用词「{r['词']}」"):
                    banned.setdefault(age, []).append(r["词"])
        elif head == ["适用", "原句"]:
            for r in rows:
                for age in _ages(r["适用"], f"白名单「{r['原句']}」"):
                    whitelist.setdefault(age, []).append(r["原句"])
        elif head == ["适用", "内容"]:
            for r in rows:
                if r["适用"] == "全部":
                    required_all.append(r["内容"])
                else:
                    for age in _ages(r["适用"], f"必备内容「{r['内容']}」"):
                        required.setdefault(age, []).append(r["内容"])
        elif head == ["适用", "范围", "文本", "应该"]:
            for r in rows:
                if r["范围"] not in SCOPES or r["应该"] not in EXPECT:
                    raise BuildError(f"红线词.md 校验样例「{r['文本']}」：范围只能是正文 / 字幕和图，应该只能是通过 / 拦下")
                for age in _ages(r["适用"], f"校验样例「{r['文本']}」"):
                    cases.append({"age": age, "scope": r["范围"], "text": r["文本"], "blocked": EXPECT[r["应该"]]})
        else:
            raise BuildError(f"红线词.md 里有不认识的表格，表头：{head}")
    if not banned or not required_all:
        raise BuildError("红线词.md 没读到禁用词或必备内容")
    return {"banned": banned, "whitelist": whitelist, "required_all": required_all,
            "required": required, "cases": cases}


def hits(rules, age, text, use_whitelist):
    """text 里命中的禁用词（去重，按词表顺序）。use_whitelist=False 用于示意图文字、字幕和语音。"""
    if use_whitelist:
        for phrase in rules["whitelist"].get(age, []):
            text = text.replace(phrase, "")
    return [w for w in rules["banned"].get(age, []) if w in text]


def failed_cases(rules):
    """跑校验样例，返回判断和预期不一致的样例。"""
    bad = []
    for c in rules["cases"]:
        got = bool(hits(rules, c["age"], c["text"], SCOPES[c["scope"]]))
        if got != c["blocked"]:
            bad.append(c)
    return bad
