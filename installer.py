"""Small silently-installable setup for Liwer (no external installer tool)."""
import ctypes
import os
import shutil
import subprocess
import sys
import winreg
from pathlib import Path

APP = "Liwer"
VERSION = "1.0"
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Liwer"


def resource(name):
    base = getattr(sys, "_MEIPASS", None)
    return Path(base) / name if base else Path(__file__).resolve().parent / name


def install_dir():
    local = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    return Path(local) / APP


def start_menu_dir():
    appdata = os.environ.get("APPDATA") or os.path.expanduser("~")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs"


def desktop_dir():
    return Path(os.environ.get("USERPROFILE") or os.path.expanduser("~")) / "Desktop"


def msg(text):
    try:
        ctypes.windll.user32.MessageBoxW(None, text, APP, 0x40)
    except Exception:
        pass


def ps_quote(value):
    return "'" + str(value).replace("'", "''") + "'"


def shortcut(path, target, description):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        script = (
            "$w = New-Object -ComObject WScript.Shell\n"
            f"$s = $w.CreateShortcut({ps_quote(path)})\n"
            f"$s.TargetPath = {ps_quote(target)}\n"
            f"$s.IconLocation = {ps_quote(str(target) + ',0')}\n"
            f"$s.Description = {ps_quote(description)}\n"
            "$s.Save()\n"
        )
        subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
        )
    except Exception:
        pass


def register_uninstall(exe):
    try:
        key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
        winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, APP)
        winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, VERSION)
        winreg.SetValueEx(key, "DisplayIcon", 0, winreg.REG_SZ, str(exe))
        winreg.SetValueEx(key, "InstallLocation", 0, winreg.REG_SZ, str(exe.parent))
        winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ, f'"{exe}" /uninstall')
        winreg.SetValueEx(key, "NoModify", 0, winreg.REG_DWORD, 1)
        winreg.SetValueEx(key, "NoRepair", 0, winreg.REG_DWORD, 1)
        winreg.CloseKey(key)
    except Exception:
        pass


def install(silent):
    dest = install_dir()
    dest.mkdir(parents=True, exist_ok=True)
    app_exe = resource("Liwer.exe")
    if not app_exe.exists():
        raise FileNotFoundError("Liwer.exe is missing from the installer bundle")

    target = dest / "Liwer.exe"
    shutil.copy2(app_exe, target)
    for name in ("PANDUAN.txt", "README.txt"):
        src = resource(name)
        if src.exists():
            shutil.copy2(src, dest / name)

    uninstaller = dest / "Uninstall-Liwer.exe"
    if getattr(sys, "frozen", False):
        shutil.copy2(sys.executable, uninstaller)
    else:
        uninstaller = Path(sys.executable)

    shortcut(start_menu_dir() / f"{APP}.lnk", target, "Desktop lyric overlay")
    shortcut(desktop_dir() / f"{APP}.lnk", target, "Desktop lyric overlay")
    register_uninstall(uninstaller)
    if not silent:
        msg(f"{APP} {VERSION} installed to:\n{dest}")


def uninstall(silent):
    dest = install_dir()
    for path in (start_menu_dir() / f"{APP}.lnk", desktop_dir() / f"{APP}.lnk"):
        try:
            path.unlink()
        except Exception:
            pass
    try:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
    except Exception:
        pass

    running = Path(sys.executable).resolve()
    for root, dirs, files in os.walk(dest, topdown=False):
        for name in files:
            path = (Path(root) / name).resolve()
            if path == running:  # a running exe cannot be deleted on Windows
                continue
            try:
                os.unlink(path)
            except Exception:
                pass
        for name in dirs:
            try:
                os.rmdir(Path(root) / name)
            except Exception:
                pass
    try:
        dest.rmdir()
    except Exception:
        pass
    if not silent:
        msg(f"{APP} uninstalled. Your settings in %APPDATA%\\{APP} were kept.")


def main():
    args = [a.lower() for a in sys.argv[1:]]
    silent = "/s" in args or "/silent" in args or "/verysilent" in args
    if "/uninstall" in args:
        uninstall(silent)
    else:
        install(silent)


if __name__ == "__main__":
    main()
