"""Linux backend for Liwer.

Windows version                      ->  Linux replacement here
-----------------------------------------------------------------------------
SMTC lewat PowerShell                ->  MPRIS lewat `playerctl` (MediaReader)
WS_EX_TRANSPARENT (click-through)    ->  X11 XShape input region kosong
-transparentcolor                    ->  X11 XShape bounding region (kotak per teks)
SystemParametersInfo(WORKAREA)       ->  _NET_WORKAREA (xprop)
GetForegroundWindow / GetWindowRect  ->  xdotool getactivewindow
keybd_event (media key)              ->  playerctl play-pause / next
CreateMutex (single instance)        ->  flock di $XDG_RUNTIME_DIR
C:\\Windows\\Fonts\\*.ttf             ->  fc-match (fontconfig)

Semua fungsi di sini aman dipanggil walau tool opsionalnya (xdotool, xprop)
nggak ada: hasilnya fallback ke "nggak ngapa-ngapain", bukan crash.
"""
import ctypes
import ctypes.util
import fcntl
import os
import re
import shutil
import subprocess
import sys
import threading
import time

IS_LINUX = sys.platform.startswith("linux")


# ---------------------------------------------------------------------------
# Config dir
# ---------------------------------------------------------------------------
def config_dir():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    folder = os.path.join(base, "Liwer")
    try:
        os.makedirs(folder, exist_ok=True)
    except Exception:
        pass
    return folder


# ---------------------------------------------------------------------------
# Single instance (flock)
# ---------------------------------------------------------------------------
_lock_fd = None


def acquire_single_instance():
    """True kalau ini instance pertama. Lock lepas otomatis saat proses mati."""
    global _lock_fd
    runtime = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
    path = os.path.join(runtime, f"liwer-{os.getuid()}.lock")
    try:
        fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        _lock_fd = fd  # simpan referensinya biar lock nggak ke-GC
        return True
    except BlockingIOError:
        return False
    except Exception:
        return True


