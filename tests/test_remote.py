import io
import os
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image

from snip import inbox, remote_client, remote_setup, serve


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.box = self.root / "pc inbox"
        shot = self.root / "a.png"
        Image.new("RGB", (8, 8)).save(shot)
        cfg = {"inbox": str(self.box), "clipy": "missing", "max_frames": 4}
        self.folders = [inbox.send([shot], cfg).parent for _ in range(2)]
        self.server = serve.make_server(str(self.box), 0, "secret", lambda _m: None)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.port = self.server.server_address[1]
        self.home = self.root / "linux home"
        self.home.mkdir()
        self.env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home))
        self.env.pop("SNIP_INBOX", None)

    def python(self, *args, **kwargs):
        return subprocess.run([sys.executable, *args], env=self.env, capture_output=True,
                              encoding="utf-8", **kwargs)

    def test_install_then_fetch_new(self):
        done = self.python("-", input=remote_setup.installer(self.port, "secret"))
        self.assertEqual(done.returncode, 0, done.stderr)
        client = self.home / ".local" / "share" / "snip" / "snip_fetch.py"
        got = self.python(str(client), "new")
        self.assertEqual(got.returncode, 0, got.stderr)
        here = (self.home / "ai-snips").as_posix()
        for folder in self.folders:
            self.assertIn(f"{here}/{folder.name}/shot-1.png", got.stdout)
            self.assertTrue((self.home / "ai-snips" / folder.name / "shot-1.png").exists())
            self.assertTrue((folder / inbox.READ_MARK).exists())
        self.assertNotIn(self.box.as_posix(), got.stdout)
        self.assertIn("No unread captures.", self.python(str(client), "new").stdout)

    def test_wrong_token_is_refused(self):
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/fetch", headers={"Authorization": "Bearer no"})
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(request)
        self.assertEqual(caught.exception.code, 403)

    def test_installer_keeps_a_command_it_did_not_write(self):
        own = self.home / ".claude" / "commands" / "snip.md"
        own.parent.mkdir(parents=True)
        own.write_text("mine")
        done = self.python("-", input=remote_setup.installer(self.port, "secret"))
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(own.read_text(), "mine")
        self.assertFalse((self.home / ".config").exists())

    def test_client_ignores_paths_outside_its_captures(self):
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w:gz") as tar:
            for name, data in (("_manifest.json", b'{"inbox":"x","captures":["0001-a"]}'),
                               ("0001-a/ok.txt", b"ok"), ("0001-a/../../evil", b"no"),
                               ("other/evil", b"no")):
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        archive.seek(0)
        remote_client.unpack(archive, self.root / "in" / "box")
        written = [p.name for p in (self.root / "in").rglob("*") if p.is_file()]
        self.assertEqual(written, ["ok.txt"])
        self.assertFalse((self.root / "evil").exists())

    def test_ssh_config_forward(self):
        old = "Host tank\n  User k\n"
        new = remote_setup.with_forward(old, "architect", 47615)
        self.assertTrue(new.startswith(old))
        self.assertIn("Host architect\n  RemoteForward 127.0.0.1:47615 127.0.0.1:47615\n", new)
        self.assertIsNone(remote_setup.with_forward(new, "architect", 47615))
        into = remote_setup.with_forward(old, "tank", 47615)
        self.assertEqual(into.count("Host tank"), 1)
        self.assertLess(into.index("RemoteForward"), into.index("User k"))


if __name__ == "__main__":
    unittest.main()
