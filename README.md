# Muse Laptop Bridge

[![Docs with EN/ID translate toggle](https://img.shields.io/badge/Docs-EN_%7C_ID_translate-4f8cff?style=for-the-badge)](https://ranggacey.github.io/muse-laptop-bridge/)
[![English](https://img.shields.io/badge/English-README-555?style=for-the-badge)](README.md)
[![Bahasa Indonesia](https://img.shields.io/badge/Bahasa-Indonesia-22c3a6?style=for-the-badge)](README.id.md)

Let your Muse agent work directly on your own laptop over a private
[Tailscale](https://tailscale.com/) network — terminal access via Windows
OpenSSH, and full GUI "computer use" (screenshot, mouse, keyboard) via a
small agent you start yourself. No port forwarding, nothing public.

> Bahasa Indonesia: [README.id.md](README.id.md) · **Usage guide (EN/ID): [USAGE.md](USAGE.md)**

## What this is

Muse runs on its own cloud machine. This project connects that machine to
your laptop so Muse can, with your permission:

- read and edit project files on the laptop,
- run builds, tests, and dev servers,
- check processes, ports, and logs,
- transfer files back and forth.

## Two modes

1. **Terminal (SSH)** — files, builds, tests, logs. Fast and scriptable.
2. **GUI computer use** — Muse screenshots your desktop, then moves the
   mouse, clicks, scrolls, and types, in a see → act → see loop, like a
   browser agent but for the whole laptop. See
   [docs/gui-control.md](docs/gui-control.md).

## What this is not
- **Not a backdoor.** You install everything yourself, you add Muse's public
  key yourself, and you can revoke it at any time by deleting one line.
- **Not public.** SSH is reachable only inside your Tailscale network
  (100.64.0.0/10), never from the open internet.

## Architecture

```text
┌────────────────────┐   Tailscale (WireGuard)   ┌──────────────────────┐
│  Muse (cloud VM)   │ ────────────────────────► │  Your Windows laptop │
│  ssh client + key  │   encrypted, private IP   │  OpenSSH Server :22  │
└────────────────────┘                           └──────────────────────┘
```

1. Both machines join the same Tailscale network (tailnet).
2. The laptop runs Windows OpenSSH Server, firewalled to Tailscale addresses.
3. Muse authenticates with an SSH key pair generated on the Muse machine.
   The private key never leaves Muse; only the public key goes on the laptop.
4. Muse runs commands through a small wrapper script
   ([`scripts/muse/ssh-laptop.sh`](scripts/muse/ssh-laptop.sh)).

Full details: [docs/architecture.md](docs/architecture.md).

## Quick start

### 1. On the laptop (Windows, PowerShell as Administrator)

Install Tailscale, sign in, then:

```powershell
.\scripts\windows\Install-OpenSsh.ps1
```

### 2. On the Muse machine

Generate a dedicated key (skip if Muse already has one) and print the
public key:

```bash
ssh-keygen -t ed25519 -f ~/.ssh/muse_laptop -N ""
cat ~/.ssh/muse_laptop.pub
```

### 3. On the laptop

Paste that public key:

```powershell
.\scripts\windows\Add-MusePublicKey.ps1 -PublicKey "ssh-ed25519 AAAA... muse"
```

### 4. On the Muse machine

Find the laptop's Tailscale IP (`tailscale ip -4` on the laptop, or the
Tailscale admin console), then:

```bash
export LAPTOP_HOST=100.x.y.z
export LAPTOP_USER=your-windows-username
./scripts/muse/check-laptop.sh
```

Expected output: your laptop hostname and Windows username.

## Day-to-day use

```bash
# Run one command
./scripts/muse/ssh-laptop.sh hostname

# PowerShell command (escape $ so bash does not expand it)
./scripts/muse/ssh-laptop.sh "powershell -NoProfile -Command \"Get-Process node\""

# Copy a file to the laptop
scp -i ~/.ssh/muse_laptop ./file.txt "$LAPTOP_USER@$LAPTOP_HOST:C:/Users/$LAPTOP_USER/"
```

More examples: [examples/commands.md](examples/commands.md).

## Safety rules we recommend

- Keep the firewall rule scoped to `100.64.0.0/10` (Tailscale only).
- Use a dedicated key for Muse; revoke by removing its line from
  `authorized_keys` (see [SECURITY.md](SECURITY.md)).
- The laptop must be on, awake, and connected to Tailscale. If it sleeps,
  SSH simply stops answering — that is expected, not a bug.
- Treat Muse like a teammate with terminal access: agree on read-only vs
  write access, and review changes with `git status` / `git diff`.

## Repository layout

```text
docs/                  architecture, setup guides, troubleshooting
examples/              copy-paste command examples
scripts/windows/       laptop-side PowerShell installers
scripts/muse/          Muse-side bash wrapper + health check
```

## License

[MIT](LICENSE)
