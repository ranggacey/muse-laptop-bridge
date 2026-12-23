<#
.SYNOPSIS
  Authorize Muse's SSH public key on this laptop.

.DESCRIPTION
  Appends the given public key to the correct authorized_keys file:
  - Administrator accounts: C:\ProgramData\ssh\administrators_authorized_keys
    (Windows OpenSSH ignores the per-user file for admins, and the file ACL
    must grant access only to Administrators and SYSTEM.)
  - Standard users: %USERPROFILE%\.ssh\authorized_keys

  Idempotent: running it twice does not duplicate the key.
  To revoke access later, delete the key's line from that file.

.EXAMPLE
  .\Add-MusePublicKey.ps1 -PublicKey "ssh-ed25519 AAAA... muse"
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^ssh-(ed25519|rsa|ecdsa) [A-Za-z0-9+/=]+')]
    [string]$PublicKey
)

$ErrorActionPreference = 'Stop'
$PublicKey = $PublicKey.Trim()

$principal = New-Object Security.Principal.WindowsPrincipal(
    [Security.Principal.WindowsIdentity]::GetCurrent())
$isAdmin = $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

if ($isAdmin) {
    $keyFile = Join-Path $env:ProgramData 'ssh\administrators_authorized_keys'
} else {
    $sshDir = Join-Path $env:USERPROFILE '.ssh'
    if (-not (Test-Path $sshDir)) {
        New-Item -ItemType Directory -Path $sshDir | Out-Null
    }
    $keyFile = Join-Path $sshDir 'authorized_keys'
}

if ((Test-Path $keyFile) -and (Select-String -Path $keyFile -SimpleMatch $PublicKey -Quiet)) {
    Write-Host "Key already authorized in $keyFile"
    return
}

Add-Content -Path $keyFile -Value $PublicKey -Encoding ascii
Write-Host "Key added to $keyFile"

if ($isAdmin) {
    # Windows OpenSSH requires strict ACLs on administrators_authorized_keys
    icacls $keyFile /inheritance:r | Out-Null
    icacls $keyFile /grant 'Administrators:F' 'SYSTEM:F' | Out-Null
    Write-Host 'ACL restricted to Administrators + SYSTEM.'
}

Write-Host 'Done. Muse can now connect: ssh <user>@<tailscale-ip>'
