# Muse Laptop Bridge

[![Docs with EN/ID translate toggle](https://img.shields.io/badge/Docs-EN_%7C_ID_translate-4f8cff?style=for-the-badge)](https://ranggacey.github.io/muse-laptop-bridge/)
[![English](https://img.shields.io/badge/English-README-555?style=for-the-badge)](README.md)
[![Bahasa Indonesia](https://img.shields.io/badge/Bahasa-Indonesia-22c3a6?style=for-the-badge)](README.id.md)

Bikin agen Muse kamu bisa kerja langsung di laptopmu sendiri lewat jaringan
privat [Tailscale](https://tailscale.com/) — akses terminal via OpenSSH
Windows, dan kontrol GUI penuh "computer use" (screenshot, mouse, keyboard)
via agen kecil yang kamu jalankan sendiri. Tanpa port forwarding, tidak ada
yang terbuka ke publik.

> **Panduan penggunaan lengkap (Indonesia/English): [USAGE.md](USAGE.md)**
> English: [README.md](README.md)

## Ini apa

Muse jalan di mesin cloud-nya sendiri. Proyek ini menyambungkan mesin itu
ke laptopmu supaya Muse bisa, dengan izinmu:

- baca dan edit file proyek di laptop,
- jalanin build, test, dan dev server,
- cek proses, port, dan log,
- kirim-terima file.

## Dua mode

1. **Terminal (SSH)** — file, build, test, log. Cepat dan bisa di-script.
2. **Kontrol GUI computer use** — Muse screenshot desktop kamu, lalu
   gerakin mouse, klik, scroll, dan ngetik, dengan loop lihat → aksi →
   lihat lagi, kayak agen browser tapi buat seluruh laptop. Lihat
   [docs/gui-control.md](docs/gui-control.md).

## Ini bukan apa
- **Bukan backdoor.** Kamu yang install semuanya, kamu yang masukin public
  key Muse, dan bisa dicabut kapan saja dengan menghapus satu baris.
- **Bukan publik.** SSH hanya bisa dijangkau dari dalam jaringan Tailscale
  kamu (100.64.0.0/10), tidak pernah dari internet terbuka.

## Arsitektur

```text
┌────────────────────┐   Tailscale (WireGuard)   ┌──────────────────────┐
│  Muse (cloud VM)   │ ────────────────────────► │  Laptop Windows kamu │
│  ssh client + key  │   terenkripsi, IP privat  │  OpenSSH Server :22  │
└────────────────────┘                           └──────────────────────┘
```

1. Dua mesin masuk jaringan Tailscale (tailnet) yang sama.
2. Laptop menjalankan OpenSSH Server Windows, firewall-nya dibatasi hanya
   untuk alamat Tailscale.
3. Muse login pakai pasangan SSH key yang dibuat di mesin Muse. Private
   key tidak pernah keluar dari Muse; yang ditaruh di laptop hanya public key.
4. Muse menjalankan perintah lewat script wrapper kecil
   ([`scripts/muse/ssh-laptop.sh`](scripts/muse/ssh-laptop.sh)).

Detail lengkap: [docs/architecture.md](docs/architecture.md).

## Mulai cepat

### 1. Di laptop (Windows, PowerShell sebagai Administrator)

Install Tailscale, login, lalu:

```powershell
.\scripts\windows\Install-OpenSsh.ps1
```

### 2. Di mesin Muse

Buat key khusus (lewati kalau Muse sudah punya) dan tampilkan public key:

```bash
ssh-keygen -t ed25519 -f ~/.ssh/muse_laptop -N ""
cat ~/.ssh/muse_laptop.pub
```

### 3. Di laptop

Tempel public key itu:

```powershell
.\scripts\windows\Add-MusePublicKey.ps1 -PublicKey "ssh-ed25519 AAAA... muse"
```

### 4. Di mesin Muse

Cari IP Tailscale laptop (`tailscale ip -4` di laptop, atau konsol admin
Tailscale), lalu:

```bash
export LAPTOP_HOST=100.x.y.z
export LAPTOP_USER=username-windows-kamu
./scripts/muse/check-laptop.sh
```

Output yang diharapkan: hostname laptop dan username Windows kamu.

## Pemakaian harian

```bash
# Jalanin satu perintah
./scripts/muse/ssh-laptop.sh hostname

# Perintah PowerShell (escape $ supaya tidak diekspansi bash)
./scripts/muse/ssh-laptop.sh "powershell -NoProfile -Command \"Get-Process node\""

# Copy file ke laptop
scp -i ~/.ssh/muse_laptop ./file.txt "$LAPTOP_USER@$LAPTOP_HOST:C:/Users/$LAPTOP_USER/"
```

Contoh lain: [examples/commands.md](examples/commands.md).

## Aturan aman yang kami sarankan

- Firewall tetap dibatasi ke `100.64.0.0/10` (Tailscale saja).
- Pakai key khusus buat Muse; cabut dengan menghapus barisnya dari
  `authorized_keys` (lihat [SECURITY.md](SECURITY.md)).
- Laptop harus menyala, tidak tidur, dan tersambung Tailscale. Kalau laptop
  tidur, SSH berhenti menjawab — itu normal, bukan bug.
- Perlakukan Muse seperti rekan tim yang punya akses terminal: sepakati
  read-only atau boleh nulis, dan review perubahan pakai `git status` /
  `git diff`.

## Lisensi

[MIT](LICENSE)
