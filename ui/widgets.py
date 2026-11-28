"""Reusable Tk widgets dressed in Liwer's design tokens.

Pure tkinter + Pillow only — no new dependencies. Every widget below is a
drop-in replacement for the default Tk look used by the settings and control
panel windows.

Backgrounds: widgets that sit on a card or window take that parent's
background (see _bg_of) instead of a fixed token. Hard-coding BG_APP inside a
SURFACE card was invisible in dark but painted patchy boxes in light.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from . import theme as T


def _bg_of(parent) -> str:
    """Background of the container a widget is placed in."""
    try:
        return parent.cget("bg")
    except Exception:
        return T.BG_APP


def apply_window_style(win: tk.Toplevel | tk.Tk) -> None:
    """Apply the base look to a window."""
    win.configure(bg=T.BG_APP)


def section_header(parent, text: str) -> tk.Label:
    """A section title with the accent color."""
    lbl = tk.Label(
        parent,
        text=text,
        bg=_bg_of(parent),
        fg=T.ACCENT,
        font=T.FONT_SECTION,
    )
    return lbl


class Card(tk.Frame):
    """A subtle elevated container — use it to group related settings."""

    def __init__(self, parent, padding: int = T.PAD, **kwargs):
        super().__init__(
            parent,
            bg=T.SURFACE,
            highlightbackground=T.BORDER,
            highlightthickness=1,
            bd=0,
            **kwargs,
        )
        self._pad = padding
        self._inner = tk.Frame(self, bg=T.SURFACE)
        self._inner.pack(fill=tk.BOTH, expand=True, padx=padding, pady=padding)

    def add(self, widget, **pack_kwargs):
        """Convenience: pack a widget into the card's inner area."""
        widget.pack(in_=self._inner, **pack_kwargs)
        return widget


class PillButton(tk.Button):
    """Flat pill-style button with primary / secondary / danger / ghost variants."""

    @staticmethod
    def _variants(parent_bg):
        # (fill, text, hover fill). Text color never changes on hover: the old
        # tuple swapped it to a near-background color, so labels vanished.
        return {
            "primary": (T.ACCENT, T.INK, T.ACCENT_HOVER),
            "secondary": (T.SURFACE_HOVER, T.TEXT, T.BORDER),
            "danger": (T.DANGER, T.INK, T.DANGER_HOVER),
            "ghost": (parent_bg, T.TEXT_MUTED, T.SURFACE_HOVER),
        }

    def __init__(
        self,
        parent,
        text: str = "",
        command=None,
        variant: str = "primary",
        width: int | None = None,
        height: int = T.BUTTON_HEIGHT,
        font=None,
        **kwargs,
    ):
        variants = self._variants(_bg_of(parent))
        bg, fg, hover = variants.get(variant, variants["primary"])
        super().__init__(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=hover,
            activeforeground=fg,
            relief="flat",
            bd=0,
            highlightthickness=0,
            font=font or T.FONT_BUTTON,
            cursor="hand2",
            width=width,
            height=1,
            # Tk's height is in text lines, not pixels; pad to the requested px.
            pady=max(0, (height - 28) // 2),
            **kwargs,
        )
        self._variant = variant
        self._colors = (bg, fg, hover)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)

    def _on_enter(self, _event):
        self.configure(bg=self._colors[2])

    def _on_leave(self, _event):
        self.configure(bg=self._colors[0])


class Toggle(tk.Checkbutton):
    """A themed checkbox / toggle switch."""

    def __init__(
        self,
        parent,
        text: str = "",
        variable=None,
        command=None,
        **kwargs,
    ):
        bg = _bg_of(parent)
        super().__init__(
            parent,
            text=text,
            variable=variable,
            command=command,
            bg=bg,
            fg=T.TEXT,
            selectcolor=T.FIELD_BG,
            activebackground=bg,
            activeforeground=T.TEXT,
            relief="flat",
            bd=0,
            highlightthickness=0,
            font=T.FONT_BUTTON,
            cursor="hand2",
            **kwargs,
        )


class SettingRow(tk.Frame):
    """Label + control on one grid row, with consistent spacing."""

    def __init__(self, parent, label: str, control: tk.Widget, pady: int = T.ROW_GAP):
        bg = _bg_of(parent)
        super().__init__(parent, bg=bg)
        self.label = tk.Label(
            self,
            text=label,
            bg=bg,
            fg=T.TEXT,
            font=T.FONT_BUTTON,
            anchor="w",
        )
        self.label.pack(side=tk.LEFT, anchor="w")
        self.control = control
        control.pack(in_=self, side=tk.RIGHT, anchor="e")
        # Control is created as a sibling of this frame; raise it or the
        # frame's opaque background hides it completely.
        control.lift()


class OptionMenu(tk.Menubutton):
    """A real dropdown button: shows the current value and an arrow."""

    def __init__(self, parent, variable, *values, command=None, width: int = 22,
                 font=None, **kwargs):
        font = font or T.FONT_BUTTON
        super().__init__(
            parent,
            textvariable=variable,
            indicatoron=True,
            direction="right",
            relief="flat",
            bg=T.SURFACE_HOVER,
            fg=T.TEXT,
            activebackground=T.BORDER,
            activeforeground=T.TEXT,
            highlightthickness=1,
            highlightbackground=T.CONTROL_EDGE,
            highlightcolor=T.CONTROL_EDGE,
            bd=0,
            font=font,
            width=width,
            cursor="hand2",
            **kwargs,
        )
        menu = tk.Menu(
            self, tearoff=0, bg=T.SURFACE, fg=T.TEXT,
            activebackground=T.ACCENT, activeforeground=T.INK,
            font=font,
        )
        for value in values:
            menu.add_radiobutton(
                label=value, variable=variable, value=value,
                command=(lambda v=value: command(v)) if command else None,
            )
        self.configure(menu=menu)


class Scale(tk.Scale):
    """Themed horizontal scale: compact, not a full-width empty box."""

    def __init__(self, parent, length: int = 160, **kwargs):
        super().__init__(
            parent,
            orient="horizontal",
            bg=T.SLIDER,
            fg=T.TEXT,
            troughcolor=T.SURFACE_HOVER,
            activebackground=T.ACCENT,
            highlightthickness=0,
            bd=0,
            sliderlength=20,
            width=14,
            length=length,
            font=T.FONT_UI_SMALL,
            **kwargs,
        )


class Entry(tk.Entry):
    """Themed single-line entry."""

    def __init__(self, parent, font=None, **kwargs):
        super().__init__(
            parent,
            bg=T.FIELD_BG,
            fg=T.TEXT,
            insertbackground=T.TEXT,
            highlightbackground=T.BORDER,
            highlightcolor=T.ACCENT,
            highlightthickness=1,
            bd=0,
            relief="flat",
            font=font or T.FONT_BUTTON,
            **kwargs,
        )


def track_card_look(canvas: tk.Canvas) -> dict:
    """Return the current track-card style dict for the overlay."""
    return {
        "bg": T.CARD_BG,
        "shadow": T.CARD_SHADOW,
        "text": T.TRACK_TEXT,
    }
