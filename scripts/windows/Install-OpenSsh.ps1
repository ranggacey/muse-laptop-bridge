<#
.SYNOPSIS
  Install and start Windows OpenSSH Server, reachable only via Tailscale.

.DESCRIPTION
  Run in PowerShell as Administrator on the laptop.
  - Installs the OpenSSH.Server capability if missing.
  - Sets sshd to start automatically and starts it.
  - Creates a firewall rule allowing TCP 22 only from the Tailscale
    CGNAT range 100.64.0.0/10. It never opens SSH to the public internet.
#>
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'

# Require Administrator
$principal = New-Object Security.Principal.WindowsPrincipal(
    [Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Run this script in PowerShell as Administrator.'
}

# Install OpenSSH Server capability if needed
$capability = Get-WindowsCapability -Online |
    Where-Object Name -like 'OpenSSH.Server*'
if ($capability.State -ne 'Installed') {
    Write-Host 'Installing OpenSSH Server...'
    Add-WindowsCapability -Online -Name $capability.Name | Out-Null
} else {
    Write-Host 'OpenSSH Server already installed.'
}

# Start sshd now and on boot
Set-Service -Name sshd -StartupType Automatic
Start-Service sshd
Write-Host "sshd status: $((Get-Service sshd).Status)"

# Firewall: allow SSH only from Tailscale addresses
$ruleName = 'Muse Laptop Bridge (SSH via Tailscale)'
$existing = Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue
if (-not $existing) {
    New-NetFirewallRule `
        -DisplayName $ruleName `
        -Direction Inbound `
        -Protocol TCP `
        -LocalPort 22 `
        -RemoteAddress '100.64.0.0/10' `
        -Action Allow | Out-Null
    Write-Host "Firewall rule created: $ruleName (100.64.0.0/10 only)"
} else {
    Write-Host "Firewall rule already exists: $ruleName"
}

Write-Host ''
Write-Host 'Done. Next: add the Muse public key with Add-MusePublicKey.ps1'
Write-Host 'Your Tailscale IP (give this to Muse as LAPTOP_HOST):'
try { & tailscale ip -4 } catch { Write-Host '  (run: tailscale ip -4)' }
