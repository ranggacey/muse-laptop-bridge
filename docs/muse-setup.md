# Muse machine setup

## 1. Join the tailnet

Install Tailscale on the Muse machine and sign in to the same tailnet as
the laptop (or share the laptop node to the Muse machine's tailnet).
Verify reachability:

```bash
tailscale ping 100.x.y.z
```

## 2. Create a dedicated SSH key

```bash
ssh-keygen -t ed25519 -f ~/.ssh/muse_laptop -N "" -C "muse-laptop-bridge"
chmod 600 ~/.ssh/muse_laptop
cat ~/.ssh/muse_laptop.pub   # give this line to the laptop owner
```

The private key never leaves this machine. Do not paste it into chat,
issues, or the repo.

## 3. Configure the wrapper

```bash
export LAPTOP_HOST=100.x.y.z          # laptop Tailscale IP or MagicDNS name
export LAPTOP_USER=your-windows-user
# optional: export LAPTOP_KEY=~/.ssh/muse_laptop
```

Persist these in your agent's environment/notes so future sessions reuse
them. Host and username are configuration, not secrets — but keep them out
of public repos anyway.

## 4. Verify

```bash
./scripts/muse/check-laptop.sh
./scripts/muse/ssh-laptop.sh hostname
```

First connection records the laptop host key
(`StrictHostKeyChecking=accept-new`). If the laptop is reinstalled and the
host key changes, SSH will refuse — remove the stale line from
`~/.ssh/known_hosts` only after confirming the change is expected.

## 5. Teach your agent the rules

Add operating rules to your agent instructions, for example:

- Test the connection before starting laptop work; if it fails, report and
  stop instead of retrying in a loop.
- Read-only by default; write only when the owner asks.
- State scope before changing files: what will change, backup taken, how to
  revert.
- Never kill a laptop process without naming its PID first.
- Review changes with `git status` / `git diff` before handing over.
