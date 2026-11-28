<p align="center">
  <img src="https://github.com/user-attachments/assets/3f8e5976-b490-4a81-9252-b0a7078ecee4" alt="Liwer — synced lyrics floating over every window" width="100%">
</p><p align="center">
  <a href="https://github.com/msskaksmkasdasd/Liwer/releases/latest"><strong>Download</strong></a>
  · <a href="#features">Features</a>
  · <a href="#preview">Preview</a>
  · <a href="#how-it-works">How it works</a>
  · <a href="#settings">Settings</a>
  · <a href="#run-from-source">Run from source</a>
  · <a href="#bahasa-indonesia">Bahasa Indonesia</a>
</p><p align="center">
  <a href="https://github.com/msskaksmkasdasd/Liwer/releases/latest">
    <img alt="Latest release" src="https://img.shields.io/github/v/release/msskaksmkasdasd/Liwer?include_prereleases&style=flat-square&color=00e5a0">
  </a>
  <img alt="Platform" src="https://img.shields.io/badge/platform-Windows%2010%2F11-0078d4?style=flat-square">
  <img alt="Python" src="https://img.shields.io/badge/python-3.10%2B-3776ab?style=flat-square">
  <img alt="UI" src="https://img.shields.io/badge/UI-Tkinter-70d6ff?style=flat-square">
</p>[!IMPORTANT]
Liwer is a transparent lyric overlay for Windows. It displays synced lyrics as a single subtitle-style line above your windows, so you can watch videos, play games, or work while listening to music—without switching away from what you're doing.

<p align="center">
  <img src="docs/demo.gif" alt="Liwer displaying synced lyrics over another window" width="760">
</p><p align="center">
  <em>No main window. No dark pill behind the text. No “searching for lyrics...” popups. Just the current line, right on time.</em>
</p>Download
1. Open the latest release.
2. Download Liwer-Setup.exe for Windows 10/11 (64-bit). Python is not required.
3. Run the installer and start playing music. Liwer detects the active track automatically.
Prefer not to install it? Download LyricsEverywhere-Portable.exe from the same Releases page and run it directly.
[!NOTE]
Windows SmartScreen may show a warning because the installer is not code-signed. If you trust the build you downloaded, select More info → Run anyway.

The installer places Liwer in %LOCALAPPDATA%\Liwer, creates Start Menu and Desktop shortcuts, and can be uninstalled from Settings → Apps. Your preferences are stored in %APPDATA%\Liwer\config.json and are kept when you uninstall.
Features
Feature	Description
Automatic song detection	Reads the Windows media session (SMTC), so there is nothing to configure. Works with Spotify, Metrolist Desktop, and YouTube in a browser.
Multiple lyric sources	Queries LRCLIB, lrc.red, BetterLyrics, NetEase, and KuGou in parallel. Results are checked against track length to help reject mismatched versions.
Word-by-word sync	Uses per-word timestamps when available. Otherwise, it estimates word timing from syllables and the track's pace.
10 animation styles	Slide up, down, left, and right; Bounce; Typewriter; Fade; Scramble; Word Drop; or None.
Translation	Shows a small line above the lyrics with the original text, CJK-only display, or a translation to English or Indonesian. Source language is detected automatically.
Romanization	Displays Japanese, Chinese, and Korean lyrics in romaji, pinyin, or romanized Hangul, with CJK font support.
Per-song lyric offset	Adjust timing for one song without changing the timing of other tracks.
Stay out of the way	Click-through mode, auto-dodge, a compact control panel, and a system tray icon.
Personalization	Adjust opacity, fonts, colors, position, animation speed, UI theme, and UI language (English / Bahasa Indonesia).


Word Drop
Word Drop gives the lyric line a karaoke-like feel: each word drops into place as it is sung. Its timing follows the current playback position rather than relying on a separate fixed timer, and the words use the same text size as the normal lyric line.
Preview
See Liwer in action:
<p align="center">
  <img src="docs/screenshots/overlay.png" alt="Liwer lyric overlay while music is playing" width="100%">
</p><p align="center">
  <img src="docs/screenshots/settings.png" alt="Liwer settings and control panel" width="100%">
