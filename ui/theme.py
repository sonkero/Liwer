"""Liwer design tokens — single source of truth for colors, fonts, spacing.

Everything here is pure Python stdlib constants so the overlay + settings +
control panel share one look without pulling in new dependencies.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Palette (dark-first, aesthetic)
# ---------------------------------------------------------------------------
BG_APP = "#0F1117"        # root window / app background
SURFACE = "#161923"       # elevated card / panel surface
SURFACE_HOVER = "#1E212D" # hover state for buttons / rows
BORDER = "#2A2E3C"        # subtle card border
TEXT = "#E8E8F0"          # primary text
TEXT_MUTED = "#8B8FA3"    # secondary / hint text
TEXT_DIM = "#5A5E6E"      # disabled / placeholder text
ACCENT = "#00FF88"        # brand green (primary action)
ACCENT_HOVER = "#38EF7D"  # brand green hover
ACCENT_ACTIVE = "#00E57A" # brand green pressed
DANGER = "#FF5252"        # destructive action (quit / close)
DANGER_HOVER = "#FF7A7A"
INK = "#08130D"           # text on top of accent (dark enough for contrast)
FIELD_BG = "#161923"      # text-entry / checkbox-box fill
SLIDER = "#0F1117"        # slider knob (turns ACCENT on hover)
CONTROL_EDGE = "#1E212D"  # 1px edge on dropdowns (invisible in dark on purpose)

# Track card (overlay)
CARD_BG = "#1C1C26"
CARD_SHADOW = "#000000"
TRACK_TEXT = "#A0A0AC"

# Transparent key color used by the overlay window
TRANSPARENT_COLOR = "#010101"

# Settings/control-panel palette. Overlay tokens (CARD_*, TRANSPARENT_COLOR)
# stay fixed so switching the UI theme never changes the lyric overlay.
_UI_DARK = {name: globals()[name] for name in (
    "BG_APP", "SURFACE", "SURFACE_HOVER", "BORDER", "TEXT", "TEXT_MUTED",
    "TEXT_DIM", "ACCENT", "ACCENT_HOVER", "ACCENT_ACTIVE", "DANGER",
    "DANGER_HOVER", "INK", "FIELD_BG", "SLIDER", "CONTROL_EDGE")}
_UI_LIGHT = {
    # Soft off-white, not paper-white: the page is a cool light gray and the
    # cards are one small step brighter, so nothing glares on a dark desktop.
    # Every text pair clears WCAG AA (4.5:1); accents are deep green, not neon.
    "BG_APP": "#E7EAF0",         # window
    "SURFACE": "#F4F6FA",        # cards (everything inside a card uses this)
    "SURFACE_HOVER": "#DDE2EA",  # control fill: buttons, dropdowns, slider trough
    "BORDER": "#CBD2DD",
    "TEXT": "#1A2130",
    "TEXT_MUTED": "#566074",
    "TEXT_DIM": "#8590A3",
    "ACCENT": "#0B7A53",
    "ACCENT_HOVER": "#096647",   # hover/press get DARKER so white text stays readable
    "ACCENT_ACTIVE": "#075238",
    "DANGER": "#C23B30",
    "DANGER_HOVER": "#A83026",
    "INK": "#FFFFFF",
    "FIELD_BG": "#FFFFFF",       # inputs and checkbox boxes: the one white spot
    "SLIDER": "#8A95A8",
    "CONTROL_EDGE": "#C4CBD7",
}


_UI_MONO = {
    # Pure black-and-white: exact neutral grays (R=G=B), no tint, no neon. The
    # surfaces sit around 68% luminance (Light is 92%), so it stays easy on the
    # eyes without going dark. The accent is charcoal, not green. DANGER is the
    # one tinted color (a muted dark red), kept so a destructive button still
    # reads as one if it is ever added back.
    "BG_APP": "#C8C8C8",
    "SURFACE": "#D6D6D6",
    "SURFACE_HOVER": "#BDBDBD",
    "BORDER": "#A3A3A3",
    "TEXT": "#111111",
    "TEXT_MUTED": "#383838",
    "TEXT_DIM": "#626262",
    "ACCENT": "#1B1B1B",
    "ACCENT_HOVER": "#343434",
    "ACCENT_ACTIVE": "#0B0B0B",
    "DANGER": "#5C2323",
    "DANGER_HOVER": "#7A3030",
    "INK": "#F2F2F2",
    "FIELD_BG": "#E9E9E9",
    "SLIDER": "#6E6E6E",
    "CONTROL_EDGE": "#B0B0B0",
}

_UI_PALETTES = {"Dark": _UI_DARK, "Light": _UI_LIGHT, "Mono": _UI_MONO}


def set_ui_theme(name: str) -> None:
    """Switch the settings palette ("Dark", "Light" or "Mono"); widgets read
    T.* when they are built. Unknown names fall back to Dark."""
    palette = _UI_PALETTES.get(name, _UI_DARK)
    for key, value in palette.items():
        globals()[key] = value

# ---------------------------------------------------------------------------
# Typography
# ---------------------------------------------------------------------------
FONT_UI = ("Segoe UI Variable Text", 10)
FONT_UI_BOLD = ("Segoe UI Variable Text", 10, "bold")
FONT_UI_SMALL = ("Segoe UI Variable Text", 9)
FONT_SECTION = ("Segoe UI Variable Text", 10, "bold")
FONT_BUTTON = ("Segoe UI Variable Text", 10)
FONT_TITLE = ("Segoe UI Variable Text", 12, "bold")

# ---------------------------------------------------------------------------
# Layout metrics
# ---------------------------------------------------------------------------
CARD_RADIUS = 10
PAD = 14
PAD_SMALL = 8
SECTION_GAP = 12
ROW_GAP = 6
BUTTON_HEIGHT = 34
BUTTON_PAD_X = 14
WINDOW_WIDTH = 420
WINDOW_MIN_WIDTH = 320

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def blend(start: str, end: str, t: float) -> str:
    """Linear blend between two hex colors; t in [0, 1]."""
    sr, sg, sb = hex_to_rgb(start)
    er, eg, eb = hex_to_rgb(end)
    return "#{:02X}{:02X}{:02X}".format(
        int(sr + (er - sr) * t),
        int(sg + (eg - sg) * t),
        int(sb + (eb - sb) * t),
    )


def accent_disabled() -> str:
    return blend(ACCENT, TEXT_DIM, 0.55)