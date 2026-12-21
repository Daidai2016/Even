# Codex Design

遵循用户本次要求，较深目录规则优先。按需阅读，修改前核对现状和 Git 差异，说明范围、做法与影响。常规可逆取舍自行处理，已确认事项不重复询问。

## 任务和文件

- 入口见 [视觉工作台](docs/VISUAL_WORKBENCH.md)。平面和动态设计按 [Skill 架构](AI_Skills/Graphic_Design/standards/VISUAL_SKILL_ARCHITECTURE.md) 选用相关规则。沿用已确认的审美、参数、流程和输出，仅交付所请求的阶段。
- 默认用仓库相对路径。素材、提示词、已验证流程分别进 `assets/`、`prompts/`、`workflows/`，工具进 `tools/`，通用文档进 `docs/`，演示进 `presentation/`，专项文件归项目。临时文件进 `work/`，实验进 `experiments/`，均不作正式交付。
- 大型本机资源和旧版本存入仓库外的 `CODEX_DESIGN_LOCAL`，目录见 [README](README.md#本地资源)。迁移先备份并核对内容，保留来源和授权。
- 大文件遵循 `.gitattributes`。本机缓存、快捷方式、备份和临时产物不入 Git。保留用户文件、成果和稳定脚本，生产脚本递增版本，常用操作优先图形入口。未经明确同意不覆盖、重命名、删除原版或重构、拆分、改变流程。
- 删除、批量移动或覆盖前核对目标和授权。新增破坏性操作另行确认。需授权时说明目标和影响，统一问“是否继续？（Y/N）”，仅接受去除首尾空格后的单个 Y 或 y，其他回答或取消均停止。参数输入除外。

## 权限和网络

- `D:\Codex_Design_Local` 及 `CODEX_DESIGN_LOCAL` 指向的资源永久只留本机，不纳入 Git，不复制到仓库发布，不上传 GitHub。即使改名、打包或迁移目录也遵守此限制。

- 可直接只读检查本地 Git。仅按明确要求提交或推送，不重复操作，不擅自硬重置、删提交、强推或覆盖远程分支。
- 所有 GitHub 访问（含脚本、快捷方式、Git 和 gh）先读取并验证当前 Git 或系统代理，仅经该代理访问。缺失或不可用时停止并报告。禁止直连、硬编码、更改、禁用或绕过代理，禁止切换 TLS 后端或忽略证书验证来绕过安全设置。
- 凭据仅用本机安全存储或环境变量。只报告是否配置，禁止输出值、片段、长度、编码或哈希，禁止写入仓库、日志、截图或聊天。
- 外部智能体默认只提建议，写入、终端、安装或自动执行需先确认权限。避免并发改写同一文件，外部代码先审查，上传先核对隐私、版权和客户授权。

## Adobe 脚本

- Illustrator 和 Photoshop 脚本放在 `scripts/<软件>/jsx/`，样例放在对应 `examples/` 或指定目录。用 ES3、小写英文和下划线，版本按 `_vNN.jsx` 递增。不要依赖浏览器或 Node.js。用代表性文件核验图层、命名、格式和参数。
- Illustrator 明确画板、单位、比例和输出尺寸。1:10 仅用于已确认的矢量、文字和版式。保持图文、图层、编组可编辑，未经确认不轮廓化、嵌入或替换链接、扩展外观。导出前核对画板、裁切、比例、色彩、文字和链接。
- Photoshop 涉及尺寸、色彩或输出时明确物理与像素尺寸、分辨率、重采样及方法、模式、位深、配置文件、转换意图、格式、质量和目录。未经确认不改变尺寸、像素数量、色彩环境或输出规则。

## 开发和验收

- 兼容 Windows PowerShell 5.1。PowerShell 文件用 UTF-8 BOM，读取 UTF-8 显式指定 `-Encoding UTF8`。Markdown、SVG、JSX 用 UTF-8，JSON/JSONC 用无 BOM UTF-8 和 LF。
- 配置与 Hooks 在 `.codex/`，市场清单在 `.agents/plugins/`，插件在 `plugins/`。自建 Skill 用稳定英文 ID 和中文界面，按[创意规范](docs/AIGC_CREATIVE_RULES.md)晋级与测试分发。系统和第三方 Skill 仅通过 `tools/localize_codex_skills.ps1` 和 `tools/config/codex_skills_zh-CN.json` 本地化，不改 ID、指令、依赖或调用策略。
- 修改 PowerShell、JSON、插件或 Skill 后运行 `powershell.exe -NoProfile -File tools/validate_repository.ps1 -ChangedOnly -NoPause`。全仓检查去掉 `-ChangedOnly`，仅使用 Skill 无需结构校验。
- 批处理隔离并记录单项失败，可能损坏源文件或批量出错时停止，不交付半成品。按影响验证，可复用同版本同范围的可靠结果。二进制成果打开或渲染复核，正式视觉交付需人工审核。只修复本次引入或阻断任务的问题。
- 运行报告记录结果、异常与耗时。交付前核对文件路径、稳定版本、临时文件和 Git 状态，说明变更、验证、未完成的真机测试及风险。客户和供应商说明只写交付规格与制作参数。
