"""The corner popup and the picker window."""
import queue
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from PIL import ImageTk

from . import captures, inbox, win


class App:
    """Owns the hidden Tk root. Other threads talk to it through post()."""

    def __init__(self, cfg, log=print):
        win.dpi_aware()
        self.cfg = cfg
        self.log = log
        self.root = tk.Tk()
        self.root.withdraw()
        self.tasks = queue.Queue()
        self.popups = []
        self.picker = None
        self.busy = 0
        self._drain()

    def post(self, fn, *args):
        self.tasks.put((fn, args))

    def _drain(self):
        while not self.tasks.empty():
            fn, args = self.tasks.get()
            try:
                fn(*args)
            except Exception as exc:  # keep the watcher alive
                self.log(f"error: {exc!r}")
        self.root.after(150, self._drain)

    # -- sending ---------------------------------------------------------

    def send(self, paths, note=""):
        self.busy += 1
        status = Popup(self, "Processing...", Path(paths[0]).name, seconds=0)

        def work():
            try:
                context = inbox.send(paths, self.cfg, note)
            except Exception as exc:
                self.post(done, None, exc)
            else:
                self.post(done, context, None)

        def done(context, error):
            self.busy -= 1
            status.close()
            if error:
                self.log(f"send failed: {error!r}")
                Popup(self, "Send failed", str(error), seconds=20)
                return
            copied = win.set_clipboard(context.as_posix())
            self.log(f"sent {context}")
            Popup(self, "Path copied - paste it or type /snip" if copied
                  else "Sent - type /snip", context.parent.name, seconds=6)

        threading.Thread(target=work, daemon=True).start()

    def offer(self, path):
        """Popup for a freshly saved capture. Doing nothing ignores it."""
        label = "New recording" if captures.kind(path) == "video" else "New screenshot"
        Popup(self, label, path.name, thumb=path, seconds=self.cfg["popup_seconds"],
              buttons=[("Send to AI", lambda: self.send([path])),
                       ("Add note...", lambda: self.pick([path])),
                       ("Ignore", lambda: None)])

    def pick(self, selected=()):
        if self.picker and self.picker.window.winfo_exists():
            self.picker.window.lift()
            self.picker.window.focus_force()
            return
        self.picker = Picker(self, selected)


class Popup:
    def __init__(self, app, title, detail, thumb=None, seconds=0, buttons=()):
        self.app = app
        previous = win.foreground_window()
        self.window = top = tk.Toplevel(app.root)
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        frame = ttk.Frame(top, padding=10, relief="solid", borderwidth=1)
        frame.pack()
        ttk.Label(frame, text=title, font=("Segoe UI", 11, "bold")).pack(anchor="w")
        ttk.Label(frame, text=detail, wraplength=340).pack(anchor="w")
        if thumb:
            image = captures.thumbnail(thumb, (340, 190))
            if image:
                self.photo = ImageTk.PhotoImage(image)
                ttk.Label(frame, image=self.photo).pack(pady=6)
        if buttons:
            row = ttk.Frame(frame)
            row.pack(anchor="e")
            for text, action in buttons:
                ttk.Button(row, text=text,
                           command=lambda a=action: (self.close(), a())).pack(side="left", padx=2)
        self.hovered = False
        top.bind("<Enter>", lambda _e: setattr(self, "hovered", True))
        top.bind("<Leave>", lambda _e: setattr(self, "hovered", False))
        app.popups.append(self)
        self._place()
        # Showing a popup must not take the keyboard away from the terminal.
        top.after(10, lambda: win.restore_foreground(previous))
        if seconds:
            self.deadline = time.monotonic() + seconds
            self._expire()

    def _expire(self):
        if not self.window.winfo_exists():
            return
        if time.monotonic() >= self.deadline and not self.hovered:
            self.close()
        else:
            self.window.after(500, self._expire)

    def _place(self):
        bottom = self.app.root.winfo_screenheight() - 60
        for popup in self.app.popups:
            popup.window.update_idletasks()
            width, height = popup.window.winfo_reqwidth(), popup.window.winfo_reqheight()
            bottom -= height + 8
            x = self.app.root.winfo_screenwidth() - width - 16
            popup.window.geometry(f"+{x}+{max(bottom, 0)}")

    def close(self):
        if self in self.app.popups:
            self.app.popups.remove(self)
            self.window.destroy()
            self._place()


