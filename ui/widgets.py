"""Reusable Tk widgets dressed in Liwer's design tokens.

Pure tkinter + Pillow only — no new dependencies. Every widget below is a
drop-in replacement for the default Tk look used by the settings and control
panel windows.
"""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageDraw, ImageTk

from . import theme as T


def apply_window_style(win: tk.Toplevel | tk.Tk) -> None:
    """Apply the base dark look to a window."""
    win.configure(bg=T.BG_APP)


def section_header(parent, text: str) -> tk.Label:
    """A section title with the accent color."""
    lbl = tk.Label(
        parent,
        text=text,
        bg=T.BG_APP,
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
    """Flat pill-style button with primary / danger variants."""

    VARIANTS = {
        "primary": (T.ACCENT, T.INK, T.ACCENT_HOVER, T.ACCENT_ACTIVE),
        "secondary": (T.SURFACE_HOVER, T.TEXT, T.BORDER, T.SURFACE_HOVER),
        "danger": (T.DANGER, T.INK, T.DANGER_HOVER, T.DANGER_HOVER),
        "ghost": (T.BG_APP, T.TEXT_MUTED, T.SURFACE_HOVER, T.BORDER),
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
        bg, fg, active_bg, active_fg = self.VARIANTS.get(
            variant, self.VARIANTS["primary"]
        )
        super().__init__(
            parent,
            text=text,
            command=command,
            bg=bg,
            fg=fg,
            activebackground=active_bg,
            activeforeground=active_fg,
            relief="flat",
            bd=0,
            highlightthickness=0,
            font=font or T.FONT_BUTTON,
            cursor="hand2",
            width=width,
            height=max(1, height // 10),  # Tk button height is in text lines
            **kwargs,
        )
        self._variant = variant
        self._colors = (bg, fg, active_bg, active_fg)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)

    def _on_enter(self, _event):
        self.configure(bg=self._colors[2], fg=self._colors[3])

    def _on_leave(self, _event):
        self.configure(bg=self._colors[0], fg=self._colors[1])


class RoundedButton(tk.Canvas):
    """Anti-aliased rounded button for accent-colored actions (no native border)."""

    VARIANTS = PillButton.VARIANTS

    def __init__(
        self,
        parent,
        text: str = "",
        command=None,
        variant: str = "primary",
        width: int | None = None,
        height: int = T.BUTTON_HEIGHT,
        font=None,
        radius: int = 12,
        **kwargs,
    ):
        try:
            parent_bg = parent.cget("bg")
        except Exception:
            parent_bg = T.BG_APP
        super().__init__(
            parent,
            width=width or 10,
            height=height,
            bg=parent_bg,
            highlightthickness=0,
            bd=0,
            **kwargs,
        )
        self._text = text
        self._command = command
        self._colors = self.VARIANTS.get(variant, self.VARIANTS["primary"])
        self._font = font or T.FONT_BUTTON
        self._radius = radius
        self._fill = self._colors[0]
        self._photo = None
        self._bg_item = self.create_image(0, 0, anchor="nw")
        self._text_item = self.create_text(
            0, 0, text=text, font=self._font, fill=self._colors[1]
        )
        self.bind("<Configure>", self._draw)
        self.bind("<Enter>", lambda _e: self._set_fill(self._colors[2], self._colors[3]))
        self.bind("<Leave>", lambda _e: self._set_fill(self._colors[0], self._colors[1]))
        self.bind("<Button-1>", lambda _e: self._set_fill(self._colors[3], self._colors[1]))
        self.bind("<ButtonRelease-1>", self._on_release)

    def _set_fill(self, fill, fg):
        self._fill = fill
        self.itemconfigure(self._text_item, fill=fg)
        self._draw()

    def _draw(self, _event=None):
        w = max(1, self.winfo_width())
        h = max(1, self.winfo_height())
        scale = 4
        img = Image.new("RGBA", (w * scale, h * scale), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        radius = min(self._radius, h // 2, w // 2) * scale
        draw.rounded_rectangle(
            (0, 0, w * scale - 1, h * scale - 1), radius=radius, fill=self._fill
        )
        img = img.resize((w, h), Image.Resampling.LANCZOS)
        self._photo = ImageTk.PhotoImage(img)
        self.itemconfigure(self._bg_item, image=self._photo)
        self.coords(self._text_item, w / 2, h / 2)

    def _on_release(self, event):
        self._set_fill(self._colors[0], self._colors[1])
        if 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height():
            if self._command:
                self._command()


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
        kwargs.setdefault("font", T.FONT_BUTTON)
        super().__init__(
            parent,
            text=text,
            variable=variable,
            command=command,
            bg=T.BG_APP,
            fg=T.TEXT,
            selectcolor=T.SURFACE,
            activebackground=T.BG_APP,
            activeforeground=T.TEXT,
            relief="flat",
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            **kwargs,
        )


class SettingRow(tk.Frame):
    """Label + control on one grid row, with consistent spacing."""

    def __init__(self, parent, label: str, control: tk.Widget, pady: int = T.ROW_GAP):
        super().__init__(parent, bg=T.BG_APP)
        self.label = tk.Label(
            self,
            text=label,
            bg=T.BG_APP,
            fg=T.TEXT,
            font=T.FONT_BUTTON,
            anchor="w",
        )
        self.label.pack(side=tk.LEFT, anchor="w")
        self.control = control
        control.pack(in_=self, side=tk.RIGHT, anchor="e")
        # Control is created before this row, so the row paints over it unless
        # the control is raised: without this every dropdown looks missing.
        control.lift()


class OptionMenu(tk.OptionMenu):
    """Themed OptionMenu — keeps the default Tk dropdown but dresses it up."""

    def __init__(self, parent, variable, *values, command=None, width: int = 26,
                 font=None, **kwargs):
        super().__init__(
            parent,
            variable,
            *values,
            command=command,
            **kwargs,
        )
        font = font or T.FONT_BUTTON
        self.configure(
            bg=T.SURFACE,
            fg=T.TEXT,
            font=font,
        )
        menu = self.nametowidget(self["menu"])
        menu.configure(
            bg=T.SURFACE,
            fg=T.TEXT,
            activebackground=T.ACCENT,
            activeforeground=T.INK,
            bd=0,
            relief="flat",
            font=font,
        )


class Scale(tk.Scale):
    """Themed horizontal scale."""

    def __init__(self, parent, **kwargs):
        kwargs.setdefault("font", T.FONT_BUTTON)
        kwargs.setdefault("bg", T.BORDER)
        kwargs.setdefault("troughcolor", T.SURFACE_HOVER)
        super().__init__(
            parent,
            orient="horizontal",
            fg=T.TEXT,
            activebackground=T.ACCENT,
            highlightthickness=0,
            bd=0,
            **kwargs,
        )


class Entry(tk.Entry):
    """Themed single-line entry."""

    def __init__(self, parent, **kwargs):
        kwargs.setdefault("font", T.FONT_BUTTON)
        super().__init__(
            parent,
            bg=T.SURFACE,
            fg=T.TEXT,
            insertbackground=T.TEXT,
            highlightbackground=T.BORDER,
            highlightthickness=1,
            bd=0,
            relief="flat",
            **kwargs,
        )


def track_card_look(canvas: tk.Canvas) -> dict:
    """Return the current track-card style dict for the overlay."""
    return {
        "bg": T.CARD_BG,
        "shadow": T.CARD_SHADOW,
        "text": T.TRACK_TEXT,
    }