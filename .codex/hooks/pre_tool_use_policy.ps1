# Codex Design PreToolUse Policy V1.1.0

$ErrorActionPreference = "Stop"

function Deny-ToolCall {
    param([string]$Reason)

    $Response = [ordered]@{
        hookSpecificOutput = [ordered]@{
            hookEventName          = "PreToolUse"
            permissionDecision     = "deny"
            permissionDecisionReason = $Reason
        }
    }

    $Response | ConvertTo-Json -Depth 5 -Compress
    exit 0
}

try {
    $InputText = [Console]::In.ReadToEnd()

    if ([string]::IsNullOrWhiteSpace($InputText)) {
        exit 0
    }

    $HookInput = $InputText | ConvertFrom-Json
    $ToolName = [string]$HookInput.tool_name
    $Command = [string]$HookInput.tool_input.command
    if (!$Command) { $Command = [string]$HookInput.tool_input.cmd }

    if ([string]::IsNullOrWhiteSpace($Command)) {
        $Command = [string]$HookInput.tool_input.patch
    }

    if ([string]::IsNullOrWhiteSpace($Command)) {
        $Command = [string]$HookInput.tool_input.input
    }

    if ($HookInput.tool_input -is [string]) { $Command = $HookInput.tool_input }
    if ($ToolName -match '^(Bash|shell_command|exec_command)$') {
        if (!$Command.Trim()) { Deny-ToolCall -Reason '无法识别命令输入。' }
        # Match Git with global options (including quoted paths) and Windows executables.
        $git = '(?i)\bgit(?:\.exe)?["'']?\s+(?:(?:-[Cc]|--git-dir|--work-tree|--config-env)(?:=|\s+)(?:"[^"]*"|''[^'']*''|\S+)\s+|--[\w-]+\s+)*'
        $ForbiddenPatterns = @(
            ($git + 'reset\b[^;\r\n]*--hard\b'),
            ($git + 'clean\b[^;\r\n]*\s-(?:-[Ff]orce\b|[a-z]*f)'),
            ($git + 'push\b[^;\r\n]*(?:--force|\s-[a-z]*f[a-z]*\b|(?:\s|:)\+\S)'),
            ($git + '(?:commit|push)\b[^;\r\n]*--no-verify\b'),
            '(?i)\b(?:http(?:\.\S+)?\.sslverify[\s="'' ]+(?:false|0)|GIT_SSL_NO_VERIFY[\s="'' ]+(?:true|1))\b',
            '(?i)\bRemove-Item\b[^\r\n]*-Recurse[^\r\n]*(?:[A-Za-z]:\\\s*$|\$env:USERPROFILE|\$HOME|~)',
            '(?i)\b(?:Set-Content|Add-Content|Out-File|Remove-Item|Move-Item|Copy-Item|New-Item|sc|ni|del|rm|mv|cp|tee)\b[^;\r\n]*(?:[\\/\s"''])(?:\.env(?:\.[\w.-]+)?|auth\.json|\.sandbox-secrets|\.codex-global-state\.json)(?=[\s"'';]|$)',
            '(?i)>{1,2}\s*[^;\r\n]*(?:\.env(?:\.[\w.-]+)?|auth\.json|\.sandbox-secrets|\.codex-global-state\.json)(?=[\s"'';]|$)'
        )
        foreach ($Pattern in $ForbiddenPatterns) {
            if ($Command -match $Pattern) {
                Deny-ToolCall -Reason "命令涉及受保护文件、Git 历史、验证或 TLS 安全规则。"
            }
        }
        $gitNetwork = $Command -match ($git + '(?:(?:fetch|pull|push|clone|ls-remote)\b|remote\s+update\b|submodule\s+(?:update|add)\b|lfs\s+(?:fetch|pull|push|clone)\b)')
        $otherClient = $Command -match '(?i)\bgh(?:\.exe)?["'']?\s+|\b(?:curl|wget|iwr|irm|Invoke-WebRequest|Invoke-RestMethod|python3?|pip|npm|npx)(?:\.exe)?\s+[^;\r\n]*\b(?:github\.com|githubusercontent\.com|github\.io)\b'
        $UsesGitHubNetwork = $gitNetwork -or $otherClient
        if ($UsesGitHubNetwork) {
            $ProjectPath = @(
                & git.exe rev-parse --show-toplevel 2>$null
            ) | Select-Object -First 1

            if ([string]::IsNullOrWhiteSpace([string]$ProjectPath)) {
                Deny-ToolCall -Reason "无法解析项目根目录，GitHub 网络操作已阻止。"
            }

            $GuardPath = Join-Path `
                ([string]$ProjectPath).Trim() `
                "tools\lib\github_proxy_guard.ps1"

            if (-not (Test-Path -LiteralPath $GuardPath -PathType Leaf)) {
                Deny-ToolCall -Reason "缺少 GitHub 代理门禁，网络操作已阻止。"
            }

            if ($Command -match '(?i)(?:--(?:no-proxy|noproxy|proxy|insecure)\b|\s-k\b|(?:http(?:\.\S+)?|remote\.\S+)\.proxy\s*=|sslbackend\s*=|(?:NO_PROXY|HTTPS?_PROXY)\s*=)') {
                Deny-ToolCall -Reason '禁止在网络命令中覆盖代理或 TLS 设置。'
            }
            $InheritedProxy = $env:HTTPS_PROXY
            $ExternalTarget = $Command -match '(?i)\bclone\b|\bls-remote\s+(?!(?:--[\w-]+\s+)*origin(?:\s|$))|(?:https?://|git@)|\bgit(?:\.exe)?\s+(?-i:-C)\s'
            . $GuardPath
            $GuardResult = Test-GitHubProxyGuard `
                -ProjectPath ([string]$ProjectPath).Trim()

            if (-not $GuardResult.Success) {
                Deny-ToolCall -Reason $GuardResult.Message
            }
            # Hook environment changes cannot be inherited by the calling process.
            if (($otherClient -or $ExternalTarget -or $GuardResult.Source -ne 'Git配置') -and
                (!$InheritedProxy -or $InheritedProxy -cne $env:HTTPS_PROXY)) {
                Deny-ToolCall -Reason '调用进程未继承已验证的代理，请使用仓库受管入口。'
            }
        }
    }

    if ($ToolName -match '^(ApplyPatch|apply_patch)$') {
        if (!$Command.Trim()) { Deny-ToolCall -Reason '无法识别补丁输入。' }
        $SensitivePathPatterns = @(
            '(?im)^\*\*\* (?:(?:Add|Update|Delete) File|Move to):\s*(?:.*[\\/])?\.env(?:\..*)?\s*$',
            '(?im)^\*\*\* (?:(?:Add|Update|Delete) File|Move to):\s*.*(?:auth\.json|\.sandbox-secrets)\s*$',
            '(?im)^\*\*\* (?:(?:Add|Update|Delete) File|Move to):\s*.*\.codex-global-state\.json\s*$'
        )

        foreach ($Pattern in $SensitivePathPatterns) {
            if ($Command -match $Pattern) {
                Deny-ToolCall -Reason "禁止通过补丁写入本地凭据或 Codex 私有状态文件。"
            }
        }
    }
}
catch {
    Deny-ToolCall -Reason "安全 hook 无法完成检查，已按失败关闭策略阻止工具调用。"
}