</p><p align="center">
  <img src="docs/screenshots/word-drop.png" alt="Liwer Word Drop animation" width="100%">
</p>Screenshot setup: Add your screenshots to docs/screenshots/ using the filenames shown above. The animated demo at docs/demo.gif is already referenced separately.

How it works
1. A background PowerShell script reads the Windows media session and reports the track title, artist, and playback position approximately every 200 ms.
2. When a track is identified, Liwer queries its lyric sources in parallel and selects a result that best matches the track's length.
3. The overlay uses the playback position and the track's offset to determine the current lyric line, then displays and animates it.
4. Translation and romanization for upcoming lines are fetched ahead of time so they are ready when needed.
Launching Liwer a second time does not create another overlay. The second launch indicates that Liwer is already running; use the system tray icon to open the control panel.
Usage
- Right-click the overlay for quick options such as font, size, color, offset, and click-through.
- Double-click the overlay (when click-through is disabled) to open the control panel.
- System tray: click the Liwer icon to open the panel, or right-click it to access the menu, including Quit Liwer.
- Press Esc to quit.
The control panel includes Settings, Play/Pause, Skip, Hide / Show, and Min. tray.
Settings
<details>
<summary><strong>Settings reference</strong></summary>Setting	What it does
Opacity, Font size, Font, Color	Customize the appearance of the main lyric line.
Plain line size / theme	Adjust the smaller line. Choose Light (white) or Dark (grey), with a thin black outline.
Show plain line above lyrics	Show or hide the smaller line above the main lyric.
Plain line languages	Choose All languages, CJK only, Translate → Indonesian, or Translate → English.
Main lyric text	Choose Original or Romanized (Latin) for CJK lyrics.
Animation / speed	Choose an animation style and adjust its speed.
Lyrics offset (ms)	Shift the lyrics for the currently playing song. Range: ±2000 ms.
Click-through	Let mouse clicks pass through the overlay. Turn it off when you need to drag the overlay.
Auto-dodge	Move the overlay away from busy areas of the foreground window.
Position	Choose Top-left, Center top, Top-right, or Center bottom.
Language / Theme	Change the control panel language and color theme.


</details>Run from source
Requirements
- Windows 10 or Windows 11
- Python 3.10 or newer
Install dependencies
pip install requests pystray pillow

# Optional: offline romanization support
pip install pykakasi pypinyin korean-romanizer
Run Liwer
python lyrics_everywhere.py
Keep the ui/ folder, media_session.ps1, and assets/ folder next to the script.
<details>
<summary><strong>Build the executables</strong></summary>python -m PyInstaller --noconfirm --clean Liwer.spec
python -m PyInstaller --noconfirm --clean Liwer-Setup.spec
</details>Notes
- Translation and some lyric sources use unofficial, keyless endpoints. They may be rate-limited or change without notice.
- Lyrics are provided by third-party services. Liwer does not host or redistribute lyric content.
- Liwer is built with Python, Tkinter, Pillow, pystray, and PyInstaller.
- The project currently has no declared open-source license. Unless a license is added, normal copyright restrictions apply.
Feedback
Found a bug or have an idea for another music source? Open an issue. Include your Windows version, music player, and a screenshot or short description of the problem if possible.
<a id="bahasa-indonesia"></a>
Bahasa Indonesia
Liwer adalah overlay lirik transparan untuk Windows. Lirik ditampilkan satu baris seperti subtitle film dan melayang di atas jendela lain. Jadi, kamu bisa menonton video, bermain game, atau bekerja sambil mendengarkan musik tanpa harus berpindah aplikasi.
Download dan instalasi
1. Buka halaman Releases terbaru.
2. Download Liwer-Setup.exe untuk Windows 10/11 (64-bit). Kamu tidak perlu menginstal Python.
3. Jalankan installer, lalu putar lagu. Liwer akan mendeteksi lagu yang sedang diputar secara otomatis.
Kalau tidak ingin menginstal aplikasi, download LyricsEverywhere-Portable.exe dari halaman Releases yang sama, lalu jalankan langsung tanpa instalasi.
[!NOTE]
Windows SmartScreen mungkin menampilkan peringatan karena installer belum memiliki tanda tangan digital (code signing). Jika kamu yakin file yang diunduh berasal dari halaman Releases resmi, pilih More info → Run anyway.

