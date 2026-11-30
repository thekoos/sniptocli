"""Command line entry point. Run `snip --help`."""
import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

from . import __version__, captures, command, config, inbox, remote_setup, win

COMMAND_FILE = Path.home() / ".claude" / "commands" / "snip.md"


def old_startup_file():
    """Written by 1.0.0, which started the watcher with VBScript."""
    return (Path(os.environ["APPDATA"]) / "Microsoft" / "Windows" / "Start Menu"
            / "Programs" / "Startup" / "snip-watcher.vbs")


def pythonw():
    candidate = Path(sys.executable).with_name("pythonw.exe")
    return str(candidate if candidate.exists() else sys.executable)


def deliver(paths, cfg, note):
    context = inbox.send(paths, cfg, note)
    copied = win.set_clipboard(context.as_posix())
    print(context.as_posix())
    print("Path copied to clipboard." if copied else "Clipboard busy; copy the path above.")


def cmd_last(args, cfg):
    kinds = {"video"} if args.video else {"image"} if args.image else {"image", "video"}
    newest = [p for p in captures.recent(cfg["watch"]) if captures.kind(p) in kinds]
    if len(newest) < args.count:
        sys.exit(f"only {len(newest)} captures found in {cfg['watch']}")
    chosen = newest[:args.count][::-1]  # oldest first, the order they happened
    for path in chosen:
        print(f"sending {path.name}")
    deliver(chosen, cfg, args.note)


def cmd_send(args, cfg):
    deliver(args.files, cfg, args.note)


def cmd_pick(_args, cfg):
    from . import ui
    ui.pick_once(cfg)


def cmd_watch(args, _cfg):
    from . import watcher
    if args.action == "run":
        watcher.run()
    elif args.action == "status":
        print("running" if win.watcher_running() else "not running")
        print(f"log: {watcher.LOG_FILE}")
    elif args.action == "stop":
        if not win.watcher_running():
            return print("not running")
        config.STATE.mkdir(parents=True, exist_ok=True)
        watcher.STOP_FILE.touch()
        for _ in range(50):
            time.sleep(0.1)
            if not win.watcher_running():
                return print("stopped")
        sys.exit("the watcher did not stop within 5 seconds")
    else:  # start
        if win.watcher_running():
            return print("already running")
        subprocess.Popen([pythonw(), "-m", "snip", "watch", "run"], cwd=config.PROJECT,
                         creationflags=subprocess.DETACHED_PROCESS
                         | subprocess.CREATE_NEW_PROCESS_GROUP)
        for _ in range(50):
            time.sleep(0.1)
            if win.watcher_running():
                return print("watcher started")
        sys.exit(f"the watcher did not start; see {watcher.LOG_FILE}")


def autostart_command():
    command = f'"{pythonw()}" "{config.PROJECT / "snip-watch.pyw"}"'
    if len(command) > 260:  # Windows ignores longer Run entries
        raise ValueError("the project path is too long for autostart; move the folder")
    return command


def cmd_autostart(args, _cfg):
    win.set_autostart(autostart_command() if args.state == "on" else None)
    old_startup_file().unlink(missing_ok=True)
    print(f"autostart {args.state}")


def cmd_read(args, cfg):
    sys.stdout.reconfigure(encoding="utf-8")
    ready, unfinished = inbox.select(cfg["inbox"], args.which)
    for folder in unfinished:
        print(f"Not ready yet (still processing): {folder.name}")
    if not ready:
        return print("No unread captures." if args.which == "new" else "No such capture is ready.")
    for folder in ready:
        print((folder / "context.md").read_text(encoding="utf-8"))
        print()
    sys.stdout.flush()
    for folder in ready:  # only after the text was delivered
        inbox.mark_read(folder)


def cmd_remote(args, cfg):
    remote_setup.add(args.host, cfg)
    if not win.watcher_running():
        print("The watcher is not running; start it with `snip watch`.")


def cmd_install_command(_args, _cfg):
    if COMMAND_FILE.exists() and command.MARKER not in COMMAND_FILE.read_text(encoding="utf-8"):
        sys.exit(f"{COMMAND_FILE} already exists and is not from snip; leaving it alone")
    COMMAND_FILE.parent.mkdir(parents=True, exist_ok=True)
    script = (config.PROJECT / "snip.cmd").as_posix()
    run = f'& "{script}"' if " " in script else script
    COMMAND_FILE.write_text(command.text(f"{run} read"), encoding="utf-8")
    print(f"installed /snip: {COMMAND_FILE}")


def main():
    parser = argparse.ArgumentParser(
        prog="snip", description="Hand chosen screenshots and recordings to AI CLIs.")
    parser.add_argument("--version", action="version", version=f"snip {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    remote = sub.add_parser("remote", help="let /snip on a Linux host fetch captures")
    remote.add_argument("action", choices=["add"])
    remote.add_argument("host", help="as you type it after ssh, e.g. architect")
    remote.set_defaults(run=cmd_remote)

    last = sub.add_parser("last", help="send the newest capture(s)")
    last.add_argument("count", nargs="?", type=int, default=1)
    only = last.add_mutually_exclusive_group()
    only.add_argument("--video", action="store_true", help="recordings only")
    only.add_argument("--image", action="store_true", help="screenshots only")
    last.add_argument("-n", "--note", default="", help="what to look at")
    last.set_defaults(run=cmd_last)

    send = sub.add_parser("send", help="send specific files")
    send.add_argument("files", nargs="+")
    send.add_argument("-n", "--note", default="")
    send.set_defaults(run=cmd_send)

    sub.add_parser("pick", help="choose from thumbnails").set_defaults(run=cmd_pick)

    read = sub.add_parser("read", help="print sent captures and mark them read")
    read.add_argument("which", nargs="?", default="latest",
                      help="latest (default), new, or a capture number")
    read.set_defaults(run=cmd_read)

    watch = sub.add_parser("watch", help="popup and hotkeys for new captures")
    watch.add_argument("action", nargs="?", default="start",
                       choices=["start", "stop", "status", "run"])
    watch.set_defaults(run=cmd_watch)

    auto = sub.add_parser("autostart", help="start the watcher at sign-in")
    auto.add_argument("state", choices=["on", "off"])
    auto.set_defaults(run=cmd_autostart)

    sub.add_parser("install-command", help="add /snip to Claude Code and Grok"
                   ).set_defaults(run=cmd_install_command)

    args = parser.parse_args()
    if getattr(args, "count", 1) < 1:
        parser.error("count must be at least 1")
    try:
        args.run(args, config.load())
    except ValueError as exc:
        sys.exit(f"snip: {exc}")


if __name__ == "__main__":
    main()