def notify(title, body):
    """Notifikasi desktop kalau notify-send ada; kalau nggak, print aja."""
    if shutil.which("notify-send"):
        try:
            subprocess.Popen(["notify-send", title, body],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        except Exception:
            pass
    print(f"[{title}] {body}", file=sys.stderr)


# ---------------------------------------------------------------------------
# Media reader (MPRIS via playerctl)
# ---------------------------------------------------------------------------
_SEP = "\u241f"
_FIELDS = ("playerInstance", "playerName", "status", "artist", "title",
           "album", "position", "mpris:length", "xesam:url")
_FORMAT = _SEP.join("{{%s}}" % f for f in _FIELDS)

# Sama kayak versi Windows: sumbernya sengaja sempit biar video/Netflix nggak
# dikira lagu. Tambah sendiri lewat env LIWER_PLAYERS="vlc,rhythmbox".
_DEFAULT_PLAYERS = ("spotify", "metrolist", "ytmdesktop", "youtube-music",
                    "youtube_music", "spotube")
_BROWSERS = ("firefox", "chromium", "chrome", "brave", "vivaldi", "opera",
             "edge", "librewolf", "zen", "floorp", "waterfox")
_BROWSER_URLS = ("youtube.com", "music.youtube.com", "open.spotify.com")


def _allowed(name, url, extra):
    n = (name or "").lower()
    if any(p in n for p in _DEFAULT_PLAYERS) or any(p in n for p in extra):
        return True
    if any(b in n for b in _BROWSERS):
        u = (url or "").lower()
        return any(h in u for h in _BROWSER_URLS)
    return False


def parse_playerctl(output, extra=(), prefer=None):
    """Satu baris playerctl -> dict track (format sama kayak SMTC reader)."""
    best, best_key = None, None
    for line in output.splitlines():
        parts = line.split(_SEP)
        if len(parts) != len(_FIELDS):
            continue
        inst, name, status, artist, title, album, pos, length, url = parts
        status = status.strip().lower()
        if status not in ("playing", "paused"):
            continue
        if not title.strip() or not _allowed(name, url, extra):
            continue
        try:
            pos_ms = int(float(pos) / 1000) if pos.strip() else 0
        except ValueError:
            pos_ms = 0
        try:
            dur_ms = int(float(length) / 1000) if length.strip() else 0
        except ValueError:
            dur_ms = 0
        track = {
            "title": title.strip(),
            "artist": artist.strip(),
            "album": album.strip(),
            "playing": status == "playing",
            "positionMs": max(0, pos_ms),
            "durationMs": max(0, dur_ms),
            "app": name,
            "player": inst,
        }
        key = (track["playing"], inst == prefer)
        if best is None or key > best_key:
            best, best_key = track, key
    return best


class MediaReader:
    """Drop-in untuk MediaReader versi Windows (start/stop/get)."""

    POLL_S = 0.35

    def __init__(self):
        self.lock = threading.Lock()
        self.current = None
        self._received_at = 0.0
        self._running = False
        self._thread = None
        self._player = None
        extra = os.environ.get("LIWER_PLAYERS", "")
        self._extra = tuple(p.strip().lower() for p in extra.split(",") if p.strip())

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._running = False

    def get(self):
        with self.lock:
            if not self.current or time.time() - self._received_at >= 8.0:
                return None
            data = dict(self.current)
            if data.get("playing"):
                pos = data.get("positionMs", 0) + (time.time() - self._received_at) * 1000
                dur = data.get("durationMs", 0)
                data["positionMs"] = int(min(pos, dur) if dur > 0 else pos)
            return data

    def _accept(self, data):
        with self.lock:
            if data is None:
                self.current = None
            else:
                self.current = data
                self._received_at = time.time()

    def _run(self):
        warned = False
        while self._running:
            if not shutil.which("playerctl"):
                if not warned:
                    notify("Liwer", "playerctl belum ke-install. "
                           "Install dulu (sudo apt install playerctl) biar lagu kedeteksi.")
                    warned = True
                time.sleep(5)
                continue
            try:
                res = subprocess.run(
                    ["playerctl", "-a", "metadata", "--format", _FORMAT],
                    capture_output=True, text=True, encoding="utf-8",
                    timeout=3,
                )
                track = parse_playerctl(res.stdout, self._extra, self._player)
                self._player = track["player"] if track else None
                self._accept(track)
            except Exception as exc:
                print(f"[MediaReader] error: {exc}", file=sys.stderr)
                self._accept(None)
            time.sleep(self.POLL_S)

    # --- kontrol (pengganti media key Windows) ---
    def control(self, command):
        if not shutil.which("playerctl"):
            return
        cmd = ["playerctl"]
        if self._player:
            cmd += ["-p", self._player]
        cmd.append(command)
        try:
            subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# X11 / XShape (ctypes, tanpa dependency pip)
# ---------------------------------------------------------------------------
class _Rect(ctypes.Structure):
    _fields_ = [("x", ctypes.c_short), ("y", ctypes.c_short),
                ("width", ctypes.c_ushort), ("height", ctypes.c_ushort)]


_SHAPE_BOUNDING, _SHAPE_INPUT = 0, 2
_SHAPE_SET = 0


class _X11:
    _inst = None

    @classmethod
    def get(cls):
        if cls._inst is None:
            cls._inst = cls()
        return cls._inst

    def __init__(self):
        self.ok = False
        self.dpy = None
        try:
            if not os.environ.get("DISPLAY"):
                return
            self.x11 = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
            self.xext = ctypes.CDLL(ctypes.util.find_library("Xext") or "libXext.so.6")
            x11, xext = self.x11, self.xext
            x11.XOpenDisplay.restype = ctypes.c_void_p
            x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
            x11.XFlush.argtypes = [ctypes.c_void_p]
            x11.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
            x11.XCloseDisplay.argtypes = [ctypes.c_void_p]
            xext.XShapeCombineRectangles.argtypes = [
                ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int,
                ctypes.c_int, ctypes.POINTER(_Rect), ctypes.c_int,
                ctypes.c_int, ctypes.c_int]
            xext.XShapeCombineMask.argtypes = [
                ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int,
                ctypes.c_int, ctypes.c_ulong, ctypes.c_int]
            xext.XShapeQueryExtension.argtypes = [
                ctypes.c_void_p, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int)]

            self.dpy = x11.XOpenDisplay(None)
            if not self.dpy:
                return
            ev, err = ctypes.c_int(), ctypes.c_int()
            if not xext.XShapeQueryExtension(self.dpy, ctypes.byref(ev), ctypes.byref(err)):
                return

            # Error X (mis. BadWindow) default-nya bunuh proses. Telen error
            # untuk koneksi kita aja; koneksi Tk tetap lewat handler aslinya.
            handler_t = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p)
            x11.XSetErrorHandler.argtypes = [handler_t]
            x11.XSetErrorHandler.restype = handler_t
            mine = self.dpy

            def _handler(dpy, event):
                if dpy == mine:
                    return 0
                return prev(dpy, event) if prev else 0

            self._handler = handler_t(_handler)
            prev = x11.XSetErrorHandler(self._handler)
            self.ok = True
        except Exception:
            self.ok = False

    def _flush(self):
        self.x11.XFlush(self.dpy)

    def set_input_passthrough(self, xid, enable):
        if not self.ok:
            return
        if enable:
            self.xext.XShapeCombineRectangles(
                self.dpy, xid, _SHAPE_INPUT, 0, 0, None, 0, _SHAPE_SET, 0)
        else:  # mask None = balik ke default (ikut bounding)
            self.xext.XShapeCombineMask(
                self.dpy, xid, _SHAPE_INPUT, 0, 0, 0, _SHAPE_SET)
        self._flush()

    def set_bounding_rects(self, xid, rects):
        if not self.ok:
            return
        if not rects:
            rects = [(0, 0, 1, 1)]
        arr = (_Rect * len(rects))(*[_Rect(int(x), int(y), max(1, int(w)), max(1, int(h)))
                                     for x, y, w, h in rects])
        self.xext.XShapeCombineRectangles(
            self.dpy, xid, _SHAPE_BOUNDING, 0, 0, arr, len(rects), _SHAPE_SET, 0)
        self._flush()

    def clear_bounding(self, xid):
        if not self.ok:
            return
        self.xext.XShapeCombineMask(self.dpy, xid, _SHAPE_BOUNDING, 0, 0, 0, _SHAPE_SET)
        self._flush()


