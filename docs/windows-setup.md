# Windows laptop setup

## 1. Install Tailscale

Download from <https://tailscale.com/download/windows>, install, and sign in
with the same account you will use on the Muse machine. Confirm the laptop
shows as connected and note its IP:

```powershell
tailscale ip -4
```

## 2. Install OpenSSH Server

Open PowerShell **as Administrator**, in this repo folder:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\scripts\windows\Install-OpenSsh.ps1
```

This installs the OpenSSH.Server capability, starts `sshd` (automatic on
boot), and creates a firewall rule allowing port 22 **only** from Tailscale
addresses (`100.64.0.0/10`).

## 3. Add Muse's public key

Get the public key from the Muse machine (`cat ~/.ssh/muse_laptop.pub`),
then on the laptop:

```powershell
.\scripts\windows\Add-MusePublicKey.ps1 -PublicKey "ssh-ed25519 AAAA... muse"
```

Administrator accounts use
`C:\ProgramData\ssh\administrators_authorized_keys` with strict ACLs;
standard users use `%USERPROFILE%\.ssh\authorized_keys`. The script picks
the right one.

## 4. Optional: PowerShell as default SSH shell

```powershell
New-ItemProperty -Path "HKLM:\SOFTWARE\OpenSSH" -Name DefaultShell `
  -Value "C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe" `
  -PropertyType String -Force
Restart-Service sshd
```

## 5. Keep the laptop reachable

- Plugged in + sleep disabled while you want Muse to work, or accept that
  SSH pauses when the laptop sleeps.
- Tailscale set to start on boot / run unattended if you want access after
  restarts without signing in first.
