# Glance Box agent hook for Claude Code and OpenAI Codex (Windows PowerShell 5.1 or
# PowerShell 7).
#
# Reports what the agent is doing (working, waiting for you, done, session ended) to the Glance
# Box push inbox, so the pet page reacts within seconds. Call it with the argument `claude` or
# `codex`. It reads the hook JSON on stdin and takes only hook_event_name, session_id,
# notification_type and tool_name from it; only the agent, the session ID (letters, digits, _
# and -, at most 64) and the state leave the computer. It never prints anything (Codex reads
# the output of a Stop hook as JSON) and always exits 0 at once; the request runs in a hidden
# background process with a 3-second limit.
#
#   UserPromptSubmit                                               -> working
#   PostToolUse                                                    -> tool
#   PermissionRequest                                              -> waiting
#   PreToolUse of AskUserQuestion (claude)                         -> waiting
#   Notification permission_prompt, elicitation_dialog,
#     agent_needs_input (claude)                                   -> waiting
#   Notification idle_prompt (claude)                              -> done
#   Stop, StopFailure, Interrupt                                   -> done
#   SessionEnd                                                     -> end
#   anything else                                                  -> nothing sent
#
# "tool" (the server reads it as working, but not right after waiting) is the heartbeat while
# the agent works: for the same session it is sent at most every 15 seconds (stamp file
# agent-<agent>.stamp beside push.env: session, state, time of the last report). Every other
# state is always sent.
#
# Settings: %APPDATA%\glancebox\push.env with the lines
#   GLANCEBOX_URL=http://192.168.1.10:8080
#   GLANCEBOX_PUSH_KEY=<the push_key of the server>
#
# %USERPROFILE%\.claude\settings.json (forward slashes: Claude Code may run the command
# through Git Bash; one entry per event, "matcher": "AskUserQuestion" for PreToolUse):
#   "hooks": {
#     "UserPromptSubmit": [{"hooks": [{"type": "command", "async": true, "command":
#       "powershell -NoProfile -ExecutionPolicy Bypass -File C:/path/to/glancebox-agent.ps1 claude"}]}],
#     ... the same for PostToolUse, PermissionRequest, Notification, Stop, StopFailure,
#     SessionEnd, and PreToolUse with the matcher ...
#   }
# %USERPROFILE%\.codex\hooks.json: the same "hooks" block with `codex` as the argument for
# UserPromptSubmit, PostToolUse, PermissionRequest, Stop, Interrupt and SessionEnd (no
# PreToolUse, no Notification); approve the hooks once with /hooks in Codex.

$ErrorActionPreference = 'SilentlyContinue'

# The usage hook's `claude -p "/usage"` runs hooks too.
if ($env:GLANCEBOX_USAGE -eq '1') { exit 0 }

$agent = "$($args[0])"
if ($agent -cne 'claude' -and $agent -cne 'codex') { exit 0 }

$url = ''
$key = ''
if (-not $env:APPDATA) { exit 0 }
$dir = Join-Path $env:APPDATA 'glancebox'
$envFile = Join-Path $dir 'push.env'
if (Test-Path -LiteralPath $envFile) {
    foreach ($line in Get-Content -LiteralPath $envFile) {
        $name, $value = $line -split '=', 2
        switch ($name.Trim()) {
            'GLANCEBOX_URL' { $url = "$value".Trim() }
            'GLANCEBOX_PUSH_KEY' { $key = "$value".Trim() }
        }
    }
}
if (-not ($url -and $key)) { exit 0 }

try {
    $raw = [Console]::In.ReadToEnd()
    # Reduce the hook JSON to the members of its top-level object, as the .sh script does, so
    # that the same key names inside strings or in nested objects do not count:
    #  1. raw line breaks and tabs can only be whitespace between tokens: make them spaces;
    #  2. drop escaped backslashes, then escaped quotes: every " left delimits a string;
    #  3. blank out braces and brackets inside strings;
    #  4. keep only a complete object, then replace nested objects and arrays by 0,
    #     innermost first, until none is left.
    $text = $raw.Replace("`0", '') -creplace '[\r\n\t]', ' '
    $text = $text.Replace('\\', '').Replace('\"', '')
    $text = [regex]::Replace($text, '"[^"]*"', [Text.RegularExpressions.MatchEvaluator] {
            param($m) $m.Value -creplace '[{}\[\]]', '_' })
    $whole = [regex]::Match($text, '^[ \f\v]*\{(.*)\}[ \f\v]*$', 'Singleline')
    if (-not $whole.Success) { exit 0 }
    $top = ',' + $whole.Groups[1].Value
    do {
        $before = $top
        $top = $top -creplace '\{[^{}]*\}', '0' -creplace '\[[^\[\]]*\]', '0'
    } while ($top -cne $before)
} catch {
    exit 0
}