def set_click_through(xid, enable=True):
    try:
        _X11.get().set_input_passthrough(int(xid), enable)
    except Exception:
        pass


def hide_from_taskbar(xid):
    """Window override-redirect memang nggak muncul di taskbar; nggak perlu apa-apa."""
    return None


def merge_rects(rects, pad=0):
    """Gabung kotak yang numpuk (x, y, w, h) biar region shape tetap kecil."""
    boxes = [[x - pad, y - pad, x + w + pad, y + h + pad] for x, y, w, h in rects]
    changed = True
    while changed and len(boxes) > 1:
        changed = False
        out = []
        while boxes:
            a = boxes.pop()
            i = 0
            while i < len(boxes):
                b = boxes[i]
                if a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]:
                    a = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                    boxes.pop(i)
                    changed = True
                else:
                    i += 1
            out.append(a)
        boxes = out
    return [(max(0, b[0]), max(0, b[1]), b[2] - max(0, b[0]), b[3] - max(0, b[1]))
            for b in boxes]


class ShapeUpdater:
    """Ganti -transparentcolor: potong window jadi kotak-kotak di sekitar teks.

    Tk di X11 nggak bisa bikin background transparan per-pixel, jadi region
    window dipotong sesuai bounding box item canvas (teks/gambar). Hasilnya
    kotak gelap tipis di belakang tiap baris, bukan seluruh window.
    """

    def __init__(self, root, canvas, transparent_color, pad=4, interval_ms=60):
        self.root, self.canvas = root, canvas
        self.transparent_color = transparent_color.lower()
        self.pad, self.interval = pad, interval_ms
        self._last = None
        self._running = False

    def start(self):
        if not _X11.get().ok:
            return False
        self._running = True
        self.root.after(self.interval, self._tick)
        return True

    def stop(self):
        self._running = False
        try:
            _X11.get().clear_bounding(self.root.winfo_id())
        except Exception:
            pass

    def _visible_rects(self):
        c = self.canvas
        rects = []
        for item in c.find_all():
            try:
                if c.itemcget(item, "state") == "hidden":
                    continue
                kind = c.type(item)
                if kind == "text":
                    if not c.itemcget(item, "text"):
                        continue
                elif kind != "image":
                    fill = (c.itemcget(item, "fill") or "").lower()
                    outline = (c.itemcget(item, "outline") or "").lower() \
                        if kind in ("rectangle", "oval", "polygon", "arc") else ""
                    solid = [v for v in (fill, outline) if v and v != self.transparent_color]
                    if not solid:
                        continue
                bb = c.bbox(item)
            except Exception:
                continue
            if bb:
                rects.append((bb[0], bb[1], bb[2] - bb[0], bb[3] - bb[1]))
        return merge_rects(rects, self.pad)

    def _tick(self):
        if not self._running:
            return
        try:
            rects = self._visible_rects()
            sig = tuple(rects)
            if sig != self._last:
                self._last = sig
                _X11.get().set_bounding_rects(self.root.winfo_id(), rects)
        except Exception:
            pass
        self.root.after(self.interval, self._tick)