Installer memasang Liwer di %LOCALAPPDATA%\Liwer, membuat shortcut Start Menu dan Desktop, serta bisa dihapus melalui Settings → Apps. Pengaturan disimpan di %APPDATA%\Liwer\config.json dan tetap tersimpan meskipun aplikasi di-uninstall.
Fitur
- Deteksi lagu otomatis: membaca Windows media session (SMTC). Mendukung Spotify, Metrolist Desktop, dan YouTube melalui browser.
- Banyak sumber lirik: LRCLIB, lrc.red, BetterLyrics, NetEase, dan KuGou.
- Sinkronisasi per kata: menggunakan timestamp per kata jika tersedia, atau memperkirakan timing berdasarkan suku kata dan tempo lagu.
- 10 gaya animasi: Slide, Bounce, Typewriter, Fade, Scramble, Word Drop, dan None.
- Terjemahan: menampilkan teks asli atau terjemahan ke Bahasa Indonesia dan Inggris.
- Romanisasi: mendukung romaji, pinyin, dan romanisasi Hangul untuk lirik Jepang, Mandarin, dan Korea.
- Offset per lagu: mengoreksi lirik yang terlalu cepat atau terlambat tanpa mengubah lagu lain.
- Tampilan fleksibel: click-through, auto-dodge, opacity, font, warna, posisi, dan tema.
- Bahasa aplikasi: tersedia dalam English dan Bahasa Indonesia.
Word Drop
Word Drop membuat setiap kata jatuh ke posisinya saat dinyanyikan, seperti efek karaoke. Timing mengikuti posisi playback lagu, bukan timer terpisah.
Cara menggunakan
- Klik kanan overlay untuk membuka opsi cepat seperti font, ukuran, warna, offset, dan click-through.
- Klik dua kali overlay (saat click-through mati) untuk membuka control panel.
- Klik ikon Liwer di system tray untuk membuka panel. Klik kanan ikon tersebut untuk melihat menu, termasuk Quit Liwer.
- Tekan Esc untuk keluar dari aplikasi.
Control panel menyediakan Settings, Play/Pause, Skip, Hide / Show, dan Min. tray.
Pengaturan
Pengaturan	Fungsi
Opacity, Font size, Font, Color	Mengatur tampilan lirik utama.
Plain line size / theme	Mengatur ukuran dan tema baris kecil di atas lirik.
Plain line languages	Memilih bahasa asli, CJK saja, atau terjemahan Indonesia / Inggris.
Main lyric text	Memilih lirik asli atau romanisasi Latin untuk bahasa CJK.
Animation / speed	Memilih gaya dan kecepatan animasi.
Lyrics offset (ms)	Menggeser timing lirik untuk lagu yang sedang diputar.
Click-through	Membuat klik mouse menembus overlay. Matikan untuk memindahkan overlay.
Auto-dodge	Memindahkan overlay dari area jendela yang sedang aktif.
Position	Memilih posisi overlay di layar.
Language / Theme	Mengubah bahasa dan tema control panel.


Menjalankan dari source code
Persyaratan: Windows 10/11 dan Python 3.10 atau lebih baru.
pip install requests pystray pillow

# Opsional: dukungan romanisasi offline
pip install pykakasi pypinyin korean-romanizer

python lyrics_everywhere.py
Pastikan folder ui/, file media_session.ps1, dan folder assets/ berada di sebelah script utama.
Catatan
- Fitur terjemahan dan beberapa sumber lirik menggunakan endpoint tidak resmi tanpa API key. Layanan tersebut bisa terkena rate limit atau berubah sewaktu-waktu.
- Lirik berasal dari layanan pihak ketiga. Liwer tidak menyimpan atau mendistribusikan ulang konten lirik.
- Liwer dibuat menggunakan Python, Tkinter, Pillow, pystray, dan PyInstaller.
- Project ini belum memiliki lisensi open-source yang ditetapkan.
Feedback
Menemukan bug atau punya ide sumber musik baru? Buat issue di GitHub. Sertakan versi Windows, nama music player, dan screenshot jika memungkinkan.
