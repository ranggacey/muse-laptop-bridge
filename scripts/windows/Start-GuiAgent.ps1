<#
.SYNOPSIS
  Start the Muse Laptop Bridge GUI agent on this laptop.

.DESCRIPTION
  - Creates a long random token on first run and stores it in
    %LOCALAPPDATA%\MuseLaptopBridge\token.txt (current user only).
    Give that token to Muse once, through a private channel.
  - Detects the Tailscale IP and binds the agent to it, so it is reachable
    only inside your tailnet. Falls back to 127.0.0.1 with a warning.
  - Runs in this console window on purpose: you can see it, and Ctrl+C
    stops it. Do NOT install it as a Windows service - services cannot
    see or control the interactive desktop.

  Requires Python 3.10+ on PATH and: pip install -r requirements-agent.txt
#>
[CmdletBinding()]
param(
    [int]$Port = 8765,
    [switch]$DryRun,
    [switch]$EnableClipboard,
    [switch]$Console
)

$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)

# Token: create once, reuse after
$stateDir = Join-Path $env:LOCALAPPDATA 'MuseLaptopBridge'
New-Item -ItemType Directory -Force -Path $stateDir | Out-Null
$tokenFile = Join-Path $stateDir 'token.txt'
if (-not (Test-Path $tokenFile)) {
    $bytes = New-Object byte[] 32
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
    $token = [Convert]::ToBase64String($bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_')
    Set-Content -Path $tokenFile -Value $token -Encoding ascii -NoNewline
    icacls $tokenFile /inheritance:r /grant:r "${env:USERNAME}:(F)" | Out-Null
    Write-Host "New token created: $tokenFile"
    Write-Host 'Give Muse the token from that file once, privately.'
    Write-Host '(It is not printed here, so screenshots cannot leak it.)'
}

# Bind to the Tailscale IP when available
$bind = '127.0.0.1'
try {
    $tsIp = (& tailscale ip -4 | Select-Object -First 1).Trim()
    if ($tsIp -match '^100\.') { $bind = $tsIp }
} catch { }
if ($bind -eq '127.0.0.1') {
    Write-Warning 'Tailscale IP not found; binding localhost only. Muse will not reach it until Tailscale is connected.'
}

$auditLog = Join-Path $stateDir 'audit.jsonl'
$agentScript = if ($Console) { 'agent\muse_laptop_agent.py' } else { 'agent\muse_laptop_gui.py' }
$agentArgs = @(
    (Join-Path $repoRoot $agentScript),
    '--host', $bind,
    '--port', $Port,
    '--token-file', $tokenFile,
    '--audit-log', $auditLog
)
if ($DryRun) { $agentArgs += '--dry-run' }
if ($EnableClipboard) { $agentArgs += '--enable-clipboard' }

Write-Host "Starting Muse Laptop Bridge $(if ($Console) {'console agent'} else {'GUI app'}) on http://${bind}:$Port"
if ($Console) { & python @agentArgs } else { & pythonw @agentArgs }
