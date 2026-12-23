# Command examples

All examples run from the Muse machine. Set `LAPTOP_HOST` and
`LAPTOP_USER` first (see docs/muse-setup.md).

## Basics

```bash
./scripts/muse/check-laptop.sh
./scripts/muse/ssh-laptop.sh hostname
./scripts/muse/ssh-laptop.sh whoami
```

## PowerShell one-liners

```bash
# Note the escaped \$ so bash does not expand PowerShell variables
./scripts/muse/ssh-laptop.sh "powershell -NoProfile -Command \"Get-Date; \$env:COMPUTERNAME\""

# List a project folder
./scripts/muse/ssh-laptop.sh "powershell -NoProfile -Command \"Get-ChildItem D:\projects\my-app\""
```

## Git on the laptop

```bash
./scripts/muse/ssh-laptop.sh "cd /d D:\projects\my-app && git status --short"
./scripts/muse/ssh-laptop.sh "cd /d D:\projects\my-app && git diff --stat"
```

## Run tests / builds

```bash
./scripts/muse/ssh-laptop.sh "cd /d D:\projects\my-app && npm test"
```

## Processes and ports

```bash
./scripts/muse/ssh-laptop.sh "tasklist /FI \"IMAGENAME eq node.exe\""
./scripts/muse/ssh-laptop.sh "netstat -ano | findstr :3000"
```

## File transfer

```bash
# Muse -> laptop
scp -i ~/.ssh/muse_laptop ./patch.diff "$LAPTOP_USER@$LAPTOP_HOST:C:/Users/$LAPTOP_USER/"

# Laptop -> Muse
scp -i ~/.ssh/muse_laptop "$LAPTOP_USER@$LAPTOP_HOST:D:/projects/my-app/build.log" ./
```

## Editing files

Prefer your agent's normal file tools over the SSH session, or apply a
patch generated on the Muse machine:

```bash
scp -i ~/.ssh/muse_laptop ./fix.patch "$LAPTOP_USER@$LAPTOP_HOST:C:/Users/$LAPTOP_USER/"
./scripts/muse/ssh-laptop.sh "cd /d D:\projects\my-app && git apply C:\Users\%USERNAME%\fix.patch"
```
