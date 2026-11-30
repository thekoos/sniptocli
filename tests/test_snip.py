import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from snip import inbox, video, watcher, win


def png(path, color="white"):
    Image.new("RGB", (64, 36), color).save(path)
    return path


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.shots = self.root / "shots"
        self.shots.mkdir()
        self.cfg = {"inbox": str(self.root / "inbox"), "clipy": "missing", "max_frames": 4}

    def test_send_copies_and_numbers_without_touching_originals(self):
        first = png(self.shots / "Screenshot 1.png")
        before = first.read_bytes()
        one = inbox.send([first], self.cfg, "Save button: broken!")
        two = inbox.send([first], self.cfg)
        self.assertEqual(one.parent.name, "0001-save-button-broken")
        self.assertEqual(two.parent.name, "0002-shot")
        self.assertEqual((one.parent / "shot-1.png").read_bytes(), before)
        self.assertEqual(first.read_bytes(), before)
        latest = Path(self.cfg["inbox"]) / "latest.md"
        self.assertEqual(latest.read_text(encoding="utf-8"), two.read_text(encoding="utf-8"))
        self.assertEqual(list(Path(self.cfg["inbox"]).glob("*.lock")), [])

    def test_send_rejects_bad_input_before_creating_anything(self):
        other = self.root / "notes.txt"
        other.write_text("x")
        for paths in ([], [other], [self.root / "gone.png"]):
            with self.assertRaises(ValueError):
                inbox.send(paths, self.cfg)
        self.assertFalse(Path(self.cfg["inbox"]).exists())

    def test_read_latest_new_and_by_number(self):
        shot = png(self.shots / "a.png")
        box = self.cfg["inbox"]
        self.assertEqual(inbox.select(box, "new"), ([], []))
        one, two, three = (inbox.send([shot], self.cfg).parent for _ in range(3))
        self.assertEqual(inbox.select(box)[0], [three])
        inbox.mark_read(three)
        # Reading the latest leaves the earlier ones unread.
        self.assertEqual(inbox.select(box, "new")[0], [one, two])
        self.assertEqual(inbox.select(box, "2")[0], [two])
        busy = Path(box) / "0004-video"
        busy.mkdir()
        self.assertEqual(inbox.select(box), ([three], [busy]))
        self.assertEqual(inbox.select(box, "4"), ([], [busy]))
        with self.assertRaises(ValueError):
            inbox.select(box, "all")

    def test_failed_send_leaves_no_folder(self):
        shot = png(self.shots / "a.png")
        with mock.patch("snip.inbox.shutil.copy2", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                inbox.send([shot], self.cfg)
        self.assertEqual(inbox.listing(self.cfg["inbox"]), [])

    def test_tracker_reports_only_new_finished_files_once(self):
        png(self.shots / "existing.png")
        tracker = watcher.Tracker([str(self.shots)])
        old = png(self.shots / "synced-old.png")
        os.utime(old, (time.time() - 3600,) * 2)
        new = png(self.shots / "new.png")
        partial = self.shots / "partial.png"
        partial.write_bytes(new.read_bytes()[:30])
        self.assertEqual(tracker.poll(), [])  # first sighting
        self.assertEqual(tracker.poll(), [new])
        self.assertEqual(tracker.poll(), [])
        png(partial)
        tracker.poll()
        self.assertEqual(tracker.poll(), [partial])

    def test_when_complete_waits_for_a_file_to_finish(self):
        full = png(self.root / "full.png").read_bytes()
        path = self.root / "saving.png"
        path.write_bytes(full[:30])
        queued, done, failed = [], [], []
        watcher.when_complete(path, lambda _ms, f: queued.append(f), done.append,
                              failed.append, tries=5)
        queued.pop()()  # same size, but not a readable image yet
        self.assertEqual((done, failed), ([], []))
        path.write_bytes(full)
        queued.pop()()  # size changed
        self.assertEqual(done, [])
        queued.pop()()  # settled
        self.assertEqual((done, failed, queued), ([path], [], []))

    def test_when_complete_gives_up(self):
        path = self.root / "broken.png"
        path.write_bytes(b"not a png")
        queued, done, failed = [], [], []
        watcher.when_complete(path, lambda _ms, f: queued.append(f), done.append,
                              failed.append, tries=2)
        while queued:
            queued.pop()()
        self.assertEqual((done, failed), ([], [path]))

    def test_select_changes(self):
        def frame(value):
            return Image.new("L", (32, 18), value)

        frames = [frame(0), frame(0), frame(200), frame(200), frame(80)]
        self.assertEqual(video.select_changes(frames, 10), [(0, []), (2, []), (4, [])])
        # Going back to a view is recorded as a time, not as another image.
        back = [frame(0), frame(200), frame(0), frame(0), frame(200)]
        self.assertEqual(video.select_changes(back, 10), [(0, [2]), (1, [4])])
        self.assertEqual(video.times(0, [2, 2.5, 10]), "00:00, again 00:02, 00:10")
        self.assertEqual(video.times(65, []), "01:05")
        many = [frame(i * 20) for i in range(12)]
        kept = video.select_changes(many, 4)
        self.assertEqual(len(kept), 4)
        self.assertEqual(kept[0][0], 0)

    def test_hotkey_parsing(self):
        self.assertEqual(win.parse_hotkey("ctrl+alt+s"), (0x4003, ord("S")))
        self.assertEqual(win.parse_hotkey("win+F9"), (0x4008, 0x78))
        for bad in ("ctrl+alt", "ctrl+banana"):
            with self.assertRaises(ValueError):
                win.parse_hotkey(bad)


if __name__ == "__main__":
    unittest.main()
