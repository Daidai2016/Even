# 开发环境统一代理配置 v4.0

[独立工具源码](../dev_proxy_sync/sync_v4.py) 供版本管理和手动部署。仓库同步和发布流程不会安装或运行它。

## Windows 部署

1. 准备 Git、系统 curl、Python 3.9 或更高版本及 pywin32。确认同一环境中有 python.exe 和 pythonw.exe。
2. 把脚本复制到 `%LOCALAPPDATA%\DevProxySync\sync_v4.py`。在同目录准备 UTF-8 文件 `repositories.txt`，每行填写一个需要检查本地 Git 配置的仓库绝对路径。仅管理用户级配置时使用空文件。不要直接在源码目录运行。
3. 确认 Discord 和 Antigravity 已按默认路径安装并保留原始快捷方式，Codex 用户目录已存在。开启 Windows 手动系统代理并使用规则模式。工具只接受无凭据的本机 HTTP 代理。
4. 桌面快捷方式和 VS Code 用户任务均选用上述 python.exe。桌面参数使用 `-I "<脚本绝对路径>" --apply --pause`，VS Code 的 process 任务使用 `["-I", "<脚本绝对路径>", "--apply"]`。首次检查可将 `--apply` 改为 `--preview`。

## 配置范围

- Discord 使用安装目录的 `.env`，Antigravity 桌面版使用独立工具目录的 `Antigravity.env`。从更新后的桌面或开始菜单快捷方式启动以加载专用变量和代理参数。
- Codex 后端使用 `CODEX_HOME` 下的 `.env`，默认位于用户目录下的 `.codex/.env`。ChatGPT 界面和 Antigravity 扩展沿用系统代理。工具不设置 Windows 全局环境变量或 VS Code 全局代理。
- Git 只配置 GitHub HTTPS 专属代理，范围包括当前用户及清单内的普通仓库。SSH、浏览器登录和账户授权不由工具管理。
- 工具直接覆盖受管环境文件，不生成备份。发现其他配置或自定义快捷方式时会停止。环境文件、仓库清单及快捷方式只保存在本机。

代理来自本机实时检测，模板仅作说明：

```dotenv
HTTP_PROXY=http://127.0.0.1:<当前HTTP端口>
HTTPS_PROXY=http://127.0.0.1:<当前HTTP端口>
NO_PROXY=localhost,127.0.0.1,::1
```

`HTTPS_PROXY` 的值仍以 `http://` 开头，因为这里连接的是本地 HTTP CONNECT 代理。无需添加空的 `ALL_PROXY=`。`NO_PROXY` 用字母 O，不是数字 0；它主要保障本机连接，不是修复所有重连问题的开关。

## 重启验证

保存工作，正常关闭全部 VS Code 窗口及独立 Codex 客户端，再重新打开实际使用的客户端。工具不会强制结束当前会话。

新建对话，测试简单回复和一次稍长的连续输出，观察是否仍出现重连 1/5～5/5。端口监听、网页访问和 TLS 检测通过不等于登录、WebSocket 或长时间流式连接正常；也不能单凭文件写入成功证明当前客户端已加载该文件。不同客户端的环境继承和加载行为可能不同。

若仍重连，记录发生时间并检查 Codex 输出日志中的连接失败、超时、403/429 或认证错误，再区分代理上游、客户端环境加载、登录与服务端问题。不要通过关闭 TLS 验证或不断增加重试次数来掩盖问题。
