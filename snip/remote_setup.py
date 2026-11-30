"""`snip remote add HOST`: installs /snip on a Linux host and adds the SSH forward."""
import base64
import json
import re
import shutil
import subprocess
from pathlib import Path

from . import command, config, serve

CLIENT = Path(__file__).with_name("remote_client.py")
REMOTE_RUN = "python3 ~/.local/share/snip/snip_fetch.py"

INSTALLER = '''
import base64, json, os, socket
from pathlib import Path
files = json.loads(base64.b64decode("{payload}"))
home = Path.home()
command = home / ".claude" / "commands" / "snip.md"
if command.exists() and files["marker"] not in command.read_text(encoding="utf-8"):
    raise SystemExit("snip: %s exists and is not from snip; nothing changed" % command)

def put(path, text, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    os.chmod(str(path), mode)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\\n") as handle:
        handle.write(text)

put(home / ".local" / "share" / "snip" / "snip_fetch.py", files["client"], 0o700)
put(home / ".config" / "snip" / "remote.json", files["settings"], 0o600)
put(command, files["command"], 0o644)
print("installed /snip on " + socket.gethostname())
'''


def installer(port, secret):
    files = {
        "marker": command.MARKER,
        "client": CLIENT.read_text(encoding="utf-8"),
        "settings": json.dumps({"port": port, "token": secret}),
        "command": command.text(REMOTE_RUN),
    }
    return INSTALLER.format(payload=base64.b64encode(json.dumps(files).encode()).decode())


def with_forward(text, host, port):
    """The SSH config text with a RemoteForward for this host, or None if present."""
    line = f"  RemoteForward 127.0.0.1:{port} 127.0.0.1:{port}"
    lines = text.splitlines()
    for start, current in enumerate(lines):
        if not re.fullmatch(rf"(?i)\s*host\s+{re.escape(host)}\s*", current):
            continue
        end = start + 1
        while end < len(lines) and not re.match(r"(?i)\s*(host|match)\s", lines[end]):
            if lines[end].split() == line.split():
                return None
            end += 1
        lines.insert(start + 1, line)
        return "\n".join(lines) + "\n"
    block = f"Host {host}\n{line}\n"
    return (text.rstrip("\n") + "\n\n" if text.strip() else "") + block


def add(host, cfg, ssh_config=None):
    user, _, name = host.rpartition("@")
    if not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", name) or (
            user and not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", user)):
        raise ValueError(f"not a host name: {host!r}")
    port = cfg["port"]
    print(f"Installing on {host}. SSH may ask for your password.")
    # Sent on stdin, so the token never appears in a process list or shell history.
    result = subprocess.run(
        ["ssh", "-o", "ClearAllForwardings=yes", host, "python3 -"],
        input=installer(port, serve.token()).encode("utf-8"))
    if result.returncode:
        raise ValueError(f"install on {host} failed; your SSH config was not changed")

    path = ssh_config or Path.home() / ".ssh" / "config"
    old = path.read_text(encoding="utf-8-sig") if path.exists() else ""
    new = with_forward(old, name, port)
    if new is None:
        print(f"{path} already forwards for {name}")
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            backup = config.STATE / "ssh_config.backup"
            shutil.copy2(path, backup)
            print(f"previous SSH config saved to {backup}")
        path.write_text(new, encoding="utf-8")
        print(f"added the forward for {name} to {path}")
    print(f"Now open a new SSH connection to {name}, start claude there and type /snip.")
