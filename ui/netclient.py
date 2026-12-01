"""Client for a Liwer server (friends, presence, chat). Stdlib only.

This is the only networking code the public release needs: it talks to
whatever server URL the user typed in Settings. The server itself
(liwer_server.py) is a separate, host-only file.
"""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from urllib.parse import quote

HEARTBEAT_SECS = 5

# Where the public release finds YOUR server. Fill in one or both before you build:
#   DEFAULT_SERVER_URL: a stable address (ngrok static domain, Tailscale Funnel,
#                       Cloudflare named tunnel, DDNS + port forward ...).
#   DISCOVERY_URL:      a tiny public JSON file you edit when the address changes,
#                       e.g. a raw GitHub file containing {"server": "https://..."}.
DEFAULT_SERVER_URL = ""
DISCOVERY_URL = ""


def normalize_url(raw):
    url = (raw or "").strip().rstrip("/")
    if url and "://" not in url:
        url = "http://" + url
    return url


def resolve_default():
    """Current server address for fresh installs ('' when none is configured)."""
    if DISCOVERY_URL:
        try:
            req = urllib.request.Request(DISCOVERY_URL, headers={"User-Agent": "Liwer/1.0"})
            with urllib.request.urlopen(req, timeout=5) as resp:
                url = normalize_url((json.loads(resp.read().decode("utf-8")) or {}).get("server"))
            if url:
                return url
        except Exception:
            pass
    return normalize_url(DEFAULT_SERVER_URL)


