"""Turning a recording into something an AI CLI can read.

Clipy supplies the transcript. Its frames are evenly spaced when a file carries no
click data, so we also take our own frame at each visible screen change.
"""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageChops

from .captures import NO_WINDOW, duration

CHANGED_PIXELS = 0.01  # share of the screen that must differ to count as a change


def timestamp(seconds):
    minutes, secs = divmod(int(seconds), 60)
    return f"{minutes:02d}:{secs:02d}"


def times(first, again):
    """"00:00" or "00:00, again 00:02, 00:10"."""
    later = list(dict.fromkeys(timestamp(s) for s in again))
    return timestamp(first) + (", again " + ", ".join(later) if later else "")


def run_clipy(clipy, source, out_dir):
    """Returns (segments, error). Everything stays on this machine (--local)."""
    if not Path(clipy).exists():
        return [], "Clipy is not installed, so there is no transcript"
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLIPY_")}
    try:
        result = subprocess.run(
            [clipy, "context", "import", str(source), "--local", "--out", str(out_dir)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=1800, env=env, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return [], f"Clipy failed: {exc}"
    transcript = Path(out_dir) / "transcript.json"
    if result.returncode or not transcript.exists():
        tail = (result.stderr or result.stdout).strip().splitlines()[-1:]
        return [], "Clipy failed: " + (tail[0] if tail else f"exit {result.returncode}")
    data = json.loads(transcript.read_text(encoding="utf-8"))
    return data.get("segments", []), None


def difference(a, b):
    """Share of pixels that visibly differ between two small grayscale images."""
    histogram = ImageChops.difference(a, b).histogram()
    return sum(histogram[25:]) / (a.width * a.height)


def select_changes(images, max_frames):
    """[(index, [indexes where that view came back])] for the frames to keep.

    Keeps the first frame and every view not seen before. When there are too
    many, the largest changes win.
    """
    kept, scores, repeats, views, current = [], {}, {}, {}, None
    for index, image in enumerate(images):
        if current is not None:
            score = difference(current, image)
            if score < CHANGED_PIXELS:
                continue  # still on the same view
        else:
            score = 1.0
        # The screen changed. Is it back on something already kept?
        distance, match = min(((difference(views[i], image), i) for i in kept),
                              default=(1.0, None))
        if distance < CHANGED_PIXELS:
            repeats[match].append(index)
            current = views[match]
        else:
            kept.append(index)
            scores[index], repeats[index], views[index] = score, [], image
            current = image
    if len(kept) > max_frames:
        rest = sorted(kept[1:], key=lambda i: scores[i], reverse=True)
        kept = sorted([kept[0]] + rest[:max_frames - 1])
    return [(i, repeats[i]) for i in kept]


def change_frames(source, out_dir, max_frames):
    """Writes the frames; returns [(seconds, path, [seconds it was shown again])]."""
    length = duration(source) or 0
    fps = min(2.0, 900 / length) if length else 2.0
    with tempfile.TemporaryDirectory() as tmp:
        result = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(source), "-vf",
             f"fps={fps},scale='min(1920,iw)':-2", "-q:v", "3",
             str(Path(tmp) / "%05d.jpg")],
            capture_output=True, text=True, errors="replace", creationflags=NO_WINDOW)
        files = sorted(Path(tmp).glob("*.jpg"))
        if not files:
            raise RuntimeError("ffmpeg produced no frames: " + result.stderr.strip()[-300:])

        def small(path):
            with Image.open(path) as image:
                return image.convert("L").resize((320, 180))

        out_dir.mkdir(parents=True, exist_ok=True)
        frames = []
        for index, again in select_changes((small(f) for f in files), max_frames):
            seconds = index / fps
            target = out_dir / f"{timestamp(seconds).replace(':', 'm')}s-{index:05d}.jpg"
            shutil.copyfile(files[index], target)
            frames.append((seconds, target, [i / fps for i in again]))
    return frames


def process(source, folder, cfg, label="video"):
    """Builds <folder>/<label>/ and returns the markdown section describing it."""
    out = folder / label
    segments, problem = run_clipy(cfg["clipy"], source, out)
    out.mkdir(parents=True, exist_ok=True)

    recording = out / "recording.mp4"
    if not recording.exists():
        recording = out / ("recording" + source.suffix.lower())
        shutil.copy2(source, recording)

    lines = [f"## Recording: {source.name}", "",
             f"Video file: {recording.as_posix()}"]
    arec = out / "recording.arec"
    if arec.exists():
        lines.append(f"Clipy report: {arec.as_posix()}")
    length = duration(recording)
    if length:
        lines.append(f"Length: {timestamp(length)}")
    if problem:
        lines += ["", f"Note: {problem}."]

    lines += ["", "### Screen changes", "",
              "Open these images to see what happened. \"again\" lists when the screen "
              "returned to that view.", ""]
    try:
        for seconds, path, again in change_frames(recording, out / "changes",
                                                  cfg["max_frames"]):
            lines.append(f"- [{times(seconds, again)}] {path.as_posix()}")
    except (OSError, RuntimeError) as exc:
        lines.append(f"- No frames: {exc}")

    lines += ["", "### Transcript", ""]
    if segments:
        lines += [f"- [{timestamp(s['startMs'] / 1000)}] {s['text']}" for s in segments]
    else:
        lines.append("No speech transcribed.")
    return "\n".join(lines)
