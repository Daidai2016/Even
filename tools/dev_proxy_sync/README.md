# 统一代理 7897

在 VS Code 选择 **Codex Design 工具箱 → 2 统一代理 7897**，或双击 [一键初始化代理7897_v2.cmd](../../一键初始化代理7897_v2.cmd)。输入数字后按回车，0 退出。初始化和切换请用当前 Windows 用户授权。

| 选项 | 作用 |
| --- | --- |
| 1 切换代理 | 选择 v2rayN、Clash Verge、FlClash 或 Clash Party。先检查目标和进程归属，再停止上一款内核并启动所选内核。会短暂断网。 |
| 2 配置开发环境 | 经当前 Windows 手动代理检测服务并预览变更。仅输入 Y 或 y 才写入。 |
| 3 初始化 | 首次部署或刷新桌面入口。备份后统一混合端口、配置 Codex `.env` 并创建桌面快捷方式。不会启动或停止代理，也不改 Windows 系统代理。 |

## 首次使用

先在需要的客户端导入节点并生成本机配置，退出界面和内核，再选 **3**。未安装的软件自动跳过。代理运行中、7897 被占用或配置不符合要求时初始化会停止。保持 TUN 关闭。

| 软件 | 所需配置和切换方式 |
| --- | --- |
| v2rayN | 需要 `guiConfigs/guiNConfig.json`、`binConfigs/config.json` 和对应内核。GUI 设为不改变系统代理，切换时直接启动 sing-box 或 Xray。 |
| Clash Verge | 需要 `verge.yaml` 和 `clash-verge.yaml`。直接启动 verge-mihomo。 |
| FlClash | 需要 `shared_preferences.json`。初始化关闭客户端的系统代理接管，沿用 Windows 绕过列表。切换时启动客户端。 |
| Clash Party | 先启用混合端口。仅修改 `%APPDATA%\mihomo-party` 下 `mihomo.yaml` 和 `work/config.yaml` 的 `mixed-port`，保留 HTTP、SOCKS 端口和订阅规则。直接使用自带内核及 work 目录。 |

便携版或多个安装副本可从仓库根目录运行 [初始化脚本](initialize_proxy_v2.ps1)，按需指定 `-V2rayHome`、`-VergeHome`、`-FlClashHome`、`-PartyHome`。例如：

```powershell
powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -File .\tools\dev_proxy_sync\initialize_proxy_v2.ps1 -PartyHome "D:\Apps\Clash Party"
```

## 日常切换

等当前任务结束再选 **1**，或双击桌面 **统一代理 7897**。CMD、终端和桌面共用选择窗口。终端优先读取本仓库初始化快捷方式中的安装目录，失效时重新查找。终端切换器只读系统代理与 Codex 环境。桌面入口会先核对 Codex 的 HTTP_PROXY 和 HTTPS_PROXY 是否指向本机 7897，以及 NO_PROXY 是否包含本机地址。需要更新时先备份再写入。取消选择或停止内核不会更新环境文件。改动环境后保存工作并重启 Codex。

切换仅确认本机监听及进程归属。停止内核会保留系统代理，依赖它的应用可能断网。如出现权限不足、占用、超时或监听者不符，先核对用户权限、安装路径、运行中的内核和端口，避免连续切换。系统代理或环境文件被其他程序改写时先排查来源。

## 开发环境与恢复

**2** 需要 Windows 手动代理、Git、系统 curl 和 Python 3.9+。仅接受无凭据的本机 HTTP 代理。检测到 Discord 或 Antigravity 时还需要同目录的 pythonw.exe 和 pywin32。[检测入口](run_proxy_sync_v2.ps1) 支持 `-Mode Check` 检查 Python，或 `-PythonPath` 指定解释器。

- [配置脚本](sync_v6.py) 管理 Discord 安装目录的 `.env`、`%LOCALAPPDATA%\DevProxySync\Antigravity.env`、Codex 的 `.env` 和对应应用快捷方式。ChatGPT 界面及 Antigravity 扩展沿用系统代理。应用前自行保留需要的原文件，更新后重启相关客户端和 VS Code。
- Git 仅调整 GitHub HTTPS 专属代理。默认管理用户级设置，可在 `%LOCALAPPDATA%\DevProxySync\repositories.txt` 每行指定一个额外仓库绝对路径。登录、SSH 和授权另行管理。
- 初始化和桌面环境更新的备份分别为 `.before-init7897-*.bak` 和 `.before-fixed7897-*.bak`。初始化失败时尝试回滚；若发生并发改写，退出客户端和 Codex 后用同目录对应备份恢复。仓库移动后重建快捷方式。
