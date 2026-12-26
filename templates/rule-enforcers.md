# Rule ↔ enforcer table · 规则 ↔ 强制手段对照表

Adapted from pstack `/correct`. Keep one per project (e.g. `Tools/rule_enforcers.md`). / 借自 pstack `/correct`，每个项目一份。

**Use / 怎么用**
- User corrects an agent → fix it, then check this table / 用户纠正一次 → 修掉，再查本表：
  - no row → add one / 没有这条 → 加一行；
  - row exists but enforcer is "prose" → it's a **repeat**: raise it to the highest level that works, in the same change / 有这条但只靠「文字」→ 算**重犯**，同次改动升到能写成的最高一层。
- Levels, high → low / 层级从高到低：**structure** 结构（only one way left, old way deleted）> **lint / script** 脚本（error names the fix）> **after-the-fact** 事后检查（`gate_report.py`）> **prose** 文字（judgment calls only）。
- A new lint counts only after it fires on a real past mistake / 新 lint 必须先在一个真实犯过的错上报出来才算数；old violations are caught only on changed lines / 老代码只在 diff 模式下拦新增的。
- Test the other side too: run at least one legitimate action from real work and confirm it passes; a check that cries wolf gets ignored / 还要测反面：拿一条真实工作里的正常操作跑一遍，确认会放行；老误报的检查没人信。
- The mistake can no longer happen → delete the prose, keep one row / 结构上已不可能再犯 → 删掉文字，只留一行。
- Wire a check that every lint id has a row (e.g. in `memory_check.py`) / 最好让脚本检查每个 lint 号都在表里。

| Rule 规则 | Enforcer 强制 | Level 层级 |
|---|---|---|
| Agents never commit / 代理不提交 | CLI deny + `run_role.sh` tripwire | structure |
| New files added to VCS and target / 新文件入库、入 target | `review_diff.py` | script |
| Mockups: light only, no emoji, no ease-in… / 设计稿约束 | `design_lint.py` | lint |
| Build before handing to the user / 编译过再交用户 | build script; skips seen by `gate_report.py session` | script + after |
| 2 failed rounds → state and test the premise / 2 轮不过先验前提 | `gate_report.py session` | after |
| <project rule> | prose ← candidate: … | prose |
