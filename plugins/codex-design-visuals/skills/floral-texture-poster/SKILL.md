---
name: floral-texture-poster
description: 创建、优化或诊断几何纸纹与丝印肌理花卉静态素材；按需提供 PS/AI 完稿方案，不用于写实修图或动态视频。
metadata:
  status: initial-example
  source-experiment: experiments/floral-texture-visual-skills/实验记录.md
---

# 花卉图片转肌理质感素材

适用于几何纸纹、丝印花卉静态转绘及其优化和诊断。普通花卉摄影、写实修图、无关海报和动态任务不触发。当前为初始示例，生成素材需另行验收。

## 转绘

- 以参考图或足以辨认花型、数量、姿态和结构的描述为准。缺少影响主体或交付规格的信息时集中询问。
- 保留原图配色，只有明确要求时才换色。背景和文字未指定时默认白底无字。用户指定的颜色、画幅、背景、材质、文案、Logo、字体和输出优先。复杂参数见 [参数保护](../../references/shared/parameter-lock.md)，互斥要求见 [冲突处理](../../references/shared/conflict-resolution.md)。
- 先辨认外轮廓、花瓣、花蕊、花心或蒴果、花托、花茎和枝叶。让全部可见部位使用一致的几何切面、叠印与纸张颗粒。按传播目标确定第一视觉和留白。
- 需要示例时查 [花卉转绘与配色](references/花卉图片转肌理质感素材.md)。只要提示词就直接给提示。诊断只给现象、证据、原因和最小修复建议。

## 制作与复核

按实际步骤选用 [生图](../../references/routes/production/image-generation.md)、[文字](../../references/shared/typography.md)、[Photoshop](../../references/routes/production/photoshop.md) 或 [Illustrator](../../references/routes/production/illustrator.md)。生成后比对花型、数量、姿态、配色和指定参数，检查局部写实残留、假文字、脏底、噪点及输出规格。连续两轮未改善同一问题时保留结果并说明限制，不标为通过。说明尚未完成的授权、印刷或人工检查。

[回归用例](tests/test-matrix.json)
