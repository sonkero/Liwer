
<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="420" viewBox="0 0 1280 420" role="img" aria-label="Liwer: lyrics on every window" xmlns:c2pa="http://c2pa.org/manifest">
[https://img.shields.io/github/v/release/sonkero/Liwer?style=flat-square&color=00e5a0](https://img.shields.io/github/v/release/sonkero/Liwer?style=flat-square&color=00e5a0)
<p align="center">
  <a href="https://github.com/sonkero/Liwer/releases/latest"><strong>Download</strong></a> ·
  <a href="#features">Features</a> ·
  <a href="#how-to-use">How to use</a> ·
  <a href="#run-from-source">Run from source</a> ·
  <a href="#bahasa-indonesia">Bahasa Indonesia</a>
</p>

<p align="center">
  <img src="https://img.shields.io/github/v/release/sonkero/Liwer?include_prereleases&style=flat-square&color=00e5a0" alt="Latest release">
  <img src="https://img.shields.io/github/license/sonkero/Liwer?style=flat-square&color=00e5a0" alt="License">
  <img src="https://img.shields.io/badge/Windows-10%2F11-0078d4?style=flat-square" alt="Windows 10/11">
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776ab?style=flat-square" alt="Python 3.10+">
</p>

**Liwer** is a lightweight lyric overlay for Windows. It displays synced lyrics above your other windows, so you can listen to music while gaming, watching videos, or working.

Get the latest version from **[GitHub Releases](https://github.com/sonkero/Liwer/releases/latest)**.

| Version | File | Description |
| :--- | :--- | :--- |
| **Installer** | `Liwer-Setup.exe` | Installs Liwer and creates shortcuts |
| **Portable** | `LyricsEverywhere-Portable.exe` | Run directly, no installation needed |

Python is not required. Windows SmartScreen may show a warning because the app is not code-signed.

## Features

- **Automatic detection** — detects tracks through Windows media sessions (SMTC), including Spotify, Metrolist Desktop, and YouTube in a browser.
- **Synced lyrics** — word-by-word timing when available, with timing estimation as a fallback.
- **Multiple lyric sources** — LRCLIB, lrc.red, BetterLyrics, NetEase, and KuGou.
- **10 animations** — including **Word Drop**, where each word drops into place as it is sung.
- **Translation & romanization** — English / Indonesian translations, plus romaji, pinyin, and romanized Hangul for CJK lyrics.
- **Personalization** — fonts, colors, opacity, position, per-song offset, click-through mode, and auto-dodge.

## How to use

1. Download either the installer or portable build from [Releases](https://github.com/sonkero/Liwer/releases/latest).
2. Install Liwer or run the portable executable directly.
3. Play music in a supported player. Liwer detects the track and shows synced lyrics.
4. Right-click the overlay for quick options, or click the tray icon to open the control panel.

Press **Esc** to quit. Settings are stored in `%APPDATA%\Liwer\config.json`.

## Run from source

**Requirements:** Windows 10/11 and Python 3.10+.
```powershell
pip install requests pystray pillow

# Optional: offline romanization
pip install pykakasi pypinyin korean-romanizer

python lyrics_everywhere.py
```
## License

Distributed under the [MIT License](LICENSE).