# The string value of a top-level member (the last one if a key repeats).
function Get-Field($name) {
    $m = [regex]::Match($top, '^.*,[ \f\v]*"' + $name + '"[ \f\v]*:[ \f\v]*"([^"]*)"',
        'Singleline')
    if ($m.Success) { $m.Groups[1].Value } else { '' }
}

$state = ''
switch -CaseSensitive (Get-Field 'hook_event_name') {
    'UserPromptSubmit' { $state = 'working' }
    'PostToolUse' { $state = 'tool' }
    'PermissionRequest' { $state = 'waiting' }
    { $_ -cin 'Stop', 'StopFailure', 'Interrupt' } { $state = 'done' }
    'SessionEnd' { $state = 'end' }
    'PreToolUse' {
        if ($agent -ceq 'claude' -and (Get-Field 'tool_name') -ceq 'AskUserQuestion') {
            $state = 'waiting'
        }
    }
    'Notification' {
        if ($agent -ceq 'claude') {
            $type = Get-Field 'notification_type'
            if ($type -cin 'permission_prompt', 'elicitation_dialog', 'agent_needs_input') {
                $state = 'waiting'
            } elseif ($type -ceq 'idle_prompt') {
                $state = 'done'
            }
        }
    }
}
if (-not $state) { exit 0 }
$session = (Get-Field 'session_id') -creplace '[^A-Za-z0-9_-]', ''
if ($session.Length -gt 64) { $session = $session.Substring(0, 64) }
if (-not $session) { exit 0 }

try {
    $stamp = Join-Path $dir "agent-$agent.stamp"
    $now = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    if ($state -ceq 'tool' -and (Test-Path -LiteralPath $stamp)) {
        $last = "$(Get-Content -LiteralPath $stamp -TotalCount 1)"
        $lastSession, $lastState, $lastTime = $last -split ' '
        # Only plain epoch seconds count, as in the .sh script.
        if ($lastSession -ceq $session -and $lastState -ceq 'tool' -and
            "$lastTime" -match '^[1-9][0-9]{0,11}$') {
            $age = $now - [long]$lastTime
            if ($age -ge 0 -and $age -lt 15) { exit 0 }
        }
    }
    # Any other state resets the heartbeat, so the first tool after it is sent at once.
    [IO.File]::WriteAllText($stamp, "$session $state $now`n")
} catch {}

# A separate hidden PowerShell process sends the request, so the hook returns at once and the
# hook runner never waits for it. The values go through the environment, so the key does not
# appear on a command line.
$request = @'
try {
    Invoke-RestMethod -Method Post -Uri $env:GLANCEBOX_PUSH_URI `
        -Headers @{ Authorization = "Bearer $env:GLANCEBOX_PUSH_KEY" } `
        -ContentType 'application/json' -TimeoutSec 3 `
        -Body ([Text.Encoding]::UTF8.GetBytes($env:GLANCEBOX_AGENT_BODY)) | Out-Null
} catch {}
'@
try {
    $env:GLANCEBOX_PUSH_URI = $url.TrimEnd('/') + '/api/v1/push/agent'
    $env:GLANCEBOX_PUSH_KEY = $key
    $env:GLANCEBOX_AGENT_BODY = '{"agent":"' + $agent + '","session":"' + $session +
        '","state":"' + $state + '"}'
    $encoded = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($request))
    $shell = (Get-Process -Id $PID).Path
    Start-Process -FilePath $shell -WindowStyle Hidden -WorkingDirectory $dir `
        -ArgumentList '-NoProfile', '-NonInteractive', '-EncodedCommand', $encoded
} catch {}
exit 0
