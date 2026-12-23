#!/usr/bin/env bash
# Health check: is the laptop reachable and answering over SSH?
# Prints hostname + Windows user on success; exits non-zero otherwise.
# Common failure causes: laptop asleep/off, Tailscale disconnected,
# sshd stopped. See docs/troubleshooting.md.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if output="$("$SCRIPT_DIR/ssh-laptop.sh" "hostname && whoami" 2>&1)"; then
  echo "Laptop reachable:"
  echo "$output"
else
  echo "Laptop NOT reachable." >&2
  echo "$output" >&2
  echo "Check: laptop on + awake, Tailscale connected, sshd running." >&2
  exit 1
fi
