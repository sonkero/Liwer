[README.md](https://github.com/user-attachments/files/35557642/README.md)
# 🎵 Liwer (v1.0.0)

**Overlay lirik desktop** clean, estetik, subtitle-style yang muncul di atas SEMUA window.
Deteksi lagu otomatis via Windows media session (Spotify, Metrolist Desktop, dll).

## About Liwer

Liwer is a desktop lyric overlay for Windows that renders synchronized lyrics as a single transparent line floating above every window, like a movie subtitle. The idea is small: watch a video, play a game, or work while listening without opening an app that covers your screen. No main window, no dark pill behind the text, no flashy "searching for lyrics..." messages — just the next line, right on time.

Under the hood, Liwer watches the Windows Media Session (SMTC) through a hidden PowerShell script, polling title, artist, and playback position every 200 ms. The source list is intentionally narrow — Spotify, Metrolist, and YouTube in a browser — so the overlay never mistakes a Netflix episode or a VLC video for a song. Once a track is identified, Liwer looks up synchronized lyrics from LRCLIB first, then falls back to several other providers when the first lookup misses. Enhanced LRC files with word-level timestamps are used as-is; otherwise the app estimates word timing so the animation still lands in sync.

The visual design is intentionally restrained: one active line, natural capitalization taken from the original lyrics, small subtitle-sized type, colors that change per line, and ten animation styles ranging from slide and fade to typewriter, scramble, and Word Drop — a karaoke-like effect whose words fall in time with playback rather than a fixed timer. For Japanese, Mandarin, or Korean songs, a plain translation line sits above the animated lyric, with automatic romanization and Windows CJK fonts, so nothing renders as empty boxes.

Everything else stays out of the way: fullscreen detection while gaming, auto-dodge when the overlay covers another window, click-through mode, a compact control panel, a tray icon, and settings for opacity, fonts, colors, timing offset, position, and UI language. Preferences live in `%APPDATA%\Liwer\config.json` and survive uninstalls.

For sharing, `dist/Liwer-Setup.exe` is a single-file installer — recipients don't need Python. It installs into `%LOCALAPPDATA%\Liwer`, adds Start Menu and Desktop shortcuts, and can be removed from Settings/Apps. A portable build is available too. Opening the app twice never produces two overlays; the second launch simply opens the control panel of the already-running instance. The app is built with Python, Tkinter, Pillow, pystray, and PyInstaller, plus an unused Rust experiment.

## Perubahan v3.0 (Anti-Karaoke & Minimalist Edition)

- ✂️ **Single Line Only**: Baris lirik kedua (next-line) yang bikin berantakan dan terasa kayak karaoke sudah dihapus total! Sekarang cuma 1 baris lirik aktif yang melayang rapi.
- 🔠 **Kapitalisasi Natural**: Huruf besar hanya di tempatnya (sesuai lirik asli), bukan dipaksa ALL-CAPS.
- 🤏 **Ukuran Jauh Lebih Kecil (Size 14)**: Teks kecil, rapi, dan estetik seperti subtitle film/modern player (bisa diatur naik/turun di menu klik kanan).
- 🚫 **Bebas Pesan Alay Karaoke**: Tulisan "🔍 Nyari lirik...", "♫ Lyrics Everywhere", countdown dll dihilangkan. Saat loading hanya ada dot `...` tipis dan sunyi.
- 🍃 **Smooth Micro-Glide Animation**: 10 gaya animasi saat pergantian lirik — Slide up / Slide down / Slide left / Slide right / Bounce / Typewriter / Fade / Scramble / Word Drop / None — dengan quartic ease-out, tanpa font jumping/resize.
  - **Scramble**: kata demi kata terkunci kiri→kanan (zigzag atas–bawah), huruf acak berputar, miring 15°.
  - **Word Drop**: gaya karaoke — 1 kata muncul dari atas lalu jatuh ke tempatnya, kata berikutnya muncul lagi dari atas, **waktunya mengikuti posisi lagu** (bukan timer tetap). Kalau liriknya punya timestamp per-kata (LRC enhanced) dipakai langsung; kalau tidak, waktunya diestimasi per panjang kata memakai hampir seluruh durasi baris (ada jeda awal & ekor buat tahan nada), dibatasi maksimal ~900ms/kata. Teks lurus **seukuran font normal** (konversi poin→piksel, bukan font PIL 14px yang kek semut) dan jatuhnya di-render **60fps** (ease-out halus, bukan lompatan 6px tiap 70ms). Posisi lagu dibaca tiap 200ms. Lirik Jepang/CJK otomatis pakai font CJK Windows (Yu Gothic / YaHei / Malgun) supaya nggak jadi kotak-kotak.
- 🎨 **Aesthetic Vibrant Colors**: Warna berganti acak per baris dengan stroke 1px tajam.

## Cara Pakai

1. Jalankan `Liwer.exe` (atau `start.bat` / `python lyrics_everywhere.py`).
2. Putar lagu di Spotify / Metrolist.
3. Overlay + kartu artis/judul muncul di **tengah bawah, mepet taskbar** (bisa diubah di Settings).
4. Panel **Liwer** terbuka otomatis: ada tombol Settings, Play/Pause, Skip, Hide, Minimize to tray, dan Quit.
5. Ikon kecil di **hidden icons tray** (sebelah jam) selalu ada — klik untuk buka panel, klik kanan untuk menu Quit.

Tidak ada jendela command prompt. Media session dibaca lewat PowerShell yang dijalankan tersembunyi. Kalau `.exe` dibuka dua kali, aplikasi tidak akan dobel — klik ikon tray di PC yang sudah jalan untuk membuka panelnya.

Overlay otomatis hilang saat ada aplikasi fullscreen (game) dan muncul lagi setelah balik ke desktop/window biasa. Lirik tetap dipantau di belakangnya, jadi sinkronnya nggak putus.

## Control Panel

Panel kecil ini punya:
- ⚙ **Settings / Opacity** — opacity, font, warna, offset, posisi, dll.
- ⏯ **Play / Pause** — kirim media key ke player aktif.
- ⏭ **Skip track** — pindah lagu berikutnya.
- 👁 **Hide / Show overlay** — sembunyikan overlay sementara.
- — **Minimize to tray** — panel hilang ke ikon tray, bukan ke taskbar.
- ❌ **Quit** — keluar total.

## System Tray (hidden icons)

Ikon hijau kecil di area notifikasi (panah `^` di sebelah jam):

- **Klik kiri** (atau pilih *Open control panel*) — buka/kembalikan panel.
- **Klik kanan** — menu: Open control panel, Show/Hide lyrics, Settings, Minimize to tray, **Quit Liwer**.
- Pas tombol **Minimize to tray** ditekan, panel dan jendela Settings disembunyikan ke tray. Klik ikon tray untuk buka lagi.
- **Cara matiin aplikasi:** klik kanan ikon tray → **Quit Liwer** (atau tombol Quit di panel, atau `Esc`).

## Settings UI

Klik kanan overlay → **⚙ Settings / Opacity**, atau dari Control Panel. Yang bisa diubah langsung:
- Opacity
- Font size + font family
- **Plain line size** — ukuran baris lirik polos di atas lirik beranimasi (biar bisa dibaca sekilas, termasuk saat Word Drop). Saat Word Drop, baris ini ikut nunggu kata pertama jatuh, jadi nggak nampilin teks penuh duluan. Munculnya cuma di-fade halus ~24ms (sedikit redup→terang), bukan ngedip. Terjemahan beberapa lirik berikutnya di-anangkan lebih awal, jadi baris ini udah siap bareng lirik utama. Teks yang terlalu panjang dipotong pakai `…` (satu baris), jadi nggak turun dan nabrak lirik utama.
- **Show plain line above lyrics** — toggle baris polos (juga tersedia di menu klik kanan: **📝 Toggle Plain Line**)
- **Plain line languages** — `All languages` (tampil di semua lagu), `CJK only` (cuma saat liriknya Jepang/Mandarin/Korea), `Translate → Indonesian` (deteksi bahasa otomatis — Inggris, Jepang, Mandarin, Tagalog, dll — lalu terjemahkan ke Indonesia), atau `Translate → English` (deteksi otomatis). Lirik Indonesia **tidak diterjemahkan** dan baris polosnya disembunyikan di semua mode. Untuk bahasa lain, baris polos kosong dulu sampai terjemahannya datang, lalu di-cache; kalau gagal, teks asli muncul sebagai fallback.
- **Plain line theme** — `Light` (teks putih + outline hitam) atau `Dark` (teks abu-abu + outline hitam, tetap kebaca di player/Discord/AI dark mode). Default: `Dark`.
- **Language** — `English` atau `Bahasa Indonesia` untuk bahasa UI (menu, Settings, Control Panel, tray). Tray butuh restart aplikasi supaya labelnya ikut berubah.
- Default color + random colors
- Show artist/title card
- Click-through
- **Animation style**: Slide up, Slide down, Slide left, Slide right, Bounce (pop + overshoot), Typewriter (teks muncul bertahap), Fade, Scramble (kata terkunci kiri→kanan, zigzag, miring 15°), Word Drop (karaoke: kata jatuh dari atas mengikuti posisi lagu, teks lurus), None
- Animation speed
- **Plain line** — teks terjemahan putih ber-outline di atas lirik utama (tanpa pill gelap)
- **Auto-dodge other windows** — cari posisi kosong otomatis kalau overlay timpa window lain
- Lyrics offset
- Posisi cepat: **Top-left** / **Center top** / **Center bottom**
- Tombol **Minimize** / **Close** di bawah jendela Settings

## Menu Klik Kanan
- 🪟 **Control panel**
- ⚙ **Settings / Opacity**
- 🔤 **Ganti Font**
- 🎵 **Toggle Info Lagu**
- 🌈 **Toggle Random Colors**
- 🔒 **Toggle click-through**
- 🔼 / 🔽 **Font size**
- ⏪ / ⏩ **Offset ±500ms**
- ❌ **Tutup / Esc**

## Installer (kirim ke temen)

`dist/Liwer-Setup.exe` adalah installer satu file. Jalankan, lalu Liwer ke-install ke `%LOCALAPPDATA%\Liwer` dengan shortcut Start Menu + Desktop, dan bisa di-uninstall lewat Settings/Apps.

- Temen lo **nggak perlu install Python**.
- Lagu yang sedang diputar saat aplikasi dibuka langsung kedeteksi.
- Auto-dodge bisa dicentang di Settings; lirik utama tanpa latar gelap.
- Settings disimpan di `%APPDATA%\Liwer\config.json` dan **tetap disimpan saat uninstall**.
- Kalau dibuka dua kali, muncul info "already running" dan **tidak ada overlay dobel** — pakai ikon tray di instance pertama untuk buka panel atau Quit.

## Build .exe

```powershell
# Launcher kecil (butuh Python ter-install + file .py/.ps1 satu folder)
powershell -ExecutionPolicy Bypass -File build_exe.ps1

# Aplikasi + installer (nggak butuh Python di PC tujuan)
python -m PyInstaller --noconfirm --clean Liwer.spec
python -m PyInstaller --noconfirm --clean Liwer-Setup.spec
```
