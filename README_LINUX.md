# Liwer — Linux port

Jalanin:

    ./install.sh      # sekali aja (apt / dnf / pacman)
    ./liwer.sh

Manual: `sudo apt install python3-tk playerctl xdotool x11-utils fonts-noto-cjk`, lalu
`python3 -m venv --system-site-packages .venv && .venv/bin/pip install -r requirements-linux.txt && .venv/bin/python lyrics_everywhere.py`.

## Yang diganti dibanding Windows

| Windows | Linux |
|---|---|
| SMTC via PowerShell | MPRIS via `playerctl` (Spotify, Metrolist, YouTube/YT Music di browser) |
| Click-through (WS_EX_TRANSPARENT) | XShape input region kosong |
| `-transparentcolor` | XShape: window dipotong jadi kotak di sekitar teks |
| Work area / window aktif | `_NET_WORKAREA` (xprop) / `xdotool getactivewindow` |
| Media key | `playerctl play-pause` / `next` |
| Font `C:\Windows\Fonts` | fontconfig (`fc-match`) |
| Mutex single-instance | `flock` di `$XDG_RUNTIME_DIR` |
| `%APPDATA%\Liwer\config.json` | `~/.config/Liwer/config.json` |

Player tambahan (selain Spotify/Metrolist/YouTube): `LIWER_PLAYERS="vlc,rhythmbox" ./liwer.sh`

## Batasan (jujur)

- **Background teks nggak bisa bener-bener transparan.** Tk di X11 nggak punya `-transparentcolor`, jadi tiap
  baris dapet kotak gelap tipis di belakangnya (kayak subtitle DVD). Teks tanpa kotak butuh overlay-nya
  ditulis ulang di GTK/Qt.
- **Pakai sesi X11.** Di Wayland, Tk jalan lewat XWayland: overlay tetap muncul, tapi auto-dodge nggak bisa
  lihat window Wayland-native / screenshot, dan "selalu di atas" bisa kalah sama window native.
- **Tray:** GNOME butuh ekstensi AppIndicator. Kalau tray nggak ada, tombol Minimize cuma iconify panel.
- **Font CJK** (Noto Sans CJK) wajib ke-install biar lirik Jepang/Mandarin/Korea nggak jadi kotak.
- Kalau crash `X Error BadLength` pas ada emoji: itu bug lama Tk + Xft + font emoji berwarna; update libXft / Tk.
