"""Settings. Defaults work as-is; ~/.snip/config.json overrides any of them."""
import json
import os
from pathlib import Path

from . import win

PROJECT = Path(__file__).resolve().parent.parent
STATE = Path(os.environ.get("SNIP_HOME") or Path.home() / ".snip")
CONFIG_FILE = STATE / "config.json"

IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
VIDEO_TYPES = {".mp4", ".mov", ".webm", ".mkv"}


def _default_watch():
    pictures = win.known_folder("pictures")
    videos = win.known_folder("videos")
    return [
        str(pictures / "Screenshots"),
        str(videos / "Screen Recordings"),
        str(videos / "Captures"),
    ]


def load():
    cfg = {
        "watch": _default_watch(),
        "inbox": str(Path.home() / "ai-snips"),
        "hotkey_send": "ctrl+alt+s",
        "hotkey_pick": "ctrl+alt+p",
        "popup_seconds": 15,
        "max_frames": 16,
        "port": 47615,  # local only; remote hosts reach it through SSH
        "clipy": str(PROJECT / "tools" / "clipy" / "node_modules" / ".bin" / "clipy.cmd"),
    }
    if CONFIG_FILE.exists():
        # utf-8-sig: Notepad and PowerShell may write a BOM.
        cfg.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8-sig")))
    return cfg