# ---------------------------------------------------------------------------
# Work area, active window, screenshots
# ---------------------------------------------------------------------------
_work_cache = (0.0, None)


def get_work_area(fallback_w=0, fallback_h=0):
    """(left, top, right, bottom) area kerja tanpa panel/dock."""
    global _work_cache
    now = time.time()
    if _work_cache[1] and now - _work_cache[0] < 5.0:
        return _work_cache[1]
    area = (0, 0, fallback_w, fallback_h)
    if shutil.which("xprop"):
        try:
            out = subprocess.run(["xprop", "-root", "_NET_WORKAREA"],
                                 capture_output=True, text=True, timeout=2).stdout
            nums = [int(n) for n in re.findall(r"-?\d+", out.split("=", 1)[-1])]
            if len(nums) >= 4 and nums[2] > 0 and nums[3] > 0:
                x, y, w, h = nums[:4]
                area = (x, y, x + w, y + h)
        except Exception:
            pass
    _work_cache = (now, area)
    return area


def get_occupied_rects(skip_xid=0):
    """Window aktif saja (sama kayak versi Windows). Butuh xdotool."""
    if not shutil.which("xdotool"):
        return []
    try:
        active = subprocess.run(["xdotool", "getactivewindow"], capture_output=True,
                                text=True, timeout=2).stdout.strip()
        if not active or int(active) == int(skip_xid):
            return []
        if shutil.which("xprop"):
            wtype = subprocess.run(["xprop", "-id", active, "_NET_WM_WINDOW_TYPE"],
                                   capture_output=True, text=True, timeout=2).stdout
            if re.search(r"_(DESKTOP|DOCK)\b", wtype):
                return []
        geo = subprocess.run(["xdotool", "getwindowgeometry", "--shell", active],
                             capture_output=True, text=True, timeout=2).stdout
        vals = dict(re.findall(r"(\w+)=(-?\d+)", geo))
        x, y = int(vals["X"]), int(vals["Y"])
        w, h = int(vals["WIDTH"]), int(vals["HEIGHT"])
    except Exception:
        return []
    if w <= 80 or h <= 60 or x < -1000 or y < -1000:
        return []
    return [(x, y, x + w, y + h)]


def find_overlay_window(root):
    return root.winfo_id()


def grab_screen_edges(edges_from_image):
    """(edge map, scale, ox, oy) dari screenshot desktop; None kalau gagal.

    Jalan di X11. Di Wayland murni screenshot diblok, jadi auto-dodge otomatis
    jatuh ke mode kotak-window.
    """
    try:
        from PIL import ImageGrab
        shot = ImageGrab.grab()
        return edges_from_image(shot, 2), 2, 0, 0
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Fonts untuk render PIL (Scramble / Word Drop)
# ---------------------------------------------------------------------------
_font_cache = {}
_FALLBACKS = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
)
_LANG_FOR_SCRIPT = {"ja": "ja", "ko": "ko", "zh": "zh-cn"}


def pil_font_path(family, bold=False, script=""):
    key = (family, bool(bold), script)
    if key in _font_cache:
        return _font_cache[key]
    path = None
    if shutil.which("fc-match"):
        pattern = family or "sans-serif"
        if script in _LANG_FOR_SCRIPT:
            pattern = f":lang={_LANG_FOR_SCRIPT[script]}"
        if bold:
            pattern += ":weight=bold" if pattern.startswith(":") else ":bold"
        try:
            out = subprocess.run(["fc-match", "-f", "%{file}", pattern],
                                 capture_output=True, text=True, timeout=3).stdout.strip()
            if out and os.path.exists(out):
                path = out
        except Exception:
            pass
    if not path:
        path = next((p for p in _FALLBACKS if os.path.exists(p)), "")
    _font_cache[key] = path
    return path


LINUX_FONT_CHOICES = [
    "Sans", "Noto Sans", "Inter", "DejaVu Sans", "Ubuntu", "Cantarell",
    "Liberation Sans", "Monospace", "JetBrains Mono", "DejaVu Sans Mono",
]
