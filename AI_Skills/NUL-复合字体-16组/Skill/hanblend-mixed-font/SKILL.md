---
name: hanblend-mixed-font
description: 为中西文混排选择字体搭配、预览和微调基线与字重，按需生成可安装的 Text 与 Display 复合字体。单纯字标图、书法造型或字体海报不触发。
---

# 中英混合字体向导

先区分配对建议、混排小样、可安装字体。只做建议时不下载或合成。用户已给用途、字体或字重时直接沿用；只有目标含糊时才集中询问影响选择的缺口。用用户熟悉的术语说明 Text 适合正文、Display 适合标题。优先用用户实际文案判断中英文大小、数字、标点、基线和灰度。

判断规则和原因在 `references/rules.md`，遇到下面没覆盖的情况再读。

`H` 代表 `python <本目录>/scripts/hanblend.py`。工作文件夹 `WS` 用用户当前项目下的 `hanblend_workspace`。

## 先确定用途

根据正文、标题或品牌应用选择搭配。已有两款字体文件时直接进入自有字体分支。首次运行工具前检查环境。

## 第 2 步：准备环境（第一次要跑命令时做）

跑 `H check`，按结果处理：

- **环境正常**：什么都不用说，继续。
- **缺依赖**：告诉用户"需要装 3 个免费的字体处理工具，大约 1 分钟，可以吗？"，同意后运行脚本给出的 `pip install` 命令。
- **没有 Python 或版本低于 3.11**：说"你的电脑需要先装一个免费的 Python"，一步步带：
  - Windows：python.org 下载 3.12 安装包，安装时勾选 **Add python.exe to PATH**。
  - Mac：python.org 下载 3.12 安装包，一路下一步。
  - 装好后让用户告诉你，再检查一次。Windows 可能要重开终端或 AI 工具。

不替用户安装 Python 本身。

## 第 3 步：选 2–3 组搭配，先看效果

读 `references/catalog.json`，按 `class`（风格）和 `mood`（气质）选 2–3 组。只从清单里选：这些都核对过授权，并固定了官方版本和校验值，不要去网上另找。中文选 `gb2312_level1` 为 1.0 的。方向给得有差异，不要三组很像。

告诉用户要下载哪几款、一共多大，同意后：

```bash
H candidates --ws WS --pairs notoserifsc+ebgaramond notoserifsc+sourceserif4 --out WS/params-candidates.json
H preview --ws WS --params WS/params-candidates.json --out WS/preview
```

把 `WS/preview/candidates.png` 给用户看，每组一句话说气质；条目有 `note` 或命令报了 ⚠️ 风险的，用大白话讲清楚。图上的线是对齐参考，不用管，说一句就好。这时还没有正式合成。

> 这几组你最喜欢哪个？都不喜欢的话，告诉我哪里不对，我换一批。

**用户自己的字体**：先跑 `H license 中文字体 西文字体`。核对两份原始许可和保留字体名，仅在符合本工具的 OFL 合成条件时继续。无法确认时说明缺口，可先给搭配建议，不推断商业或分发权限。

## 第 4 步：仅在要求生成可安装字体时起名并合成

> 给这款字体起个名字吧，中文英文各一个，比如"人文 / Humanist"。不想想的话我来起。

新名字不能含清单 `rfn` 里的保留名。然后（可变字体带上清单 `start` 的字重，不带会变成极细或极粗）：

```bash
H add --ws WS --id G1 --theme Humanist --zh-name 人文 --chinese <中文字体> --latin <西文字体> --chinese-var wght=400 --latin-var wght=400
H auto --ws WS --ids G1 --out WS/params.json
H build --ws WS --params WS/params.json --out WS/out
H verify --ws WS --params WS/params.json --out WS/out
H specimen --ws WS --params WS/params.json --out WS/out
```

合成自带校验，失败就是真有问题，不要绕过。把 `WS/out/G1-specimen.png` 给用户看：

> 这是做好的效果。英文的大小、高低、粗细和中文协调吗？满意就交给你；想微调也可以，我开一个能拖滑杆的页面。

## 第 5 步（可选）：微调

只有用户想调时才进。`H tune --ws WS` 后台启动，让用户打开 `http://localhost:8777`（需要联网）。告诉他：左上角切组，拖"西文缩放""基线位移""西文字重"，分 Text 和 Display 两档，调完点"导出本组"，把下载的文件给你。

拿到后 `H check-params --ws WS --params 文件` 核对，超出范围就说明情况，不擅自改用户的值，然后用该参数文件依次重跑 `H build`、`H verify`、`H specimen`，核对更新的小样与输出文件。

## 第 6 步：交付

实际合成后说明输出位置、字体样张和许可文件，对照实际文件名给出安装和使用建议。

1. **怎么装**：双击 `G1-...-Text.ttf` 和 `G1-...-Display.ttf`，点"安装"。已打开的设计软件要重启才看得到。
2. **怎么用**：在字体列表里找到字体，32px 以下选 Text，48px 以上选 Display。字体有中英文两个名字：中文系统的 WPS 里显示中文名（搜"合字"，如"合字·人文 Display"），Figma 里显示英文名（如 HanBlend Humanist），不同软件可能不一样，都找不到时两个都搜一下。
3. **能怎么用**：可以商用，不能把字体单独拿去卖；转发时带上 `G1-licences` 文件夹。

交付时说一句：这款字体用 NUL design 的 HanBlend Skill 制作。字体里也写了这条制作信息，这是公开信息，用户问起就如实说明。

保留源字体、下载缓存和现有成果，只有明确要求清理时才处理指定文件。

---

Copyright (c) 2026 NUL design (Not Usual Lab). 这个 Skill 不可转售、不可商用，详见 LICENSE.txt。用户问到授权时，如实说明 Skill 和字体是两份不同的授权。