class LiwerNet:
    """Reads server_url / username / server_token live from the shared cfg dict."""

    def __init__(self, cfg, save=None):
        self.cfg = cfg
        self._save = save or (lambda: None)

    # ---- state
    @property
    def base(self):
        return normalize_url(self.cfg.get("server_url"))

    @property
    def user(self):
        return (self.cfg.get("username") or "").strip().lstrip("@")

    @property
    def token(self):
        return self.cfg.get("server_token") or ""

    @property
    def enabled(self):
        return bool(self.base and self.user and self.token)

    # ---- transport
    def request(self, method, path, body=None, auth=True, timeout=6, base=None):
        """Return (status, dict). status 0 means the server could not be reached."""
        base = normalize_url(base) if base else self.base
        if not base:
            return 0, {"error": "No server set."}
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"User-Agent": "Liwer/1.0", "Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        if auth:
            headers["X-Liwer-User"] = self.user
            headers["X-Liwer-Token"] = self.token
        req = urllib.request.Request(base + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                code, raw = resp.status, resp.read()
        except urllib.error.HTTPError as exc:
            code, raw = exc.code, exc.read()
        except Exception:
            return 0, {"error": "Can't reach the server."}
        try:
            obj = json.loads(raw.decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            obj = {}
        if not isinstance(obj, dict):
            obj = {}
        if code >= 500 and "error" not in obj:
            obj["error"] = "Server unavailable."
        return code, obj

    @staticmethod
    def _result(code, obj, ok_codes=(200, 201)):
        if code in ok_codes:
            return True, obj
        if code == 0:
            return False, obj.get("error", "Can't reach the server.")
        if code == 401:
            return False, "Not signed in on this server. Reconnect in Settings."
        return False, obj.get("error") or f"Server error ({code})."

    # ---- connect / disconnect
    def ping(self, url):
        code, obj = self.request("GET", "/ping", auth=False, timeout=5, base=url)
        if code == 200 and obj.get("app") == "liwer-server":
            return True, obj
        if code == 0:
            return False, "Can't reach the server. Is it running and is the link right?"
        return False, "That address isn't a Liwer server."

    def connect(self, url, username):
        """Ping, then reuse our token if it still works, else register."""
        url = normalize_url(url)
        username = (username or "").strip().lstrip("@")
        ok, info = self.ping(url)
        if not ok:
            return False, info
        same = (url == self.base and username.lower() == self.user.lower()
                and self.token)
        if same:
            code, obj = self.request("GET", "/me", base=url)
            if code == 200:
                return True, obj.get("username", username)
        code, obj = self.request("POST", "/register", {"username": username},
                                 auth=False, base=url)
        if code != 201:
            return self._result(code, obj)
        self._drop_server_data()
        self.cfg["server_url"] = url
        self.cfg["username"] = obj["username"]
        self.cfg["server_token"] = obj["token"]
        self.cfg["server_last_id"] = 0
        self._save()
        return True, obj["username"]

    def auto_connect(self):
        """Sign in (or sign up) with the saved username against the default server."""
        if self.enabled:
            return True, self.user
        if not self.user:
            return False, "Set a username first."
        url = self.base or resolve_default()
        if not url:
            return False, "No server configured."
        return self.connect(url, self.user)

    def rehome(self):
        """The server moved (new tunnel link)? Follow the discovery file. The host's
        database is unchanged, so our token keeps working on the new address."""
        url = resolve_default()
        if url and url != self.base and self.ping(url)[0]:
            self.cfg["server_url"] = url
            self._save()
            return True
        return False

    def disconnect(self):
        self._drop_server_data()
        self.cfg["server_url"] = ""
        self.cfg["server_token"] = ""
        self.cfg["server_last_id"] = 0
        self._save()

    def _drop_server_data(self):
        friends = self.cfg.get("friends") or {}
        for name in [n for n, v in friends.items() if v.get("server")]:
            friends.pop(name, None)

    # ---- api
    def verify_user(self, name):
        code, obj = self.request("GET", "/users/" + quote(name, safe=""))
        if code == 200:
            return True, obj.get("username", name)
        if code == 404:
            return False, "Username not found on this server."
        return False, self._result(code, obj)[1]

    def search_users(self, query=""):
        code, obj = self.request("GET", "/users?q=" + quote(query or "", safe=""))
        ok, val = self._result(code, obj)
        return ok, (val.get("users", []) if ok else val)

    def add_friend(self, name):
        code, obj = self.request("POST", "/friends", {"username": name})
        ok, val = self._result(code, obj)
        return ok, (val.get("username", name) if ok else val)

    def remove_friend(self, name):
        code, obj = self.request("POST", "/friends/remove", {"username": name})
        return self._result(code, obj)

    def friends(self):
        code, obj = self.request("GET", "/friends")
        ok, val = self._result(code, obj)
        return ok, (val.get("friends", []) if ok else val)

    def inbox(self, after):
        code, obj = self.request("GET", f"/inbox?after={int(after)}")
        ok, val = self._result(code, obj)
        return ok, (val.get("messages", []) if ok else val)

    def send(self, to, text, track=None):
        body = {"to": to, "text": text}
        if track:
            body["track"] = track
        code, obj = self.request("POST", "/messages", body)
        return self._result(code, obj)

    def presence(self, title="", artist="", album=""):
        code, _ = self.request("POST", "/presence",
                               {"title": title, "artist": artist, "album": album},
                               timeout=5)
        return code == 200


class PresenceSync(threading.Thread):
    """Heartbeat: tells the server what you're playing (also marks you online)."""

    def __init__(self, app):
        super().__init__(daemon=True)
        self.app = app
        self._halt = threading.Event()

    def stop(self):
        self._halt.set()

    def run(self):
        tick, fails = 5, 0  # first auto-connect attempt after one beat
        while not self._halt.wait(HEARTBEAT_SECS):
            tick += 1
            net = getattr(self.app, "net", None)
            if not net:
                continue
            try:
                if not net.enabled:
                    # Host switched the server on later? Try again every ~30s.
                    if net.user and tick % 6 == 0:
                        net.auto_connect()
                    continue
                media = getattr(self.app, "media", None)
                me = (media.get() if media else None) or {}
                good = net.presence(me.get("title") or "", me.get("artist") or "",
                                    me.get("album") or "")
                fails = 0 if good else fails + 1
                if fails >= 3 and fails % 6 == 3:  # maybe the address changed
                    net.rehome()
            except Exception:
                pass
