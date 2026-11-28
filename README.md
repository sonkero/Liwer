<p align="center">
  <img src="https://github.com/user-attachments/assets/3f8e5976-b490-4a81-9252-b0a7078ecee4" alt="Liwer — synced lyrics floating over every window" width="100%">
</p>

<p align="center">
  <a href="https://github.com/msskaksmkasdasd/Liwer/releases/latest"><strong>Download</strong></a> ·
  <a href="#features">Features</a> ·
  <a href="#usage">Usage</a> ·
  <a href="#run-from-source">Run from source</a> ·
  <a href="#bahasa-indonesia">Bahasa Indonesia</a>
</p>

<p align="center">
  <img src="https://img.shields.io/github/v/release/msskaksmkasdasd/Liwer?include_prereleases&style=flat-square&color=00e5a0" alt="Latest release">
  <img src="https://img.shields.io/badge/Windows-10%2F11-0078d4?style=flat-square" alt="Windows 10/11">
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776ab?style=flat-square" alt="Python 3.10+">
</p>

**Liwer** is a lightweight lyric overlay for Windows. It displays synced lyrics above your other windows, so you can listen to music while gaming, watching videos, or working.

<p align="center">
  <img src="docs/demo.gif" alt="Liwer lyric overlay demo" width="760">
</p>

## Download

Get the latest version from **[GitHub Releases](https://github.com/msskaksmkasdasd/Liwer/releases/latest)**.

- **Installer:** `Liwer-Setup.exe` — installs Liwer and creates shortcuts.
- **Portable:** `LyricsEverywhere-Portable.exe` — run it directly, no installation needed.

Python is not required. Windows SmartScreen may show a warning because the app is not code-signed.

## Features

- **Automatic detection** — detects songs through Windows media sessions (SMTC). Supports Spotify, Metrolist Desktop, and YouTube in a browser.
- **Synced lyrics** — word-by-word timing when available, with timing estimation as a fallback.
- **Multiple lyric sources** — LRCLIB, lrc.red, BetterLyrics, NetEase, and KuGou.
- **Word Drop and 9 other animations** — lyrics animate in time with playback.
- **Translation and romanization** — English / Indonesian translations, plus romaji, pinyin, and romanized Hangul for CJK lyrics.
- **Personalization** — fonts, colors, opacity, position, per-song offset, click-through, and auto-dodge.

## Usage

1. Download either build from [Releases](https://github.com/msskaksmkasdasd/Liwer/releases/latest).
2. Install or run the portable executable.
3. Play music in a supported player. Liwer detects the track and displays its lyrics.
4. Right-click the overlay for quick options, or use the tray icon to open the control panel.

Press **Esc** to quit. Your settings are stored in `%APPDATA%\Liwer\config.json`.

## Run from source

**Requirements:** Windows 10/11 and Python 3.10+.

```powershell
pip install requests pystray pillow

# Optional: offline romanization
pip install pykakasi pypinyin korean-romanizer

python lyrics_everywhere.py
```

Keep the `ui/` folder, `media_session.ps1`, and `assets/` folder next to the script.

To build the executables:

```powershell
python -m PyInstaller --noconfirm --clean Liwer.spec
python -m PyInstaller --noconfirm --clean Liwer-Setup.spec
```

## Notes

- Some lyric and translation sources use unofficial endpoints and may change or be rate-limited.
- Lyrics are provided by third-party services. Liwer does not host or redistribute lyric content.
- Built with Python, Tkinter, Pillow, pystray, and PyInstaller.
- No open-source license has been declared yet.

## Feedback

Found a bug? [Open an issue](https://github.com/msskaksmkasdasd/Liwer/issues/new).

---

## Bahasa Indonesia

**Liwer** adalah overlay lirik ringan untuk Windows. Lirik yang sinkron tampil di atas jendela lain, jadi kamu tetap bisa main game, menonton, atau bekerja sambil mendengarkan musik.

### Download

Buka [GitHub Releases](https://github.com/msskaksmkasdasd/Liwer/releases/latest):

- **Installer:** `Liwer-Setup.exe` — memasang aplikasi dan membuat shortcut.
- **Portable:** `LyricsEverywhere-Portable.exe` — langsung jalankan tanpa instalasi.

Python tidak diperlukan.

### Fitur

- Deteksi lagu otomatis melalui Windows media session (SMTC).
- Sinkronisasi lirik per kata.
- Lima sumber lirik: LRCLIB, lrc.red, BetterLyrics, NetEase, dan KuGou.
- 10 animasi, termasuk **Word Drop**.
- Terjemahan Inggris / Indonesia dan romanisasi Jepang, Mandarin, serta Korea.
- Pengaturan font, warna, opacity, posisi, offset per lagu, click-through, dan auto-dodge.

### Cara menggunakan

1. Download installer atau portable dari halaman Releases.
2. Install atau jalankan file portable.
3. Putar lagu di Spotify, Metrolist Desktop, atau YouTube melalui browser.
4. Klik kanan overlay untuk opsi cepat, atau klik ikon tray untuk membuka control panel.

Tekan **Esc** untuk keluar. Pengaturan tersimpan di `%APPDATA%\Liwer\config.json`.

### Menjalankan dari source code

Persyaratan: Windows 10/11 dan Python 3.10+.

```powershell
pip install requests pystray pillow
python lyrics_everywhere.py
```

Folder `ui/`, file `media_session.ps1`, dan folder `assets/` harus berada di sebelah script utama.

### Catatan

Beberapa sumber lirik dan terjemahan menggunakan endpoint tidak resmi yang bisa berubah atau terkena rate limit. Liwer tidak meng-host atau mendistribusikan ulang lirik.
