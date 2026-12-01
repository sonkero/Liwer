"""
Liwer - Desktop Lyric Overlay
Overlay lirik minimalis, clean, always-on-top, transparan tanpa background.
Deteksi lagu otomatis via Windows media session (Spotify, Metrolist, dll) & sinkron lirik LRCLIB.

v3.0 Minimalist Edition:
- Single line only (no cluttered next-line / karaoke look)
- Small, crisp, subtitle-like text (default size 14)
- Natural capitalization (huruf kapital natural sesuai lirik)
- No tacky karaoke messages/emojis ("Nyari lirik...", etc. dihilangkan)
- Smooth micro-glide animation (subtle & elegant)
- Aesthetic random colors with ultra-clean 1px drop shadow
"""

import base64
import json
import math
import os
import queue
import random
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import colorchooser, font as tkfont, ttk
from urllib.parse import quote
import ctypes
import ctypes.wintypes

# --- Liwer UI design tokens & themed widgets ---
from ui import theme as T
from ui.widgets import (
    apply_window_style,
    Card,
    Entry,
    OptionMenu,
    PillButton,
    RoundedButton,
    Scale,
    section_header,
    SettingRow,
    Toggle,
    track_card_look,
)


# Tanpa ini, Tk melaporkan piksel logis yang di-scale (mis. 1536x864 pada layar
# fisik 1920x1080 @125%), sehingga semua hitungan posisi jadi meleset.
def _enable_dpi_awareness():
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PER_MONITOR_AWARE
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()  # fallback Vista+
    except Exception:
        pass


_enable_dpi_awareness()

# --- Linux backend (MPRIS / X11 / fontconfig); Windows pakai jalur aslinya ---
IS_WIN = sys.platform == "win32"
if not IS_WIN:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import platform_linux as _pl
UI_FONT = "Segoe UI Variable Text" if IS_WIN else "Sans"

# --- optional: requests (fallback ke urllib kalau ga ada) ---
try:
    import requests
    def http_get(url, timeout=8, headers=None):
        r = requests.get(url, timeout=timeout,
                         headers={"User-Agent": "Liwer/1.0", **(headers or {})})
        r.raise_for_status()
        return r.json()
except ImportError:
    import urllib.request, urllib.error
    def http_get(url, timeout=8, headers=None):
        req = urllib.request.Request(
            url, headers={"User-Agent": "Liwer/1.0", **(headers or {})})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

# --- auto-detect -> target language translation for the plain line ---
_TRANSLATION_CACHE = {}
_ROMAJI_CACHE = {}
_INDONESIAN_TEXT = set()  # lines Google detected as Indonesian: never translate/repeat
_SAME_LANG_TEXT = set()   # (text, target) already in the target language (e.g. English -> en)
_GENDER_CACHE = {}        # artist -> Wikidata gender (None cached too)
_GENDER_QIDS = {"Q6581097": "male", "Q6581072": "female"}
CJK_ONLY_HINT = ("CJK only: plain line only for Chinese/Japanese/Korean lyrics; "
                 "Latin lines stay hidden.")


def artist_gender(artist):
    """Best-effort singer gender from Wikidata; None when unknown (keyless)."""
    artist = (artist or "").strip()
    if not artist:
        return None
    if artist in _GENDER_CACHE:
        return _GENDER_CACHE[artist]
    gender = None
    try:
        found = http_get(
            "https://www.wikidata.org/w/api.php?action=wbsearchentities"
            "&language=en&format=json&limit=3&search=" + quote(artist), timeout=5)
        ids = "|".join(x["id"] for x in found.get("search", [])[:3])
        if ids:
            data = http_get(
                "https://www.wikidata.org/w/api.php?action=wbgetentities"
                "&format=json&props=claims&ids=" + ids, timeout=5)
            for entity in data.get("entities", {}).values():
                claims = entity.get("claims", {}).get("P21") or []
                if claims:
                    qid = claims[0]["mainsnak"]["datavalue"]["value"]["id"]
                    gender = _GENDER_QIDS.get(qid)
                    if gender:
                        break
    except Exception:
        pass
    _GENDER_CACHE[artist] = gender  # negative results cached too
    return gender


def singer_pronouns(text, gender):
    """Google maps Indonesian 'dia' to 'he'; fix it when the singer is female."""
    if gender != "female" or not text:
        return text
    for src, dst in (("himself", "herself"), ("him", "her"), ("his", "her"), ("he", "she")):
        text = re.sub(
            r"\b" + src + r"\b",
            lambda m: dst.capitalize() if m.group(0)[0].isupper() else dst,
            text, flags=re.IGNORECASE)
    return text

# shortcut: word-list guess misses poetic Indonesian lines without these words
_ID_STRONG = frozenset(("yang", "dan", "aku", "kamu", "saya", "tidak", "sudah",
                        "karena", "untuk", "dengan", "adalah", "di", "ke",
                        "dari", "dalam", "pada", "juga", "akan", "bisa",
                        "kita", "mereka", "ini", "itu", "masih", "tanpa"))
_ID_HINT = _ID_STRONG | frozenset((
    "kau", "cinta", "hati", "saat", "semua", "selamat", "malam", "sayang",
    "seorang", "belajar", "bayangannya", "lukanya", "dibalut", "lagu",
    "sedikit", "disangka", "mimpinya", "jadi", "besar", "seribu",
    "dirimu", "mana", "berpijak", "pun", "tiada", "jauh", "diri",
    "terlanjur", "lupa", "terlalu", "lama", "berfoya", "sampai", "terlena",
    "besok", "coba", "izin", "pulang", "cepat", "bilang", "saja", "siapa",
    "sedang", "sakit", "lusa", "terlambat", "celaka", "habiskan", "cutimu",
    "sebelum", "usai",
))
_WORD_RE = re.compile(r"[a-z]+")


def is_indonesian(text):
    """Skip translation/duplication when the lyric line is already Indonesian."""
    words = set(_WORD_RE.findall((text or "").lower()))
    hits = words & _ID_HINT
    if bool(hits & _ID_STRONG) or len(hits) >= 2:
        return True
    # Malay/Indonesian affixes ("ber-", "ter-", "-nya", "-mu", "-ku") are
    # productive: poetic lines often have no standalone function words.
    return any(w.startswith(("ber", "ter", "meng", "meny"))
               or w.endswith(("nya", "mu", "ku")) for w in words)


def _is_real_translation(source, result, target):
    """Reject "translations" that are just the original line coming back.

    MyMemory/Google sometimes echo the source (or leave it in kana/kanji/hangul)
    when they fail. Showing that in a Translate mode looks like the plain line is
    stuck on Japanese, so treat it as a failed attempt instead.
    """
    if result.strip() == source.strip():
        return False
    src_script = _font_script(source)
    if src_script and _font_script(result) and target not in ("ja", "ko", "zh"):
        return False
    return True


def translate_text(text, target):
    """Translate any language into `target` (2-letter code); None if unavailable."""
    text = (text or "").strip()
    if not text:
        return None
    key = (text, target)
    if key in _TRANSLATION_CACHE:
        return _TRANSLATION_CACHE[key]
    # shortcut: unofficial keyless endpoints. Google's gtx/chrome buckets now
    # 429 from this IP; the web host works, MyMemory is the last resort.
    quoted = quote(text)
    endpoints = [
        # shortcut: single? buckets 429 from this IP; dict-chrome-ex still answers.
        ("google_dict", "https://clients5.google.com/translate_a/t"
                        "?client=dict-chrome-ex&sl=auto&tl=" + target + "&q=" + quoted),
        ("google", "https://translate.google.com/translate_a/single"
                   "?client=at&sl=auto&tl=" + target + "&dt=t&q=" + quoted),
        ("google", "https://translate.googleapis.com/translate_a/single"
                   "?client=gtx&sl=auto&tl=" + target + "&dt=t&q=" + quoted),
    ]
    if target == "id":
        # MyMemory has no auto-detect; CJK needs an explicit pair.
        source = {"ja": "ja", "ko": "ko", "zh": "zh-CN"}.get(_font_script(text), "en")
        endpoints.append(("mymemory", "https://api.mymemory.translated.net/get"
                          "?q=" + quoted + "&langpair=" + source + "|id"))
    for attempt in range(2):
        for kind, url in endpoints:
            try:
                data = http_get(url, timeout=3)
                if kind == "mymemory":
                    if data.get("quotaFinished"):
                        continue
                    result = (data.get("responseData") or {}).get("translatedText", "").strip()
                    if "INVALID SOURCE" in result.upper():
                        continue
                else:
                    if kind == "google_dict":
                        # [[translation, detected_lang], ...] (dict-chrome-ex).
                        segments = data if isinstance(data, (list, tuple)) else []
                        while (len(segments) == 1 and isinstance(segments[0], (list, tuple))
                               and segments[0] and not isinstance(segments[0][0], str)):
                            segments = segments[0]
                        first = segments[0] if segments and isinstance(segments[0], (list, tuple)) else []
                        detected = first[1] if len(first) > 1 else ""
                        result = "".join(
                            seg[0] for seg in segments
                            if isinstance(seg, (list, tuple)) and seg
                            and isinstance(seg[0], str)
                        ).strip()
                    else:
                        try:
                            detected = data[2] or ""
                        except Exception:
                            detected = ""
                        result = "".join(part[0] for part in data[0] if part and part[0]).strip()
                    detected = str(detected or "").split("-")[0]
                    if detected and detected == target:  # already in the target language
                        if target == "id":
                            _INDONESIAN_TEXT.add(text)
                        else:
                            _SAME_LANG_TEXT.add(key)
                        return None
                if result and _is_real_translation(text, result, target):
                    _TRANSLATION_CACHE[key] = result
                    return result
            except Exception:
                pass
        if attempt == 0:
            time.sleep(0.2)  # one quick retry for a transient hiccup
    return None

# PIL dipisah dari pystray: tray bisa nggak ada di Linux, tapi Word Drop /
# Scramble tetap butuh PIL.
try:
    from PIL import (Image as PILImage, ImageDraw as PILImageDraw,
                     ImageFont as PILImageFont, ImageTk as PILImageTk)
    PIL_AVAILABLE = True
except Exception:
    PIL_AVAILABLE = False

# --- optional: system tray icon (hidden-icons area near the clock) ---
try:
    import pystray
    from PIL import (Image as PILImage, ImageDraw as PILImageDraw,
                     ImageFont as PILImageFont, ImageTk as PILImageTk)

    def make_tray_image():
        """Use the bundled logo; keep the drawn glyph as a fallback."""
        try:
            img = PILImage.open(resource_path("assets/logo.ico")).convert("RGBA")
            return img.resize((64, 64), PILImage.Resampling.LANCZOS)
        except Exception:
            img = PILImage.new("RGBA", (64, 64), (0, 0, 0, 0))
            d = PILImageDraw.Draw(img)
            d.rounded_rectangle((2, 2, 62, 62), radius=14, fill=(18, 18, 26, 255))
            d.rounded_rectangle((12, 17, 52, 24), radius=3, fill=(0, 255, 136, 255))
            d.rounded_rectangle((12, 29, 44, 36), radius=3, fill=(0, 255, 136, 210))
            d.rounded_rectangle((12, 41, 36, 48), radius=3, fill=(0, 255, 136, 150))
            return img

    TRAY_AVAILABLE = True
except Exception:
    TRAY_AVAILABLE = False

# ---------------------------------------------------------------------------
# Resource paths (works from source AND from a PyInstaller one-file bundle)
# ---------------------------------------------------------------------------
def resource_path(name):
    base = getattr(sys, "_MEIPASS", None)
    if base:
        return os.path.join(base, name)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), name)


# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
def _default_config_path():
    if not IS_WIN:
        return os.path.join(_pl.config_dir(), "config.json")
    if getattr(sys, "frozen", False):
        appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
        folder = os.path.join(appdata, "Liwer")
        try:
            os.makedirs(folder, exist_ok=True)
        except Exception:
            pass
        target = os.path.join(folder, "config.json")
        old = os.path.join(appdata, "LyricsEverywhere", "config.json")
        if not os.path.exists(target) and os.path.exists(old):
            try:
                with open(old, "r", encoding="utf-8") as src:
                    content = src.read()
                with open(target, "w", encoding="utf-8") as dst:
                    dst.write(content)
            except Exception:
                pass
        bundled = resource_path("config.json")
        if not os.path.exists(target) and os.path.exists(bundled):
            try:
                with open(bundled, "r", encoding="utf-8") as src:
                    content = src.read()
                with open(target, "w", encoding="utf-8") as dst:
                    dst.write(content)
            except Exception:
                pass
        return target
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")


CONFIG_FILE = _default_config_path()
# Playback lands words 120ms early so the Word Drop is visible, but the slider
# stays at 0 so other users see a neutral offset.
HIDDEN_PLAYBACK_OFFSET_MS = -120
DEFAULT_CONFIG = {
    "font_family": UI_FONT,
    "font_size": 14,
    "font_weight": "bold",
    "plain_font_size": 10,
    "show_plain_line": True,
    "plain_line_mode": "All languages",  # "CJK only", "Translate → Indonesian", "Translate → English"
    "plain_line_theme": "Dark",  # "Light" (white on black outline) or "Dark"
    "main_script": "Original",  # main lyric text: "Original" or "Romanized (Latin)"
    "language": "English",  # or "Bahasa Indonesia"
    "opacity": 0.98,
    "position_x": 16,  # 16px from the left edge of the screen
    "position_y": 16,  # 16px from the top edge of the screen
    "max_width": 2000,  # capped to the work area; long lines stay full-size
    "show_track_info": True,
    "click_through": True,
    "lyrics_offset_ms": 0,  # slider value; HIDDEN_PLAYBACK_OFFSET_MS is applied at playback
    # Per-song offsets win over the global one: keyed "artist|title", lower-cased.
    "song_offsets_ms": {},
    "betterlyrics_enabled": True,   # word-synced TTML source (Metrolist's first provider)
    "betterlyrics_first": False,    # keep LRCLIB first; BetterLyrics is a fallback
    "betterlyrics_api_key": "",     # optional; uncached songs may need one
    "random_colors": True,
    "default_color": "#00FF88",
    "animation_style": "Slide up",
    "animation_speed": 12,
    "auto_dodge": False,
    "show_control_panel": True,
    "friends": {},  # name -> last shared {"title", "artist", "line"}
    "chats": {},    # name -> [{"from", "text"}] (local only, no server)
    "ui_theme": "Light",  # Settings / control panel palette ("Light", "Mono" or "Dark")
}

# Display-only translations. Config values (animation style, plain-line mode)
# stay in English internally; the UI translates labels and maps them back.
UI_TEXT_ID = {
    "Control panel": "Panel kontrol",
    "Play": "Putar",
    "Friends": "Teman",
    "Settings / Opacity": "Pengaturan / Opasitas",
    "Toggle Random Colors": "Ganti warna acak",
    "Toggle Plain Line": "Tampilkan/sembunyikan baris polos",
    "Reset offset": "Atur ulang offset",
    "Settings": "Pengaturan",
    "APPEARANCE": "TAMPILAN",
    "Opacity": "Opasitas",
    "Font size": "Ukuran font",
    "Plain line size": "Ukuran baris polos",
    "Language": "Bahasa",
    "English": "Inggris",
    "Default color": "Warna bawaan",
    "Color": "Warna",
    "Pick lyric color": "Pilih warna lirik",
    "Pick": "Pilih",
    "Theme": "Tema",
    "Window theme": "Tema jendela",
    "Hide / Show": "Sembunyikan / Tampilkan",
    "Min. tray": "Min. tray",
    "BEHAVIOR": "PERILAKU",
    "Random colors each track": "Warna acak tiap lagu",
    "Show artist / title card": "Tampilkan kartu artis / judul",
    "Show plain line above lyrics": "Tampilkan baris polos di atas lirik",
    "Light": "Terang",
    "Mono": "Hitam-Putih",
    "Dark": "Gelap",
    "Plain line theme": "Tema baris polos",
    "Main lyric text": "Teks lirik utama",
    "Original": "Asli",
    "Romanized (Latin)": "Romanisasi (Latin)",
    "Plain line languages": "Bahasa baris polos",
    "All languages": "Semua bahasa",
    "CJK only": "Hanya CJK",
    CJK_ONLY_HINT: "CJK hanya menampilkan baris polos untuk lirik Mandarin/Jepang/Korea; baris Latin disembunyikan.",
    "Translate → Indonesian": "Terjemahkan → Indonesia",
    "Translate → English": "Terjemahkan → Inggris",
    "Click-through (drag)": "Klik-tembus (geser)",
    "Auto-dodge other windows": "Hindari jendela lain",
    "Slide up": "Geser atas",
    "Slide down": "Geser bawah",
    "Slide left": "Geser kiri",
    "Slide right": "Geser kanan",
    "Bounce": "Memantul",
    "Typewriter": "Mesin tik",
    "Fade": "Memudar",
    "Scramble": "Acak huruf",
    "Word Drop": "Kata berjatuhan",
    "None": "Tidak ada",
    "Animation": "Animasi",
    "Animation speed": "Kecepatan animasi",
    "Lyrics offset (ms)": "Offset lirik (ms)",
    "POSITION": "POSISI",
    "Top-left": "Kiri atas",
    "Center top": "Tengah atas",
    "Center bottom": "Tengah bawah",
    "Minimize": "Minimalkan",
    "Close": "Tutup",
    "No music playing": "Tidak ada musik diputar",
    "Play / Pause": "Putar / Jeda",
    "Skip track": "Lagu berikutnya",
    "Hide / Show overlay": "Sembunyikan / Tampilkan overlay",
    "Minimize to tray": "Minimalkan ke tray",
    "Quit": "Keluar",
    "Show this panel on startup": "Tampilkan panel ini saat mulai",
    "Add friend": "Tambah teman",
    "Remove": "Hapus",
    "Send current track": "Kirim lagu ini",
    "Copy title": "Salin judul",
    "Send": "Kirim",
    "Chat is stored locally on this device.": "Chat disimpan lokal di perangkat ini.",
    "No friends yet": "Belum ada teman",
    "Add a name above to start chatting.": "Tambahkan nama di atas untuk mulai chat.",
    "Same song as you!": "Lagu yang sama kayak lu!",
    "Same artist": "Artis yang sama",
    "No shared track yet": "Belum ada lagu yang dikirim",
    "Play a song first": "Putar lagu dulu",
    "You": "Kamu",
    "Open control panel": "Buka panel kontrol",
    "Show / Hide lyrics": "Tampilkan / Sembunyikan lirik",
    "Quit Liwer": "Keluar dari Liwer",
    "♪ No lyrics found": "♪ Lirik tidak ditemukan",
}

PLAIN_LINE_MODES = ["All languages", "CJK only", "Translate → Indonesian",
                    "Translate → English"]
