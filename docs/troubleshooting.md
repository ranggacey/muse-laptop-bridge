# Troubleshooting

## Connection timed out / no route

The laptop is asleep, off, or Tailscale is disconnected.

- Wake the laptop and check the Tailscale tray icon shows Connected.
- `tailscale ping <laptop-ip>` from the Muse machine.
- Confirm both machines are in the same tailnet (admin console).

## Connection refused

Laptop reachable, but sshd is not listening.

```powershell
Get-Service sshd
Start-Service sshd
```

Also confirm the firewall rule exists and allows `100.64.0.0/10`:

```powershell
Get-NetFirewallRule -DisplayName 'Muse Laptop Bridge*'
```

## Permission denied (publickey)

- The public key line is missing or in the wrong file. Administrator
  accounts must use `C:\ProgramData\ssh\administrators_authorized_keys`;
  the per-user file is ignored for admins.
- ACLs on `administrators_authorized_keys` must allow only Administrators
  and SYSTEM. Re-run `Add-MusePublicKey.ps1` to fix.
- Wrong username: `LAPTOP_USER` must match the Windows account exactly
  (`whoami` on the laptop shows `HOSTNAME\username`).

## Host key verification failed

The laptop's SSH host key changed (reinstall, sshd reinstall). If expected:

```bash
ssh-keygen -R 100.x.y.z
```

Then reconnect to record the new key.

## Commands run but tools are "not recognized"

SSH sessions get a minimal PATH. Per-user installs (Laragon, XAMPP, fnm,
scoop) often are not on it. Use full paths, e.g.
`D:\laragon\bin\php\php-8.3\php.exe`, or prepend PATH inside the command:

```powershell
$env:Path = "D:\laragon\bin\php\php-8.3;" + $env:Path; php -v
```

## PowerShell variables arrive empty

Bash expanded `$variable` before SSH sent the command. Escape it (`\$`) or
wrap the remote command in single quotes.

## File transfer (scp) fails but ssh works

- Quote Windows paths with forward slashes:
  `user@host:C:/Users/user/file.txt`.
- If the target file already exists and a tool refuses to overwrite
  (e.g. `certutil -decode` in manual base64 transfers), delete the target
  first.
- Fallback: base64-encode on one side, decode on the other.
