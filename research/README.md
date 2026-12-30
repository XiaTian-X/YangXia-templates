# 课程研究索引

未经专业审核，不是医学建议，不能替代医生的判断。

## 现行周五恢复选修

以[居家版非训练日安排](../dist/18-39岁-居家版.md#非训练日)和[训练单规则](../docs/训练单格式.md#减量交替拉伸和器材适配)为准。本人自管的 18–39 岁居家起始标准段，通过培训掌握评估且周复盘放行到第 2 周，周五没有主课、尚未选恢复活动时，可主动选择原全身拉伸。当天状态允许才做。保留原四节主课和午晚散步，不替换已有安排，不和慢骑叠加。

20:00–20:20 是预留时段。按第六章原次序做一轮，动作合计约 12 分钟，换姿势另留时间。完成后单列恢复选修，“动了”只记一次，不计主课。见[原整轮与随课整理回归](../tests/test_stretch_course.py)。

## 两组未采用的旧方案

下肢五项独立成课、三站两坐和稳态步行均未开放。以下材料只用于查找依据和复核反例。周三和周五分别假设改动一处，不能把两份合成日程拼成一周。引用旧版行号的链接用于复原当时的判断，当前适用范围以现行成品为准。

| 要核对的问题 | 研究说明 | 复核代码与回归 |
| --- | --- | --- |
| 原整轮前五项能否拆出，和腿臀随课整理有何不同 | [原整轮和实际部分](stretch-reuse.md) | [核对原文](stretch_relax.py) · [回归](../tests/test_stretch_relax.py) |
| 周三五项的动作、辨侧、支撑与退出有多少依据 | [地面版与三站两坐](electives/lower-body.md) | [核对证据](electives/review.py) · [回归](../tests/test_elective_review.py) |
| 午间保留、换位或提前结束如何影响原活动与计数 | [周三日程与转位](electives/flex-day.md) | [核对合成周](electives/flex_day.py) · [回归](../tests/test_flex_day.py) |
| 改到周五后，用量、换侧与实际经过能否核齐 | [周五下肢五项](friday_lower_body.md) | [核对同做法的保持与结案](friday_lower_body.py) · [回归](../tests/test_friday_lower_body.py) |
| 三段步行怎样辨认速度与换段，有哪些不能沿用 | [步行文字对照](walking.md) | [核对分段](walking.py) · [回归](../tests/test_walking.py) |
| 单次用量、周频次与可用时段分别有哪些依据 | [步行适用性](walk_admission.md) | [核对时段](walk_admission.py) · [回归](../tests/test_walk_admission.py) |
| 无屏、断音或提前停走时能确认什么 | [静止阅读情境](walk_scenarios.md) | [核对情境](walk_scenarios.py) · [回归](../tests/test_walk_scenarios.py) |
| 周五两次散步和相邻主课怎样保留，跨周资料缺什么 | [周五两门分别对照](walk_friday.md) | [原时段](walk_friday.py) · [七个滚动窗口](walk_friday_load.py) · [回归](../tests/test_walk_friday.py) |

同名、同做法的保持时间只说明动作重合，不能据此抵扣负荷。合成时间只用于验证程序判断，无法说明实际用时或能否独立退出。两门都不能从原恢复活动继承开练或计数资格。

## 复验

在模板仓根目录运行 `python3 -B -m unittest discover -s tests`。只复核某一行时，在命令末尾加 `-p 'test_friday_lower_body.py'`，文件名按表中回归链接替换。

`python3 -B research/electives/review.py --require-publishable` 对周三旧案预期返回退出码 2，表示未准入。正常读取核对报告或测试通过都不代表可以排课。
