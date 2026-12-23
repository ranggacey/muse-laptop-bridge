# Contributing

Issues and pull requests are welcome.

Ground rules:

- **No secrets, ever.** No private keys, Tailscale auth keys, real
  hostnames, usernames, or personal IPs in code, docs, issues, or PRs.
  Use placeholders like `100.x.y.z` and `your-windows-user`.
- **Security defaults stay conservative.** Changes that widen network
  exposure (firewall scope, auth methods) need a clear justification.
- **Scripts must be idempotent** and safe to re-run.
- Keep docs bilingual where practical: English in `README.md`, Indonesian
  in `README.id.md`.

Before submitting, run:

```bash
bash -n scripts/muse/*.sh
```

PowerShell scripts: test on a real Windows machine and say so in the PR.
