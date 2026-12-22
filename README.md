# Codex Design

[AI 视觉设计工作台](docs/VISUAL_WORKBENCH.md) 是品牌、海报、图像、排印、Adobe 和动态设计的导航。仓库同时维护创意规范、可复用工作流和自动化工具。

## 开始使用

在 VS Code 打开仓库，运行任务 **Codex Design 工具箱**，输入编号。

| 编号 | 操作 |
| --- | --- |
| 1 | 检查仓库、环境与 MCP，报告保存到本地资源库的「日志」目录 |
| 2 | [统一代理 7897](tools/dev_proxy_sync/README.md) |
| 3 | 一键部署与同步，自动区分首次部署和日常更新 |
| 4 | 提交并推送，执行前核对改动 |
| 5 | 部署与维护，包括 Git 状态和单独验证仓库 |
| 6 | 打开 Skill 中文速查表，首次打开时自动生成 |

新电脑安装 Git、Git LFS、Python 3.9+（含 pip）和 Node.js 22+（含 npm）后先选 **3 一键部署与同步**，完成后重开 Codex。部署会验证仓库、配置 Git、生成插件、补装受管能力、应用中文界面并创建桌面入口。GitHub 访问必须先通过代理检查。

### Skill 中文速查表

工具箱 **6** 和桌面 **Even Codex Design → 01_开发工具 → Skill 中文速查表** 打开同一个本机页面。**3 一键部署与同步** 在技能和插件中文化成功后刷新清单。已打开的页面按 F5 查看更新。只读检查不写入。可直接查看[日常技能示例](docs/SKILL_QUICK_REFERENCE_ZH.md)。

- 页面从用户技能、系统技能和插件缓存生成，保存在 `docs/SKILL_QUICK_REFERENCE_ZH.html`，不纳入 Git。更新失败时保留旧页。请在模板和配置中维护页面内容。
- 收藏与自定义重要程度保存在当前浏览器的本地存储中。请使用同一浏览器配置和仓库路径打开。插件升级沿用原有偏好。清除浏览器数据、切换浏览器或移动仓库可能导致无法读取原偏好。偏好不经 Git 同步。
- 单独刷新可运行 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools/lib/skill_reference.ps1 -Update`，无需访问网络。

## 跨电脑使用

桌面 **Even Codex Design** 包含开发工具、Adobe 脚本和项目管理入口。移动仓库后用 **5 → 3** 刷新快捷方式。[图标规范](assets/icons/README.md) 随源文件维护，本机环境以工具箱 **1** 的检查结果为准。

新增能力登记在 [能力清单](tools/config/codex_capabilities.json)，中文名称维护在 [中文映射](tools/config/codex_skills_zh-CN.json)。需要发布时用 **4** [选择发布范围](#选择发布范围)，执行前核对文件清单。委托 Codex 时，提交和推送均需明确授权。换电脑时双击桌面「Even Codex Design → 01_开发工具 → 一键部署与同步」，或选择工具箱 **3**。

一键部署先同步 71 个全局技能到当前用户的 `.codex/skills`，再处理插件。全部 71 项仅手动触发，输入 `$技能ID` 调用，例如 `$systematic-debugging`。单独核验可运行 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools/sync_codex_capabilities.ps1 -SkillsOnly -CheckOnly -NoPause`。

- 新电脑使用 8 个仓库技能、55 个固定版本的公开技能和 8 个兼容入口。同步范围为技能 ID、中文界面和调用策略。已安装的第三方正文、其他技能和本机工具环境保留。公开版本或兼容入口可能与个人改写版不同。
- 旧目录中内容一致的受管副本移到用户目录下的 `.codex/backups/skill-sync`，冲突会中止并保留原件。下载失败可重试，已装好的技能不会重复下载。
- 同步会补装当前用户缺少的 `browser-use`、`dws` 和 `firecrawl`，版本见能力清单。保留已有可用版本，命令异常时报告错误。只读检查仅核验版本。
- Browser Use 由 uv 隔离安装，缺少 uv 时临时通过 pip 获取。另两个命令使用 npm 全局目录，保留新生成的 PowerShell 启动文件为包内备份，优先使用 `.cmd`。安装不自动登录、不写入密钥、不额外分发技能。
- 使用手册、OpenMontage 项目、模型和凭据不随 Git 同步。依赖本机程序的技能需另备运行环境。

新电脑先完整克隆仓库，再运行 **3**。入口检查当前分支、工作区和代理，只快进到已核对的远程提交。缺少仓库保护、插件生成记录或本机入口时自动执行首次部署，日常更新则同步 Skills、插件和中文名称。未提交修改、领先、分叉或无共同历史都会停止，不自动提交、合并分叉或重置。

自研技能更新前备份到本机「备份/技能同步/」，发现未知版本或手动修改时保留并提示。已有第三方版本不会强制覆盖，账户授权和可选运行环境需在各机配置。

首次部署、**5 → 1 重新部署本机** 或 **5 → 5** 为当前克隆安装提交和推送检查，拦截受保护路径、缓存、备份、链接和超过 10 MiB 的普通文件。禁止将本机资源复制、改名或打包后发布。新增文件会比对本机资源的大小与内容指纹，可识别逐字节相同的副本。编辑、转换或打包后仍需人工核对。历史重建前的克隆请重新克隆，勿合并旧历史。

一键同步会核对当前克隆实际使用的 Git 钩子目录及两个钩子的完整内容。缺少受管钩子时进入部署流程。发现自定义钩子、内容异常或路径重定向时停止并保留原件。可在仓库根目录只读运行 `python -I -B tools/lib/repository_guard.py check-hooks`。退出码 0 表示匹配，2 表示待安装，1 表示需要核对配置或文件。

