# Skill 来源与维护

遵循[仓库规则](../AGENTS.md)。维护前先查[能力清单](../tools/config/codex_capabilities.json)中的类型、ID、来源和作用域。仅使用 Skill 时无需同步、打包或安装。

## 从哪里修改

| 类型 | 维护位置与边界 |
| --- | --- |
| 仓库快照 `snapshot` | 按 `sourcePath` 找到 `AI_Skills/` 下的源目录。修改源文件，保留原作者、来源和授权信息。快照类型只说明同步方式。 |
| 公开来源 `github` | 用 `repository`、`sourcePath` 和 `revisions` 定位固定提交。升级前核对来源、许可、依赖和同仓库受影响的其他 Skill。保留已安装的第三方正文。 |
| 兼容入口 `entry` | 在清单维护 `description` 和 `instruction`，说明能力边界，避免将入口当作完整上游实现。 |
| 系统及第三方中文界面 | 只用[中文映射](../tools/config/codex_skills_zh-CN.json)和[本地化工具](../tools/localize_codex_skills.ps1)。本地化不改 ID、正文、依赖或调用策略，不重写仓库快照。 |

- 按 `id`（缺省用 `name`）和 `nested` 核对实际调用名。自动触发以 `automaticSkills` 为准，其余受管技能按需显式调用。增减条目时同步核对[清单校验](../tools/lib/global_skills.py)、中文映射和 README 的数量与策略。
- 自建 Skill 使用稳定英文 ID 和中文界面，按[创意规范](../docs/AIGC_CREATIVE_RULES.md)评审与晋级。视觉任务遵守[视觉 Skill 架构](Graphic_Design/standards/VISUAL_SKILL_ARCHITECTURE.md)。

## 分发与验证

- 市场清单在 `.agents/plugins/`，插件清单在 `plugins/<插件名>/.codex-plugin/plugin.json`。视觉插件取自 `Graphic_Design/skills/` 和 `Graphic_Design/references/`，工作流插件取自 `promote-creative-workflow/`。分发副本由[打包脚本](../tools/lib/managed_skills.py)生成，不直接编辑。
- 打包按 Git 索引列出的路径读取工作区内容。新增文件先核对跟踪状态，未跟踪文件不会打入包。实验留在 `experiments/`，避免随整个源目录分发。改变分发内容时递增对应插件清单版本，核对入口和引用依赖。
- 修改创意晋级规范时核对工作流 Skill 内的同名参考文档。保持评审标准一致，包内链接只指向随包分发的文件。
- 本机安装目录和插件缓存不作为维护源。发现个人修改、未知版本或冲突时保留原件，报告差异。同步受管快照前核对备份，保留非受管文件。
- 运行[仓库验证](../AGENTS.md#开发和验收)。需要分发时按 [README](../README.md#规范与生产) 生成副本并核对实际内容。分别记录结构检查、安装测试、真实素材验证和人工评审结果。未执行的环节不得标记通过。
