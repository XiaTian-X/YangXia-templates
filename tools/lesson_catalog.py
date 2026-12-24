"""成人居家与纯徒手的课名。键与训练单的日一致，不能用课名反推可排的日子。"""
import re

from build import BuildError, CONTENT, md_tables

PATH = CONTENT / "rules" / "课名.md"
PRODUCTS = {
    f"{years}岁-{place}版{suffix}": (age, venue, phase)
    for age, years in (("a18", "18-39"), ("a40", "40-64"))
    for venue, place in (("home", "居家"), ("bw", "纯徒手"))
    for phase, suffix in (("起始", ""), ("稳定", "（稳定期）"))
}
STANDARD = list("ABCD")
REDUCED = ["A", "B+C", "D"]
TOKEN = re.compile(r"\{\{(课名|类别):([^{}]+)\}\}")


def load(path=PATH):
    tables = md_tables(path)
    if len(tables) != 1 or tables[0][0] != ["训练日键", "课名", "类别", "归属"]:
        raise BuildError("课名：需要唯一的课名表")
    result = {}
    for row in tables[0][1]:
        day, title = row.get("训练日键"), row.get("课名", "")
        if (day in result or not re.fullmatch("[一-鿿]+", title)
                or row.get("归属") != "主课" or row.get("类别") != ("综合" if day == "D" else "力量")):
            raise BuildError(f"课名：重复的键或无效条目 {day}")
        result[day] = dict(title=title, category=row["类别"], kind=row["归属"])
    if set(result) != set(STANDARD + REDUCED) or len({v["title"] for v in result.values()}) != len(result):
        raise BuildError("课名：训练日键缺失、多余或课名重复")
    return result


def for_product(name, age, venue, phase):
    scope = PRODUCTS.get(name)
    if scope is None and not (age in ("a18", "a40") and venue in ("home", "bw")):
        return {}
    if scope != (age, venue, phase):
        raise BuildError(f"{name}：课名表与成品、年龄、场地或阶段不符")
    catalog = load()
    if phase == "稳定":
        del catalog["B+C"]
    return catalog


def render(text, product):
    if not TOKEN.search(text):
        return text
    name = product["文件名"]
    catalog = for_product(name, product["年龄段"], product["场地"], product["类型"])

    def replace(m):
        field, day = m.groups()
        if day not in catalog:
            raise BuildError(f"{name}：课名表没有训练日 {day}")
        return catalog[day]["title" if field == "课名" else "category"]

    return TOKEN.sub(replace, text)


def for_plan(name, plan):
    catalog = for_product(name, plan["age"], plan["venue"], plan["phase"])
    if catalog:
        expected = {"稳定": STANDARD} if plan["phase"] == "稳定" else {"标准": STANDARD, "减量": REDUCED}
        if ({k: s["days"] for k, s in plan["segments"].items()} != expected
                or plan["code"] != plan["age"] + "·" + plan["venue"]
                or any(r["day"] not in expected[s] for r in plan["rows"] for s in r["segments"])):
            raise BuildError(f"{name}：课名表与训练单的成品、段或训练日不符")
    return catalog


def section(text, heading):
    """取唯一的完整标题及小节，遇到同级或更高标题即止。"""
    level = len(heading.split(" ", 1)[0])
    matches = list(re.finditer("^" + re.escape(heading) + "$", text, re.M))
    if len(matches) != 1:
        raise BuildError(f"课名：找不到唯一的小节「{heading}」")
    body = text[matches[0].end():]
    return re.split(r"^#{1," + str(level) + r"} ", body, maxsplit=1, flags=re.M)[0]
