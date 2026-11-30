#!/usr/bin/env python3
"""Runs on the Linux host: fetches captures from your PC through the SSH forward.

Standard library only. Installed by `snip remote add`.
"""
import io
import json
import os
import shutil
import sys
import tarfile
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path, PurePosixPath

MANIFEST = "_manifest.json"


def request(settings, path, data=None):
    url = "http://127.0.0.1:{}{}".format(settings["port"], path)
    req = urllib.request.Request(
        url, data=data, headers={"Authorization": "Bearer " + settings["token"]})
    # Never send the token through a proxy.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return opener.open(req, timeout=300)


def safe_members(tar, captures):
    for member in tar.getmembers():
        parts = PurePosixPath(member.name).parts
        if (member.isfile() and len(parts) > 1 and parts[0] in captures
                and ".." not in parts and "\\" not in member.name):
            yield member, parts


def unpack(archive, root):
    """Puts the captures under root. Returns the manifest."""
    with tarfile.open(fileobj=archive, mode="r:gz") as tar:
        manifest = json.loads(tar.extractfile(MANIFEST).read().decode("utf-8"))
        captures = manifest["captures"]
        for name in captures:
            if PurePosixPath(name).name != name or name in (".", "..") or "\\" in name:
                raise SystemExit("snip: refusing an unsafe capture name")
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        for name in captures:
            shutil.rmtree(str(root / name), ignore_errors=True)
        for member, parts in safe_members(tar, set(captures)):
            target = root.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            data = tar.extractfile(member).read()
            if target.suffix in (".md", ".arec", ".json"):
                # Point the paths written on the PC at the copies here.
                data = data.replace((manifest["inbox"] + "/").encode("utf-8"),
                                    (root.as_posix() + "/").encode("utf-8"))
            target.write_bytes(data)
    return manifest


def main():
    which = sys.argv[1] if len(sys.argv) > 1 else "latest"
    config = Path.home() / ".config" / "snip" / "remote.json"
    settings = json.loads(config.read_text(encoding="utf-8"))
    root = Path(os.environ.get("SNIP_INBOX") or Path.home() / "ai-snips")
    try:
        with tempfile.TemporaryFile() as archive:
            with request(settings, "/fetch?which=" + urllib.parse.quote(which)) as response:
                shutil.copyfileobj(response, archive)
            archive.seek(0)
            manifest = unpack(archive, root)
    except urllib.error.HTTPError as exc:
        raise SystemExit("snip: your PC refused the request ({} {}). "
                         "Run `snip remote add` again if the token changed.".format(
                             exc.code, exc.reason))
    except (OSError, tarfile.TarError) as exc:
        raise SystemExit(
            "snip: cannot fetch from your PC ({}). Check that the snip watcher is "
            "running on the PC and that this SSH connection was opened after "
            "`snip remote add`.".format(exc))

    for name in manifest["unfinished"]:
        print("Not ready yet (still processing): " + name)
    if not manifest["captures"]:
        print("No unread captures." if which == "new" else "No such capture is ready.")
        return
    out = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    sys.stdout.flush()
    for name in manifest["captures"]:
        out.write((root / name / "context.md").read_text(encoding="utf-8") + "\n\n")
    out.flush()
    out.detach()
    try:
        request(settings, "/ack", json.dumps(manifest["captures"]).encode("utf-8")).close()
    except OSError:
        print("snip: fetched, but could not mark these as read on your PC.", file=sys.stderr)


if __name__ == "__main__":
    main()
