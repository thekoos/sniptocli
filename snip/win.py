"""Win32 calls: known folders, clipboard, hotkeys, single instance."""
import ctypes
import threading
import winreg
from ctypes import wintypes
from pathlib import Path

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32")
ole32 = ctypes.WinDLL("ole32")

kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.CreateMutexW.restype = wintypes.HANDLE
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.OpenMutexW.restype = wintypes.HANDLE
kernel32.OpenMutexW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.GetForegroundWindow.restype = wintypes.HWND
user32.SetForegroundWindow.argtypes = [wintypes.HWND]


class _GUID(ctypes.Structure):
    _fields_ = [("d1", wintypes.DWORD), ("d2", wintypes.WORD),
                ("d3", wintypes.WORD), ("d4", ctypes.c_ubyte * 8)]


_FOLDERS = {
    "pictures": "{33E28130-4E1E-4676-835A-98395C3BC3BB}",
    "videos": "{18989B1D-99B5-455B-841C-AB7C74E4DDFC}",
}


def known_folder(name):
    """Real location of Pictures/Videos, which OneDrive may have redirected."""
    guid = _GUID()
    ole32.CLSIDFromString(_FOLDERS[name], ctypes.byref(guid))
    out = ctypes.c_wchar_p()
    if shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(out)):
        return Path.home() / name.title()
    try:
        return Path(out.value)
    finally:
        ole32.CoTaskMemFree(out)


def set_clipboard(text):
    data = text.encode("utf-16-le") + b"\0\0"
    handle = kernel32.GlobalAlloc(0x0002, len(data))  # GMEM_MOVEABLE
    ctypes.memmove(kernel32.GlobalLock(handle), data, len(data))
    kernel32.GlobalUnlock(handle)
    for _ in range(20):  # another program may hold the clipboard briefly
        if user32.OpenClipboard(None):
            break
        threading.Event().wait(0.05)
    else:
        return False
    try:
        user32.EmptyClipboard()
        return bool(user32.SetClipboardData(13, handle))  # CF_UNICODETEXT
    finally:
        user32.CloseClipboard()


def dpi_aware():
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(1)
    except OSError:
        pass


def foreground_window():
    return user32.GetForegroundWindow()


def restore_foreground(handle):
    if handle:
        user32.SetForegroundWindow(handle)


_MUTEX = "Local\\snip-watcher"
_held = []


def acquire_single_instance():
    handle = kernel32.CreateMutexW(None, False, _MUTEX)
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        kernel32.CloseHandle(handle)
        return False
    _held.append(handle)
    return True


def watcher_running():
    handle = kernel32.OpenMutexW(0x00100000, False, _MUTEX)  # SYNCHRONIZE
    if handle:
        kernel32.CloseHandle(handle)
    return bool(handle)


_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def set_autostart(command):
    """Runs `command` at each sign-in for this user; None removes the entry."""
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _RUN_KEY) as key:
        if command is None:
            try:
                winreg.DeleteValue(key, "snip-watcher")
            except FileNotFoundError:
                pass
        else:
            winreg.SetValueEx(key, "snip-watcher", 0, winreg.REG_SZ, command)


_MODS = {"alt": 0x1, "ctrl": 0x2, "shift": 0x4, "win": 0x8}


def parse_hotkey(spec):
    mods, key = 0x4000, None  # MOD_NOREPEAT
    for part in spec.lower().split("+"):
        part = part.strip()
        if part in _MODS:
            mods |= _MODS[part]
        elif len(part) == 1 and part.isalnum():
            key = ord(part.upper())
        elif part.startswith("f") and part[1:].isdigit() and 1 <= int(part[1:]) <= 24:
            key = 0x70 + int(part[1:]) - 1
        else:
            raise ValueError(f"unknown key in hotkey: {spec!r}")
    if key is None:
        raise ValueError(f"hotkey has no key: {spec!r}")
    return mods, key


def listen_hotkeys(bindings, on_press, on_error):
    """bindings: {name: "ctrl+alt+s"}. Callbacks run on the listener thread."""

    def run():
        names = {}
        for ident, (name, spec) in enumerate(bindings.items(), 1):
            try:
                mods, key = parse_hotkey(spec)
            except ValueError as exc:
                on_error(str(exc))
                continue
            if user32.RegisterHotKey(None, ident, mods, key):
                names[ident] = name
            else:
                on_error(f"hotkey {spec} is already used by another program")
        msg = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x0312 and msg.wParam in names:  # WM_HOTKEY
                on_press(names[msg.wParam])

    threading.Thread(target=run, daemon=True).start()
