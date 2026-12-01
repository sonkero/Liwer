"""Settings rows for the Liwer server: connect as a client, and (host build only)
start/stop your own server from the app.

The HOST SERVER block only appears when `app.host_server` exists, i.e. when the
host-only liwer_server.py is next to the app. The public release never has it.
"""

from __future__ import annotations

import threading
import time
import tkinter as tk

from . import theme as T
from .friends import valid_username
from .netclient import DEFAULT_SERVER_URL, normalize_url
from .widgets import Entry, PillButton, SettingRow, Toggle, section_header


def run_bg(widget, work, done):
    """Run work() -> (ok, value) off the UI thread, then done(ok, value) on it."""
    box = []

    def runner():
        try:
            box.append(work())
        except Exception as exc:  # noqa: BLE001
            box.append((False, str(exc)))

    threading.Thread(target=runner, daemon=True).start()

    def poll():
        try:
            if not widget.winfo_exists():
                return
        except tk.TclError:
            return
        if box:
            done(*box[0])
        else:
            widget.after(100, poll)

    widget.after(100, poll)


def _friends_tab(app):
    return getattr(app, "panel_friends", None)


def build_server_rows(app, inner, row, save):
    """Add the SERVER (+ HOST SERVER) rows to the settings grid; return next row."""
    tr, cfg = app.tr, app.cfg
    pos = {"row": row}

    def header(text):
        section_header(inner, tr(text)).grid(
            row=pos["row"], column=0, columnspan=2, sticky="ew",
            pady=(T.SECTION_GAP, T.ROW_GAP))
        pos["row"] += 1

    def full(widget, sticky="ew", **grid):
        widget.grid(row=pos["row"], column=0, columnspan=2, sticky=sticky, **grid)
        pos["row"] += 1

    # ------------------------------------------------------------ client side
    header("SERVER")
    url_var = tk.StringVar(value=cfg.get("server_url") or normalize_url(DEFAULT_SERVER_URL))
    name_var = tk.StringVar(value=cfg.get("username", ""))
    full(SettingRow(inner, tr("Server link"), Entry(inner, textvariable=url_var, width=28)))
    full(SettingRow(inner, tr("Username"), Entry(inner, textvariable=name_var, width=28)))

    status_lbl = tk.Label(inner, text="", bg=T.SURFACE, fg=T.TEXT_MUTED,
                          font=T.FONT_UI_SMALL, wraplength=420, justify="center")

    def say(text, color=None):
        status_lbl.configure(text=text, fg=color or T.TEXT_MUTED)

    def idle_status():
        if app.net.enabled:
            say(f"● {tr('Connected as')} @{app.net.user}", T.ACCENT)
        else:
            say("○ " + tr("Not connected"))

    def sync_friends_tab():
        tab = _friends_tab(app)
        if tab is not None:
            try:
                tab.net = app.net
                tab._last_poll = 0.0
                tab.hint.configure(text=tr(
                    "Chat is synced through your server." if app.net.enabled
                    else "Chat is local, stored on this device."))
                tab.refresh()
            except tk.TclError:
                pass

    def connect():
        url = normalize_url(url_var.get())
        ok, name = valid_username(name_var.get())
        if not url:
            return say(tr("Enter the server link first."), T.DANGER)
        if not ok:
            return say(tr(name), T.DANGER)
        say(tr("Connecting..."))

        def done(ok_, msg):
            if ok_:
                url_var.set(app.net.base)
                save()
                idle_status()
                sync_friends_tab()
            else:
                say(tr(str(msg)), T.DANGER)

        run_bg(inner, lambda: app.net.connect(url, name), done)

    def disconnect():
        app.net.disconnect()
        idle_status()
        sync_friends_tab()

    btns = tk.Frame(inner, bg=T.SURFACE)
    PillButton(btns, text=tr("Connect"), command=connect).pack(side="left")
    PillButton(btns, text=tr("Disconnect"), command=disconnect,
               variant="secondary").pack(side="left", padx=(8, 0))
    full(btns, sticky="", pady=T.ROW_GAP)
    full(status_lbl)
    idle_status()

    # -------------------------------------------------------------- host side
    host = getattr(app, "host_server", None)
    if host is None:
        return pos["row"]

    header("HOST SERVER")
    port_var = tk.StringVar(value=str(cfg.get("host_port", 8765)))
    full(SettingRow(inner, tr("Port"), Entry(inner, textvariable=port_var, width=8)))

    auto = tk.BooleanVar(value=bool(cfg.get("host_autostart", False)))
    tunnel = tk.BooleanVar(value=bool(cfg.get("host_tunnel", False)))

    def apply_auto():
        cfg["host_autostart"] = bool(auto.get())
        save()

    def apply_tunnel():
        cfg["host_tunnel"] = bool(tunnel.get())
        save()
        host.set_tunnel(tunnel.get())

    full(Toggle(inner, tr("Start server when Liwer starts"), variable=auto,
                command=apply_auto), sticky="w", pady=T.ROW_GAP)
    full(Toggle(inner, tr("Share online (Cloudflare tunnel)"), variable=tunnel,
                command=apply_tunnel), sticky="w", pady=T.ROW_GAP)

    info_var = tk.StringVar()
    note = {"text": ""}
    info_lbl = tk.Label(inner, textvariable=info_var, bg=T.SURFACE, fg=T.TEXT_MUTED,
                        font=T.FONT_UI_SMALL, wraplength=420, justify="center")

    def toggle_server():
        if host.running:
            host.stop()
        else:
            try:
                port = int(port_var.get())
                if not 1024 <= port <= 65535:
                    raise ValueError
            except ValueError:
                note["text"] = tr("Port must be a number between 1024 and 65535.")
                paint()
                return
            cfg["host_port"] = port
            save()
            note["text"] = ""
            ok, err = host.start(port=port, tunnel=bool(tunnel.get()))
            if not ok:
                paint()
                return
            if not url_var.get().strip():
                url_var.set(host.urls()["local"])  # point your own client at it
        paint()

    def copy_link():
        if host.running:
            inner.clipboard_clear()
            inner.clipboard_append(host.best_url())

    def users_popup():
        top = inner.winfo_toplevel()
        win = tk.Toplevel(top)
        win.title(tr("Registered users"))
        win.configure(bg=T.BG_APP)
        win.geometry("340x380")
        win.transient(top)
        body = tk.Frame(win, bg=T.BG_APP)
        body.pack(fill="both", expand=True, padx=14, pady=14)

        def render():
            for child in body.winfo_children():
                child.destroy()
            users = host.users() if host.running else []
            if not users:
                tk.Label(body, text=tr("No users yet.") if host.running
                         else tr("Start the server first."), bg=T.BG_APP,
                         fg=T.TEXT_MUTED, font=T.FONT_UI_SMALL).pack(pady=20)
                return
            for user in users:
                line = tk.Frame(body, bg=T.SURFACE)
                line.pack(fill="x", pady=2)
                seen = (time.strftime("%d/%m %H:%M", time.localtime(user["seen"]))
                        if user["seen"] else tr("never"))
                tk.Label(line, text=f"@{user['name']}", bg=T.SURFACE, fg=T.TEXT,
                         font=T.FONT_UI_BOLD).pack(side="left", padx=10, pady=6)
                tk.Label(line, text=seen, bg=T.SURFACE, fg=T.TEXT_DIM,
                         font=T.FONT_UI_SMALL).pack(side="left")
                PillButton(line, text=tr("Remove"), variant="secondary", height=26,
                           font=T.FONT_UI_SMALL,
                           command=lambda n=user["name"]: (host.delete_user(n), render())
                           ).pack(side="right", padx=8)

        render()

    actions = tk.Frame(inner, bg=T.SURFACE)
    start_btn = PillButton(actions, text=tr("Start server"), command=toggle_server)
    start_btn.pack(side="left")
    PillButton(actions, text=tr("Copy link"), command=copy_link,
               variant="secondary").pack(side="left", padx=(8, 0))
    PillButton(actions, text=tr("Users"), command=users_popup,
               variant="secondary").pack(side="left", padx=(8, 0))
    full(actions, sticky="", pady=T.ROW_GAP)
    full(info_lbl)

    def paint():
        start_btn.configure(text=tr("Stop server") if host.running else tr("Start server"))
        if not host.running:
            info_var.set(note["text"] or host.last_error or "○ " + tr("Server is off"))
            return
        urls = host.urls()
        lines = [f"● {tr('Running')} · {host.user_count()} {tr('users')}",
                 f"{tr('Same Wi-Fi')}: {urls['lan']}"]
        state = host.tunnel_state
        if state == "ready":
            lines.append(f"{tr('Online')}: {urls['tunnel']}")
        elif state == "starting":
            lines.append(f"{tr('Online')}: " + tr("starting..."))
        elif state == "missing":
            lines.append(tr("cloudflared not found: install it or put cloudflared.exe "
                            "next to config.json."))
        elif state == "failed":
            lines.append(tr("Tunnel failed to start."))
        info_var.set("\n".join(lines))

    def tick():
        try:
            if not inner.winfo_exists():
                return
        except tk.TclError:
            return
        paint()
        inner.after(1000, tick)

    tick()
    return pos["row"]