class Picker:
    """Grid of recent captures. Click to select, add a note, send."""

    COLUMNS = 4
    LIMIT = 24

    def __init__(self, app, selected=(), on_close=None):
        self.app = app
        self.on_close = on_close
        self.selected = [Path(p) for p in selected]
        self.photos, self.tiles = [], {}

        self.window = top = tk.Toplevel(app.root)
        top.title("snip - choose captures to send")
        top.protocol("WM_DELETE_WINDOW", self.close)

        bar = ttk.Frame(top, padding=8)
        bar.pack(side="bottom", fill="x")
        ttk.Label(bar, text="Note:").pack(side="left")
        self.note = ttk.Entry(bar)
        self.note.pack(side="left", fill="x", expand=True, padx=6)
        self.button = ttk.Button(bar, command=self.submit)
        self.button.pack(side="left")
        self.note.bind("<Return>", lambda _e: self.submit())
        top.bind("<Escape>", lambda _e: self.close())

        canvas = tk.Canvas(top, width=1040, height=620, highlightthickness=0)
        scroll = ttk.Scrollbar(top, orient="vertical", command=canvas.yview)
        grid = ttk.Frame(canvas, padding=6)
        grid.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=grid, anchor="nw")
        canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        top.bind("<MouseWheel>", lambda e: canvas.yview_scroll(-e.delta // 120, "units"))

        paths = captures.recent(app.cfg["watch"], self.LIMIT)
        paths = [p for p in self.selected if p not in paths] + paths
        if not paths:
            ttk.Label(grid, text="No captures found in the watched folders.").grid()
        for index, path in enumerate(paths):
            self._tile(grid, index, path)
        self._refresh()
        top.lift()
        top.focus_force()
        self.note.focus_set()

    def _tile(self, grid, index, path):
        tile = tk.Frame(grid, highlightthickness=3, cursor="hand2")
        tile.grid(row=index // self.COLUMNS, column=index % self.COLUMNS, padx=4, pady=4)
        image = captures.thumbnail(path, (240, 135))
        widgets = [tile]
        if image:
            photo = ImageTk.PhotoImage(image)
            self.photos.append(photo)
            widgets.append(tk.Label(tile, image=photo, width=240, height=135))
        try:
            when = time.strftime("%d %b %H:%M", time.localtime(path.stat().st_mtime))
        except OSError:
            when = path.name
        marker = "VIDEO  " if captures.kind(path) == "video" else ""
        widgets.append(tk.Label(tile, text=marker + when))
        for widget in widgets[1:]:
            widget.pack()
        for widget in widgets:
            widget.bind("<Button-1>", lambda _e, p=path: self._toggle(p))
        self.tiles[path] = tile

    def _toggle(self, path):
        if path in self.selected:
            self.selected.remove(path)
        else:
            self.selected.append(path)
        self._refresh()

    def _refresh(self):
        for path, tile in self.tiles.items():
            color = "#0a6cff" if path in self.selected else tile.master.winfo_toplevel().cget("bg")
            tile.configure(highlightbackground=color, highlightcolor=color)
        count = len(self.selected)
        self.button.configure(text=f"Send {count} to AI" if count else "Select captures",
                              state="normal" if count else "disabled")

    def submit(self):
        if not self.selected:
            return
        paths, note = list(self.selected), self.note.get()
        self.window.destroy()
        self.app.send(paths, note)
        if self.on_close:
            self.on_close()

    def close(self):
        self.window.destroy()
        if self.on_close:
            self.on_close()


def pick_once(cfg):
    """The picker as a standalone command: exits after sending or closing."""
    app = App(cfg)

    def finish():
        if app.busy or app.popups:
            app.root.after(300, finish)
        else:
            app.root.quit()

    app.picker = Picker(app, on_close=finish)
    app.root.mainloop()