# Main (animated) lyric: keep the original script, or show the Latin reading of
# kanji / hanzi / hangul (romaji, pinyin, romanized hangul) so you can sing along.
MAIN_SCRIPT_MODES = ["Original", "Romanized (Latin)"]
MAIN_ROMAJI_WAIT_S = 0.6  # max wait for a reading before falling back to the original
_MAIN_ROMAJI_SEM = threading.Semaphore(3)  # don't hammer the reading endpoint
PLAIN_THEMES = {
    "Light": {"fill": "#FFFFFF", "fade": "#D8D8E0", "outline": "#000000"},
    "Dark": {"fill": "#A0A0A0", "fade": "#5A5A5A", "outline": "#000000"},
}
TRANSLATE_MODES = {"Translate → Indonesian": "id", "Translate → English": "en"}
PLAIN_COLOR = PLAIN_THEMES["Light"]["fill"]  # kept for older probes
PLAIN_Y = 10  # slightly higher than before; still clear of the drop path
LYRIC_Y = 40  # closer to the plain line; 44 left too much air under other fonts
PLAIN_FADE_START = PLAIN_THEMES["Light"]["fade"]
PLAIN_FADE_STEPS = 3
PLAIN_FADE_DELAY = 8  # ~24ms total: settled before the main lyric finishes arriving
WD_FALL_START = -8  # px above rest; -22 used to cross into the plain line
PANEL_FONT = UI_FONT
PANEL_TITLE_FONT = (PANEL_FONT, 12, "bold")
PANEL_BTN_PRIMARY = (PANEL_FONT, 10, "bold")  # Settings / Play-Pause / Skip
PANEL_BTN_SECONDARY = (PANEL_FONT, 10)
WD_LEAD_MS = 150  # Word Drop lead: words land later; 0 was too fast
# The drop takes ~130ms to land, so start it a bit EARLY: the word then lands on
# the beat instead of trailing it (this removes most of the manual offset nudging).
WD_ANIM_COMP_MS = 70
# Latin-script lines (English, etc.) ran ~100ms late in Word Drop while Japanese
# was spot on, so a global offset can't fix it. Reveal Latin words this much
# earlier; override with cfg["wd_latin_early_ms"].
WD_LATIN_EARLY_MS = 100
WD_DEFAULT_MS_PER_SYLLABLE = 250.0  # used until a song's own pace is measured
WD_TAIL_MS = 150  # held note / instrumental at the end of the line
# LRCLIB often leaves 6-10s between lines while the vocal is much shorter.
# 900ms/word spread a 10-word line over 9s and trailed the singer badly.
WD_MAX_WORD_MS = 450  # (kept for old configs; pace is now measured per song)

# Scramble: time-based so it looks the same at any frame rate.
SCRAMBLE_MIN_MS = 350       # shortest total scramble time
SCRAMBLE_MS_PER_STEP = 45   # total = animation_speed * this (12 -> 540ms)
SCRAMBLE_REROLL_MS = 55     # glyphs change this often (every 16ms was flicker)


def main_romanized(cfg):
    """True when the main lyric should be drawn as its Latin reading."""
    return (cfg or {}).get("main_script", "Original") == "Romanized (Latin)"


def plain_theme(cfg):
    name = (cfg or {}).get("plain_line_theme", "Dark")
    return PLAIN_THEMES.get(name, PLAIN_THEMES["Dark"])
ANIMATION_STYLES = [
    "Slide up", "Slide down", "Slide left", "Slide right",
    "Bounce", "Typewriter", "Fade", "Scramble", "Word Drop", "None",
]


def tr(text, cfg=None):
    """Translate a display string when the app language is Bahasa Indonesia."""
    if (cfg or {}).get("language") == "Bahasa Indonesia":
        text = UI_TEXT_ID.get(text, text)
    if text in ("Bounce", "Word Drop", "Memantul", "Kata berjatuhan"):
        text += " (recommend)"  # label only: _untr keeps the stored config value
    return text


FONT_CHOICES = [
    "Segoe UI Variable Text",
    "Bahnschrift",
    "Trebuchet MS",
    "Calibri",
    "Arial",
    "Consolas",
]
if not IS_WIN:
    FONT_CHOICES = list(_pl.LINUX_FONT_CHOICES)

# Scramble animation: characters that churn before settling into place.
SCRAMBLE_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!@#$%^&*?"
# Map UI font names -> Windows font files (for the tilted PIL-rendered text).
_SCRAMBLE_FONT_FILES = {
    "Consolas": "consola.ttf",
    "Segoe UI Variable Text": "segoeui.ttf",
    "Bahnschrift": "bahnschrift.ttf",
    "Trebuchet MS": "trebuc.ttf",
    "Calibri": "calibri.ttf",
    "Arial": "arial.ttf",
}
_PIL_BOLD_FILES = {
    "consola.ttf": "consolab.ttf",
    "segoeui.ttf": "seguisb.ttf",
    "trebuc.ttf": "trebucbd.ttf",
    "calibri.ttf": "calibrib.ttf",
    "arial.ttf": "arialbd.ttf",
}
# PIL has no Tk-style font linking: a Latin face draws CJK as tofu boxes.
# Fall back to a Windows CJK face when the lyric needs one.
_CJK_FONT_PAIRS = {
    "ja": (("YuGothM.ttc", "YuGothB.ttc"), ("msgothic.ttc", "msgothic.ttc")),
    "ko": (("malgun.ttf", "malgunbd.ttf"),),
    "zh": (("msyh.ttc", "msyhbd.ttc"), ("YuGothM.ttc", "YuGothB.ttc")),
}


def _song_offset_key(artist, title):
    return f"{artist or ''}|{title or ''}".strip().lower()


def _current_track(overlay):
    media = getattr(overlay, "media", None)
    return (media.get() or {}) if media else {}


def _offset_for_track(cfg, artist, title, include_hidden_default=True):
    """Saved per-song offset, then the global value (plus the hidden lead at playback)."""
    saved = cfg.get("song_offsets_ms") or {}
    key = _song_offset_key(artist, title)
    if key in saved:
        try:
            return int(saved[key])
        except (TypeError, ValueError):
            pass
    base = int(cfg.get("lyrics_offset_ms", 0) or 0)
    return base + HIDDEN_PLAYBACK_OFFSET_MS if include_hidden_default else base


def _font_script(text):
    text = text or ""
    if re.search(r"[\u3040-\u30ff]", text):
        return "ja"
    if re.search(r"[\uac00-\ud7af]", text):
        return "ko"
    if re.search(r"[\u3400-\u9fff\uf900-\ufaff\uff00-\uffef]", text):
        return "zh"
    return ""


_KAKASI = None
_OFFLINE_LOCK = threading.Lock()


def _offline_reading(text, script):
    """Offline reading via pykakasi / pypinyin / korean-romanizer, if installed.

    Instant and works without internet:
        pip install pykakasi pypinyin korean-romanizer
    """
    global _KAKASI
    try:
        with _OFFLINE_LOCK:
            if script == "ja":
                import pykakasi
                if _KAKASI is None:
                    _KAKASI = pykakasi.kakasi()
                parts = [i.get("hepburn") or i.get("orig", "") for i in _KAKASI.convert(text)]
                return " ".join(p for p in parts if p).strip() or None
            if script == "zh":
                from pypinyin import lazy_pinyin
                return " ".join(lazy_pinyin(text)).strip() or None
            if script == "ko":
                from korean_romanizer.romanizer import Romanizer
                return Romanizer(text).romanize().strip() or None
    except Exception:
        pass
    return None


def _google_reading(data):
    """Pull the source-text transliteration out of a translate_a/single reply.

    With dt=t&dt=rm it is the last entry of data[0]: [null, null, <target
    translit>, <SOURCE translit>]. (The old code read data[1][3], which is empty
    for this request, so no reading was ever found.)
    """
    try:
        for item in reversed(data[0] or []):
            if (isinstance(item, list) and len(item) >= 4
                    and isinstance(item[3], str) and item[3].strip()):
                return item[3].strip()
        legacy = (data[1] or [None, None, None, None])[3]
        if isinstance(legacy, str) and legacy.strip():
            return legacy.strip()
    except Exception:
        pass
    return None


def get_romaji(text):
    """Reading of a CJK line (romaji / romanized hangul / pinyin), cached."""
    text = (text or "").strip()
    script = _font_script(text)
    if not text or not script:
        return None
    if text in _ROMAJI_CACHE:
        return _ROMAJI_CACHE[text]
    reading = _offline_reading(text, script)
    if reading and reading != text:
        _ROMAJI_CACHE[text] = reading
        return reading
    lang = {"ja": "ja", "ko": "ko", "zh": "zh-CN"}[script]
    tail = "&sl=" + lang + "&tl=en&dt=t&dt=rm&q=" + quote(text)
    endpoints = (
        "https://translate.googleapis.com/translate_a/single?client=gtx" + tail,
        "https://translate.google.com/translate_a/single?client=at" + tail,
    )
    for attempt in range(2):
        for url in endpoints:
            try:
                reading = _google_reading(http_get(url, timeout=3))
            except Exception:
                reading = None
            if reading and reading != text:
                _ROMAJI_CACHE[text] = reading
                return reading
        if attempt == 0:
            time.sleep(0.2)
    return None

# Aesthetic modern color palette
LYRIC_COLORS = [
    "#00FF88",  # Mint Green
    "#38EF7D",  # Emerald Mint
    "#00E5FF",  # Electric Cyan
    "#70D6FF",  # Sky Blue
    "#FF70A6",  # Rose Pink
    "#FF5252",  # Coral Red
    "#FFD166",  # Warm Gold
    "#E0AAFF",  # Soft Lavender
    "#06D6A0",  # Teal Mint
    "#FF9F1C",  # Amber Sunset
    "#48CAE4",  # Ice Blue
    "#C77DFF",  # Violet
]

def load_config():
    cfg = dict(DEFAULT_CONFIG)
    try:
        if os.path.exists(CONFIG_FILE):
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                user = json.load(f)
            cfg.update(user)
            if not IS_WIN:  # nama font Windows-only -> alias fontconfig
                win_only = {"Segoe UI Variable Text": "Sans", "Segoe UI": "Sans",
                            "Bahnschrift": "Sans", "Trebuchet MS": "Sans",
                            "Calibri": "Sans", "Arial": "Sans", "Consolas": "Monospace"}
                cfg["font_family"] = win_only.get(cfg.get("font_family"), cfg.get("font_family"))
            if cfg.get("plain_line_mode") == "EN → Indonesian":  # old setting name
                cfg["plain_line_mode"] = "Translate → Indonesian"
    except Exception:
        pass
    return cfg

def save_config(cfg):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
    except Exception:
        pass

def random_color(exclude=None):
    choices = [c for c in LYRIC_COLORS if c != exclude] if exclude else LYRIC_COLORS
    return random.choice(choices)

def blend_color(start, end, t):
    try:
        start = start.lstrip("#")
        end = end.lstrip("#")
        sr, sg, sb = (int(start[i:i + 2], 16) for i in (0, 2, 4))
        er, eg, eb = (int(end[i:i + 2], 16) for i in (0, 2, 4))
        return "#{:02X}{:02X}{:02X}".format(
            int(sr + (er - sr) * t),
            int(sg + (eg - sg) * t),
            int(sb + (eb - sb) * t),
        )
    except Exception:
        return end

# ---------------------------------------------------------------------------
# LRCLIB - fetch synced lyrics
# ---------------------------------------------------------------------------
_lyrics_cache = {}


def spread_plain_lyrics(text, duration_sec=0):
    """Plain lyrics have no timestamps; distribute them across the song.

    Giving every line time=0 pins the overlay on the last line forever.
    """
    lines = [ln.strip() for ln in (text or "").split("\n") if ln.strip()]
    if not lines:
        return None
    dur_ms = max(1000, int(duration_sec * 1000))
    step = dur_ms / len(lines)
    return [{"time": int(i * step), "text": ln} for i, ln in enumerate(lines)]


# A candidate whose length differs more than this is another version/another
# song: its timestamps would be off, so it is rejected instead of used.
LYRICS_DURATION_TOL_S = 5.0
_TITLE_NOISE = re.compile(
    r"\s*[\(\[（【][^\)\]）】]*?(ver\.?|version|remaster\w*|feat\.?|ft\.?|official|video|"
    r"\bmv\b|lyrics?|live|edit|mix|album|single|instrumental|audio|visualizer)"
    r"[^\)\]）】]*[\)\]）】]", re.I)


def _title_variants(title):
    """Original title first, then cleaned forms ("衝撃(album ver.) - Shogeki(album
    ver.)" -> "衝撃 - Shogeki" -> "衝撃", "Shogeki"); at most 4."""
    out = []

    def add(v):
        v = re.sub(r"\s+", " ", v or "").strip(" -–—")
        if v and v not in out:
            out.append(v)

    title = (title or "").strip()
    add(title)
    clean = _TITLE_NOISE.sub("", title)
    clean = re.sub(r"\s+[-–—]\s+(remaster\w*|live|.*version).*$", "", clean, flags=re.I)
    add(clean)
    parts = re.split(r"\s+[-–—]\s+", clean)
    if len(parts) > 1:
        for part in parts:
            add(part)
    return out[:4]


def _rank_by_duration(items, get_sec, duration_sec, tol=LYRICS_DURATION_TOL_S):
    """Drop candidates whose length is off by more than tol; closest first.
    Unknown lengths stay usable but rank after verified ones."""
    ranked = []
    for item in items:
        sec = get_sec(item)
        if duration_sec > 0 and sec:
            diff = abs(sec - duration_sec)
            if diff > tol:
                continue
        else:
            diff = tol
        ranked.append((diff, item))
    ranked.sort(key=lambda pair: pair[0])
    return [item for _diff, item in ranked]


def _synced_lines(lrc_text):
    """Parsed lines, or None if it isn't really synced (e.g. a one-line '♪ instrumental')."""
    lines = parse_lrc(lrc_text) if lrc_text else None
    return lines if lines and len(lines) >= 3 else None


def _lrclib_fetch(variants, artist, album, duration_sec, deadline):
    """(synced lines or None, plain-lyrics fallback or None)."""
    best_plain = [None]

    def take(item):
        if not isinstance(item, dict) or item.get("instrumental"):
            return None
        lines = parse_lrc(item.get("syncedLyrics") or "")
        if lines:
            return lines
        plain = item.get("plainLyrics") or ""
        if plain and best_plain[0] is None:
            best_plain[0] = spread_plain_lyrics(plain, duration_sec)
        return None

    # 1) exact lookups. The album tag is only sent with the untouched title:
    #    "(album ver.)" style album names are what made /get miss before.
    for i, v in enumerate(variants):
        if time.monotonic() > deadline:
            break
        params = f"track_name={quote(v)}&artist_name={quote(artist)}"
        if album and i == 0:
            params += f"&album_name={quote(album)}"
        if duration_sec > 0:
            params += f"&duration={int(duration_sec)}"
        try:
            got = take(http_get("https://lrclib.net/api/get?" + params, timeout=5))
            if got:
                return got, best_plain[0]
        except Exception:
            pass

    # 2) searches, but only accept a result of the right length
    queries = []
    for v in variants[:3]:
        queries.append(f"track_name={quote(v)}&artist_name={quote(artist)}")
        queries.append(f"q={quote((artist + ' ' + v).strip())}")
    queries.append(f"q={quote(variants[0])}")
    seen = set()
    want_artist = {w for w in re.findall(r"[a-z0-9]+", (artist or "").lower()) if len(w) > 1}
    for qi, q in enumerate(queries):
        if time.monotonic() > deadline:
            break
        try:
            items = http_get("https://lrclib.net/api/search?" + q, timeout=5)
        except Exception:
            continue
        if not isinstance(items, list):
            continue
        # Artist queries get a looser length check; the title-only fallback must
        # still name the same artist or it grabs a different song with that title.
        tol = LYRICS_DURATION_TOL_S * 3 if qi < len(queries) - 1 else LYRICS_DURATION_TOL_S
        for item in _rank_by_duration(
                items, lambda it: float(it.get("duration") or 0), duration_sec, tol):
            if qi == len(queries) - 1 and artist:
                got_artist = {w for w in re.findall(
                    r"[a-z0-9]+", (item.get("artistName") or "").lower()) if len(w) > 1}
                if not (want_artist & got_artist):
                    continue
            if item.get("id") in seen:
                continue
            seen.add(item.get("id"))
            got = take(item)
            if got:
                return got, best_plain[0]
    return None, best_plain[0]


