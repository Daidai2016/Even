---
name: floral-texture-motion-poster
description: 基于已确认的几何肌理花卉静态母版创建、优化或诊断动态海报，按需规划 AE 制作；不用于无静态母版的自由视频生成。
metadata:
  status: initial-example
  source-experiment: experiments/floral-texture-visual-skills/实验记录.md
  supersedes-validity: none
---

# 肌理质感花卉动态海报

仅处理已确认几何肌理花卉母版的动态方案、制作、优化与诊断。无母版时只列方案和缺口。扁平 PNG 仅可做受限测试，说明遮挡、形变和分层限制。历史测试不能证明本版质量。

## 继承与参数

- 先查 [静态父 Skill](../floral-texture-poster/SKILL.md)，继承已确认的主体、构图、色彩、肌理、文字、背景和品牌约束。核对花瓣前后层、花茎连接、锚点、纹理和遮挡。逐瓣绽放需要独立花瓣或可重建的分层资产，缺层时说明可行范围。旋转一周、推镜或循环仅按本次要求加入。诊断只报告问题。
- 保留指定的时长、帧率、节奏、首尾帧、转场、循环、镜头、音频和输出。缺少时长、帧率、平台格式时询问或标为方案假设。复杂参数见 [参数保护](references/common/shared/parameter-lock.md)，互斥要求见 [冲突处理](references/common/shared/conflict-resolution.md)。
- 默认固定镜头、不循环、无音频，从确认母版开始，在稳定可读状态结束。仅经许可运镜，元素缩放不能替代用户指定的推镜。

## 时序与验收

- 区分静态阅读顺序 H1–H3 和运动注意力 M1–M3，主运动不能持续遮挡、变形或削弱第一阅读目标。按秒或帧标明对象、方向、幅度、缓动、遮挡和停留。按问题查 [花卉运动](references/floral-motion.md)、[运动层级](references/common/routes/motion/motion-hierarchy.md)、[节奏](references/common/routes/motion/timing.md)、[转场](references/common/routes/motion/transition.md) 或 [循环](references/common/routes/motion/loop.md)。
- 仅方案任务交付时序和首尾帧设计即可。进入 [AE 制作](references/common/routes/production/after-effects.md) 时检查图层、锚点、预合成和关键帧。按 [视频验收](references/common/routes/motion/audit.md) 抽查首尾帧、最大形变帧和遮挡交接帧，核对花茎连接、标题停留、运动连续性、边缘闪烁、背景漂移、文字、循环跳点和输出规格。沿用父 Skill 重试边界。

回归复核应覆盖触发边界、硬锁参数、画幅变化和交付规格。未用代表性素材复测前，保持初始示例状态。
