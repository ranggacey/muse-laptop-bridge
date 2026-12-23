# Muse Laptop Bridge — Usage Guide / Panduan Penggunaan

Let your Muse work directly on your own Windows laptop over a private
[Tailscale](https://tailscale.com/) network: terminal access through Windows
OpenSSH, and full GUI computer use — screenshot, mouse, and keyboard — through
a small token-authenticated agent.

> **Prefer a translate button?** Open the [docs site](https://ranggacey.github.io/muse-laptop-bridge/) and tap **ID / EN**.
> Di file ini: [English](#english) · [Bahasa Indonesia](#bahasa-indonesia)

---

## English

### What you get

| Mode | What Muse can do | Transport |
| --- | --- | --- |
| **GUI computer use** | See the screen, move/click/drag the mouse, scroll, type, press hotkeys | HTTPS-less HTTP on your Tailscale IP, bearer token |
| **Terminal** | Run commands, edit files, manage services | SSH (key-only) over Tailscale |

The interaction loop is the same one Muse uses on the web:
**screenshot → decide → act → screenshot again to verify.**

### Requirements

- A Windows 10/11 laptop (the machine Muse will control)
- [Tailscale](https://tailscale.com/download) installed and signed in on
  **both** the laptop and the machine Muse runs on (same tailnet)
- Python 3.10+ on the laptop (GUI mode)
- Administrator access on the laptop (one-time firewall / OpenSSH setup)

Nothing is exposed to the public internet. Both ports only accept
connections from the Tailscale address range (`100.64.0.0/10`).

### Quick start — GUI mode (recommended)

**1. Clone and install dependencies on the laptop**

```powershell
git clone https://github.com/ranggacey/muse-laptop-bridge.git
cd muse-laptop-bridge
pip install --user -r requirements-agent.txt
```

**2. Open the firewall for Tailscale only** (PowerShell as Administrator)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\Install-GuiAgentFirewall.ps1
```

**3. Start the agent**

```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\Start-GuiAgent.ps1
```

On first run a random token is created at
`%LOCALAPPDATA%\MuseLaptopBridge\token.txt`. Give that token to Muse once,
privately. The agent window stays open and shows every action; `Ctrl+C`
stops it. The agent must run in your interactive desktop session — that is
what lets it see and control the screen.

**4. Point Muse at the agent**

```bash
export MUSE_LAPTOP_URL=http://100.x.y.z:8765   # your laptop's Tailscale IP
export MUSE_LAPTOP_TOKEN=<token from step 3>

python3 client/muse_laptop_client.py status
python3 client/muse_laptop_client.py screenshot screen.png
python3 client/muse_laptop_client.py click 500 500
python3 client/muse_laptop_client.py type "Hello from Muse"
python3 client/muse_laptop_client.py hotkey ctrl s
```

Coordinates are normalized to **0–1000** on both axes, so they match what
Muse sees in the screenshot regardless of the real resolution. Add
`--pixel` to any mouse command to use raw pixels instead.

> If Muse runs in a sandbox that cannot open direct TCP connections to your
> tailnet, forward the port through SSH instead and use
> `http://127.0.0.1:18765` as the URL:
>
> ```bash
> ssh -L 18765:100.x.y.z:8765 user@100.x.y.z -N
> ```

### Client commands

| Command | Description |
| --- | --- |
| `status` | Health, screen size, paused state |
| `screenshot <file.png> [--max-width N]` | Save a screenshot |
| `move <x> <y>` | Move the mouse |
| `click <x> <y> [--button right\|middle] [--double]` | Click |
| `drag <x1> <y1> <x2> <y2>` | Drag between two points |
| `scroll <amount> [--x X --y Y]` | Scroll (negative = down) |
| `type "<text>"` | Type text (Unicode safe, via paste) |
| `press <key>` | Press one key, e.g. `enter`, `esc`, `f5` |
| `hotkey <key> <key>...` | Key combination, e.g. `hotkey winleft r` |
| `wait <seconds>` | Pause between actions |
| `pause` / `resume` | Freeze / unfreeze all input actions |
| `position` | Current mouse position (pixels + normalized) |
| `windows` | Open windows with titles, bounds, active flag |
| `open <app>` | Launch an app by plain name, e.g. `open notepad` |
| `batch <actions.json>` | Run up to 50 actions in one request |
| `clipboard [text]` | Read/set clipboard (agent needs `--enable-clipboard`) |
| `screenshot f.png --region l,t,w,h` | Crop a region (pixels) for a closer look |
| `desktop` | Show/hide the desktop (Win+D) |
| `start-menu` | Open the Start menu |
| `task-view` | Task View: all windows and virtual desktops |
| `desktop-folder` | Open the Desktop folder in Explorer |
| `new-desktop` / `close-desktop` / `next-desktop` / `prev-desktop` | Virtual desktops |
| `focus [title]` | Bring a window to front (partial title ok) |
| `close-app [title]` | Close a window/app (omit title = active) |
| `minimize` / `maximize` / `restore [title]` | Window state |

### Terminal mode (SSH)

**On the laptop** (PowerShell as Administrator):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\Install-OpenSsh.ps1
powershell -ExecutionPolicy Bypass -File scripts\windows\Add-MusePublicKey.ps1 -PublicKey "ssh-ed25519 AAAA... muse"
```

**On Muse's machine:**

```bash
export LAPTOP_HOST=100.x.y.z
export LAPTOP_USER=your-windows-user
scripts/muse/check-laptop.sh
scripts/muse/ssh-laptop.sh hostname
```

### Safety model

- **Private network only.** Firewall rules accept the Tailscale range
  (`100.64.0.0/10`) and nothing else. The agent refuses public binds unless
  you explicitly pass `--allow-public-bind` (don't).
- **Token auth.** Every request needs the bearer token; it is compared in
  constant time and never printed to the console, so screenshots can't leak it.
- **Visible by design.** The agent runs in a console window on the desktop
  and logs each action (coordinates and key names, never typed text).
- **Failsafe.** Slam the mouse into a screen corner to abort an action.
  `pause` freezes input instantly; `Ctrl+C` stops the agent.
- **Limits.** Primary monitor only. No audio, webcam, or file transfer in
  GUI mode. UAC prompts and the lock screen cannot be controlled.

### Troubleshooting

| Symptom | Fix |
| --- | --- |
| `Connection refused` | Agent not running, or wrong Tailscale IP. Check the agent window and `tailscale ip -4`. |
| `401 unauthorized` | Token mismatch. Re-copy it from `%LOCALAPPDATA%\MuseLaptopBridge\token.txt`. |
| Screenshot is black | Laptop is locked or asleep. Unlock it; the agent needs an interactive session. |
| Clicks land in the wrong place | You mixed coordinate spaces. Default is 0–1000; `--pixel` is raw pixels. |
| Proxy errors from Muse's sandbox | The client bypasses `HTTP(S)_PROXY` by default; use the SSH tunnel above if direct TCP is blocked. |

---

## Bahasa Indonesia

### Yang kamu dapat

| Mode | Kemampuan Muse | Jalur |
| --- | --- | --- |
| **GUI computer use** | Melihat layar, menggerakkan/klik/drag mouse, scroll, mengetik, menekan hotkey | HTTP di IP Tailscale laptop, autentikasi token |
| **Terminal** | Menjalankan perintah, mengedit file, mengelola service | SSH (hanya key) lewat Tailscale |

Pola interaksinya sama seperti Muse memainkan web:
**screenshot → putuskan → bertindak → screenshot lagi untuk verifikasi.**

### Syarat

- Laptop Windows 10/11 (mesin yang akan dikontrol Muse)
- [Tailscale](https://tailscale.com/download) terpasang dan login di
  **kedua** sisi: laptop dan mesin tempat Muse berjalan (tailnet yang sama)
- Python 3.10+ di laptop (untuk mode GUI)
- Akses Administrator di laptop (sekali saja, untuk firewall / OpenSSH)

Tidak ada yang dibuka ke internet publik. Kedua port hanya menerima koneksi
dari rentang alamat Tailscale (`100.64.0.0/10`).

### Mulai cepat — mode GUI (disarankan)

**1. Clone dan install dependency di laptop**

```powershell
git clone https://github.com/ranggacey/muse-laptop-bridge.git
cd muse-laptop-bridge
pip install --user -r requirements-agent.txt
```

**2. Buka firewall khusus Tailscale** (PowerShell sebagai Administrator)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\Install-GuiAgentFirewall.ps1
```

**3. Jalankan agennya**

```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\Start-GuiAgent.ps1
```

Saat pertama jalan, token acak dibuat di
`%LOCALAPPDATA%\MuseLaptopBridge\token.txt`. Berikan token itu ke Muse
sekali saja, lewat jalur privat. Jendela agen tetap terbuka dan menampilkan
setiap aksi; `Ctrl+C` untuk berhenti. Agen harus berjalan di sesi desktop
interaktifmu — itu yang membuatnya bisa melihat dan mengontrol layar.

**4. Arahkan Muse ke agen**

```bash
export MUSE_LAPTOP_URL=http://100.x.y.z:8765   # IP Tailscale laptopmu
export MUSE_LAPTOP_TOKEN=<token dari langkah 3>

python3 client/muse_laptop_client.py status
python3 client/muse_laptop_client.py screenshot screen.png
python3 client/muse_laptop_client.py click 500 500
python3 client/muse_laptop_client.py type "Halo dari Muse"
python3 client/muse_laptop_client.py hotkey ctrl s
```

Koordinat dinormalisasi ke **0–1000** di kedua sumbu, jadi selalu cocok
dengan yang Muse lihat di screenshot, berapa pun resolusi aslinya. Tambahkan
`--pixel` pada perintah mouse untuk memakai piksel mentah.

> Jika Muse berjalan di sandbox yang tidak bisa membuka koneksi TCP langsung
> ke tailnet-mu, teruskan port-nya lewat SSH dan pakai
> `http://127.0.0.1:18765` sebagai URL:
>
> ```bash
> ssh -L 18765:100.x.y.z:8765 user@100.x.y.z -N
> ```

### Perintah client

| Perintah | Keterangan |
| --- | --- |
| `status` | Kesehatan agen, ukuran layar, status pause |
| `screenshot <file.png> [--max-width N]` | Simpan screenshot |
| `move <x> <y>` | Gerakkan mouse |
| `click <x> <y> [--button right\|middle] [--double]` | Klik |
| `drag <x1> <y1> <x2> <y2>` | Seret dari titik satu ke titik lain |
| `scroll <jumlah> [--x X --y Y]` | Scroll (negatif = ke bawah) |
| `type "<teks>"` | Ketik teks (aman Unicode, lewat paste) |
| `press <tombol>` | Tekan satu tombol, mis. `enter`, `esc`, `f5` |
| `hotkey <tombol> <tombol>...` | Kombinasi tombol, mis. `hotkey winleft r` |
| `wait <detik>` | Jeda antar aksi |
| `pause` / `resume` | Bekukan / cairkan semua aksi input |
| `position` | Posisi mouse sekarang (piksel + ternormalisasi) |
| `windows` | Jendela terbuka: judul, batas, mana yang aktif |
| `open <app>` | Buka aplikasi dari namanya, mis. `open notepad` |
| `batch <actions.json>` | Jalankan sampai 50 aksi dalam satu request |
| `clipboard [teks]` | Baca/isi clipboard (agen perlu `--enable-clipboard`) |
| `screenshot f.png --region l,t,w,h` | Potong area (piksel) buat lihat lebih dekat |
| `desktop` | Tampilkan/sembunyikan desktop (Win+D) |
| `start-menu` | Buka menu Start |
| `task-view` | Task View: semua jendela dan desktop virtual |
| `desktop-folder` | Buka folder Desktop di Explorer |
| `new-desktop` / `close-desktop` / `next-desktop` / `prev-desktop` | Desktop virtual |
| `focus [judul]` | Bawa jendela ke depan (judul sebagian boleh) |
| `close-app [judul]` | Tutup jendela/aplikasi (tanpa judul = yang aktif) |
| `minimize` / `maximize` / `restore [judul]` | Keadaan jendela |

### Mode terminal (SSH)

**Di laptop** (PowerShell sebagai Administrator):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\Install-OpenSsh.ps1
powershell -ExecutionPolicy Bypass -File scripts\windows\Add-MusePublicKey.ps1 -PublicKey "ssh-ed25519 AAAA... muse"
```

**Di mesin Muse:**

```bash
export LAPTOP_HOST=100.x.y.z
export LAPTOP_USER=user-windows-kamu
scripts/muse/check-laptop.sh
scripts/muse/ssh-laptop.sh hostname
```

### Model keamanan

- **Hanya jaringan privat.** Aturan firewall hanya menerima rentang
  Tailscale (`100.64.0.0/10`). Agen menolak bind publik kecuali kamu sengaja
  memberi `--allow-public-bind` (jangan).
- **Autentikasi token.** Setiap request wajib membawa token; perbandingannya
  constant-time dan token tidak pernah dicetak ke console, jadi screenshot
  tidak bisa membocorkannya.
- **Terlihat secara desain.** Agen berjalan di jendela console di desktop dan
  mencatat setiap aksi (koordinat dan nama tombol, tidak pernah teks ketikan).
- **Failsafe.** Banting mouse ke pojok layar untuk membatalkan aksi.
  `pause` membekukan input seketika; `Ctrl+C` menghentikan agen.
- **Batasan.** Hanya monitor utama. Mode GUI tanpa audio, webcam, atau
  transfer file. Prompt UAC dan lock screen tidak bisa dikontrol.

### Pemecahan masalah

| Gejala | Solusi |
| --- | --- |
| `Connection refused` | Agen belum jalan, atau IP Tailscale salah. Cek jendela agen dan `tailscale ip -4`. |
| `401 unauthorized` | Token tidak cocok. Salin ulang dari `%LOCALAPPDATA%\MuseLaptopBridge\token.txt`. |
| Screenshot hitam | Laptop terkunci atau tidur. Buka kuncinya; agen butuh sesi interaktif. |
| Klik meleset | Koordinat tertukar. Default 0–1000; `--pixel` adalah piksel mentah. |
| Error proxy dari sandbox Muse | Client melewati `HTTP(S)_PROXY` secara default; pakai tunnel SSH di atas bila TCP langsung terblokir. |

---

## License / Lisensi

MIT — see [LICENSE](LICENSE). Copyright © Rangga Figo Hidayat.
