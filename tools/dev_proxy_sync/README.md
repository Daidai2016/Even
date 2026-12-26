# 统一代理 7897

在 VS Code 选择 **Codex Design 工具箱 → 1 统一代理 7897**，或双击 [一键初始化代理7897_v2.cmd](../../一键初始化代理7897_v2.cmd)。输入数字后按回车，0 关闭终端窗口，7 返回上级菜单。菜单按首次使用的点击顺序编号，1 → 5 依次完成配置与验收；初始化和切换请用当前 Windows 用户授权。每项任务执行完毕后可选择关闭终端窗口或返回上一级菜单。

| 选项 | 作用 |
| --- | --- |
| 1 初始化 | 首次部署或刷新桌面入口。备份后统一混合端口、配置 Codex `.env` 并创建桌面快捷方式。不会启动或停止代理，也不改 Windows 系统代理。成功后返回终端，按 2 启动或切换代理；桌面互斥图标可在完成后选 6 → 1 安装。 |
| 2 启动或切换代理 | 选择 v2rayN、Clash Verge、FlClash 或 Clash Party。先检查目标和进程归属，再停止上一款内核并打开所选客户端界面，由客户端启动其内核。会短暂断网。 |
| 3 检查 7897 | 只读列出客户端、TCP 监听和 UDP 占用的进程名与 PID，空闲或进程不匹配时返回非零。此项不测试外网。 |
| 4 配置开发环境 | 经当前 Windows 手动代理检测服务并预览变更。仅输入 Y 或 y 才写入。 |
| 5 验证两仓库访问 | 核对 Git 或 Windows 代理，经代理只读查询 Even 和 codex-mcp 的 main 分支。未克隆 codex-mcp 时不会创建目录。临时网络异常最多尝试 3 次，代理、证书或权限检查失败时停止。 |
| 6 互斥图标管理 | 子选项 1 安装或修复互斥图标，子选项 2 恢复直启图标（保留本机备份），3 返回上级，0 关闭终端窗口。仅处理已安装客户端的桌面入口，现有 7897 配置可直接选此项，无需重新初始化。 |
| 7 返回上级 | 返回工具箱主菜单；单独运行时退出。 |
| 0 关闭终端窗口 | 关闭当前终端窗口。 |

## 首次使用

先在需要的客户端导入节点并生成本机配置，退出界面和内核，再选 **1**。未安装的软件自动跳过。代理运行中、7897 被占用或配置不符合要求时初始化会停止。保持 TUN 关闭。

初始化只写入配置。随后按 **2** 启动或切换代理，用 **3** 检查监听，按需用 **4** 配置开发环境，再用 **5** 验证代理与仓库权限。已有可用代理可直接用 **5**。验证通过后，从工具箱主菜单选 **2** 部署与同步。

| 软件 | 所需配置和切换方式 |
| --- | --- |
| v2rayN | 需要 `guiConfigs/guiNConfig.json`、`binConfigs/config.json` 和对应内核。GUI 设为不改变系统代理，切换时打开 v2rayN 客户端，由客户端启动 sing-box 或 Xray。 |
| Clash Verge | 需要 `verge.yaml` 和 `clash-verge.yaml`。切换时打开 Clash Verge 客户端，由客户端启动 `verge-mihomo`；初始化同步界面端口 `verge_mixed_port`（兼容 `mixed_port`），关闭客户端系统代理接管与代理守护。TUN 需保持关闭。 |
| FlClash | 需要 `shared_preferences.json`。初始化关闭客户端的系统代理接管，沿用 Windows 绕过列表。切换时启动客户端。 |
| Clash Party | 先启用混合端口。关闭系统代理接管。初始化同步 `%APPDATA%\mihomo-party` 下 `config.yaml` 的 `showMixedPort` 以及 `mihomo.yaml` 和 `work/config.yaml` 的 `mixed-port`，保留 HTTP、SOCKS 端口和订阅规则。切换时打开 Clash Party 客户端，由客户端使用自带内核及 work 目录。 |

便携版或多个安装副本可从仓库根目录运行 [初始化脚本](initialize_proxy_v2.ps1)，按需指定 `-V2rayHome`、`-VergeHome`、`-FlClashHome`、`-PartyHome`。例如：

