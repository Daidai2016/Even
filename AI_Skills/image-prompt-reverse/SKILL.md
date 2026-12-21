---
name: image-prompt-reverse
description: 根据已有图片或系列参考提炼可复用的绘图提示词，支持海报文字还原、系列共性分析与指定工具适配。仅点评或一般图片问答无需调用。
---

# 参考图反推

查看实际图片。目标是复现可见特征，无法从成图确定原始提示词、模型、镜头参数或作者。无法辨认时说明缺口，不编造细节。

先找决定相似度的关系：主体位置与占比、轮廓与遮挡、观看角度、主光方向、色块分布、材质与留白。按图取舍。系列图先提取共同设定，再列每张的变化项，见 references/series-consistency.md。

按需选读 references/ 下的场景资料：字体与海报 logo-font.md、摄影 photography.md、插画 illustration.md、三维 3d-render.md、风景 landscape.md、角色 ip-character.md、混合题材 general.md。只借用与画面相符的细节。

保留要求还原的全部文案及位置、层级、大小写和标点。无法辨认的文字单独标明位置，避免把占位说明写进画面。用户要求精简时才删减文案。复杂排字见 references/prompt-optimization.md。

默认直接交付一段可复制的自然语言提示词。需要解释时区分观察与推测；需要结构时参考 references/prompt-structure.md。指定工具时按 references/tool-adaptation.md 调整。仅在用户要求试生成或对比时重绘。