## 本地资源

本机用户环境变量 `CODEX_DESIGN_LOCAL` 指向仓库外的资源库。新电脑先复制所需目录，设置此变量并重启终端。Git 同步和仓库备份不包含这些资源，请单独备份。

| 本地目录 | 用途 |
| --- | --- |
| `日志/` | 环境检查与工作区恢复报告每类保留最新 30 份，快捷方式日志保留一份。 |
| `字体/NUL-复合字体-16组/` | 字体成品、授权和使用说明。生成工具仍在仓库。 |
| `模型/video-depth-pose/` | 深度和姿态模型。离线运行前复制整个目录。 |
| `技能/` | 第三方 Skill 原始副本及本地适配。按需恢复，避免覆盖已安装的版本。 |
| `素材/icons/png/`、`实验/` | 图标预览和实验原图。SVG、ICO 与实验记录留在仓库。 |
| `归档/`、`备份/` | 旧脚本、历史文档、迁移清单和修改前备份。按清单中的原路径恢复到副本后再验证。 |
| `缓存/`、`临时文件/` | 可重新生成的缓存与临时产物。 |

## 选择发布范围

工具箱 **4** 和新生成的桌面发布快捷方式使用 [V2.2.0](tools/git_publish_v2.2.0.ps1)。已有快捷方式可能仍指向旧版，可用 **5 → 3** 刷新。旧版会暂存全部修改。

| 输入 | 提交内容 |
| --- | --- |
| 1 | 仅已暂存的内容。保留同一文件尚未暂存的修改。 |
| 2 | 按编号选取工作区完整文件，多个编号用空格分隔。范围外有已暂存文件时停止。重命名按删除和新增分别列出。 |
| 3 | 全部改动，包括未忽略的新文件。 |

先在临时索引预览清单，再确认提交和推送。删除需额外确认。当前分支已有的领先提交也会列出并随同推送。确认后复查分支、暂存区和所选内容，发现变化时停止。若正式暂存后检查失败，保留现场供核对，不自动重置。仅需提交时不要使用此入口。

## 运行与验证

- 自动快速检查用 `-Fast`，检查变更文件的格式、语法和敏感内容，跳过全仓参数、资源和 Skill 同步检查。Hook 提示仅供参考。
- 任务完成用 `-ChangedOnly`，按变更追加文档引用、工具参数、Skill 关联检查。删除或改名会复查其他文档的链接。
- 发布前在临时目录对选定的 Git 快照运行全仓验证，另行检查实际暂存和待推送提交。全仓工作区检查用工具箱 **5 → 8 仅验证仓库**。

检查本次改动时，在仓库根目录运行以下命令。去掉 `-ChangedOnly` 可执行全仓检查。`-ExecutionPolicy Bypass` 仅对本次 PowerShell 进程生效。

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools/validate_repository.ps1 -ChangedOnly -NoPause
```

`.codex/` 保存项目配置和 Hooks。工具箱、桌面和工作区恢复共用环境检查与发布脚本。环境检查列出 Codex MCP，检查启动程序或本机端口，不发起 MCP 业务调用。仓库验证检查脚本语法、工具函数参数、配置、文档链接、插件副本、本机技能与外置资源。自动验证提示不能替代人工验收。

### 离线回归测试

在仓库根目录运行以下命令。使用 Windows PowerShell 5.1、Git、Python、Robocopy 和 Windows 快捷方式组件。

```powershell
python -X utf8 -I -B -m unittest discover -s tools/tests -v
```

| 测试 | 核对范围 |
| --- | --- |
| [发布](tools/tests/test_publish_scope.py) | 暂存范围、并发变化、取消、验证提示与本地推送 |
| [跨电脑部署](tools/tests/test_workstation.py) | 两套用户目录、首次部署与重复同步、版本冲突、备份、快进与分叉、钩子缺失或损坏 |
| [本机资源保护](tools/tests/test_resource_guard.py) | 改名副本、LFS 指针、历史提交、受保护路径、大小限制、链接、备份排除及清单校验 |

测试在 `work/` 下创建临时仓库，用合成素材替代本机资产。Git 仅使用本地文件传输。第三方 Skill、远程代理结果和外部安装步骤使用测试替身。实际迁机时仍需在目标机核对代理、登录、外部命令、插件加载、桌面入口与本机资源。仓库备份不包含外置资源，请单独备份。

## 规范与生产

- [仓库规则](AGENTS.md) · [版本管理](AGENTS.md#版本管理) · [自动化工具](tools/AGENTS.md) · [Skill 来源与维护](AI_Skills/AGENTS.md)
- [Adobe 脚本](scripts/AGENTS.md) · [软件协作指南](scripts/common/docs/ADOBE_AUTOMATION_GUIDE.md) · [Illustrator](scripts/illustrator/docs/README.md) · [Photoshop](scripts/photoshop/docs/README.md)
- [创意能力晋级](docs/AIGC_CREATIVE_RULES.md) · [视觉 Skill 架构](AI_Skills/Graphic_Design/standards/VISUAL_SKILL_ARCHITECTURE.md)

`AI_Skills/` 维护源文件和共享规则，`plugins/` 仅跟踪插件清单。部署、同步能力或安装本地插件时自动生成分发副本。直接使用本地市场前需先生成一次，单独刷新可运行 **python -I -B tools/lib/managed_skills.py package**。手动修改过的副本需先核对。测试包安装成功后仍需用真实素材验证并完成人工评审，才能用于正式生产。
