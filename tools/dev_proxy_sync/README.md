# 在新电脑上恢复 VS Code 代理任务

Git 拉取只更新仓库里的源码和模板。每台 Windows 电脑需单独部署一次。更新脚本后，本机副本也需要手动更新。

1. 按[部署说明](../docs/CODEX_PROXY.md)检查依赖，创建 `%LOCALAPPDATA%\DevProxySync`，将 [sync_v4.py](sync_v4.py) 复制到该目录。在同一目录创建 UTF-8 编码的 `repositories.txt`，每行填写一个本机仓库绝对路径。仅管理用户级配置时留空。
2. 在 VS Code 命令面板中打开“任务: 打开用户任务”。先备份原配置，再将[模板](tasks.example.json)中 `tasks` 数组里的任务对象加入用户任务。同名任务已存在时只替换该项，保留其他任务。
3. 模板默认使用当前用户目录下的 Anaconda。若 Python 安装在其他位置，将用户任务的 `command` 改为已安装 pywin32 的实际 `python.exe` 路径。
4. 模板默认使用 `--apply`，运行后会修改本机配置。首次验证建议先改为 `--preview`，确认代理可达后运行“[环境] 开发环境统一代理配置”。核对预览结果后再恢复 `--apply`。

若终端提示启动目录 `cwd` 不存在，请在资源管理器中打开 `%LOCALAPPDATA%\DevProxySync`，检查目录和两个文件是否齐全，并确认用户任务中没有旧电脑的绝对路径。请勿将本机仓库清单、环境文件或任务备份提交到 Git。
