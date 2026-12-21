# Codex Design

[AI 视觉设计工作台](docs/VISUAL_WORKBENCH.md) 是品牌、海报、图像、排印、Adobe 和动态设计的导航。仓库同时维护创意规范、可复用工作流和自动化工具。

## 开始使用

在 VS Code 打开仓库，运行任务 **Codex Design 工具箱**，输入编号。

| 用途 | 选项 |
| --- | --- |
| 日常检查 | 1 环境与 MCP 检查 · 2 仓库验证 · 3 [统一代理 7897](tools/dev_proxy_sync/README.md) |
| Git | 4 状态 · 5 同步 GitHub · 6 提交并推送 |
| 工作站 | 7 首次部署 · 8 恢复工作区 · 9 创建桌面工作台 |
| 单项维护 | 10 仓库 Git 规范 · 11 安装工作流插件 · 12 加固 Codex 全局配置 |

新电脑安装 Git、Git LFS 和 Python 3.9+ 后先选 **7**，完成后重开 Codex。部署会验证仓库、配置当前克隆的 Git 换行、补装受管能力、应用中文界面并创建桌面入口。无需重复执行单项维护。全局配置加固单独选择，会先备份。

**1** 检查 Windows、开发工具、Adobe、MCP、Hooks 和插件，报告写入 `logs/`。**5** 仅在工作区干净、代理可用且本地 main 落后时快进同步。**6** 会提交并推送本地修改。GitHub 访问必须先通过代理检查。

## 跨电脑使用

桌面 **Even Codex Design** 包含开发工具、Adobe 脚本和项目管理入口。移动仓库后用 **9** 刷新快捷方式。[图标规范](assets/icons/README.md) 随源文件维护，本机环境以工具箱 **1** 的检查结果为准。

新增能力登记在 [能力清单](tools/config/codex_capabilities.json)，中文名称维护在 [中文映射](tools/config/codex_skills_zh-CN.json)。发布变更后，在另一台已部署的电脑双击 **Codex Skills 与插件同步**。它先同步仓库，再补齐缺失能力并应用中文名称。自研技能更新前备份到本机「备份/技能同步/」，发现未知版本或手动修改时保留并提示。已有第三方版本不会强制覆盖，账户授权和可选运行环境需在各机配置。

**7** 或 **10** 为当前克隆安装提交和推送检查，拦截受保护路径、缓存、备份、链接和超过 10 MiB 的普通文件。禁止将本机资源复制、改名或打包后发布。路径检查无法识别所有改名的副本。历史重建前的克隆请重新克隆，勿合并旧历史。

## 本地资源

本机用户环境变量 `CODEX_DESIGN_LOCAL` 指向仓库外的资源库。新电脑先复制所需目录，设置此变量并重启终端。Git 同步和仓库备份不包含这些资源，请单独备份。

| 本地目录 | 用途 |
| --- | --- |
| `字体/NUL-复合字体-16组/` | 字体成品、授权和使用说明。生成工具仍在仓库。 |
| `模型/video-depth-pose/` | 深度和姿态模型。离线运行前复制整个目录。 |
| `技能/` | 第三方 Skill 原始副本及本地适配。按需恢复，避免覆盖已安装的版本。 |
| `素材/icons/png/`、`实验/` | 图标预览和实验原图。SVG、ICO 与实验记录留在仓库。 |
| `归档/`、`备份/` | 旧脚本、历史文档、迁移清单和修改前备份。按清单中的原路径恢复到副本后再验证。 |
| `缓存/`、`临时文件/` | 可重新生成的缓存与临时产物。 |

## 运行与验证

`.codex/` 保存项目配置和 Hooks。工具箱、桌面和工作区恢复共用环境检查与发布脚本。环境检查列出 Codex MCP，检查启动程序或本机端口，不发起 MCP 业务调用。仓库验证检查脚本语法、工具函数参数、配置、文档链接、插件副本、本机技能与外置资源。自动验证提示不能替代人工验收。

## 规范与生产

- [仓库规则和 Adobe 脚本约束](AGENTS.md) · [软件协作指南](scripts/common/docs/ADOBE_AUTOMATION_GUIDE.md) · [Illustrator](scripts/illustrator/docs/README.md) · [Photoshop](scripts/photoshop/docs/README.md)
- [创意能力晋级](docs/AIGC_CREATIVE_RULES.md) · [视觉 Skill 架构](AI_Skills/Graphic_Design/standards/VISUAL_SKILL_ARCHITECTURE.md)

`AI_Skills/` 维护源文件和共享规则，`plugins/` 保存安装分发副本。同步能力时自动生成缺失或过期的分发副本，单独刷新可运行 **python -I -B tools/lib/managed_skills.py package**。手动修改过的副本需先核对。测试包安装成功后仍需用真实素材验证并完成人工评审，才能用于正式生产。
