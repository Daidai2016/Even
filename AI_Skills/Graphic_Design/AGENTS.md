# 平面与动态视觉

- 仅在主要目标匹配时使用 `skills/<名称>/SKILL.md`。静态花卉肌理转绘用 `floral-texture-poster`，基于已确认母版的动态延展用 `floral-texture-motion-poster`。普通海报、字体、品牌色或画幅要求不单独触发它们。
- 用户确认的主体、颜色、画幅、背景、材质、文案、Logo、字体、输出和运动参数不得被默认值覆盖。出现冲突查 [取舍顺序](references/shared/conflict-resolution.md)。第一视觉由传播目标决定。
- 简单请求直接完成。需要模板时看 [提示示例](references/Prompt_Framework.md)，专项问题按需查 `references/shared/` 和 `references/routes/` 相应文件。诊断只给证据与建议。

## 仅维护 Skill 时

- 新建或修改时查 [工程参考](standards/VISUAL_SKILL_ARCHITECTURE.md) 与 [实验和分发](../../docs/AIGC_CREATIVE_RULES.md)，普通创作跳过。
- 在仓库根运行 `python AI_Skills/Graphic_Design/scripts/validate_skills.py`，对受影响的 Skill 运行 `skill-creator` 的 `quick_validate.py`，再按根规则验证。