def _fetch_netease(variants, artist, duration_sec):
    """Synced lyrics from NetEase Cloud Music (no key). Result is length-checked."""
    headers = {"Referer": "https://music.163.com/",
               "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    try:
        for v in variants[:2]:
            kw = (v + " " + artist).strip()
            data = http_get(
                "https://music.163.com/api/search/get/web?csrf_token=&hlpretag="
                "&hlposttag=&type=1&offset=0&total=true&limit=8&s=" + quote(kw),
                timeout=5, headers=headers)
            songs = (data.get("result") or {}).get("songs") or []
            for song in _rank_by_duration(
                    songs, lambda x: float(x.get("duration") or x.get("dt") or 0) / 1000,
                    duration_sec)[:2]:
                lyr = http_get(
                    "https://music.163.com/api/song/lyric?lv=1&kv=1&tv=-1&id="
                    + str(song.get("id")), timeout=5, headers=headers)
                lines = _synced_lines((lyr.get("lrc") or {}).get("lyric"))
                if lines:
                    return lines
    except Exception:
        pass
    return None


def _fetch_kugou(variants, artist, duration_sec):
    """Synced lyrics from KuGou (no key). Result is length-checked."""
    try:
        for v in variants[:2]:
            kw = (artist + " - " + v).strip(" -") if artist else v
            data = http_get(
                "https://lyrics.kugou.com/search?ver=1&man=yes&client=pc&hash="
                f"&duration={int(duration_sec * 1000)}&keyword=" + quote(kw), timeout=5)
            for cand in _rank_by_duration(
                    data.get("candidates") or [],
                    lambda c: float(c.get("duration") or 0) / 1000, duration_sec)[:2]:
                dl = http_get(
                    "https://lyrics.kugou.com/download?ver=1&client=pc&fmt=lrc&charset=utf8"
                    f"&id={cand.get('id')}&accesskey={cand.get('accesskey')}", timeout=5)
                text = base64.b64decode(dl.get("content") or "").decode("utf-8-sig", "replace")
                lines = _synced_lines(text)
                if lines:
                    return lines
    except Exception:
        pass
    return None


# --- BetterLyrics (Apple-style TTML, word/syllable timing) -----------------
# Same source Metrolist tries first. Endpoint/params per the BetterLyrics API docs:
#   GET /getLyrics?s=<song>&a=<artist>&al=<album>&d=<seconds>  ->  {"ttml": "..."}
# Uncached songs may need an API key; put it in config as "betterlyrics_api_key".
# Keys are not issued to new users, so lrc.red (the upstream that fills that
# cache, and a keyless provider inside Metrolist) is queried directly below.
_BL_HOSTS = ("https://lyrics-api.boidu.dev", "https://api.betterlyrics.org")


def _http_get_text(url, timeout=4, headers=None):
    import urllib.request
    req = urllib.request.Request(
        url, headers={"User-Agent": "Liwer/1.0", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def _ttml_time(value):
    """TTML clock value ("1:02.345", "12.5s", "800ms", "00:01:02.3") -> ms or None."""
    v = (value or "").strip().lower()
    if not v:
        return None
    try:
        if v.endswith("ms"):
            ms = float(v[:-2])
        elif v.endswith("s"):
            ms = float(v[:-1]) * 1000
        elif v.endswith("m"):
            ms = float(v[:-1]) * 60000
        elif v.endswith("h"):
            ms = float(v[:-1]) * 3600000
        elif ":" in v:
            ms = 0.0
            for part in v.split(":"):
                ms = ms * 60 + float(part)
            ms *= 1000
        else:
            ms = float(v) * 1000
    except ValueError:
        return None
    return int(ms) if ms >= 0 and math.isfinite(ms) else None


def parse_ttml(text):
    """TTML -> Liwer lines with per-word times. Translation / transliteration /
    background-vocal spans are skipped. None if nothing usable."""
    import xml.etree.ElementTree as ET
    try:
        root = ET.fromstring((text or "").lstrip("\ufeff").strip())
    except ET.ParseError:
        return None
    local = lambda tag: tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""

    def role(el):
        for k, val in el.attrib.items():
            if k.rsplit("}", 1)[-1] == "role":
                return val
        return ""

    lines = []
    for p in root.iter():
        if local(p.tag) != "p":
            continue
        tokens = []  # [text, time, space_after]

        def walk(el):
            for child in el:
                if local(child.tag) != "span" or role(child) in (
                        "x-translation", "x-transliteration", "x-bg"):
                    if child.tail and tokens and child.tail.isspace():
                        tokens[-1][2] = True
                    continue
                if any(local(c.tag) == "span" for c in child):
                    walk(child)
                else:
                    t = "".join(child.itertext())
                    if t.strip():
                        tokens.append([t.strip(), _ttml_time(child.get("begin")),
                                       t[-1:].isspace()])
                if child.tail and tokens and child.tail.isspace():
                    tokens[-1][2] = True

        walk(p)
        if tokens:
            words, cur, cur_t = [], "", None
            for tok_text, tok_time, space_after in tokens:
                cur += tok_text
                if cur_t is None:
                    cur_t = tok_time
                if space_after:
                    words.append((cur, cur_t))
                    cur, cur_t = "", None
            if cur:
                words.append((cur, cur_t))
            clean = " ".join(w for w, _t in words)
            line_t = _ttml_time(p.get("begin"))
            if line_t is None:
                line_t = next((t for _w, t in words if t is not None), None)
            if not clean or line_t is None:
                continue
            line = {"time": line_t, "text": clean}
            if all(t is not None for _w, t in words):
                line["words"] = [{"time": t, "text": w} for w, t in words]
            lines.append(line)
        else:
            clean = re.sub(r"\s+", " ", "".join(p.itertext())).strip()
            line_t = _ttml_time(p.get("begin"))
            if clean and line_t is not None:
                lines.append({"time": line_t, "text": clean})
    lines.sort(key=lambda x: x["time"])
    return lines if len(lines) >= 4 else None


def _fetch_betterlyrics(variants, artist, album, duration_sec, api_key=""):
    """Word-synced lines from BetterLyrics, or None. Length-checked so a remix /
    wrong version is rejected instead of shown out of sync."""
    headers = {"X-API-Key": api_key} if api_key else {}
    try:
        for v in variants[:2]:
            q = "s=" + quote(v) + "&a=" + quote(artist or "")
            if album:
                q += "&al=" + quote(album)
            if duration_sec > 0:
                q += "&d=" + str(int(duration_sec))
            for host in _BL_HOSTS:
                try:
                    body = _http_get_text(host + "/getLyrics?" + q, timeout=4,
                                          headers=headers)
                except Exception:
                    continue
                ttml = body
                try:
                    data = json.loads(body)
                    ttml = data.get("ttml") if isinstance(data, dict) else ""
                except ValueError:
                    pass  # raw XML body
                lines = parse_ttml(ttml or "")
                if not lines:
                    continue
                if duration_sec > 0:
                    last = lines[-1]["time"] / 1000.0
                    if last > duration_sec + 3 or last < duration_sec * 0.35:
                        continue
                return lines
    except Exception:
        pass
    return None


def _fetch_lrcred(variants, artist, duration_sec):
    """Word-synced TTML straight from lrc.red (Metrolist's keyless upstream)."""
    def words(s):
        return {w for w in re.findall(r"[^\W_]+", (s or "").casefold(), re.UNICODE)
                if len(w) > 1}

    try:
        for v in variants[:2]:
            want_title, want_artist = words(v), words(artist)
            data = http_get("https://lrc.red/api/v1?q=" + quote((v + " " + artist).strip()),
                            timeout=4)
            cands = []
            for r in data.get("results") or []:
                dur = float(r.get("duration") or 0)
                if duration_sec > 0 and dur and abs(dur - duration_sec) > LYRICS_DURATION_TOL_S * 3:
                    continue
                if not (want_title & words(r.get("track_name"))):
                    continue
                if want_artist and not (want_artist & words(r.get("artist_name"))):
                    continue
                url = r.get("lyricsUrl") or ""
                if not url.startswith("https://lrc.red/"):
                    continue
                cands.append((r.get("timing_type") != "word", abs(dur - duration_sec), url))
            for _line, _diff, url in sorted(cands)[:3]:
                lines = parse_ttml(_http_get_text(url, timeout=4))
                if not lines:
                    continue
                if duration_sec > 0:
                    last = lines[-1]["time"] / 1000.0
                    if last > duration_sec + 3 or last < duration_sec * 0.35:
                        continue
                return lines
    except Exception:
        pass
    return None


def fetch_lyrics(title, artist, album="", duration_sec=0, force=False):
    key = f"{artist}|{title}"
    cached = _lyrics_cache.get(key)
    if cached and not force:
        return cached

    from concurrent.futures import ThreadPoolExecutor
    variants = _title_variants(title) or [title or ""]
    deadline = time.monotonic() + 9.0
    pool = ThreadPoolExecutor(max_workers=4)
    # All sources are asked at once. lrc.red gives real word timing without a key
    # (Metrolist's own upstream); BetterLyrics stays an optional fallback because
    # uncached queries need a key nobody can get right now.
    cfg = load_config()
    use_bl = bool(cfg.get("betterlyrics_enabled", True))
    f_lr = pool.submit(_fetch_lrcred, variants, artist, duration_sec)
    f_lrc = pool.submit(_lrclib_fetch, variants, artist, album, duration_sec, deadline)
    f_net = pool.submit(_fetch_netease, variants, artist, duration_sec)
    f_kug = pool.submit(_fetch_kugou, variants, artist, duration_sec)
    f_bl = (pool.submit(_fetch_betterlyrics, variants, artist, album, duration_sec,
                        str(cfg.get("betterlyrics_api_key", "") or ""))
            if use_bl else None)

    def wait(fut, default=None):
        try:
            return fut.result(timeout=max(0.1, deadline - time.monotonic() + 1.0))
        except Exception:
            return default

    result = None
    bl = wait(f_bl) if f_bl else None
    bl_latin = bool(bl) and not any(_font_script(ln["text"]) for ln in bl[:8])
    lr = wait(f_lr)
    synced, plain = wait(f_lrc, (None, None))
    if bl_latin and cfg.get("betterlyrics_first", True):
        result = bl
    elif lr:
        result = lr
    elif synced:
        result = synced
    else:
        result = wait(f_net) or wait(f_kug) or bl or plain  # unsynced text is the last resort
    pool.shutdown(wait=False)

    # Never cache failure: a network hiccup must not stick forever.
    if result:
        _lyrics_cache[key] = result
    return result

_LRC_INLINE_TIME = re.compile(r"<(\d+):(\d+)\.(\d+)>")


def parse_lrc(lrc_text):
    lines = []
    for line in lrc_text.split("\n"):
        m = re.match(r"\[(\d+):(\d+)\.(\d+)\]\s*(.*)", line.strip())
        if not m:
            continue
        mins, secs, ms_part, text = m.groups()
        ms = int(ms_part)
        if len(ms_part) == 2:
            ms *= 10
        elif len(ms_part) == 1:
            ms *= 100
        time_ms = int(mins) * 60000 + int(secs) * 1000 + ms

        # Enhanced LRC carries <mm:ss.xx> marks; Word Drop follows the singer
        # instead of guessing. Marks may split one word into syllables, so group
        # segments back into words using the whitespace between them.
        marks = list(_LRC_INLINE_TIME.finditer(text))
        words = []
        if marks:
            pieces, current, current_time, spaced = [], "", None, False
            for i, mark in enumerate(marks):
                end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
                raw = text[mark.end():end]
                piece = raw.strip()
                if not piece:
                    spaced = True  # an empty mark still ends the previous word
                    continue
                if current and (spaced or raw[:1].isspace()):
                    pieces.append((current, current_time))
                    current, current_time = "", None
                current += piece
                if current_time is None:
                    wm, ws, wfrac = mark.groups()
                    wms = int(wfrac)
                    if len(wfrac) == 2:
                        wms *= 10
                    elif len(wfrac) == 1:
                        wms *= 100
                    current_time = int(wm) * 60000 + int(ws) * 1000 + wms
                spaced = raw[-1:].isspace()
            if current:
                pieces.append((current, current_time))
            clean = " ".join(word for word, _t in pieces)
            words = [{"time": t, "text": word} for word, t in pieces if t is not None]
        else:
            clean = re.sub(r"\s+", " ", text).strip()
        if not clean:
            continue
        line = {"time": time_ms, "text": clean}
        if words and len(words) == len(clean.split()):
            line["words"] = words
        lines.append(line)
    lines.sort(key=lambda x: x["time"])
    return lines if lines else None


# ---------------------------------------------------------------------------
# Word Drop timing (used when the lyric source has no per-word stamps)
# ---------------------------------------------------------------------------
_V = "aeiouAEIOU\u00e0-\u00e5\u00e8-\u00ef\u00f2-\u00f6\u00f9-\u00fd\u00ff"
# 'y' is a vowel only when it is not glued to another vowel ("sa-yang", "play").
_VOWEL_RE = re.compile("[" + _V + "]+[yY]?|(?<![" + _V + "])[yY](?![" + _V + "])")


def _is_cjk_char(ch):
    o = ord(ch)
    return (0x3040 <= o <= 0x30FF or 0x3400 <= o <= 0x9FFF
            or 0xAC00 <= o <= 0xD7AF or 0xF900 <= o <= 0xFAFF)


def count_syllables(word):
    """Rough syllable count. Singing time follows syllables, not letters:
    "I" is short, "everything" is long, a CJK character is one beat."""
    if not any(ch.isalnum() for ch in word):
        return 0
    cjk = sum(1 for ch in word if _is_cjk_char(ch))
    latin = "".join(" " if _is_cjk_char(ch) else ch for ch in word)
    groups = len(_VOWEL_RE.findall(latin))
    low = latin.lower().strip(".,!?;:\"')(")
    if groups > 1 and low.endswith("e") and not low.endswith(("le", "ee", "ie", "ye")):
        groups -= 1  # silent final e: "time", "love"
    if groups == 0 and any(ch.isalnum() for ch in latin):
        groups = 1  # "hmm", "shh", digits
    return max(1, cjk + groups)


def pause_weight(word):
    """Extra beats of silence after a word that ends a phrase."""
    w = word.rstrip("\"')]\u201d\u2019")
    if w.endswith(("...", "\u2026")):
        return 1.2
    if w.endswith((".", "!", "?", "\u3002", "\uff01", "\uff1f")):
        return 1.0
    if w.endswith((",", ";", ":", "\uff0c", "\u3001", "\u2014", "-")):
        return 0.5
    return 0.0


def estimate_ms_per_syllable(lyrics):
    """Measure the song's own sung pace from its densest lines.

    A line's gap includes silence, so the true pace is the FAST end of the
    distribution: take a low percentile of gap/syllables over normal lines."""
    rates = []
    for i in range(len(lyrics) - 1):
        gap = lyrics[i + 1]["time"] - lyrics[i]["time"] - WD_TAIL_MS
        syll = sum(count_syllables(w) for w in lyrics[i]["text"].split())
        if syll >= 3 and 800 <= gap <= 7000:
            rates.append(gap / syll)
    if len(rates) < 3:
        return WD_DEFAULT_MS_PER_SYLLABLE
    rates.sort()
    rate = rates[int(len(rates) * 0.3)]
    return max(120.0, min(450.0, rate))


def word_start_times(words, line_time, next_time, ms_per_syll):
    """Estimated start time (ms) of each word, already shifted by the drop
    animation compensation. Words are weighted by syllables plus phrase pauses;
    the sung span is the pace-based estimate, never longer than the line gap."""
    if not words:
        return []
    weights = [max(0.4, count_syllables(w) + pause_weight(w)) for w in words]
    total = sum(weights)
    gap = next_time - line_time - WD_TAIL_MS
    span = max(1.0, min(float(gap), total * ms_per_syll))
    start = line_time + WD_LEAD_MS - WD_ANIM_COMP_MS
    times, acc = [], 0.0
    for weight in weights:
        times.append(int(start + span * acc / total))
        acc += weight
    return times

# ---------------------------------------------------------------------------
# Media Session Reader (PowerShell subprocess)
# ---------------------------------------------------------------------------
class MediaReader:
    def __init__(self):
        self.lock = threading.Lock()
        self.current = None
        self._received_at = 0.0
        self._proc = None
        self._thread = None
        self._running = False

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False
        if self._proc:
            try:
                self._proc.kill()
            except Exception:
                pass

    def get(self):
        with self.lock:
            # A dead/hung PowerShell child used to leave the last track dict
            # frozen here forever, so lyrics stayed on one line indefinitely.
            if not self.current or time.time() - self._received_at >= 8.0:
                return None
            data = dict(self.current)
            if data.get("playing"):
                # SMTC publishes every 200ms; age the snapshot so the 70ms UI
                # poll does not add another delay to each word reveal.
                pos = data.get("positionMs", 0) + (time.time() - self._received_at) * 1000
                dur = data.get("durationMs", 0)
                data["positionMs"] = int(min(pos, dur) if dur > 0 else pos)
            return data

    def _accept(self, data):
        """Store one parsed SMTC line, rejecting error/idle snapshots."""
        with self.lock:
            if (data.get("error") or
                    (data.get("playing") is False and not data.get("title"))):
                self.current = None
            else:
                self.current = data
                self._received_at = time.time()

    def _run(self):
        script = resource_path("media_session.ps1")
        # Absolute path so media detection still works if PATH is stripped/broken.
        system_root = os.environ.get("SystemRoot", r"C:\Windows")
        powershell = os.path.join(
            system_root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe"
        )
        if not os.path.exists(powershell):
            powershell = "powershell.exe"
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = subprocess.SW_HIDE
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        while self._running:
            try:
                self._proc = subprocess.Popen(
                    [powershell, "-NoProfile", "-NonInteractive",
                     "-ExecutionPolicy", "Bypass", "-File", script],
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    text=True, encoding="utf-8", bufsize=1,
                    startupinfo=startupinfo, creationflags=creationflags
                )
                for line in self._proc.stdout:
                    if not self._running:
                        break
                    line = line.strip()
                    if line.startswith("{"):
                        try:
                            data = json.loads(line)
                            self._accept(data)
                        except json.JSONDecodeError:
                            pass
            except Exception as e:
                print(f"[MediaReader] error: {e}", file=sys.stderr)
            finally:
                if self._proc:
                    try:
                        self._proc.kill()
                    except Exception:
                        pass
                self._proc = None
                # Do not keep serving a track snapshot from a process that just
                # died; the next update() will clear state and refetch on respawn.
                with self.lock:
                    self.current = None
            if self._running:
                time.sleep(5)

if not IS_WIN:
    MediaReader = _pl.MediaReader  # MPRIS via playerctl

# ---------------------------------------------------------------------------
# Win32 helpers
# ---------------------------------------------------------------------------
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080

def set_click_through(hwnd, enable=True):
    try:
        user32 = ctypes.windll.user32
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        if enable:
            style |= WS_EX_TRANSPARENT | WS_EX_LAYERED
        else:
            style &= ~WS_EX_TRANSPARENT
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
    except Exception:
        pass

def hide_from_taskbar(hwnd):
    try:
        user32 = ctypes.windll.user32
        style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        style |= WS_EX_TOOLWINDOW
        user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
    except Exception:
        pass


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


SPI_GETWORKAREA = 0x0030


def get_work_area(fallback_w=0, fallback_h=0):
    """Usable desktop area (excludes the taskbar)."""
    rect = RECT()
    try:
        if ctypes.windll.user32.SystemParametersInfoW(
            SPI_GETWORKAREA, 0, ctypes.byref(rect), 0
        ):
            return rect.left, rect.top, rect.right, rect.bottom
    except Exception:
        pass
    return 0, 0, fallback_w, fallback_h


_ENUMWINDOWS_PROC = (ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
                     if IS_WIN else None)


def get_occupied_rects(skip_hwnd=0):
    """Only the foreground window counts; windows behind it shouldn't move us."""
    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    if not hwnd or hwnd == skip_hwnd or not user32.IsWindowVisible(hwnd):
        return []
    if user32.IsIconic(hwnd):
        return []
    window_pid = ctypes.c_ulong()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(window_pid))
    if window_pid.value == os.getpid():
        return []
    skip_classes = (
        "Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
        "Windows.UI.Core.CoreWindow", "Windows.UI.Core.CoreWind",
        "CEF-OSC-WIDGET",
    )
    cls = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, cls, 256)
    if cls.value in skip_classes or user32.GetWindowTextLengthW(hwnd) == 0:
        return []
    rect = RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return []
    if rect.left < -1000 or rect.top < -1000:
        return []
    if rect.right - rect.left <= 80 or rect.bottom - rect.top <= 60:
        return []
    return [(rect.left, rect.top, rect.right, rect.bottom)]


def find_overlay_hwnd(w, h, title="Liwer"):
    """Find the visible overlay HWND (Tk ids can point at a nested/client HWND)."""
    user32 = ctypes.windll.user32
    match = [0]

    @_ENUMWINDOWS_PROC
    def callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        if n == 0:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        if buf.value != title:
            return True
        rect = RECT()
        if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            if (abs((rect.right - rect.left) - w) <= 2 and
                    abs((rect.bottom - rect.top) - h) <= 2):
                match[0] = hwnd
                return False
        return True

    try:
        user32.EnumWindows(callback, 0)
    except Exception:
        pass
    return match[0]


if not IS_WIN:
    set_click_through = _pl.set_click_through
    hide_from_taskbar = _pl.hide_from_taskbar
    get_work_area = _pl.get_work_area
    get_occupied_rects = _pl.get_occupied_rects

    def find_overlay_hwnd(w, h, title="Liwer"):
        return 0


def overlap_area(a, b):
    x = max(0, min(a[2], b[2]) - max(a[0], b[0]))
    y = max(0, min(a[3], b[3]) - max(a[1], b[1]))
    return x * y


# --- Smart auto-dodge: look at the real screen, not at window rectangles -------
# A maximized browser is one big rectangle, so "least overlap" can't tell its
# empty title bar from its text. Instead the desktop is screenshotted and every
# candidate spot is scored by how many text-like edges sit underneath it.
DODGE_MIN_BUSY = 0.015     # share of edge pixels under the overlay that means "text here"
DODGE_BETTER_RATIO = 0.6   # a new spot must be at least this much quieter than the current one
DODGE_COOLDOWN_S = 2.5     # after a move, stay put for a moment (no ping-pong)


def edges_from_image(shot, scale=2):
    """Black/white map of strong edges (text, borders, icons) from a screenshot."""
    from PIL import ImageFilter
    small = shot.convert("L").reduce(scale)
    return small.filter(ImageFilter.FIND_EDGES).point(lambda v: 255 if v > 28 else 0)


def grab_screen_edges():
    """(edge map, scale, origin_x, origin_y) of the whole desktop, or None."""
    if not IS_WIN:
        return _pl.grab_screen_edges(edges_from_image)
    try:
        from PIL import ImageGrab
        user32 = ctypes.windll.user32
        shot = ImageGrab.grab(all_screens=True)
        ox, oy = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)
        return edges_from_image(shot, 2), 2, ox, oy
    except Exception:
        return None