```powershell
powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -File .\tools\dev_proxy_sync\initialize_proxy_v2.ps1 -PartyHome "D:\Apps\Clash Party"
```

## 双击客户端图标互斥启动

选 **6** 后选 **1**，核对目标后输入 Y。初始化完成后也可随时在终端选 **6 → 1** 完成这一步。互斥设置独立执行，取消或失败不会撤销之前的初始化。直接调用初始化脚本不会改动各客户端图标。

- 双击 v2rayN、FlClash、Clash Verge 或 Clash Party 的个人桌面图标，直接启动相应客户端。如已有客户端运行或 TCP/UDP 7897 被占用，提示后退出，不结束进程。切换前请先从托盘退出原客户端。选项 **2** 仍用于主动切换内核。
- 启动期间与初始化及内核切换共用锁。启动后最多轮询约 20 秒，按 PID 去重检查唯一 TCP 监听者、客户端和核心进程名称，并核对 UDP 占用。未通过时只提示。仅运行内核时选 **3** 可查看 PID，不能据此确认 GUI 匹配。直接启动 EXE、开始菜单和开机自启不受图标约束。
- [安装工具](proxy_shortcuts_v1.ps1) 复用初始化发现的路径，支持相同的四个 Home 参数。将[启动脚本](guard_proxy_v1.ps1)、路径和备份保存在本机 %LOCALAPPDATA%\ProxyGuard7897 下。Original 保留初始直启图标，Archive 存放历次变更前的副本。首次没有原图标时生成直启图标。已有的同名公共直启图标备份后移出公共桌面，其他用户会受影响。选 **6** 后选 **2** 只恢复个人桌面。目标冲突或有自定义启动参数时停止。
- 原路径更新通常无需处理。更新重建了快捷方式、更改了安装位置或拉取新版启动脚本后，再选 **6 → 1**。未安装后台监控。旧版独立互斥图标也可用 **6 → 1** 升级。

## 日常切换

等当前任务结束再选 **2**，或双击桌面 **统一代理 7897**。CMD、终端和桌面共用选择窗口。终端优先读取本仓库初始化快捷方式中的安装目录，失效时重新查找。终端切换器只读系统代理与 Codex 环境。桌面入口会先核对 Codex 的 HTTP_PROXY 和 HTTPS_PROXY 是否指向本机 7897，以及 NO_PROXY 是否包含本机地址。需要更新时先备份再写入。取消选择或停止内核不会更新环境文件。改动环境后保存工作并重启 Codex。

切换仅确认本机监听及进程归属。停止内核会保留系统代理，依赖它的应用可能断网。如出现权限不足、占用、超时或监听者不符，先核对用户权限、安装路径、运行中的内核和端口，避免连续切换。系统代理或环境文件被其他程序改写时先排查来源。

## 开发环境与恢复

**4** 需要 Windows 手动代理、Git、系统 curl 和 Python 3.9+。仅接受无凭据的本机 HTTP 代理。检测到 Discord 或 Antigravity 时还需要同目录的 pythonw.exe 和 pywin32。[检测入口](run_proxy_sync_v2.ps1) 支持 `-Mode Check` 检查 Python，或 `-PythonPath` 指定解释器。

- [配置脚本](sync_v6.py) 管理 Discord 安装目录的 `.env`、`%LOCALAPPDATA%\DevProxySync\Antigravity.env`、Codex 的 `.env` 和对应应用快捷方式。ChatGPT 界面及 Antigravity 扩展沿用系统代理。应用前自行保留需要的原文件，更新后重启相关客户端和 VS Code。
- Git 仅调整 GitHub HTTPS 专属代理。默认管理用户级设置，可在 `%LOCALAPPDATA%\DevProxySync\repositories.txt` 每行指定一个额外仓库绝对路径。登录、SSH 和授权另行管理。
- 初始化和桌面环境更新的备份分别为 `.before-init7897-*.bak` 和 `.before-fixed7897-*.bak`。初始化失败时尝试回滚；若发生并发改写，退出客户端和 Codex 后用同目录对应备份恢复。仓库移动后重建快捷方式。
