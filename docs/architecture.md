# Architecture

## Pieces

| Piece | Where | Role |
| --- | --- | --- |
| Muse agent | Cloud VM | Decides what to run; holds the SSH private key |
| Tailscale | Both machines | Private WireGuard network; stable 100.x IPs, NAT traversal, no port forwarding |
| OpenSSH Server | Windows laptop | Accepts SSH on port 22, key-only for Muse |
| Wrapper script | Muse machine | One place for host/user/key/timeout settings |

## Why Tailscale instead of port forwarding

- The laptop keeps a stable private IP (100.x.y.z) on any Wi-Fi.
- Nothing is exposed to the public internet; the Windows firewall rule
  additionally restricts port 22 to `100.64.0.0/10`.
- If the laptop sleeps or Tailscale disconnects, SSH simply times out.
  There is no always-on public endpoint to attack.

## Why SSH instead of remote desktop

The agent works in text: files, commands, logs, diffs. SSH gives exactly
that surface, is scriptable, and every action leaves a command trail.
GUI automation (screen, mouse, clicks) is deliberately out of scope.
For browser tasks, use the Muse browser / Chrome extension instead.

## Trust boundaries

- **Private key**: generated and stored only on the Muse machine
  (`~/.ssh/muse_laptop`, mode 600). Never copied to the laptop or chat.
- **Public key**: stored on the laptop in `authorized_keys`. Deleting that
  one line revokes all access.
- **Network**: Tailscale identity + ACLs decide which devices can even
  reach port 22; the firewall rule is a second layer.
- **Commands**: Muse can run anything the Windows user can run. Agree on
  read-only vs write rules in your agent instructions, and review with git.

## Command execution notes (Windows OpenSSH)

- The default shell for SSH sessions is `cmd.exe` unless you change
  `DefaultShell` in `C:\ProgramData\ssh\sshd_config`. Call PowerShell
  explicitly when you need it:
  `powershell -NoProfile -Command "..."`.
- From bash, escape `$` inside double quotes (`\$`) so bash does not expand
  PowerShell variables before SSH sends them.
- Tools installed per-user (Laragon, XAMPP, version managers) may not be on
  the SSH session PATH. Use full paths or set PATH inside the command.
- Long-running dev servers started over SSH die when the session ends
  unless detached (`Start-Process`, `nohup`-equivalents, or a service).
  Announce PID + port, and stop them when done.
