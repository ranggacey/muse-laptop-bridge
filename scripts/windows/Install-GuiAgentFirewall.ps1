<#
.SYNOPSIS
  Allow the GUI agent port through Windows Firewall, Tailscale only.

.DESCRIPTION
  Run once in PowerShell as Administrator. Creates an inbound rule for
  TCP 8765 restricted to the Tailscale CGNAT range 100.64.0.0/10.
  Never widen this to Any / public networks.
#>
[CmdletBinding()]
param([int]$Port = 8765)

$ErrorActionPreference = 'Stop'

$principal = New-Object Security.Principal.WindowsPrincipal(
    [Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw 'Run this script in PowerShell as Administrator.'
}

$ruleName = 'Muse Laptop Bridge (GUI agent via Tailscale)'
if (Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue) {
    Write-Host "Firewall rule already exists: $ruleName"
    return
}

New-NetFirewallRule `
    -DisplayName $ruleName `
    -Direction Inbound `
    -Protocol TCP `
    -LocalPort $Port `
    -RemoteAddress '100.64.0.0/10' `
    -Action Allow | Out-Null

Write-Host "Firewall rule created: $ruleName (port $Port, 100.64.0.0/10 only)"
