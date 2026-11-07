---
name: template-maintain
description: 维护养夏计划模板（YangXia-templates）：改计划正文、官方参数、红线词、动作索引、入口问卷、示意图，构建、校验、登记 CHANGELOG、在模板仓库提交。用户要改某份计划的内容或数字时用。
---

# 改模板

完整规则见 `AGENTS.md`、`docs/维护指南.md`、`docs/架构说明.md`。这里是流程。

## 步骤

1. **改之前**先把成品备份到临时目录：`cp -R dist <临时目录>/dist-before`。
2. 找到要改的源文件：
   - 成品清单 `content/products.md`，年龄段对应读者文件夹，章节顺序在 `_layout.txt`。
   - 成人文件夹里**一个文件供 6 份成品用**：只想改某个场地或年龄段，就写版本块。
   - 官方数字只改 `content/params/官方参数.md`，正文写 `{{ID}}`。新参数先核对官方原文，核实标记填 ✅ 或 ☑️。
3. 改完运行 `python3 tpl.py all`，要求 0 错误 0 警告。
4. 看差异：`git diff dist/`；或者 `python3 tpl.py verify <临时目录>/dist-before --svg-tol 0.1`，确认只变了想变的地方。
5. 连带要改的：
   - 动作库里加、改、删动作 → 同步 `content/动作索引.md`。漏了 `check.py` 会报。
   - 改了"先问医生"那一节的标题 → 同步 `content/入口问卷.md`。
   - 改了红线规则 → 在 `content/params/红线词.md` 的"校验样例"里加一条体现这次改动的样例。
   - 改了训练处方或呼吸节奏 → 告诉用户：主仓库要重新生成课程核心库的离线样例（`node packages/course-core/test/make-fixtures.ts`），已导出的课程要重新检查。
6. 登记 `CHANGELOG.md`：开发中写在 `## 未发布` 下面，写清日期、改了什么、为什么。发版时才改成 `## vX.Y · 日期`，由用户决定。
7. **在模板仓库里提交**（这是独立仓库，不是主仓库）。不准用 `--no-verify`。

## 不做

- 不改 `dist/` 里的文件。
- 不为了让成品通过校验而删红线词、放宽必备项。
- 不凭记忆写官方数字和指南内容。
- 不删"未经专业审核""不是医学建议"这类提示。
