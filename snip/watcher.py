"""Background watcher: notices new captures and asks. It never processes on its own."""
import time

from . import captures, config, serve, ui, win

LOG_FILE = config.STATE / "watch.log"
STOP_FILE = config.STATE / "stop"


def log(message):
    config.STATE.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as handle:
        handle.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n")


class Tracker:
    """Reports each new, finished capture exactly once.

    Files that exist at startup, and older files copied or synced into a watched
    folder, are not reported.
    """

    def __init__(self, folders, now=None):
        self.folders = folders
        self.started = (now or time.time()) - 5
        self.known = set(captures.scan(folders))
        self.pending = {}

    def poll(self):
        ready = []
        found = captures.scan(self.folders)
        for path, (mtime, size) in found.items():
            if path in self.known or mtime < self.started:
                continue
            # Wait until the size holds still and the file opens cleanly.
            if size and self.pending.get(path) == size and captures.is_complete(path):
                self.known.add(path)
                del self.pending[path]
                ready.append(path)
            else:
                self.pending[path] = size
        self.pending = {p: s for p, s in self.pending.items() if p in found}
        return ready


def when_complete(path, schedule, done, failed, tries=60, size=None):
    """Calls done(path) once the file stops growing and opens cleanly.

    schedule(milliseconds, callback) runs the next check without blocking.
    """
    try:
        now = path.stat().st_size
    except OSError:
        return failed(path)
    if now and now == size and captures.is_complete(path):
        done(path)
    elif tries:
        schedule(1000, lambda: when_complete(path, schedule, done, failed, tries - 1, now))
    else:
        failed(path)


def run():
    if not win.acquire_single_instance():
        print("snip watcher is already running")
        return
    cfg = config.load()
    config.STATE.mkdir(parents=True, exist_ok=True)
    STOP_FILE.unlink(missing_ok=True)
    app = ui.App(cfg, log)
    app.root.report_callback_exception = lambda _t, exc, _tb: log(f"error: {exc!r}")
    tracker = Tracker(cfg["watch"])

    def not_ready(path):
        log(f"not sent, file never finished saving: {path}")
        ui.Popup(app, "Not sent - file is not complete", path.name, seconds=12)

    def send_newest():
        newest = captures.recent(cfg["watch"], 1)
        if newest:
            # A recording may still be saving; never send half a file.
            when_complete(newest[0], app.root.after, lambda p: app.send([p]), not_ready)
        else:
            ui.Popup(app, "Nothing to send", "No captures found", seconds=5)

    def hotkey(name):
        app.post(send_newest if name == "send" else app.pick)

    def hotkey_error(message):
        log(message)
        app.post(lambda: ui.Popup(app, "snip hotkey unavailable", message, seconds=12))

    win.listen_hotkeys({"send": cfg["hotkey_send"], "pick": cfg["hotkey_pick"]},
                       hotkey, hotkey_error)
    serve.start(cfg, log)

    def tick():
        if STOP_FILE.exists():
            STOP_FILE.unlink(missing_ok=True)
            log("stopped")
            app.root.quit()
            return
        try:
            for path in tracker.poll():
                log(f"new capture {path}")
                app.offer(path)
        except Exception as exc:
            log(f"error: {exc!r}")
        app.root.after(1000, tick)

    log(f"watching {', '.join(cfg['watch'])}")
    tick()
    app.root.mainloop()
