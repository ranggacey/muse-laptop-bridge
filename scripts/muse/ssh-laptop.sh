#!/usr/bin/env bash
# Run a command on your laptop from the Muse machine, over Tailscale + SSH.
#
# Required environment:
#   LAPTOP_HOST   Tailscale IP or MagicDNS name of the laptop (100.x.y.z)
#   LAPTOP_USER   Windows username on the laptop
# Optional:
#   LAPTOP_KEY    Path to the private key (default: ~/.ssh/muse_laptop)
#   LAPTOP_PORT   SSH port (default: 22)
#
# Usage:
#   ./ssh-laptop.sh hostname
#   ./ssh-laptop.sh "powershell -NoProfile -Command \"Get-Date\""
set -euo pipefail

: "${LAPTOP_HOST:?Set LAPTOP_HOST to the laptop Tailscale IP (100.x.y.z)}"
: "${LAPTOP_USER:?Set LAPTOP_USER to the Windows username}"
LAPTOP_KEY="${LAPTOP_KEY:-$HOME/.ssh/muse_laptop}"
LAPTOP_PORT="${LAPTOP_PORT:-22}"

exec ssh \
  -i "$LAPTOP_KEY" \
  -p "$LAPTOP_PORT" \
  -o BatchMode=yes \
  -o StrictHostKeyChecking=accept-new \
  -o ConnectTimeout=10 \
  -o ServerAliveInterval=15 \
  -o ServerAliveCountMax=4 \
  "$LAPTOP_USER@$LAPTOP_HOST" "$@"
