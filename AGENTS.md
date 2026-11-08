# 养夏计划模板 · agent 维护规则

本仓库（YangXia-templates）是**养夏计划模板**：按年龄段和场地分的四周运动、作息、饮食计划。成品由脚本从 `content/` 拼出来，不是手写的。完整说明见 `docs/架构说明.md`、`docs/维护指南.md`。

它通常放在主仓库 `YangXia/templates/` 里，但**是独立的 git 仓库**：在这里改的东西，在这里提交；不要读、不要依赖主仓库的任何文件。

## 必须遵守

1. **不改 `dist/`**。改 `content/` 或 `figures/`，再运行 `python3 tpl.py all`，要求 0 错误 0 警告。
2. **改完看成品差异**：`git diff dist/`，确认只有预期的变化；成人文件夹一个文件同时供 6 份成品使用。
3. **官方数字只写 `{{参数ID}}`**，只在 `content/params/官方参数.md` 里定义；新参数必须先核对官方原文，核实标记填 ✅ 或 ☑️。不编数字、不凭记忆写指南内容。
4. **红线不能碰**：`tools/check.py` 会拦下的词（6–12、13–17 岁的体重热量类，65 岁以上的跳跃、闭眼、憋气等），不要靠改校验规则绕过去；示意图里的文字没有否定语境白名单。
5. **每次改动登记 `CHANGELOG.md`**：开发中写在 `## 未发布` 下；发版时改成 `## vX.Y · 日期`（封面日期取自这里）。
6. **提交前检查不能跳过**：不用 `git commit --no-verify` / `-n`，不改 `core.hooksPath`。新克隆先运行 `python3 tpl.py setup`。Claude Code 里由 `.claude/hooks/guard-git.mjs` 拦这类命令（和主仓库同一份）。
7. 这些计划**不是医学建议**；"未经专业审核"的标注不能删。
8. **改处方要同时改训练单**：组数、次数、休息、取舍、条件变体、难度阶梯写在正文里，也结构化在 `content/plans/`（规则参数在 `content/rules/`）。`tpl.py check` 会从正文独立推一遍比对、逐字核对原句、查漏转；训练单不新写处方，格式见 `docs/训练单格式.md`。正文有歧义的不猜，记进 `docs/正文歧义清单.md`。

## 常用命令

```
python3 tpl.py all                     # 生成图 → 构建 → 校验（日常用这一条）
python3 tpl.py build 18-39岁-健身房版   # 只构建一份
python3 tpl.py verify <参照dist> --ignore-version --svg-tol 0.1   # 和改动前比对
python3 tpl.py setup                   # 启用提交前检查
```

只改结构、不改内容时：改之前先把 `dist/` 复制一份到临时目录，改完用 `verify` 比对，成品 `.md` 必须逐字节一致。