def region_busy(info, box):
    """Share (0..1) of edge pixels inside box (screen coords); None if off-screen."""
    from PIL import ImageStat
    edges, scale, ox, oy = info
    width, height = edges.size
    l = max(0, int((box[0] - ox) / scale))
    t = max(0, int((box[1] - oy) / scale))
    r = min(width, int((box[2] - ox) / scale))
    b = min(height, int((box[3] - oy) / scale))
    if r - l < 4 or b - t < 4:
        return None
    return ImageStat.Stat(edges.crop((l, t, r, b))).mean[0] / 255.0

# ---------------------------------------------------------------------------
# Overlay Window — Sleek Minimalist Single-Line
# ---------------------------------------------------------------------------

TRANSPARENT_COLOR = "#010101"

# Crisp 1px outline for sharp readability without bulky shadow
OUTLINE_OFFSETS = [
    (-1, 0), (1, 0), (0, -1), (0, 1), (1, 1)
]

class LyricsOverlay:
    def tr(self, text):
        return tr(text, self.cfg)

    def _untr(self, display, values):
        """Map a translated OptionMenu choice back to its stored config value."""
        for value in values:
            if self.tr(value) == display:
                return value
        return display

    def _refresh_language(self):
        self._build_menu()
        self._rebuild_ui_windows()

    @staticmethod
    def _window_pos(win):
        """(x, y) in the same coordinates geometry('+x+y') accepts."""
        try:
            m = re.search(r"\+(-?\d+)\+(-?\d+)$", win.geometry())
            return (int(m.group(1)), int(m.group(2))) if m else None
        except Exception:
            return None

    def _rebuild_ui_windows(self):
        """Re-create the unified panel so it picks up a new language or palette."""
        panel_pos = (self._window_pos(self.panel_win)
                     if self.panel_win is not None and self.panel_win.winfo_exists() else None)
        tab = None
        if (self.panel_notebook is not None and self.panel_notebook.winfo_exists()):
            try:
                tab = self.panel_notebook.index(self.panel_notebook.select())
            except tk.TclError:
                tab = None
        if self.panel_win is not None:
            self._close_panel()
            self._open_control_panel()
            if panel_pos:
                self.panel_win.geometry(f"+{panel_pos[0]}+{panel_pos[1]}")
            if tab is not None and self.panel_notebook is not None:
                try:
                    self.panel_notebook.select(tab)
                except tk.TclError:
                    pass

    def _apply_ui_theme(self, name):
        """Switch the Settings/control-panel palette live."""
        if name == self.cfg.get("ui_theme"):
            return
        self.cfg["ui_theme"] = name
        save_config(self.cfg)
        T.set_ui_theme(name)
        # Next tick: the click came from a widget this rebuild destroys.
        self.root.after(0, self._rebuild_ui_windows)

    def __init__(self):
        self.cfg = load_config()
        T.set_ui_theme(self.cfg.get("ui_theme", "Dark"))
        self.media = MediaReader()
        self.lyrics = None
        self.current_key = ""
        self.current_line_idx = -1
        self._lyrics_loading = False
        self._lyrics_loading_at = 0.0
        self._lyrics_retry_at = 0
        self._fetch_generation = 0
        self.visible = True
        self.click_through = self.cfg.get("click_through", True)
        self.settings_win = None  # kept for older callers; Settings is a panel tab now
        self.panel_win = None
        self.panel_notebook = None
        self.panel_track_var = None
        self.dragging = False
        self.drag_x = 0
        self.drag_y = 0
        self.auto_dodge_pause_until = 0
        self.auto_dodge_var = None
        self.home_position = None
        self.dodging = False
        self._tray_icon = None
        self._tray_thread = None
        self._tray_queue = queue.Queue()

        # Animation state
        self.anim_frame = 0
        self.anim_total = max(8, self.cfg.get("animation_speed", 12))
        self._anim_token = 0
        self._anim_t0 = 0.0
        self._scramble_final = False
        self._scr_final_key = None
        self.anim_style = self.cfg.get("animation_style", "Slide up")
        self.anim_active = False
        self.anim_text = ""
        self.current_color = random_color() if self.cfg.get("random_colors", True) else self.cfg.get("default_color", "#00FF88")

        # --- build window ---
        self.root = tk.Tk()
        self.root.title("Liwer")
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.configure(bg=TRANSPARENT_COLOR)
        if IS_WIN:
            self.root.attributes("-transparentcolor", TRANSPARENT_COLOR)
        self.root.attributes("-alpha", self.cfg.get("opacity", 0.98))
        self.root.withdraw()

        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        work_left, work_top, work_right, work_bottom = get_work_area(screen_w, screen_h)
        win_w = min(self.cfg.get("max_width", 2000), max(200, work_right - work_left - 40))
        win_h = 95  # Compact height: lyric line + tiny track card underneath

        if self.cfg.get("position_x", -1) < 0:
            x = (work_left + work_right - win_w) // 2
        else:
            x = self.cfg["position_x"]
        # A wide default must not push the lyric strip off-screen.
        x = max(work_left, min(x, work_right - win_w - 8))
        if self.cfg.get("position_y", -1) < 0:
            y = max(work_top, work_bottom - win_h - 10)
        else:
            y = self.cfg["position_y"]

        self.root.geometry(f"{win_w}x{win_h}+{x}+{y}")
        self.home_position = (x, y)

        self.canvas = tk.Canvas(
            self.root, width=win_w, height=win_h,
            bg=TRANSPARENT_COLOR, highlightthickness=0, bd=0
        )
        self.canvas.pack(fill=tk.BOTH, expand=True)

        self.win_w = win_w
        self.win_h = win_h
        self.wrap_w = win_w - 40
        self.cx = win_w // 2
        self.lyric_y = LYRIC_Y

        # Setup Fonts
        self._init_fonts()

        # Tiny track info card, centered directly under the lyric line
        self.track_x = self.cx
        self.track_y = 70
        self.card_x = 10
        self.card_y = 7
        self.card_pad_x = 10
        self.card_pad_y = 4
        self.card_radius = 7

        self.card_shadow_items = self._new_round_rect(T.CARD_SHADOW, stipple="gray50")
        self.card_items = self._new_round_rect(T.CARD_BG)

        self.tid_track_shadow = self.canvas.create_text(
            self.track_x + 1, self.track_y + 1, text="", fill=T.CARD_SHADOW,
            font=self.font_track, anchor="center"
        )
        self.tid_track = self.canvas.create_text(
            self.track_x, self.track_y, text="", fill=T.TRACK_TEXT,
            font=self.font_track, anchor="center"
        )
        self._show_track_card(False)

        # Plain, non-animated reference line above the animated lyric line.
        # Both themes use a thin dark outline; Dark is muted grey, Light white.
        self.plain_y = PLAIN_Y
        self.tid_plain_outlines = []
        for ox, oy in OUTLINE_OFFSETS:
            self.tid_plain_outlines.append(self.canvas.create_text(
                self.cx + ox, self.plain_y + oy, text="", fill="#000000",
                font=self.font_plain, anchor="center"
            ))
        self.tid_plain_shadow = self.canvas.create_text(
            self.cx + 1, self.plain_y + 1, text="", fill="#000000",
            font=self.font_plain, anchor="center"
        )
        self.tid_plain = self.canvas.create_text(
            self.cx, self.plain_y, text="", fill=PLAIN_COLOR,
            font=self.font_plain, anchor="center"
        )
        self._apply_plain_theme()

        # Single active lyric line (crisp 1px outline + colored text)
        self.tid_outlines = []
        for ox, oy in OUTLINE_OFFSETS:
            tid = self.canvas.create_text(
                self.cx + ox, self.lyric_y + oy, text="", fill="#000000",
                font=self.font_active, anchor="center"
            )
            self.tid_outlines.append(tid)

        self.tid_active = self.canvas.create_text(
            self.cx, self.lyric_y, text="", fill=self.current_color,
            font=self.font_active, anchor="center"
        )

        # Scramble text is drawn into a PIL image and shown here at the same
        # size as the normal lyric. Hidden except while Scramble is running.
        self.scramble_photo = None
        self.tid_scramble = self.canvas.create_image(
            self.cx, self.lyric_y, image="", state="hidden", anchor="center"
        )
        # The Word Drop image is created last; keep the plain reference line on
        # top of it so a falling word can never hide the translation.
        for tid in self.tid_plain_outlines:
            self.canvas.tag_raise(tid)
        self.canvas.tag_raise(self.tid_plain_shadow)
        self.canvas.tag_raise(self.tid_plain)

        # Word Drop (karaoke) state: revealed words fall into place one by one
        # as the song position crosses each word's estimated timestamp.
        self.wd_words = []
        self.wd_revealed = 0
        self.wd_offsets = []
        self._wd_loop_pending = False

        # Context menu
        self._build_menu()

        self.canvas.bind("<Button-3>", self.show_menu)
        self.canvas.bind("<Button-1>", self.start_drag)
        self.canvas.bind("<Double-Button-1>", self._on_double_click)
        self.canvas.bind("<B1-Motion>", self.do_drag)
        self.canvas.bind("<ButtonRelease-1>", self.stop_drag)
        self.root.bind("<Escape>", lambda e: self.quit())

        # Show
        self.root.deiconify()
        self.root.update_idletasks()

        hwnd = int(self.root.frame(), 16)
        hide_from_taskbar(hwnd)
        if self.click_through:
            set_click_through(hwnd, True)
        if not IS_WIN:
            # X11 nggak punya -transparentcolor: potong window ke kotak teks.
            self._shape = _pl.ShapeUpdater(self.root, self.canvas, TRANSPARENT_COLOR)
            self._shape.start()
        self._place_window(x, y, win_w, win_h)
        # Tk can re-apply geometry when the mainloop starts; reassert once.
        self.root.after(300, lambda: self._place_window(x, y, win_w, win_h))

        if os.environ.get("LE_DEBUG_POS"):
            try:
                rect = RECT()
                ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect))
                debug = os.path.join(
                    os.environ.get("TEMP", "."), "le_pos_debug.txt"
                )
                with open(debug, "w", encoding="utf-8") as f:
                    f.write(
                        f"screen={screen_w}x{screen_h}\n"
                        f"work={work_left},{work_top},{work_right},{work_bottom}\n"
                        f"config={self.cfg.get('position_x')},{self.cfg.get('position_y')}\n"
                        f"geometry={win_w}x{win_h}+{x}+{y}\n"
                        f"tk={self.root.winfo_x()},{self.root.winfo_y()}\n"
                        f"rect={rect.left},{rect.top},{rect.right},{rect.bottom}\n"
                    )
            except Exception:
                pass

    def _init_fonts(self):
        family = self.cfg.get("font_family", UI_FONT)
        size = self.cfg.get("font_size", 14)
        weight = self.cfg.get("font_weight", "bold")
        plain_size = max(8, int(self.cfg.get("plain_font_size", 10)))

        # Fallback to Segoe UI if variable font not found
        try:
            self.font_active = tkfont.Font(family=family, size=size, weight=weight)
            self.font_track = tkfont.Font(family=family, size=max(7, size - 7))
            self.font_plain = tkfont.Font(family=family, size=plain_size, weight="normal")
        except Exception:
            family = "Segoe UI" if IS_WIN else "Sans"
            self.font_active = tkfont.Font(family=family, size=size, weight=weight)
            self.font_track = tkfont.Font(family=family, size=max(7, size - 7))
            self.font_plain = tkfont.Font(family=family, size=plain_size, weight="normal")
        self.font_family = family

    # ----- track info card -----

    def _new_round_rect(self, fill, stipple=None):
        """One polygon only - overlapping shapes made visible dots at the corners."""
        opts = {"fill": fill, "outline": ""}
        if stipple:
            opts["stipple"] = stipple
        return [self.canvas.create_polygon(0, 0, 0, 0, **opts)]

    def _place_round_rect(self, items, x1, y1, x2, y2):
        r = max(1, min(self.card_radius, (x2 - x1) // 2, (y2 - y1) // 2))
        steps = 5
        corners = (
            (x2 - r, y1 + r, -90, 0),
            (x2 - r, y2 - r, 0, 90),
            (x1 + r, y2 - r, 90, 180),
            (x1 + r, y1 + r, 180, 270),
        )
        points = []
        for cx, cy, start, end in corners:
            for i in range(steps + 1):
                angle = math.radians(start + (end - start) * i / steps)
                points.extend((cx + r * math.cos(angle), cy + r * math.sin(angle)))
        for item in items:
            self.canvas.coords(item, *points)

    def _show_track_card(self, show):
        state = "normal" if show else "hidden"
        for item in self.card_shadow_items + self.card_items:
            self.canvas.itemconfigure(item, state=state)

    def _set_track_text(self, text):
        if not text or not self.cfg.get("show_track_info", True):
            self.canvas.itemconfigure(self.tid_track, text="")
            self.canvas.itemconfigure(self.tid_track_shadow, text="")
            self._show_track_card(False)
            return

        self.canvas.itemconfigure(self.tid_track, text=text)
        self.canvas.itemconfigure(self.tid_track_shadow, text=text)
        self.canvas.update_idletasks()
        bbox = self.canvas.bbox(self.tid_track)
        if not bbox:
            self._show_track_card(False)
            return

        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        cw = tw + self.card_pad_x * 2
        ch = th + self.card_pad_y * 2
        x1 = max(2, (self.win_w - cw) // 2)
        y1 = max(2, bbox[1] - self.card_pad_y)
        x2 = min(self.win_w - 2, x1 + cw)
        y2 = min(self.win_h - 2, y1 + ch)

        self._place_round_rect(self.card_shadow_items, x1 + 2, y1 + 2, x2 + 2, y2 + 2)
        self._place_round_rect(self.card_items, x1, y1, x2, y2)
        self._show_track_card(True)

    def _set_plain_text(self, text, translated=None, romaji=None):
        """Full line above the animated words, filtered by the chosen mode."""
        self._plain_source = text or ""
        mode = self.cfg.get("plain_line_mode", "All languages")
        shown = self._plain_source
        to_english = mode == "Translate → English"
        if (not to_english and
                (is_indonesian(self._plain_source) or self._plain_source in _INDONESIAN_TEXT)):
            shown = ""  # already Indonesian: don't translate or repeat it
        elif not self.cfg.get("show_plain_line", True):
            shown = ""
        elif mode == "CJK only" and not _font_script(shown):
            shown = ""
        elif mode in TRANSLATE_MODES:
            target = TRANSLATE_MODES[mode]
            key = (self._plain_source, target)
            # Prefetch may have finished before this line became current; use
            # that result instead of leaving a gap until the next flush.
            ready = getattr(self, "_translation_ready", {})
            cached = _TRANSLATION_CACHE.get(key) or ready.get(key)
            if key in _SAME_LANG_TEXT:
                shown = ""  # already in the target language: nothing to translate
            elif cached:
                shown = cached
            elif translated is not None:
                shown = translated  # finished attempt ("" if translation failed)
            else:
                shown = ""  # don't flash the untranslated line before it arrives
                self._translate_plain_async(self._plain_source, target)
        elif shown and _font_script(shown) and not main_romanized(self.cfg):
            # Reading instead of a second copy of the kanji/hangul line. (When the
            # main lyric is already romanized, the small line keeps the original.)
            ready = getattr(self, "_romaji_ready", {})
            reading = romaji or _ROMAJI_CACHE.get(shown) or ready.get(shown)
            if reading:
                shown = reading
            elif shown not in getattr(self, "_romaji_attempted", set()):
                self._romaji_async(shown)
        if to_english and shown:
            shown = singer_pronouns(shown, getattr(self, "_singer_gender", None))
        if (shown and getattr(self, "anim_style", "") == "Word Drop"
                and getattr(self, "_plain_wait_word", False)):
            shown = ""  # Word Drop hasn't dropped its first word yet
        if shown and hasattr(self, "font_plain"):
            try:
                limit = max(80, getattr(self, "wrap_w", 800) - 8)
                if self.font_plain.measure(shown) > limit:
                    while shown and self.font_plain.measure(shown + "…") > limit:
                        shown = shown[:-1]
                    if shown:
                        shown += "…"  # one line only: never wrap down into the lyric
            except Exception:
                pass  # stub without font metrics must not block the lyric
        self.canvas.itemconfigure(self.tid_plain, text=shown)
        self.canvas.itemconfigure(self.tid_plain_shadow, text=shown)
        for tid in getattr(self, "tid_plain_outlines", []):
            self.canvas.itemconfigure(tid, text=shown)
        if shown != getattr(self, "_plain_shown", ""):
            self._plain_shown = shown
            if shown:
                self._fade_plain_in()
            else:
                self._plain_fade_gen = getattr(self, "_plain_fade_gen", 0) + 1

    def _apply_plain_theme(self):
        theme = plain_theme(self.cfg)
        self.canvas.itemconfigure(self.tid_plain, fill=theme["fill"])
        state = "normal" if theme["outline"] else "hidden"
        self.canvas.itemconfigure(self.tid_plain_shadow, state=state)
        for tid in getattr(self, "tid_plain_outlines", []):
            self.canvas.itemconfigure(tid, state=state)
        if theme["outline"]:
            self.canvas.itemconfigure(self.tid_plain_shadow, fill=theme["outline"])
            for tid in getattr(self, "tid_plain_outlines", []):
                self.canvas.itemconfigure(tid, fill=theme["outline"])

    def _fade_plain_in(self):
        """Ease the plain line up from its shadow colour instead of popping in."""
        gen = getattr(self, "_plain_fade_gen", 0) + 1
        self._plain_fade_gen = gen
        theme = plain_theme(self.cfg)
        root = getattr(self, "root", None)
        if root is None or not hasattr(root, "after"):
            self.canvas.itemconfigure(self.tid_plain, fill=theme["fill"])
            return
        self.canvas.itemconfigure(self.tid_plain, fill=theme["fade"])

        def step(i):
            if self._plain_fade_gen != gen:
                return
            t = (i + 1) / PLAIN_FADE_STEPS
            self.canvas.itemconfigure(
                self.tid_plain, fill=blend_color(theme["fade"], theme["fill"], t)
            )
            if i + 1 < PLAIN_FADE_STEPS:
                root.after(PLAIN_FADE_DELAY, lambda: step(i + 1))

        root.after(PLAIN_FADE_DELAY, lambda: step(0))

    def _translate_plain_async(self, text, target):
        if not hasattr(self, "_translating"):
            self._translating = set()
        key = (text, target)
        if key in self._translating:
            return
        self._translating.add(key)

        def work():
            result = None
            for attempt in range(3):
                result = translate_text(text, target)
                if result or text in _INDONESIAN_TEXT or (text, target) in _SAME_LANG_TEXT:
                    break
                time.sleep(1.0 + attempt)  # endpoint rate-limited: back off, retry
            self._translating.discard(key)
            if not hasattr(self, "_translation_ready"):
                self._translation_ready = {}
            # Translate modes never fall back to the original line: the original
            # is the main lyric's job. A failed line stays empty (and is retried
            # on the next prefetch) instead of repeating Japanese/Korean/Chinese.
            self._translation_ready[key] = result or ""
            if not result:
                getattr(self, "_translation_attempted", set()).discard(key)

        threading.Thread(target=work, daemon=True).start()

    def _gender_async(self, artist):
        def work():
            self._singer_gender = artist_gender(artist)
            self._gender_dirty = True  # picked up on the Tk thread in update()
        threading.Thread(target=work, daemon=True).start()

    def _romaji_async(self, text):
        if not hasattr(self, "_romaji_attempted"):
            self._romaji_attempted = set()
        if text in self._romaji_attempted:
            return
        self._romaji_attempted.add(text)

        def work():
            result = get_romaji(text)
            if not hasattr(self, "_romaji_ready"):
                self._romaji_ready = {}
            if result:
                self._romaji_ready[text] = result

        threading.Thread(target=work, daemon=True).start()

    def _flush_translation(self):
        """Pick up finished translations/readings on the Tk thread."""
        source = getattr(self, "_plain_source", "")
        if not source:
            return
        target = TRANSLATE_MODES.get(self.cfg.get("plain_line_mode", ""))
        if target:
            ready = getattr(self, "_translation_ready", {})
            key = (source, target)
            if key in ready:
                self._set_plain_text(source, translated=ready.pop(key))
        elif _font_script(source):
            ready = getattr(self, "_romaji_ready", {})
            if source in ready:
                self._set_plain_text(source, romaji=ready.pop(source))

    def _prefetch_plain_translations(self, start=0, count=10):
        """Warm upcoming lines so the plain line is ready with the main lyric."""
        if not self.cfg.get("show_plain_line", True):
            return
        target = TRANSLATE_MODES.get(self.cfg.get("plain_line_mode", ""))
        if not hasattr(self, "_translation_attempted"):
            self._translation_attempted = set()
        start = max(0, start)
        for line in (getattr(self, "lyrics", None) or [])[start:start + count]:
            text = (line.get("translation") or line.get("text") or "").strip()
            if not text:
                continue
            if target != "en" and (is_indonesian(text) or text in _INDONESIAN_TEXT):
                continue
            if target:
                key = (text, target)
                if (key in _TRANSLATION_CACHE or key in self._translation_attempted
                        or key in _SAME_LANG_TEXT):
                    continue
                self._translation_attempted.add(key)
                self._translate_plain_async(text, target)
            elif _font_script(text) and not main_romanized(self.cfg):
                self._romaji_async(text)

    # ----- main lyric reading (romaji / pinyin / romanized hangul) -----

    def _main_romaji_async(self, text):
        """Fetch one reading in the background; retry a failed one after 20s."""
        text = (text or "").strip()
        if not text or text in _ROMAJI_CACHE:
            return
        if not hasattr(self, "_main_romaji_state"):
            self._main_romaji_state = {}  # text -> next allowed try (inf = in flight)
        state = self._main_romaji_state
        if state.get(text, 0) > time.time():
            return
        state[text] = float("inf")

        def work():
            try:
                with _MAIN_ROMAJI_SEM:
                    get_romaji(text)
            finally:
                state[text] = 0 if text in _ROMAJI_CACHE else time.time() + 20

        threading.Thread(target=work, daemon=True).start()

    def _prefetch_main_romaji(self, start=0, count=10):
        """Warm the next lines so the romanized lyric is ready when it starts."""
        if not main_romanized(self.cfg):
            return
        start = max(0, start)
        for line in (getattr(self, "lyrics", None) or [])[start:start + count]:
            text = (line.get("text") or "").strip()
            if text and _font_script(text) and text not in _ROMAJI_CACHE:
                self._main_romaji_async(text)

    def _resolve_main_text(self, idx, raw):
        """Text for the main lyric of line idx, or None to wait a moment longer."""
        if not main_romanized(self.cfg) or not _font_script(raw):
            return raw
        key = raw.strip()
        reading = _ROMAJI_CACHE.get(key)
        if reading:
            return reading
        self._main_romaji_async(key)
        pending = getattr(self, "_main_romaji_state", {}).get(key, 0) == float("inf")
        if not pending:
            return raw  # lookup failed recently: show the original, don't stall
        started = getattr(self, "_main_wait", None)
        if not started or started[0] != idx:
            started = self._main_wait = (idx, time.perf_counter())
        if time.perf_counter() - started[1] < MAIN_ROMAJI_WAIT_S:
            return None  # reading is on its way: hold the animation briefly
        return raw  # too slow: fall back to the original script

    def _place_window(self, x, y, w=None, h=None):
        """Tk geometry + physical Win32 position (keeps DPI-scaled builds exact)."""
        x, y = int(x), int(y)
        w = int(w if w is not None else self.win_w)
        h = int(h if h is not None else self.win_h)
        self.root.geometry(f"+{x}+{y}")
        try:
            if sys.platform == "win32":
                hwnd = find_overlay_hwnd(w, h)
                before = RECT()
                if hwnd:
                    ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(before))
                    ok = ctypes.windll.user32.SetWindowPos(
                        hwnd, 0, x, y, w, h,
                        0x0004 | 0x0010,  # SWP_NOZORDER | SWP_NOACTIVATE
                    )
                    after = RECT()
                    ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(after))
                    if os.environ.get("LE_DEBUG_POS"):
                        import traceback
                        caller = traceback.extract_stack()[-2]
                        with open(os.path.join(os.environ.get("TEMP", "."), "le_pos_debug.txt"),
                                  "a", encoding="utf-8") as f:
                            f.write(
                                f"CALLER {caller.filename}:{caller.lineno} "
                                f"place req={x},{y} size={w}x{h} hwnd={hwnd} "
                                f"before={before.left},{before.top} "
                                f"after={after.left},{after.top} ok={ok}\n"
                            )
        except Exception as exc:
            if os.environ.get("LE_DEBUG_POS"):
                try:
                    with open(os.path.join(os.environ.get("TEMP", "."), "le_pos_debug.txt"),
                              "a", encoding="utf-8") as f:
                        f.write(f"place ERROR {exc}\n")
                except Exception:
                    pass

    # ----- auto dodge -----

    def _set_home_position(self, x, y, pause_seconds=2):
        """User-chosen spot becomes home; dodge may move away but always comes back."""
        self.home_position = (int(x), int(y))
        self.dodging = False
        self._place_window(*self.home_position)
        self.cfg["position_x"] = self.home_position[0]
        self.cfg["position_y"] = self.home_position[1]
        self.auto_dodge_pause_until = time.time() + pause_seconds
        save_config(self.cfg)

    def _dodge_log(self, msg):
        if not os.environ.get("LE_DEBUG_DODGE"):
            return
        try:
            with open(os.path.join(os.environ.get("TEMP", "."), "le_dodge_debug.txt"),
                      "a", encoding="utf-8") as f:
                f.write(msg + "\n")
        except Exception:
            pass

    def _smart_dodge_target(self, rects, cur, home, area):
        """Pick a spot by what is actually on screen. Returns (handled, target);
        handled=False means the screenshot path is unavailable (use rectangles)."""
        info = grab_screen_edges()
        if info is None:
            return False, None
        w, h = self.win_w, self.win_h
        # The overlay must stay visible in screenshots/recordings, so mask its
        # own pixels out of the edge map instead of hiding it from capture.
        try:
            from PIL import ImageDraw
            edges, scale, ox, oy = info
            x, y = self.root.winfo_x(), self.root.winfo_y()
            ImageDraw.Draw(edges).rectangle(
                (int((x - ox) / scale), int((y - oy) / scale),
                 int((x + w - ox) / scale), int((y + h - oy) / scale)),
                fill=0)
        except Exception:
            pass
        wl, wt, wr, wb = area
        margin = 16
        xs = {home[0], wl + margin, (wl + wr - w) // 2, wr - w - margin}
        ys = {home[1], max(wt, wb - h - 4)}
        y = wt + margin
        while y <= wb - h - 4:  # a row of spots every overlay-height down the screen
            ys.add(y)
            y += max(h, 60)
        cands = {(x, y) for x in xs for y in ys} | {home, cur}

        def busy(pos):
            v = region_busy(info, (pos[0], pos[1], pos[0] + w, pos[1] + h))
            return 1.0 if v is None else v  # off-screen counts as worst

        scores = {pos: busy(pos) for pos in cands}
        cur_s, home_s = scores[cur], scores[home]
        # Quietest spot; on (near) ties prefer home, then the closest to home.
        best = min(cands, key=lambda p: (round(scores[p], 3), p != home,
                                         abs(p[0] - home[0]) + abs(p[1] - home[1])))
        target = None
        if not rects:
            if self.dodging:
                target = home  # nothing in front any more: go back
        elif self.dodging and home_s < DODGE_MIN_BUSY:
            target = home  # home is clear again
        elif cur_s >= DODGE_MIN_BUSY and scores[best] <= cur_s * DODGE_BETTER_RATIO:
            target = best
        self._dodge_log(f"smart cur={cur}:{cur_s:.3f} home={home}:{home_s:.3f} "
                        f"best={best}:{scores[best]:.3f} rects={len(rects)} "
                        f"dodge={self.dodging} target={target}")
        return True, target

    def _rect_dodge_target(self, rects, cur, home, area):
        """Fallback (old Windows / no screenshot): least overlap with the front window."""
        x, y = cur
        hx, hy = home
        w, h = self.win_w, self.win_h
        wl, wt, wr, wb = area
        margin = 16
        center_x = (wl + wr - w) // 2
        bottom_y = max(wt, wb - h - 4)
        candidates = [
            (hx, hy),
            (wl + margin, wt + margin),
            (center_x, wt + margin),
            (wr - w - margin, wt + margin),
            (center_x, (wt + wb - h) // 2),
            (center_x, bottom_y),
            (wl + margin, bottom_y),
            (wr - w - margin, bottom_y),
        ]
        # A small partial cover must still count; the old 12% threshold meant a
        # window grazing the overlay never moved.
        significant = max(600, int(w * h * 0.03))

        def score(pos):
            box = (pos[0], pos[1], pos[0] + w, pos[1] + h)
            # Largest single-window overlap; avoids double counting when several
            # maximized windows cover the same pixels.
            return max((overlap_area(box, r) for r in rects), default=0)

        home_score = score(home)
        cur_score = score((x, y))
        best = min(candidates,
                   key=lambda p: (score(p), p != home,
                                  abs(p[0] - hx) + abs(p[1] - hy)))
        best_score = score(best)
        target = None
        if self.dodging and home_score < significant:
            target = home  # home is clear -> always return to the chosen spot
        elif cur_score >= significant and best_score < cur_score:
            target = best  # any meaningfully better spot beats sitting under a window
        self._dodge_log(f"rect cur={cur}:{cur_score} home={home}:{home_score} "
                        f"best={best}:{best_score} sig={significant} "
                        f"rects={len(rects)} dodge={self.dodging} target={target}")
        return target

    def _auto_dodge(self):
        try:
            enabled = bool(self.cfg.get("auto_dodge", False))
            hwnd = int(self.root.frame(), 16)
            # The Settings tab overlaps the chosen spot while the user is picking
            # a preset; never let dodge fight that manual choice.
            if (self.panel_win is not None and self.panel_win.winfo_exists()
                    and self.panel_win.state() != "withdrawn"):
                self.auto_dodge_pause_until = time.time() + 1
            elif enabled and time.time() >= self.auto_dodge_pause_until:
                rects = get_occupied_rects(hwnd)
                if self.home_position:
                    cur = (self.root.winfo_x(), self.root.winfo_y())
                    home = self.home_position
                    sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
                    area = get_work_area(sw, sh)
                    handled, target = self._smart_dodge_target(rects, cur, home, area)
                    if not handled:
                        target = self._rect_dodge_target(rects, cur, home, area)
                    if target is not None and target != cur:
                        self._place_window(*target)
                        self.dodging = target != home
                        self.auto_dodge_pause_until = time.time() + DODGE_COOLDOWN_S
                        # Deliberately NOT saving config: the user's home stays intact.
        except Exception as exc:
            self._dodge_log(f"ERROR {exc}")
        self.root.after(1000, self._auto_dodge)

    def _keep_topmost(self):
        """Apps can bury a topmost window; re-assert it so lyrics stay visible."""
        self.root.attributes("-topmost", True)
        if not IS_WIN:
            try:
                self.root.lift()
            except Exception:
                pass
        self.root.after(500, self._keep_topmost)

    def _build_menu(self):
        if getattr(self, "menu", None) is not None:
            self.menu.destroy()
        self.menu = tk.Menu(self.root, tearoff=0, bg="#12121a", fg="#ffffff",
                            activebackground="#202030", activeforeground="#00ff88",
                            font=("Segoe UI" if IS_WIN else "Sans", 10))

        # Font sub-menu
        self.font_menu = tk.Menu(self.menu, tearoff=0, bg="#12121a", fg="#ffffff",
                                 activebackground="#202030", activeforeground="#00ff88")
        for font_id in FONT_CHOICES:
            self.font_menu.add_command(label=font_id, command=lambda f=font_id: self.change_font_family(f))

        self.menu.add_command(label="🪟 " + self.tr("Control panel"), command=self._open_control_panel)
        self.menu.add_command(label="⚙ " + self.tr("Settings / Opacity"), command=self._open_settings)
        self.menu.add_separator()
        self.menu.add_cascade(label="🔤 Ganti Font", menu=self.font_menu)
        self.menu.add_command(label="🌈 " + self.tr("Toggle Random Colors"), command=self.toggle_random_colors)
        self.menu.add_command(label="🎵 Toggle Info Lagu", command=self.toggle_track_info)
        self.menu.add_command(label="📝 " + self.tr("Toggle Plain Line"), command=self.toggle_plain_line)
        self.menu.add_command(label="🔒 Toggle click-through (kunci/buka drag)", command=self.toggle_click_through)
        self.menu.add_command(label="👁 Sembunyiin / Tampilin", command=self.toggle_visibility)
        self.menu.add_separator()
        self.menu.add_command(label="🔼 Font lebih besar (+1)", command=lambda: self.change_font_size(1))
        self.menu.add_command(label="🔽 Font lebih kecil (-1)", command=lambda: self.change_font_size(-1))
        self.menu.add_separator()
        self.menu.add_command(label="⏪ Offset -500ms", command=lambda: self.change_offset(-500))
        self.menu.add_command(label="⏩ Offset +500ms", command=lambda: self.change_offset(500))
        self.menu.add_command(label="🔄 " + self.tr("Reset offset"), command=lambda: self.change_offset(0, reset=True))
        self.menu.add_separator()
        self.menu.add_command(label="❌ Tutup", command=self.quit)

    # ----- menu actions -----

    def show_menu(self, event):
        if self.click_through:
            hwnd = int(self.root.frame(), 16)
            set_click_through(hwnd, False)
        try:
            self.menu.tk_popup(event.x_root, event.y_root)
        finally:
            if self.click_through:
                self.root.after(300, lambda: set_click_through(int(self.root.frame(), 16), True))

    def _on_double_click(self, event):
        if not self.click_through:
            self._open_control_panel()

    def _close_settings(self):
        # Settings is a tab now; "Close" means close the unified panel.
        self.auto_dodge_var = None
        self._close_panel()

    def _open_settings(self):
        """Open the unified panel on the Settings tab (no second window)."""
        was_open = self.panel_win is not None and self.panel_win.winfo_exists()
        self._open_control_panel()
        if self.panel_notebook is not None:
            self.panel_notebook.select(self._settings_tab_index)
        if not was_open and self.panel_win is not None:
            self.panel_win.deiconify()
            self.panel_win.lift()
            self.panel_win.focus_force()

    def _build_settings_tab(self, parent, win):
        # One scrolling card instead of a raw grid — looks like a real settings app.
        container = tk.Frame(parent, bg=T.BG_APP)
        container.pack(fill=tk.BOTH, expand=True, padx=T.PAD, pady=T.PAD)
        container.columnconfigure(0, weight=1)

        settings_card = Card(container, padding=T.PAD_SMALL)
        settings_card.grid(row=0, column=0, sticky="nsew")
        inner = settings_card._inner
        inner.columnconfigure(0, weight=1)

        row = 0

        def section(text):
            nonlocal row
            section_header(inner, self.tr(text)).grid(
                row=row, column=0, columnspan=2, sticky="w", pady=(T.SECTION_GAP, T.ROW_GAP)
            )
            row += 1

        def add_scale(text, from_, to, resolution, variable, command):
            nonlocal row
            shown = tk.StringVar()
            def sync(*_):
                v = variable.get()
                shown.set(f"{v:g}" if isinstance(v, float) else str(v))
            variable.trace_add("write", sync)
            sync()
            # Left cell: name on the left, live value on the right (right next to
            # the track), so the track itself can span the dropdown's full width.
            name_box = tk.Frame(inner, bg=T.SURFACE)
            name_box.grid(row=row, column=0, sticky="ew", pady=T.ROW_GAP)
            tk.Label(name_box, text=self.tr(text), bg=T.SURFACE, fg=T.TEXT,
                     font=T.FONT_BUTTON).pack(side="left")
            tk.Label(name_box, textvariable=shown, bg=T.SURFACE, fg=T.TEXT_MUTED,
                     font=T.FONT_UI_SMALL, width=6, anchor="e").pack(side="right", padx=(0, 8))
            # Right cell: exactly the dropdown's width and pinned to the same right
            # edge, so slider and dropdowns start and end on the same x.
            box = tk.Frame(inner, bg=T.SURFACE_HOVER, width=control_width)
            box.grid(row=row, column=1, sticky="e", pady=T.ROW_GAP)
            slider = Scale(
                box, from_=from_, to=to, resolution=resolution,
                variable=variable, command=command, showvalue=False,
                length=control_width, sliderrelief="flat",
                width=10, sliderlength=18,
            )
            slider.pack(fill="x")
            # Column 1 hugs the control; column 0 takes the slack.
            inner.columnconfigure(1, weight=0)
            row += 1

        section("APPEARANCE")

        language = tk.StringVar(value=self.tr(self.cfg.get("language", "English")))
        def apply_language(value):
            self.cfg["language"] = self._untr(value, ["English", "Bahasa Indonesia"])
            save_config(self.cfg)
            win.after(0, self._refresh_language)
        language_menu = OptionMenu(
            inner, language,
            *(self.tr(v) for v in ("English", "Bahasa Indonesia")),
            command=apply_language,
        )
        SettingRow(
            inner, self.tr("Language"), language_menu,
        ).grid(row=row, column=0, columnspan=2, sticky="ew")
        row += 1
        # Realize the font before measuring: a fresh Menubutton reports its
        # unstyled width until Tk has done a geometry pass.
        win.update_idletasks()
        control_width = language_menu.winfo_reqwidth()

        opacity = tk.DoubleVar(value=float(self.cfg.get("opacity", 0.98)))
        def apply_opacity(_=None):
            value = round(float(opacity.get()), 2)
            self.cfg["opacity"] = value
            self.root.attributes("-alpha", value)
            save_config(self.cfg)
        add_scale("Opacity", 0.20, 1.00, 0.01, opacity, apply_opacity)

        font_size = tk.IntVar(value=int(self.cfg.get("font_size", 14)))
        def apply_font_size(_=None):
            delta = int(font_size.get()) - int(self.cfg.get("font_size", 14))
            if delta:
                self.change_font_size(delta)
        add_scale("Font size", 10, 32, 1, font_size, apply_font_size)

        plain_size = tk.IntVar(value=int(self.cfg.get("plain_font_size", 10)))
        def apply_plain_size(_=None):
            value = max(8, min(20, int(plain_size.get())))
            self.cfg["plain_font_size"] = value
            self.font_plain = tkfont.Font(
                family=self.font_family, size=value, weight="normal"
            )
            self._apply_plain_font()
            save_config(self.cfg)
        add_scale("Plain line size", 8, 20, 1, plain_size, apply_plain_size)

        font_family = tk.StringVar(value=self.cfg.get("font_family", FONT_CHOICES[0]))
        font_options = list(FONT_CHOICES)
        if font_family.get() not in font_options:
            font_options.insert(0, font_family.get())
        SettingRow(
            inner, "Font",
            OptionMenu(inner, font_family, *font_options, command=self.change_font_family),
        ).grid(row=row, column=0, columnspan=2, sticky="ew")
        row += 1

        default_color = tk.StringVar(value=self.cfg.get("default_color", "#00FF88"))
        color_row = tk.Frame(inner, bg=T.SURFACE)
        color_row.grid(row=row, column=0, columnspan=2, sticky="ew", pady=T.ROW_GAP)
        # Theme + default color share one row; both use readable UI fonts.
        tk.Label(color_row, text=self.tr("Color"), bg=T.SURFACE, fg=T.TEXT,
                 font=T.FONT_BUTTON).pack(side="left")
        Entry(color_row, textvariable=default_color, width=7,
              font=T.FONT_UI_SMALL).pack(side="left", padx=(6, 4), ipady=2)
        def pick_color():
            _, hex_color = colorchooser.askcolor(
                initialcolor=default_color.get(), parent=win, title=self.tr("Pick lyric color")
            )
            if not hex_color:
                return
            default_color.set(hex_color)
            self.cfg["default_color"] = hex_color
            if not self.cfg.get("random_colors", True):
                self.current_color = hex_color
                self.canvas.itemconfigure(self.tid_active, fill=hex_color)
            save_config(self.cfg)
        PillButton(color_row, text=self.tr("Pick"), command=pick_color,
                   variant="secondary", font=T.FONT_UI_SMALL,
                   height=24).pack(side="left", padx=(0, 8))
        theme_names = ("Light", "Mono", "Dark")
        ui_theme = tk.StringVar(value=self.tr(self.cfg.get("ui_theme", "Dark")))
        def apply_ui_theme(value):
            self._apply_ui_theme(self._untr(value, theme_names))
        # Same width as the other dropdowns, so every choice lines up.
        OptionMenu(
            color_row, ui_theme, *(self.tr(v) for v in theme_names),
            command=apply_ui_theme, font=T.FONT_BUTTON,
        ).pack(side="right")
        tk.Label(color_row, text=self.tr("Theme") + ":", bg=T.SURFACE, fg=T.TEXT,
                 font=T.FONT_BUTTON).pack(side="right", padx=(0, 4))
        row += 1

        section("BEHAVIOR")

        random_colors = tk.BooleanVar(value=bool(self.cfg.get("random_colors", True)))
        def apply_random_colors():
            self.cfg["random_colors"] = bool(random_colors.get())
            if not self.cfg["random_colors"]:
                self.current_color = self.cfg.get("default_color", "#00FF88")
                self.canvas.itemconfigure(self.tid_active, fill=self.current_color)
            save_config(self.cfg)
        Toggle(
            inner, self.tr("Random colors each track"), variable=random_colors,
            command=apply_random_colors,
        ).grid(row=row, column=0, columnspan=2, sticky="w", pady=T.ROW_GAP)
        row += 1

        show_track = tk.BooleanVar(value=bool(self.cfg.get("show_track_info", True)))
        def apply_show_track():
            self.cfg["show_track_info"] = bool(show_track.get())
            if not self.cfg["show_track_info"]:
                self._set_track_text("")
            save_config(self.cfg)
        Toggle(
            inner, self.tr("Show artist / title card"), variable=show_track,
            command=apply_show_track,
        ).grid(row=row, column=0, columnspan=2, sticky="w", pady=T.ROW_GAP)
        row += 1

        plain_line = tk.BooleanVar(value=bool(self.cfg.get("show_plain_line", True)))
        def apply_plain_line():
            self.cfg["show_plain_line"] = bool(plain_line.get())
            self._set_plain_text(getattr(self, "_plain_source", ""))
            save_config(self.cfg)
        Toggle(
            inner, self.tr("Show plain line above lyrics"), variable=plain_line,
            command=apply_plain_line,
        ).grid(row=row, column=0, columnspan=2, sticky="w", pady=T.ROW_GAP)
        row += 1

        cjk_hint = tk.Label(
            inner, text=self.tr(CJK_ONLY_HINT), bg=T.SURFACE, fg=T.TEXT_MUTED,
            font=T.FONT_UI_SMALL, wraplength=300, justify="left")
        plain_mode = tk.StringVar(value=self.tr(self.cfg.get("plain_line_mode", "All languages")))
        def apply_plain_mode(value):
            self.cfg["plain_line_mode"] = self._untr(value, PLAIN_LINE_MODES)
            self._set_plain_text(getattr(self, "_plain_source", ""))
            self._prefetch_plain_translations(getattr(self, "current_line_idx", 0), 10)
            if self.cfg["plain_line_mode"] == "CJK only":
                cjk_hint.grid()
            else:
                cjk_hint.grid_remove()
            save_config(self.cfg)
        SettingRow(
            inner, self.tr("Plain line"),
            OptionMenu(inner, plain_mode, *(self.tr(v) for v in PLAIN_LINE_MODES),
                       command=apply_plain_mode),
        ).grid(row=row, column=0, columnspan=2, sticky="ew")
        cjk_hint.grid(row=row + 1, column=0, columnspan=2, sticky="w", pady=(2, 4))
        if self.cfg.get("plain_line_mode") != "CJK only":
            cjk_hint.grid_remove()
        row += 2

        plain_theme = tk.StringVar(
            value=self.tr(self.cfg.get("plain_line_theme", "Dark"))
        )
        def apply_plain_theme(value):
            self.cfg["plain_line_theme"] = self._untr(value, PLAIN_THEMES)
            self._apply_plain_theme()
            self._set_plain_text(getattr(self, "_plain_source", ""))
            save_config(self.cfg)
        SettingRow(
            inner, self.tr("Plain line theme"),
            OptionMenu(inner, plain_theme, *(self.tr(v) for v in PLAIN_THEMES),
                       command=apply_plain_theme),
        ).grid(row=row, column=0, columnspan=2, sticky="ew")
        row += 1

        click_through = tk.BooleanVar(value=bool(self.cfg.get("click_through", True)))
        def apply_click_through():
            value = bool(click_through.get())
            self.click_through = value
            set_click_through(int(self.root.frame(), 16), value)
            self.cfg["click_through"] = value
            save_config(self.cfg)
        Toggle(
            inner, self.tr("Click-through (drag)"), variable=click_through,
            command=apply_click_through,
        ).grid(row=row, column=0, columnspan=2, sticky="w", pady=T.ROW_GAP)
        row += 1

        auto_dodge = tk.BooleanVar(value=bool(self.cfg.get("auto_dodge", False)))
        self.auto_dodge_var = auto_dodge
        def apply_auto_dodge():
            self.cfg["auto_dodge"] = bool(auto_dodge.get())
            if self.cfg["auto_dodge"]:
                self.home_position = (self.root.winfo_x(), self.root.winfo_y())
                self.dodging = False
            save_config(self.cfg)
        Toggle(
            inner, self.tr("Auto-dodge other windows"),
            variable=auto_dodge, command=apply_auto_dodge,
        ).grid(row=row, column=0, columnspan=2, sticky="w", pady=T.ROW_GAP)
        row += 1

        main_script = tk.StringVar(value=self.tr(
            self.cfg.get("main_script", "Original")
            if self.cfg.get("main_script", "Original") in MAIN_SCRIPT_MODES else "Original"))
        def apply_main_script(value):
            self.cfg["main_script"] = self._untr(value, MAIN_SCRIPT_MODES)
            save_config(self.cfg)
            self._prefetch_main_romaji(max(0, getattr(self, "current_line_idx", 0)), 10)
            self._set_plain_text(getattr(self, "_plain_source", ""))
            self.current_line_idx = -1  # redraw the current line in the new script
        SettingRow(
            inner, self.tr("Main lyric text"),
            OptionMenu(inner, main_script, *(self.tr(v) for v in MAIN_SCRIPT_MODES),
                       command=apply_main_script),
        ).grid(row=row, column=0, columnspan=2, sticky="ew")
        row += 1

        anim_style = tk.StringVar(value=self.tr(self.cfg.get("animation_style", "Slide up")))
        anim_options = [self.tr(v) for v in ANIMATION_STYLES]
        if self.cfg.get("animation_style", "Slide up") not in ANIMATION_STYLES:
            anim_style.set(self.tr("Slide up"))
        def apply_anim_style(value):
            value = self._untr(value, ANIMATION_STYLES)
            prev = self.anim_style
            self.cfg["animation_style"] = value
            self.anim_style = value
            save_config(self.cfg)
            if prev == "Scramble" and value != "Scramble":
                self.canvas.itemconfigure(self.tid_scramble, state="hidden")
                self._scramble_final = False
                self.anim_active = False
                self.current_line_idx = -1  # redraw the line in the new style
            if prev == "Word Drop" and value != "Word Drop":
                # Remove the karaoke strip so plain text is not drawn on top.
                self.canvas.itemconfigure(self.tid_scramble, state="hidden")
                self.wd_words, self.wd_revealed, self.wd_offsets = [], 0, []
                self._plain_wait_word = False  # stale gate used to hide the plain line
                if hasattr(self, "_set_plain_text"):
                    self._set_plain_text(getattr(self, "_plain_source", ""))
            elif value == "Word Drop":
                text = ""
                if 0 <= self.current_line_idx < len(self.lyrics or []):
                    text = self.lyrics[self.current_line_idx]["text"]
                self.wd_words = text.split()
                self.wd_revealed = 0
                self.wd_offsets = [0.0] * len(self.wd_words)
                self.anim_active = False  # cancel any in-flight glide
                self.current_line_idx = -1  # force _start_glide_animation next update
        SettingRow(
            inner, self.tr("Animation"),
            OptionMenu(inner, anim_style, *anim_options, command=apply_anim_style),
        ).grid(row=row, column=0, columnspan=2, sticky="ew")
        row += 1

        anim_speed = tk.IntVar(value=int(self.cfg.get("animation_speed", 12)))
        def apply_anim_speed(_=None):
            value = max(8, int(anim_speed.get()))
            self.cfg["animation_speed"] = value
            self.anim_total = value
            save_config(self.cfg)
        add_scale("Animation speed", 8, 40, 1, anim_speed, apply_anim_speed)

        track = _current_track(self)
        offset = tk.IntVar(value=_offset_for_track(
            self.cfg, track.get("artist", ""), track.get("title", ""),
            include_hidden_default=False))
        def apply_offset(_=None):
            # Look the song up NOW. The window used to keep the track it was opened
            # with, so after a song change the slider wrote to the old song's key
            # and the current song never moved, whatever the value.
            now = _current_track(self)
            key = _song_offset_key(now.get("artist", ""), now.get("title", ""))
            if key == "|":
                return  # nothing playing: don't store an offset nobody will read
            self.cfg.setdefault("song_offsets_ms", {})[key] = int(offset.get())
            save_config(self.cfg)
        add_scale("Lyrics offset (ms)", -2000, 2000, 10, offset, apply_offset)

        section("POSITION")

        work_left, work_top, work_right, work_bottom = get_work_area(
            self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        )

        def move_top_left():
            self._set_home_position(work_left + 16, work_top + 16)

        def move_center_top():
            x = (work_left + work_right - self.win_w) // 2
            self._set_home_position(x, work_top + 16)

        def move_top_right():
            x = max(work_left, work_right - self.win_w - 16)
            self._set_home_position(x, work_top + 16)

        def move_center_bottom():
            x = (work_left + work_right - self.win_w) // 2
            y = max(work_top, work_bottom - self.win_h - 4)
            self._set_home_position(x, y)

        pos_row = tk.Frame(inner, bg=T.SURFACE)
        pos_row.grid(row=row, column=0, columnspan=2, sticky="ew", pady=T.SECTION_GAP)
        for i, (text, command) in enumerate((
                ("Top-left", move_top_left),
                ("Center top", move_center_top),
                ("Top-right", move_top_right),
                ("Center bottom", move_center_bottom))):
            col, grid_row = i % 2, i // 2
            pos_row.columnconfigure(col, weight=1, uniform="pos")
            PillButton(pos_row, text=self.tr(text), command=command,
                       variant="secondary", font=T.FONT_UI_SMALL,
                       height=26).grid(row=grid_row, column=col, sticky="ew", padx=4, pady=2)
        row += 1

        actions = tk.Frame(inner, bg=T.SURFACE)
        actions.grid(row=row, column=0, columnspan=2, pady=(T.SECTION_GAP, 0))
        PillButton(actions, text=self.tr("Minimize"), command=self._minimize_to_tray,
                   variant="secondary").pack(side="left", padx=(0, 8))
        PillButton(actions, text=self.tr("Close"), command=self._close_settings,
                   variant="primary").pack(side="left")

    def _close_panel(self):
        if self.panel_win is not None:
            self.panel_win.destroy()
            self.panel_win = None
            self.panel_notebook = None
            self.panel_track_var = None

    def _open_control_panel(self):
        if self.panel_win is not None and self.panel_win.winfo_exists():
            self.panel_win.deiconify()
            self.panel_win.lift()
            self.panel_win.focus_force()
            return

        win = tk.Toplevel(self.root)
        self.panel_win = win
        win.title("Liwer")
        win.configure(bg=T.BG_APP)
        win.resizable(False, False)
        win.attributes("-topmost", False)
        win.geometry("516x599+16+110")
        win.protocol("WM_DELETE_WINDOW", self._close_panel)

        container = tk.Frame(win, bg=T.BG_APP)
        container.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Liwer.TNotebook", background=T.BG_APP, borderwidth=0)
        style.configure("Liwer.TNotebook.Tab", background=T.SURFACE,
                        foreground=T.TEXT_MUTED, padding=(12, 6), font=T.FONT_BUTTON)
        style.map("Liwer.TNotebook.Tab",
                  background=[("selected", T.ACCENT)],
                  foreground=[("selected", T.INK)])

        notebook = ttk.Notebook(container, style="Liwer.TNotebook", height=537)
        notebook.pack(fill=tk.BOTH, expand=True)
        self.panel_notebook = notebook

        # Tab 1: the old control panel, unchanged apart from living in a tab.
        controls = tk.Frame(notebook, bg=T.BG_APP)
        notebook.add(controls, text=self.tr("Play"))

        play_content = tk.Frame(controls, bg=T.BG_APP)
        play_content.pack(expand=True)

        header = Card(play_content, padding=8)
        header.pack(fill=tk.X, pady=(0, 6))
        hi = header._inner
        tk.Label(hi, text="Liwer", bg=T.SURFACE, fg=T.ACCENT,
                 font=PANEL_TITLE_FONT).pack(anchor="w")
        self.panel_track_var = tk.StringVar(
            value=getattr(self, "_panel_track_text", None) or self.tr("No music playing"))
        track_label = tk.Label(hi, textvariable=self.panel_track_var, bg=T.SURFACE,
                               fg=T.TEXT_MUTED, font=T.FONT_UI, justify="left")
        track_label.pack(anchor="w", pady=(4, 0))

        width_spacer = tk.Frame(play_content, bg=T.BG_APP, height=1)
        width_spacer.pack()

        def button_row(specs, uniform, pady, height, font):
            frame = tk.Frame(play_content, bg=T.BG_APP)
            frame.pack(fill=tk.X, pady=pady)
            last = len(specs) - 1
            for i, (text, command, variant) in enumerate(specs):
                frame.columnconfigure(i, weight=1, uniform=uniform)
                cls = RoundedButton if variant == "primary" else PillButton
                cls(frame, text=text, command=command, variant=variant,
                    height=height, font=font).grid(
                    row=0, column=i, sticky="ew",
                    padx=(0 if i == 0 else 4, 0 if i == last else 4))

        button_row([
            (self.tr("Settings"), self._open_settings, "primary"),
            (self.tr("Play/Pause"), self.toggle_play_pause, "primary"),
            (self.tr("Skip"), self.skip_track, "primary"),
        ], "prim", (0, 6), 36, PANEL_BTN_PRIMARY)

        # No Quit here: it stays on the overlay's right-click menu, tray and Esc.
        button_row([
            (self.tr("Hide / Show"), self.toggle_visibility, "secondary"),
            (self.tr("Min. tray"), self._minimize_to_tray, "secondary"),
        ], "sec", (0, 6), 32, PANEL_BTN_SECONDARY)

        show_panel = tk.BooleanVar(value=bool(self.cfg.get("show_control_panel", True)))
        def apply_show_panel():
            self.cfg["show_control_panel"] = bool(show_panel.get())
            save_config(self.cfg)
        Toggle(
            play_content, self.tr("Show this panel on startup"), variable=show_panel,
            command=apply_show_panel,
        ).pack(anchor="center", pady=(4, 2))

        # Tab 2: Settings, scrollable so the unified window stays a sane height.
        settings = tk.Frame(notebook, bg=T.BG_APP)
        notebook.add(settings, text=self.tr("Settings"))
        canvas = tk.Canvas(settings, bg=T.BG_APP, highlightthickness=0)
        scroll = ttk.Scrollbar(settings, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        host = tk.Frame(canvas, bg=T.BG_APP)
        canvas_host = canvas.create_window((0, 0), window=host, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(canvas_host, width=e.width))
        host.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        def scroll_settings(event):
            num = getattr(event, "num", 0)
            up = (num == 4) if num in (4, 5) else event.delta > 0
            canvas.yview_scroll(-1 if up else 1, "units")

        def bind_mouse_scroll(widget):
            widget.bind("<MouseWheel>", scroll_settings, add="+")
            if not IS_WIN:
                widget.bind("<Button-4>", scroll_settings, add="+")
                widget.bind("<Button-5>", scroll_settings, add="+")
            for child in widget.winfo_children():
                bind_mouse_scroll(child)

        canvas.bind("<MouseWheel>", scroll_settings)
        if not IS_WIN:
            canvas.bind("<Button-4>", scroll_settings)
            canvas.bind("<Button-5>", scroll_settings)
        self._build_settings_tab(host, win)
        bind_mouse_scroll(host)
        # Match the controls tab to the settings tab's real width, so dropping
        # Friends doesn't leave the old oversized spacer behind.
        win.update_idletasks()
        panel_width = host.winfo_reqwidth()
        track_label.configure(wraplength=panel_width - 50)
        width_spacer.configure(width=panel_width)
        self._settings_tab_index = notebook.index(settings)
        notebook.select(0)

    def _update_panel_track(self, text):
        self._panel_track_text = text
        if (self.panel_win is not None and self.panel_win.winfo_exists()
                and self.panel_track_var is not None):
            self.panel_track_var.set(text)

    def _send_media_key(self, vk):
        try:
            user32 = ctypes.windll.user32
            user32.keybd_event(vk, 0, 0, 0)
            user32.keybd_event(vk, 0, 2, 0)
        except Exception:
            pass

    def toggle_play_pause(self):
        if not IS_WIN:
            return self.media.control("play-pause")
        self._send_media_key(0xB3)

    def skip_track(self):
        if not IS_WIN:
            return self.media.control("next")
        self._send_media_key(0xB0)

    def _apply_plain_font(self):
        """Keep the plain line, its shadow and its outline on one font."""
        for tid in getattr(self, "tid_plain_outlines", []):
            self.canvas.itemconfigure(tid, font=self.font_plain)
        self.canvas.itemconfigure(self.tid_plain, font=self.font_plain)
        self.canvas.itemconfigure(self.tid_plain_shadow, font=self.font_plain)

    def change_font_family(self, family_name):
        self.cfg["font_family"] = family_name
        self._init_fonts()
        self.canvas.itemconfigure(self.tid_track, font=self.font_track)
        self.canvas.itemconfigure(self.tid_track_shadow, font=self.font_track)
        self._apply_plain_font()
        self.canvas.itemconfigure(self.tid_active, font=self.font_active)
        for tid in self.tid_outlines:
            self.canvas.itemconfigure(tid, font=self.font_active)
        self._set_track_text(self.canvas.itemcget(self.tid_track, "text"))
        save_config(self.cfg)

    def toggle_track_info(self):
        curr = self.cfg.get("show_track_info", True)
        self.cfg["show_track_info"] = not curr
        if not self.cfg["show_track_info"]:
            self._set_track_text("")
        save_config(self.cfg)

    def toggle_plain_line(self):
        self.cfg["show_plain_line"] = not self.cfg.get("show_plain_line", True)
        self._set_plain_text(getattr(self, "_plain_source", ""))
        if self.cfg["show_plain_line"]:
            self._prefetch_plain_translations(getattr(self, "current_line_idx", 0), 10)
        save_config(self.cfg)

    def toggle_random_colors(self):
        curr = self.cfg.get("random_colors", True)
        self.cfg["random_colors"] = not curr
        if not self.cfg["random_colors"]:
            self.current_color = self.cfg.get("default_color", "#00FF88")
            self.canvas.itemconfigure(self.tid_active, fill=self.current_color)
        save_config(self.cfg)

    def toggle_click_through(self):
        self.click_through = not self.click_through
        hwnd = int(self.root.frame(), 16)
        set_click_through(hwnd, self.click_through)
        self.cfg["click_through"] = self.click_through
        save_config(self.cfg)

    def _apply_visibility(self):
        if self.visible:
            self.root.deiconify()
        else:
            self.root.withdraw()

    def toggle_visibility(self):
        self.visible = not self.visible
        self._apply_visibility()

    def change_font_size(self, delta):
        new_size = max(10, min(32, self.cfg.get("font_size", 14) + delta))
        self.cfg["font_size"] = new_size
        self._init_fonts()
        self.canvas.itemconfigure(self.tid_track, font=self.font_track)
        self.canvas.itemconfigure(self.tid_track_shadow, font=self.font_track)
        self._apply_plain_font()
        self.canvas.itemconfigure(self.tid_active, font=self.font_active)
        for tid in self.tid_outlines:
            self.canvas.itemconfigure(tid, font=self.font_active)
        self._set_track_text(self.canvas.itemcget(self.tid_track, "text"))
        save_config(self.cfg)

    def change_offset(self, delta, reset=False):
        track = _current_track(self)
        key = _song_offset_key(track.get("artist", ""), track.get("title", ""))
        saved = self.cfg.setdefault("song_offsets_ms", {})
        if reset:
            saved.pop(key, None)
            self.cfg["lyrics_offset_ms"] = 0
        else:
            current = saved.get(key)
            if current is None:
                current = self.cfg.get("lyrics_offset_ms", 0)
            saved[key] = int(current) + delta
        save_config(self.cfg)

    def start_drag(self, event):
        if not self.click_through:
            self.dragging = True
            self.drag_x = event.x
            self.drag_y = event.y

    def do_drag(self, event):
        if self.dragging and not self.click_through:
            x = self.root.winfo_x() + event.x - self.drag_x
            y = self.root.winfo_y() + event.y - self.drag_y
            self._place_window(x, y)

    def stop_drag(self, event):
        if self.dragging:
            self.dragging = False
            self._set_home_position(self.root.winfo_x(), self.root.winfo_y(), pause_seconds=20)

    # ----- system tray -----

    def _tray_command(self, command):
        """pystray callbacks run on their own thread; hand work to Tk."""
        self._tray_queue.put(command)

    def _start_tray(self):
        if not TRAY_AVAILABLE or self._tray_icon is not None:
            return

        def q(command):
            return lambda _icon, _item: self._tray_command(command)

        menu = pystray.Menu(
            pystray.MenuItem(self.tr("Open control panel"), q("panel"), default=True),
            pystray.MenuItem(self.tr("Show / Hide lyrics"), q("toggle")),
            pystray.MenuItem(self.tr("Settings"), q("settings")),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(self.tr("Minimize to tray"), q("minimize")),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(self.tr("Quit Liwer"), q("quit")),
        )
        icon = pystray.Icon("Liwer", make_tray_image(),
                            "Liwer", menu)
        self._tray_icon = icon

        def run_icon():
            try:
                icon.run()
            except Exception:
                pass

        self._tray_thread = threading.Thread(target=run_icon, daemon=True,
                                             name="LiwerTray")
        self._tray_thread.start()

    def _minimize_to_tray(self):
        """Hide the panel into the notification area; tray icon stays reachable."""
        try:
            if self.panel_win is not None and self.panel_win.winfo_exists():
                if TRAY_AVAILABLE and self._tray_icon is not None:
                    self.panel_win.withdraw()
                else:  # tray nggak ada (mis. GNOME tanpa AppIndicator)
                    self.panel_win.iconify()
        except Exception:
            pass

    def _poll_tray(self):
        try:
            while True:
                command = self._tray_queue.get_nowait()
                if command == "panel":
                    self._open_control_panel()
                elif command == "toggle":
                    self.toggle_visibility()
                elif command == "settings":
                    self._open_settings()
                elif command == "minimize":
                    self._minimize_to_tray()
                elif command == "quit":
                    self.quit()
                    return
        except queue.Empty:
            pass
        try:
            if self._tray_icon is not None and self.root.winfo_exists():
                self.root.after(150, self._poll_tray)
        except Exception:
            pass

    def quit(self):
        try:
            if self._tray_icon is not None:
                self._tray_icon.stop()
        except Exception:
            pass
        self.media.stop()
        self.root.destroy()

    # ----- lyric change animation (slide up / fade / none) -----

    def _pil_font_px(self, path=None):
        """Pixel size whose rendered WIDTH matches the Tk canvas font exactly.

        Tk ``font_size`` is in points while PIL truetype takes pixels. Naively
        using 14 made the karaoke text tiny; using ``linespace * 1.05`` made it
        ~30% wider than normal. Calibrating against Tk's own ``measure()`` lands
        on the true size (e.g. Consolas 14pt bold -> 18px here), at any DPI.
        """
        fallback = max(8, int(round(self.cfg.get("font_size", 14) * 96 / 72)))
        f = getattr(self, "font_active", None)
        if f is None or not PIL_AVAILABLE or not path:
            return fallback
        try:
            sample = "MW@#il1Hello world"
            tk_w = float(f.measure(sample))
            probe = PILImageDraw.Draw(PILImage.new("RGBA", (1, 1), (0, 0, 0, 0)))
            ref = PILImageFont.truetype(path, 100)
            w100 = float(probe.textlength(sample, font=ref))
            if w100 <= 0:
                return fallback
            px = max(8, min(72, int(round(100.0 * tk_w / w100))))
            cur = PILImageFont.truetype(path, px)
            w_cur = float(probe.textlength(sample, font=cur))
            if w_cur > 0:
                px = max(8, min(72, int(round(px * tk_w / w_cur))))
            return px
        except Exception:
            return fallback

    def _pil_font_path(self, family, bold=False, script=""):
        """Resolve a Windows font file, including the correct bold face."""
        if not IS_WIN:
            return _pl.pil_font_path(family, bold, script)
        fname = _SCRAMBLE_FONT_FILES.get(family, "arial.ttf")
        font_dir = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
        if script:
            for regular, heavy in _CJK_FONT_PAIRS.get(script, ()):
                path = os.path.join(font_dir, heavy if bold else regular)
                if os.path.exists(path):
                    return path
        if bold:
            stem, ext = os.path.splitext(fname)
            candidates = [
                _PIL_BOLD_FILES.get(fname.lower()),
                stem + "bd" + ext,
                stem + "b" + ext,
            ]
            for cand in candidates:
                if cand and os.path.exists(os.path.join(font_dir, cand)):
                    fname = cand
                    break
        path = os.path.join(font_dir, fname)
        if not os.path.exists(path):
            path = os.path.join(font_dir, "arial.ttf")
        return path

    def _word_drop_font(self, text=""):
        """Font for Word Drop, sized in PIXELS to match the normal Tk lyric.

        Tk's ``font_size`` is in points while PIL truetype takes pixels; using
        the point value directly made the karaoke text look like ants. The size
        is calibrated against Tk's own ``measure()`` so it matches exactly.
        """
        if not PIL_AVAILABLE:
            return None
        family = self.cfg.get("font_family", UI_FONT)
        bold = str(self.cfg.get("font_weight", "bold")).lower() == "bold"
        script = _font_script(text)
        # Font calibration is disk I/O + text measuring; the 60fps fall loop
        # must not redo it on every frame.
        key = (family, bold, self.cfg.get("font_size", 14), script)
        if getattr(self, "_wd_font_key", None) == key:
            return self._wd_font
        self._wd_font_key = key
        path = self._pil_font_path(family, bold, script)
        px = self._pil_font_px(path)
        try:
            self._wd_font = PILImageFont.truetype(path, px)
        except Exception:
            try:
                self._wd_font = PILImageFont.truetype(
                    path, max(8, int(self.cfg.get("font_size", 14)))
                )
            except Exception:
                self._wd_font = None
        return self._wd_font

    def _fit_drop_font(self, words, font, limit):
        """Shrink a long lyric line just enough to fit the overlay width."""
        probe = PILImageDraw.Draw(PILImage.new("RGBA", (1, 1), (0, 0, 0, 0)))
        gap = 10
        widths = [probe.textlength(w, font=font) for w in words]
        width = lambda ws: int(sum(ws) + gap * (len(ws) - 1)) + 24
        key = (" ".join(words), limit, getattr(font, "size", 0))
        if getattr(self, "_wd_fit_key", None) == key:
            return self._wd_fit_font, self._wd_fit_widths
        if width(widths) > limit and getattr(font, "size", 0) > 8:
            path = getattr(font, "path", None)
            if path:
                for px in range(int(font.size) - 1, 7, -1):
                    small = PILImageFont.truetype(path, px)
                    ws = [probe.textlength(w, font=small) for w in words]
                    if width(ws) <= limit:
                        font, widths = small, ws
                        break
                else:
                    font = PILImageFont.truetype(path, 8)
                    widths = [probe.textlength(w, font=font) for w in words]
        self._wd_fit_key, self._wd_fit_font, self._wd_fit_widths = key, font, widths
        return font, widths

    def _render_scramble(self, full_text, reveal_count, color, tick=0):
        """Draw the line with the first `reveal_count` words locked in and the
        rest as scrambled glyphs.

        Layout is built from the REAL words, and every scrambled glyph is
        centred in a cell as wide as the real character, so nothing shifts when
        glyphs change (proportional fonts used to make the line breathe). The
        font comes from the REAL text: choosing it from the scrambled ASCII made
        CJK lines flip fonts mid-animation. Glyphs are deterministic per `tick`,
        so redraws inside one tick are stable."""
        if not PIL_AVAILABLE:
            return None
        words = (full_text or "").split()
        if not words:
            return None
        font = self._word_drop_font(full_text)
        if font is None:
            return None

        limit = max(80, int(getattr(self, "win_w", 800)) - 16)
        font, widths = self._fit_drop_font(words, font, limit)
        probe = PILImageDraw.Draw(PILImage.new("RGBA", (1, 1), (0, 0, 0, 0)))
        gap = 10
        total_w = int(sum(widths) + gap * (len(words) - 1)) + 24
        font_px = getattr(font, "size", 20)
        headroom = 24
        img = PILImage.new("RGBA", (max(1, total_w), max(1, int(font_px) + 2 * headroom)),
                           (0, 0, 0, 0))
        d = PILImageDraw.Draw(img)
        dim = blend_color("#24242C", color, 0.6)

        x = 12.0
        for i, word in enumerate(words):
            if i < reveal_count:
                d.text((x + 1, headroom + 1), word, font=font, fill=(0, 0, 0, 255))
                d.text((x, headroom), word, font=font, fill=color)
            else:
                cell_x = x
                for k, ch in enumerate(word):
                    cell_w = probe.textlength(ch, font=font)
                    glyph = random.Random(tick * 7919 + i * 131 + k).choice(SCRAMBLE_CHARS)
                    gx = cell_x + (cell_w - probe.textlength(glyph, font=font)) / 2.0
                    d.text((gx + 1, headroom + 1), glyph, font=font, fill=(0, 0, 0, 255))
                    d.text((gx, headroom), glyph, font=font, fill=dim)
                    cell_x += cell_w
            x += widths[i] + gap

        try:
            return PILImageTk.PhotoImage(img)
        except Exception:
            return None

    def _show_scramble_final(self, text, color):
        """Keep the finished Scramble line on the SAME renderer as the animation.

        Swapping to Tk canvas text at the end changed spacing, antialiasing and
        position by a few px: that was the visible 'jump' when a line settled."""
        key = (text, color, self.cfg.get("font_family"), self.cfg.get("font_size"),
               self.cfg.get("font_weight"))
        if self._scramble_final and getattr(self, "_scr_final_key", None) == key:
            return
        photo = self._render_scramble(text, len(text.split()), color)
        if photo is None:
            self._scramble_final = False
            self.canvas.itemconfigure(self.tid_scramble, state="hidden")
            self.canvas.itemconfigure(self.tid_active, text=text, fill=color)
            for tid in self.tid_outlines:
                self.canvas.itemconfigure(tid, text=text)
            return
        self._scr_final_key = key
        self._scramble_final = True
        self.scramble_photo = photo  # keep a reference (Tk GC)
        self.canvas.itemconfigure(self.tid_scramble, image=photo, state="normal")
        self.canvas.coords(self.tid_scramble, self.cx, self.lyric_y)
        self.canvas.itemconfigure(self.tid_active, text="")
        for tid in self.tid_outlines:
            self.canvas.itemconfigure(tid, text="")

    def _animate_scramble(self, target_color, token):
        full_text = getattr(self, "anim_text", "")
        words = full_text.split()
        if not words:
            self.anim_active = False
            return
        elapsed = (time.perf_counter() - self._anim_t0) * 1000.0
        total_ms = max(SCRAMBLE_MIN_MS, self.anim_total * SCRAMBLE_MS_PER_STEP)
        t = min(1.0, elapsed / total_ms)
        # Linear left-to-right lock-in. The old quartic ease revealed ~30% of
        # the words on frame 1, so there was almost no scramble phase at all.
        reveal = len(words) if t >= 1.0 else int(len(words) * t)
        photo = self._render_scramble(
            full_text, reveal, target_color, int(elapsed // SCRAMBLE_REROLL_MS))
        if photo is None:  # Pillow unavailable: fall back to plain text
            self.anim_active = False
            self._scramble_final = False
            self.canvas.itemconfigure(self.tid_scramble, state="hidden")
            self.canvas.itemconfigure(self.tid_active, text=full_text, fill=target_color)
            for tid in self.tid_outlines:
                self.canvas.itemconfigure(tid, text=full_text)
            return
        self.scramble_photo = photo  # keep a reference (Tk GC)
        self.canvas.itemconfigure(self.tid_scramble, image=photo, state="normal")
        self.canvas.coords(self.tid_scramble, self.cx, self.lyric_y)
        self.canvas.itemconfigure(self.tid_active, text="")
        for tid in self.tid_outlines:
            self.canvas.itemconfigure(tid, text="")
        if t >= 1.0:
            self.anim_active = False
            self._scr_final_key = None
            self._show_scramble_final(full_text, target_color)
            return
        self.root.after(16, lambda: self._animate_glide(target_color, token))

    def _render_word_drop(self, words, revealed, offsets, color):
        """Draw the first `revealed` words; each may sit above its resting
        spot (`offsets[i] < 0`) so it looks like it is falling into place.
        Drawn straight (no tilt) so the text stays full size and readable."""
        if not PIL_AVAILABLE:
            return None
        visible = list(words[:revealed])
        if not visible:
            return None
        font = self._word_drop_font(" ".join(visible))
        if font is None:
            return None

        limit = max(80, int(getattr(self, "win_w", 800)) - 16)
        font, widths = self._fit_drop_font(visible, font, limit)
        probe = PILImageDraw.Draw(PILImage.new("RGBA", (1, 1), (0, 0, 0, 0)))
        gap = 10
        total_w = int(sum(widths) + gap * (len(visible) - 1)) + 24
        # 24px of headroom above AND below the resting line: the falling word
        # starts WD_FALL_START px up (never clipped, never over the plain line)
        # and the resting text is exactly centred on the canvas' lyric_y anchor.
        font_px = getattr(font, "size", 20)
        DROP_HEADROOM = 24
        line_h = int(font_px) + 2 * DROP_HEADROOM
        img = PILImage.new("RGBA", (max(1, total_w), max(1, line_h)), (0, 0, 0, 0))
        d = PILImageDraw.Draw(img)

        x = 12.0
        base_y = DROP_HEADROOM
        for i, word in enumerate(visible):
            off = offsets[i] if i < len(offsets) else 0
            y = base_y + off
            d.text((x + 1, y + 1), word, font=font, fill=(0, 0, 0, 255))
            d.text((x, y), word, font=font, fill=color)
            x += widths[i] + gap

        # No rotation and no downscale: keep the text at its real size so it
        # is as readable as the normal (non-PIL) lyric line.
        try:
            return PILImageTk.PhotoImage(img)
        except Exception:
            return None

    def _animate_glide(self, target_color, token=None):
        if not self.anim_active:
            return
        # A newer line started: this chain is stale. Without the token the old
        # chain kept running next to the new one (two timers advancing the same
        # frame counter = double speed + flicker on every line change).
        if token is not None and token != self._anim_token:
            return
        self.anim_frame += 1
        if self.anim_style == "Scramble":
            self._animate_scramble(target_color, token)
            return
        t = self.anim_frame / self.anim_total
        style = self.anim_style
        full_text = getattr(self, "anim_text", "")

        # Quartic ease-out: smooth decelerating progress
        ease = 1.0 - math.pow(1.0 - t, 4)

        if t >= 1.0 or style == "None":
            self.anim_active = False
            self.canvas.itemconfigure(self.tid_scramble, state="hidden")
            self.canvas.coords(self.tid_active, self.cx, self.lyric_y)
            for i, (ox, oy) in enumerate(OUTLINE_OFFSETS):
                self.canvas.coords(self.tid_outlines[i], self.cx + ox, self.lyric_y + oy)
            if full_text:
                self.canvas.itemconfigure(self.tid_active, text=full_text)
                for tid in self.tid_outlines:
                    self.canvas.itemconfigure(tid, text=full_text)
            self.canvas.itemconfigure(self.tid_active, fill=target_color)
            return

        x, y = self.cx, self.lyric_y
        fill = target_color

        if style == "Fade":
            fill = blend_color("#24242C", target_color, ease)
        elif style == "Slide down":
            y = self.lyric_y - int(10 * (1.0 - ease))
        elif style == "Slide left":
            x = self.cx + int(45 * (1.0 - ease))
        elif style == "Slide right":
            x = self.cx - int(45 * (1.0 - ease))
        elif style == "Bounce":
            # ease-out-back: overshoots then settles for a springy pop
            c1, c3 = 1.70158, 2.70158
            u = t - 1.0
            back = 1.0 + c3 * u ** 3 + c1 * u ** 2
            y = self.lyric_y + int(18 * (1.0 - back))
        elif style == "Typewriter":
            if full_text:
                shown = full_text[:max(1, int(len(full_text) * ease))]
                self.canvas.itemconfigure(self.tid_active, text=shown)
                for tid in self.tid_outlines:
                    self.canvas.itemconfigure(tid, text=shown)
        else:  # Slide up (default)
            y = self.lyric_y + int(8 * (1.0 - ease))

        self.canvas.coords(self.tid_active, x, y)
        for i, (ox, oy) in enumerate(OUTLINE_OFFSETS):
            self.canvas.coords(self.tid_outlines[i], x + ox, y + oy)
        self.canvas.itemconfigure(self.tid_active, fill=fill)

        self.root.after(16, lambda: self._animate_glide(target_color, token))

    def _start_glide_animation(self, text, color):
        self.anim_text = text
        self._anim_token += 1
        self._anim_t0 = time.perf_counter()
        self._scramble_final = False
        self._scr_final_key = None
        self.canvas.itemconfigure(self.tid_scramble, state="hidden")
        # Word Drop draws the words itself; showing the plain line here would
        # flash the whole lyric before the first word's timestamp arrives.
        plain = "" if self.anim_style == "Word Drop" else text
        self.canvas.itemconfigure(self.tid_active, text=plain, fill=color)
        for tid in self.tid_outlines:
            self.canvas.itemconfigure(tid, text=plain)

        if self.anim_style == "Word Drop":
            # Driven by update(): each word drops as its estimated time passes.
            self.anim_active = False
            self.wd_words = text.split()
            self.wd_revealed = 0
            self.wd_offsets = [0.0] * len(self.wd_words)
            return

        if self.anim_style == "None":
            self.anim_active = False
            self.canvas.coords(self.tid_active, self.cx, self.lyric_y)
            for i, (ox, oy) in enumerate(OUTLINE_OFFSETS):
                self.canvas.coords(self.tid_outlines[i], self.cx + ox, self.lyric_y + oy)
            self.canvas.itemconfigure(self.tid_active, fill=color)
            return

        self.anim_frame = 0
        self.anim_active = True
        if self.anim_style == "Fade":
            self.canvas.itemconfigure(self.tid_active, fill="#24242C")
        self._animate_glide(color, self._anim_token)

    def _tick_word_drop(self, adj_pos, idx, text):
        """Reveal words on their real (or estimated) times and ease their fall."""
        words = self.wd_words or text.split()
        if not words:
            return
        line = self.lyrics[idx]
        n = len(words)
        timed = line.get("words")
        cache_key = (self.current_key, id(self.lyrics), idx, n)
        if getattr(self, "_wd_times_key", None) != cache_key:
            if timed and len(timed) == n:
                # Real per-word stamps (Enhanced LRC): follow them exactly.
                times = [w["time"] - WD_ANIM_COMP_MS for w in timed]
            else:
                # No word-level data: syllable weights + phrase pauses over a
                # pace measured from THIS song, not one fixed ms-per-word.
                rate_key = (self.current_key, id(self.lyrics))
                if getattr(self, "_wd_rate_key", None) != rate_key:
                    self._wd_rate = estimate_ms_per_syllable(self.lyrics)
                    self._wd_rate_key = rate_key
                next_time = (self.lyrics[idx + 1]["time"] if idx + 1 < len(self.lyrics)
                             else line["time"] + 4000)
                times = word_start_times(words, line["time"], next_time, self._wd_rate)
            # Per-script lead for ESTIMATED times only: Latin lines ran late, CJK
            # stays as tuned. Real word stamps (BetterLyrics/Enhanced LRC) are exact.
            if not (timed and len(timed) == n) and not _font_script(line.get("text", "")):
                try:
                    early = int(self.cfg.get("wd_latin_early_ms", WD_LATIN_EARLY_MS))
                except (TypeError, ValueError):
                    early = WD_LATIN_EARLY_MS
                times = [t - early for t in times]
            self._wd_times, self._wd_times_key = times, cache_key
        times = self._wd_times
        expected = sum(t <= adj_pos for t in times)

        changed = False
        while self.wd_revealed < expected:
            self.wd_offsets[self.wd_revealed] = float(WD_FALL_START)
            self.wd_revealed += 1
            changed = True

        if changed:
            # Hide the plain canvas text once; the smooth 60fps render loop
            # takes over drawing the karaoke strip from here.
            self.canvas.itemconfigure(self.tid_active, text="")
            for tid in self.tid_outlines:
                self.canvas.itemconfigure(tid, text="")
            self._wd_kick()
            if self.wd_revealed == 1:
                self._plain_wait_word = False
                if hasattr(self, "_set_plain_text"):
                    self._set_plain_text(getattr(self, "_plain_source", ""))
        elif not self.wd_revealed:
            # No words due yet: stay quiet instead of flashing the full line.
            self.canvas.itemconfigure(self.tid_scramble, state="hidden")
            self.canvas.itemconfigure(self.tid_active, text="")
            for tid in self.tid_outlines:
                self.canvas.itemconfigure(tid, text="")

    def _wd_kick(self):
        """Start the dedicated 60fps fall loop (no duplicate timers)."""
        if getattr(self, "_wd_loop_pending", False):
            return
        self._wd_loop_pending = True
        self.root.after(16, self._wd_frame)

    def _wd_frame(self):
        """Ease falling words down at ~60fps, independent of the 70ms media poll."""
        self._wd_loop_pending = False
        if self.anim_style != "Word Drop":
            return
        words = self.wd_words or []
        if not words or self.wd_revealed <= 0:
            return

        falling = False
        for i in range(self.wd_revealed):
            off = self.wd_offsets[i]
            if off < 0:
                # Proportional (ease-out) step: fast at first, soft landing.
                step = max(1.5, abs(off) * 0.20)
                self.wd_offsets[i] = min(0.0, off + step)
                if self.wd_offsets[i] < 0:
                    falling = True

        photo = self._render_word_drop(
            words, self.wd_revealed, self.wd_offsets, self.current_color
        )
        if photo is not None:
            self.scramble_photo = photo  # keep reference (Tk GC)
            self.canvas.itemconfigure(self.tid_scramble, image=photo, state="normal")
            self.canvas.coords(self.tid_scramble, self.cx, self.lyric_y)
        else:
            # Pillow/PhotoImage can fail; never leave the line blank because
            # _tick_word_drop already cleared the plain canvas text.
            text = getattr(self, "anim_text", "") or " ".join(words)
            self.canvas.itemconfigure(self.tid_scramble, state="hidden")
            self.canvas.itemconfigure(self.tid_active, text=text,
                                      fill=self.current_color)
            for tid in self.tid_outlines:
                self.canvas.itemconfigure(tid, text=text)

        if falling:
            self._wd_kick()

    # ----- lyrics fetch -----

    def _fetch_lyrics_async(self, title, artist, album, duration_ms, expected_key,
                            generation, force=False):
        # Everything inside try: a malformed/non-numeric durationMs used to
        # raise before the loading flag could ever be cleared -> "..." forever.
        try:
            try:
                dur_sec = float(duration_ms) / 1000 if float(duration_ms) > 0 else 0
            except (TypeError, ValueError):
                dur_sec = 0
            result = fetch_lyrics(title, artist, album, dur_sec, force=force)
        except Exception:
            result = None
        # Ignore results from an older track/request that finished late.
        if expected_key == self.current_key and generation == self._fetch_generation:
            self.lyrics = result
            self._lyrics_loading = False
            self._prefetch_plain_translations()
            self._prefetch_main_romaji(0, 10)

    # ----- text setters -----

    def _set_active_text_immediate(self, text, fill=None):
        self.anim_active = False
        self._scramble_final = False
        self.canvas.itemconfigure(self.tid_scramble, state="hidden")
        self.canvas.itemconfigure(self.tid_active, text=text)
        if fill:
            self.canvas.itemconfigure(self.tid_active, fill=fill)
        for tid in self.tid_outlines:
            self.canvas.itemconfigure(tid, text=text)

    # ----- main update loop -----

    def update(self):
        LyricsOverlay._flush_translation(self)
        if getattr(self, "_gender_dirty", False):
            self._gender_dirty = False
            self._set_plain_text(getattr(self, "_plain_source", ""))
        media = self.media.get()

        if not media or not media.get("title"):
            self._set_track_text("♪ Liwer")
            self._update_panel_track(self.tr("No music playing"))
            self._set_active_text_immediate("")
            self._set_plain_text("")
            self.lyrics = None
            self.current_key = ""
            self._singer_gender = None
            self.current_line_idx = -1
            self._lyrics_loading = False
            self.root.after(500, self.update)
            return

        title = media.get("title", "")
        artist = media.get("artist", "")
        album = media.get("album", "")
        pos_ms = media.get("positionMs", 0)
        dur_ms = media.get("durationMs", 0)
        playing = media.get("playing", False)

        # Track display (top-left card + control panel status)
        track_text = f"{artist} — {title}" if artist else title
        if len(track_text) > 65:
            track_text = track_text[:62] + "..."
        self._set_track_text(track_text)
        self._update_panel_track(track_text)

        # Track change check
        key = f"{artist}|{title}"
        if key != self.current_key:
            self.current_key = key
            self._singer_gender = None
            self._gender_dirty = False
            self._gender_async(artist)
            self._fetch_generation += 1
            self.lyrics = None
            self.current_line_idx = -1
            self._lyrics_loading = True
            self._lyrics_loading_at = time.time()
            self._lyrics_retry_at = 0
            # Clean minimal searching: just a tiny subtle dot, no karaoke message
            self._set_active_text_immediate("...", fill="#55555A")
            self._set_plain_text("")
            t = threading.Thread(
                target=self._fetch_lyrics_async,
                args=(title, artist, album, dur_ms, key, self._fetch_generation),
                daemon=True
            )
            t.start()
            self.root.after(200, self.update)
            return

        if self._lyrics_loading:
            # Watchdog: a crashed/stuck fetch thread used to hold this flag
            # forever, leaving the "..." state with no retry.
            started = getattr(self, "_lyrics_loading_at", 0.0)
            if started and time.time() - started > 12.0:
                self._lyrics_loading = False
                self.lyrics = None
                self._lyrics_retry_at = 0
            else:
                self.root.after(300, self.update)
                return

        if not self.lyrics:
            self._set_active_text_immediate(self.tr("♪ No lyrics found"), fill="#55555A")
            self._set_plain_text("")
            now = time.time()
            if now >= self._lyrics_retry_at:
                self._lyrics_retry_at = now + 15
                self._fetch_generation += 1
                t = threading.Thread(
                    target=self._fetch_lyrics_async,
                    args=(title, artist, album, dur_ms, key,
                          self._fetch_generation, True),
                    daemon=True
                )
                t.start()
            self.root.after(1000, self.update)
            return

        # Find current lyric index
        offset = _offset_for_track(self.cfg, artist, title)
        adj_pos = pos_ms + offset
        idx = -1
        for i, line in enumerate(self.lyrics):
            if line["time"] <= adj_pos:
                idx = i
            else:
                break

        if idx >= 0:
            raw_text = self.lyrics[idx]["text"]
            current_text = raw_text

            # New lyric line? -> Micro-glide animation & pick new vibrant color
            if idx != self.current_line_idx:
                self._prefetch_main_romaji(idx, 10)
                # Main lyric as original script or Latin reading. The text must
                # be settled BEFORE the animation starts (Word Drop splits it
                # into words once), so wait briefly for a reading in flight.
                main_text = self._resolve_main_text(idx, raw_text)
                if main_text is None:
                    self.root.after(40, self.update)
                    return
                self._main_text, self._main_text_idx = main_text, idx
                current_text = main_text
                self.current_line_idx = idx
                self._prefetch_plain_translations(idx, 10)
                if self.anim_style == "Word Drop":
                    self._plain_wait_word = True  # no plain-line spoiler before word 1
                self._set_plain_text(
                    self.lyrics[idx].get("translation") or raw_text
                )
                if self.cfg.get("random_colors", True):
                    self.current_color = random_color(self.current_color)
                else:
                    self.current_color = self.cfg.get("default_color", "#00FF88")
                self._start_glide_animation(current_text, self.current_color)
            elif getattr(self, "_main_text_idx", None) == idx:
                current_text = self._main_text  # same line: keep the chosen script

            if self.anim_style == "Word Drop":
                # Re-render every tick: reveal is tied to song position, and
                # words that just appeared ease down over subsequent ticks.
                self._tick_word_drop(adj_pos, idx, current_text)
            elif self.anim_style == "Scramble" and self._scramble_final:
                # Finished line stays on the PIL renderer (re-drawn only if the
                # font/size/colour changed) so it never jumps to Tk text.
                self._show_scramble_final(current_text, self.current_color)
            elif not self.anim_active:
                self.canvas.itemconfigure(self.tid_active, text=current_text, fill=self.current_color)
        else:
            # Before the first lyric line: show a quiet music note.
            self._set_active_text_immediate("♪", fill="#55555A")
            self._set_plain_text("")

        # Word Drop reveals on song position, so poll faster: a 70ms poll added up
        # to 70ms of lateness to every word.
        interval = (30 if self.anim_style == "Word Drop" else 70) if playing else 500
        self.root.after(interval, self.update)

    def run(self):
        self.media.start()
        self._start_tray()
        if self.cfg.get("show_control_panel", True):
            self._open_control_panel()
        self.root.after(500, self.update)
        self.root.after(1000, self._auto_dodge)
        self.root.after(500, self._keep_topmost)
        self._poll_tray()
        self.root.mainloop()


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
_single_instance_mutex = None

def acquire_single_instance():
    if not IS_WIN:
        return _pl.acquire_single_instance()
    global _single_instance_mutex
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.CreateMutexW(None, False, "Local\\LiwerSingleton")
        if not handle:
            return True
        if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            kernel32.CloseHandle(handle)
            return False
        _single_instance_mutex = handle
    except Exception:
        pass
    return True

def main():
    if not acquire_single_instance():
        if not IS_WIN:
            _pl.notify("Liwer", "Liwer sudah jalan. Buka panelnya lewat ikon tray, atau tutup dulu yang lama.")
            sys.exit(0)
        try:
            ctypes.windll.user32.MessageBoxW(
                0,
                "Liwer is already running.\n\n"
                "Click its icon in the system tray (near the clock) to open "
                "the control panel, or use Quit there to close it.",
                "Liwer",
                0x40,
            )
        except Exception:
            pass
        sys.exit(0)

    print("🎵 Liwer v3.0 Minimalist")
    print("   - Single clean subtitle line (no karaoke vibe)")
    print("   - Small, crisp font (size 14)")
    print("   - Natural capitalization")
    print("   - Subtle smooth micro-glide")
    print("   - Right-click for options (font, size, offset, drag)")
    print("   - Esc to exit")
    print()

    overlay = LyricsOverlay()
    overlay.run()


if __name__ == "__main__":
    main()
