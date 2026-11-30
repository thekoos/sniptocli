"""Finding captures in the watched folders. Read-only: originals are never changed."""
import subprocess
from pathlib import Path

from PIL import Image

from .config import IMAGE_TYPES, VIDEO_TYPES

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def kind(path):
    suffix = Path(path).suffix.lower()
    if suffix in IMAGE_TYPES:
        return "image"
    if suffix in VIDEO_TYPES:
        return "video"
    return None


def scan(folders):
    """{path: (mtime, size)} for every capture file directly in the folders."""
    found = {}
    for folder in folders:
        try:
            entries = list(Path(folder).iterdir())
        except OSError:
            continue
        for path in entries:
            if kind(path) is None:
                continue
            try:
                stat = path.stat()
            except OSError:
                continue
            found[path] = (stat.st_mtime, stat.st_size)
    return found


def recent(folders, limit=None):
    found = scan(folders)
    ordered = sorted(found, key=lambda p: found[p][0], reverse=True)
    return ordered[:limit] if limit else ordered


def duration(path):
    """Seconds, or None if the file is not (yet) a readable video."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", str(path)],
            capture_output=True, text=True, timeout=30, creationflags=NO_WINDOW)
        return float(out.stdout.strip())
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def is_complete(path):
    """True once the recorder has finished writing the file."""
    if kind(path) == "image":
        try:
            with Image.open(path) as image:
                image.load()
            return True
        except (OSError, SyntaxError, ValueError):
            return False
    return duration(path) is not None


def thumbnail(path, size):
    """A PIL image for the popup and picker, or None."""
    try:
        if kind(path) == "image":
            with Image.open(path) as image:
                image.thumbnail(size)
                return image.convert("RGB")
        out = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(path), "-frames:v", "1",
             "-vf", f"scale={size[0]}:{size[1]}:force_original_aspect_ratio=decrease",
             "-f", "image2pipe", "-vcodec", "png", "-"],
            capture_output=True, timeout=30, creationflags=NO_WINDOW)
        import io
        return Image.open(io.BytesIO(out.stdout)).convert("RGB")
    except (OSError, SyntaxError, ValueError, subprocess.TimeoutExpired):
        return None
