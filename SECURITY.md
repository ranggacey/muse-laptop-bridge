# Security

## Threat model

This bridge gives an AI agent terminal access to your laptop. That is
powerful by design, so the defaults are conservative:

- SSH is reachable **only** from your Tailscale network
  (`100.64.0.0/10`). The Windows firewall rule created by
  `Install-OpenSsh.ps1` enforces this. Never widen it to `Any`.
- Authentication is **public-key only** for the Muse key. The private key
  stays on the Muse machine; only the public key is stored on the laptop.
- No passwords, tokens, or private keys belong in this repository, in
  scripts, or in chat. `.gitignore` blocks common key filenames, but treat
  that as a seatbelt, not a guarantee.

## Revoking access

Remove Muse's public key line from the laptop:

- Standard user: `C:\Users\<you>\.ssh\authorized_keys`
- Administrator account: `C:\ProgramData\ssh\administrators_authorized_keys`

Or stop the service entirely:

```powershell
Stop-Service sshd
Set-Service sshd -StartupType Disabled
```

Access ends immediately. There is no other persistence mechanism in this
project.

## Recommended operating rules

1. Agree explicitly whether Muse may write files or only read.
2. Review agent changes with `git status` and `git diff` before committing.
3. Never let the agent run destructive commands (`Remove-Item -Recurse`,
   `git reset --hard`, disk tools) without naming the exact target first.
4. Keep Tailscale ACLs tight: only your own devices in the tailnet, or use
   Tailscale ACL tags to limit which devices may reach the laptop on port 22.
5. Rotate the Muse key if you suspect it leaked: generate a new pair,
   add the new public key, remove the old line.

## Reporting issues

Open a GitHub issue. Do not include private keys, Tailscale auth keys, or
personal IP addresses/hostnames in reports.

## GUI agent specifics

- The GUI agent needs a bearer token (min. 24 chars) on every request and
  binds only to loopback or the Tailscale IP unless explicitly overridden.
- It runs visibly in your desktop session; Ctrl+C, `POST /pause`, and the
  PyAutoGUI corner failsafe all stop control. It is never installed as a
  service and has no persistence.
- Screenshots show whatever is on screen. Run the agent only while you
  want Muse operating the laptop.
- Audit entries record actions and coordinates, never typed text.
