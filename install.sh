#!/usr/bin/env bash
# Installer Liwer buat Linux. Aman dijalanin ulang.
set -e
cd "$(dirname "$(readlink -f "$0")")"

if command -v apt-get >/dev/null; then
  sudo apt-get install -y python3 python3-venv python3-tk python3-gi playerctl xdotool x11-utils \
       fontconfig fonts-noto-cjk fonts-noto-color-emoji gir1.2-ayatanaappindicator3-0.1 \
    || sudo apt-get install -y python3 python3-venv python3-tk python3-gi playerctl xdotool x11-utils fontconfig fonts-noto-cjk
elif command -v dnf >/dev/null; then
  sudo dnf install -y python3 python3-tkinter python3-gobject playerctl xdotool xorg-x11-utils \
       fontconfig google-noto-sans-cjk-fonts libayatana-appindicator-gtk3
elif command -v pacman >/dev/null; then
  sudo pacman -S --needed --noconfirm python tk python-gobject playerctl xdotool xorg-xprop \
       fontconfig noto-fonts-cjk libayatana-appindicator
else
  echo "Distro nggak dikenali. Install manual: python3-tk, playerctl, xdotool, xprop, fontconfig, font CJK (Noto Sans CJK)."
fi

python3 -m venv --system-site-packages .venv
.venv/bin/pip install -r requirements-linux.txt

cat > liwer.sh <<LAUNCH
#!/usr/bin/env bash
cd "$(pwd)"
exec .venv/bin/python lyrics_everywhere.py "\$@"
LAUNCH
chmod +x liwer.sh

mkdir -p "$HOME/.local/share/applications"
cat > "$HOME/.local/share/applications/liwer.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=Liwer
Comment=Lyric overlay
Exec=$(pwd)/liwer.sh
Icon=$(pwd)/assets/logo.png
Terminal=false
Categories=AudioVideo;Audio;
DESK

echo "Beres. Jalanin: ./liwer.sh (atau cari 'Liwer' di menu aplikasi)."
