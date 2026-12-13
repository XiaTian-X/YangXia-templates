"""模板发布记录。只读 CHANGELOG，历史分界之前的编号不按新规则重排。"""
import re
from datetime import date, datetime, timedelta, timezone

# a383904 接入规夏。v1.0.0 是切换前最后一版，发布时间晚于 v3.4。
SWITCH = date(2026, 12, 13)
LAST_LEGACY = ("v1.0.0", "2026-11-24")
BEIJING = timezone(timedelta(hours=8))
DATE_TAG = re.compile(r"v[0-9]{4}\.[0-9]{2}\.[0-9]{2}")
HEADER = re.compile(r"## (v[0-9.]+) · ([0-9]{4}-[0-9]{2}-[0-9]{2})")


class ReleaseError(ValueError):
    """供命令行和提交钩子显示的版本错误。"""


def beijing_today():
    return datetime.now(BEIJING).date()


def _headings(text):
    """二级标题保留给发布记录。代码块内的标题示例不参与编号。"""
    fence = None
    for number, line in enumerate(text.splitlines(), 1):
        if fence:
            if fence.fullmatch(line):
                fence = None
            continue
        opening = re.match(r" {0,3}(`{3,}|~{3,})", line)
        if opening:
            marker = opening[1]
            fence = re.compile(r" {0,3}" + marker + marker[0] + r"*[ \t]*")
            continue
        # v1.0.0 的标题前有说明文字。保留普通正文和三级小节，但不跳过错写的版本标题。
        # 只在识别疑似标题时处理全角井号，不更改实际待校验的字节。
        stripped = line.lstrip().replace("＃", "#")
        if (re.match(r"##(?!#)", stripped)
                or re.match(r"#+\s*[vV][0-9.]+\s*$", stripped)
                or re.match(r"(?:#+\s*)?(?:[vV]?[0-9.]+\s*·|未发布\s*$)", stripped)):
            yield number, line


def parse(text, today):
    """返回从新到旧的 (带 v 的版本, ISO 日期) 列表及开发状态。"""
    records = []
    pending = legacy = False
    seen = set()
    for number, line in _headings(text):
        where = f"CHANGELOG.md:{number} "
        if line == "## 未发布":
            if pending or records:
                raise ReleaseError(where + "未发布只能在最前面出现一次")
            pending = True
            continue
        match = HEADER.fullmatch(line)
        if not match:
            raise ReleaseError(where + "版本标题应为 ## vYYYY.MM.DD · YYYY-MM-DD")
        version, stamp = match.groups()
        try:
            day = date.fromisoformat(stamp)
        except ValueError:
            raise ReleaseError(where + f"无效公历日期 {stamp}") from None
        if version in seen:
            raise ReleaseError(where + f"重复的版本号 {version}")
        if legacy:
            # 旧编号有同日多版。新记录不得插入旧段。
            if not re.fullmatch(r"v[0-9]+\.[0-9]+", version) or stamp > records[-1][1]:
                raise ReleaseError(where + "历史编号或顺序有误，新版本应放在 v1.0.0 之前")
        elif (version, stamp) == LAST_LEGACY:
            legacy = True
        else:
            expected = "v" + stamp.replace("-", ".")
            if version != expected:
                raise ReleaseError(where + f"版本号 {version} 与日期不符，应为 {expected}")
            if not SWITCH <= day <= today:
                raise ReleaseError(where + f"日期 {stamp} 应在接入日 {SWITCH} 至北京时间今天 {today} 之间")
            if records and stamp >= records[-1][1]:
                raise ReleaseError(where + "日期版本须从新到旧排列")
        seen.add(version)
        records.append((version, stamp))
    if not legacy:
        raise ReleaseError("CHANGELOG.md 缺少历史分界 ## v1.0.0 · 2026-11-24")
    return records, pending


def read(root):
    try:
        text = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise ReleaseError(f"无法读取 CHANGELOG.md：{exc}") from exc
    return parse(text, beijing_today())
