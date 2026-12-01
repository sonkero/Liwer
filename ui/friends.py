"""Friends + local chat tab for Liwer's unified panel.

No network here: contacts and messages live in config.json. "Send current
track" stores the playing song as that friend's last shared track, which is
what powers the Listening / Match cards.
"""

from __future__ import annotations

import tkinter as tk

from . import theme as T
from .widgets import Card, Entry, PillButton


def match_type(me, friend):
    """'song' for an exact track match, 'artist' for the same artist, else None."""
    title = (me.get("title") or "").strip().lower()
    artist = (me.get("artist") or "").strip().lower()
    f_title = (friend.get("title") or "").strip().lower()
    f_artist = (friend.get("artist") or "").strip().lower()
    if not (title and artist and f_title and f_artist):
        return None
    if f_title == title and f_artist == artist:
        return "song"
    return "artist" if f_artist == artist else None


def append_message(chats, name, text, mine=True):
    """Append to a thread and return it; caller persists the config."""
    thread = chats.setdefault(name, [])
    thread.append({"from": "me" if mine else name, "text": text})
    return thread


class FriendsTab:
    def __init__(self, parent, app, tr, save):
        self.app = app
        self.cfg = app.cfg
        self.tr = tr
        self.save = save
        self.names = []
        self.msg_var = tk.StringVar()
        self.new_var = tk.StringVar()
        self.frame = tk.Frame(parent, bg=T.BG_APP)
        self._build()
        self.refresh()

    def _build(self):
        left = tk.Frame(self.frame, bg=T.BG_APP, width=170)
        left.pack(side="left", fill="y", padx=(0, 8))

        add_row = tk.Frame(left, bg=T.BG_APP)
        add_row.pack(fill="x")
        self.new_entry = Entry(add_row, textvariable=self.new_var)
        self.new_entry.pack(side="left", fill="x", expand=True)
        PillButton(add_row, text="+", command=self.add_friend, variant="secondary",
                   width=3, height=26).pack(side="left", padx=(4, 0))
        self.new_entry.bind("<Return>", lambda _event: self.add_friend())

        self.friend_list = tk.Listbox(
            left, bg=T.SURFACE, fg=T.TEXT, selectbackground=T.ACCENT,
            selectforeground=T.INK, highlightbackground=T.BORDER,
            highlightcolor=T.ACCENT, highlightthickness=1, relief="flat",
            font=T.FONT_BUTTON, height=9, width=20, exportselection=False,
        )
        self.friend_list.pack(fill="both", expand=True, pady=(6, 0))
        self.friend_list.bind("<<ListboxSelect>>", self._on_select)
        self.remove_btn = PillButton(
            left, text=self.tr("Remove"), command=self.remove_friend,
            variant="ghost", height=26,
        )
        self.remove_btn.pack(fill="x", pady=(6, 0))

        right = tk.Frame(self.frame, bg=T.BG_APP)
        right.pack(side="left", fill="both", expand=True)

        info = Card(right, padding=T.PAD_SMALL)
        info.pack(fill="x")
        inner = info._inner
        self.card_title = tk.Label(inner, text="", bg=T.SURFACE, fg=T.TEXT,
                                   font=T.FONT_SECTION, anchor="w", justify="left")
        self.card_title.pack(fill="x", anchor="w")
        self.card_match = tk.Label(inner, text="", bg=T.SURFACE, fg=T.ACCENT,
                                   font=T.FONT_UI_SMALL, anchor="w", justify="left")
        self.card_match.pack(fill="x", anchor="w", pady=(2, 0))
        self.card_line = tk.Label(inner, text="", bg=T.SURFACE, fg=T.TEXT_MUTED,
                                  font=T.FONT_UI_SMALL, anchor="w", wraplength=330,
                                  justify="left")
        self.card_line.pack(fill="x", anchor="w", pady=(2, 0))

        actions = tk.Frame(inner, bg=T.SURFACE)
        actions.pack(fill="x", pady=(6, 0))
        self.track_btn = PillButton(actions, text=self.tr("Send current track"),
                                    command=self.send_track, height=30)
        self.track_btn.pack(side="left")
        self.copy_btn = PillButton(actions, text=self.tr("Copy title"),
                                   command=self.copy_title, variant="secondary", height=30)
        self.copy_btn.pack(side="left", padx=(6, 0))
        self.hint = tk.Label(inner, text=self.tr("Chat is stored locally on this device."),
                             bg=T.SURFACE, fg=T.TEXT_MUTED, font=T.FONT_UI_SMALL,
                             anchor="w", justify="left")
        self.hint.pack(fill="x", anchor="w", pady=(6, 0))

        chat = Card(right, padding=T.PAD_SMALL)
        chat.pack(fill="both", expand=True, pady=(8, 0))
        chat_inner = chat._inner
        self.chat_view = tk.Text(
            chat_inner, height=9, wrap="word", bg=T.FIELD_BG, fg=T.TEXT,
            insertbackground=T.TEXT, relief="flat", highlightbackground=T.BORDER,
            highlightcolor=T.ACCENT, highlightthickness=1, font=T.FONT_UI_SMALL,
            state="disabled",
        )
        self.chat_view.pack(fill="both", expand=True)
        entry_row = tk.Frame(chat_inner, bg=T.SURFACE)
        entry_row.pack(fill="x", pady=(6, 0))
        self.msg_entry = Entry(entry_row, textvariable=self.msg_var)
        self.msg_entry.pack(side="left", fill="x", expand=True)
        self.msg_entry.bind("<Return>", lambda _event: self.send_message())
        PillButton(entry_row, text=self.tr("Send"), command=self.send_message,
                   height=30).pack(side="left", padx=(6, 0))

    # ---------------------------------------------------------------- helpers
    def _me(self):
        return (self.app.media.get() or {}) if getattr(self.app, "media", None) else {}

    def current(self):
        selected = self.friend_list.curselection()
        if not selected:
            return None
        idx = selected[0]
        return self.names[idx] if idx < len(self.names) else None

    def _badge(self, name):
        kind = match_type(self._me(), self.cfg.get("friends", {}).get(name) or {})
        return {"song": "  🎯", "artist": "  🎵"}.get(kind, "")

    def refresh(self):
        self.names = list((self.cfg.get("friends") or {}).keys())
        keep = self.current()
        self.friend_list.delete(0, tk.END)
        for name in self.names:
            self.friend_list.insert(tk.END, f"{name}{self._badge(name)}")
        if self.names:
            idx = self.names.index(keep) if keep in self.names else 0
            self.friend_list.selection_set(idx)
        self._on_select()

    def _on_select(self, _event=None):
        name = self.current()
        me = self._me()
        has_track = bool((me.get("title") or "").strip() and (me.get("artist") or "").strip())
        self.track_btn.configure(state="normal" if (name and has_track) else "disabled")
        self.copy_btn.configure(state="normal" if name else "disabled")
        self.remove_btn.configure(state="normal" if name else "disabled")
        self.msg_entry.configure(state="normal" if name else "disabled")

        if not name:
            self.card_title.configure(text=self.tr("No friends yet"))
            self.card_match.configure(text="")
            self.card_line.configure(text=self.tr("Add a name above to start chatting."))
            self._render_chat()
            return

        friend = (self.cfg.get("friends") or {}).get(name) or {}
        title, artist = friend.get("title", ""), friend.get("artist", "")
        if title and artist:
            self.card_title.configure(text=f"🎧 {name}: {title} — {artist}")
        else:
            self.card_title.configure(text=f"🎧 {name}")
        kind = match_type(me, friend)
        self.card_match.configure(text={
            "song": self.tr("Same song as you!"),
            "artist": self.tr("Same artist") + f": {me.get('artist', '')}",
        }.get(kind, ""))
        self.card_line.configure(text=friend.get("line") or self.tr("No shared track yet"))
        self._render_chat()

    def _render_chat(self):
        name = self.current()
        lines = []
        for msg in (self.cfg.get("chats") or {}).get(name, []):
            who = self.tr("You") if msg.get("from") == "me" else msg.get("from", "")
            lines.append(f"{who}: {msg.get('text', '')}")
        self.chat_view.configure(state="normal")
        self.chat_view.delete("1.0", "end")
        self.chat_view.insert("1.0", "\n".join(lines))
        self.chat_view.configure(state="disabled")
        self.chat_view.see("end")

    # ---------------------------------------------------------------- actions
    def add_friend(self):
        name = self.new_var.get().strip()
        if not name:
            return
        friends = self.cfg.setdefault("friends", {})
        if name in friends:
            self.new_var.set("")
            return
        friends[name] = {}
        self.cfg.setdefault("chats", {}).setdefault(name, [])
        self.save(self.cfg)
        self.new_var.set("")
        self.refresh()
        if name in self.names:
            self.friend_list.selection_set(self.names.index(name))
            self._on_select()

    def remove_friend(self):
        name = self.current()
        if not name:
            return
        (self.cfg.get("friends") or {}).pop(name, None)
        (self.cfg.get("chats") or {}).pop(name, None)
        self.save(self.cfg)
        self.refresh()

    def send_track(self):
        name = self.current()
        me = self._me()
        title = (me.get("title") or "").strip()
        artist = (me.get("artist") or "").strip()
        if not (name and title and artist):
            self.hint.configure(text=self.tr("Play a song first"))
            return
        friend = self.cfg.setdefault("friends", {}).setdefault(name, {})
        friend.update({"title": title, "artist": artist})
        append_message(self.cfg.setdefault("chats", {}), name, f"🎵 {title} — {artist}")
        self.save(self.cfg)
        self.hint.configure(text=self.tr("Chat is stored locally on this device."))
        self.refresh()
        if name in self.names:
            self.friend_list.selection_set(self.names.index(name))
            self._on_select()

    def copy_title(self):
        friend = (self.cfg.get("friends") or {}).get(self.current()) or {}
        title = friend.get("title") or ""
        artist = friend.get("artist") or ""
        text = f"{title} — {artist}".strip(" —")
        if text:
            self.frame.clipboard_clear()
            self.frame.clipboard_append(text)

    def send_message(self):
        name, text = self.current(), self.msg_var.get().strip()
        if not (name and text):
            return
        append_message(self.cfg.setdefault("chats", {}), name, text)
        self.save(self.cfg)
        self.msg_var.set("")
        self._render_chat()
