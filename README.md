# snip

Hand the screenshots and screen recordings you choose to Claude Code and Grok CLI.
Nothing is copied or processed unless you pick it. Originals are never changed.

Runs on Windows. Claude or Grok on a Linux host can fetch your captures over SSH.

## Use

    snip watch              popup for each new capture, plus hotkeys
    Ctrl+Alt+S              send the newest capture (watcher running)
    Ctrl+Alt+P              open the picker (watcher running)

    snip last               send the newest capture
    snip last 3             send the newest three together
    snip last --video -n "the save button does nothing"
    snip pick               choose from thumbnails
    snip send FILE...       send specific files

    snip watch status | stop
    snip autostart on | off     start the watcher at sign-in

After a send, the path to `context.md` is on your clipboard. Paste it into the CLI,
or type:

    /snip                           the latest capture only
    /snip new                       every capture not read yet
    /snip 4 why is this failing?    capture 4

"Read" means fetched by `/snip` (or `snip read`); pasting a path does not count.
The unread list is shared by all your CLI sessions. The CLI may ask permission to
run the command or to read outside your project folder.

## Claude or Grok on a Linux host over SSH

    snip remote add architect

Run it once per host, in your own terminal (SSH may ask for the password). It
installs `/snip` on the host and adds a `RemoteForward` line to your SSH config.
Then open a **new** SSH connection. `/snip` and `/snip new` work as they do locally;
captures are copied to `~/ai-snips` on the host when a session there asks.

- The watcher on the PC must be running and the SSH connection open.
- If you have several connections to one host, only the first carries the forward.
  A warning on the others is expected.
- While connected, anyone with root on the host can use its token to fetch from your
  inbox. Add only hosts you trust.
- To remove a host: delete the `RemoteForward` line, and on the host delete
  `~/.claude/commands/snip.md`, `~/.local/share/snip` and `~/.config/snip`.
- The host needs `python3`.

## What you get

    %USERPROFILE%\ai-snips\
      latest.md                     copy of the most recent context.md
      0001-shot\                    context.md, shot-1.png
      0002-save-button\
        context.md                  your note, screen changes, transcript
        video\recording.mp4
        video\recording.arec        Clipy's report
        video\changes\              one image per visible screen change

The inbox is never cleaned up automatically; delete folders when you like.

## Setup

Needs Python with Pillow, ffmpeg on PATH, and Node for transcripts.

    python -m pip install pillow
    cd tools\clipy
    npm ci
    .\node_modules\.bin\clipy.cmd models download english-fast
    .\node_modules\.bin\clipy.cmd speech install
    cd ..\..
    .\snip.cmd install-command

Add this folder to your PATH to type `snip` from anywhere.

Without Clipy, recordings still work but have no transcript. Clipy runs with
`--local`, so nothing is uploaded by it. Anything you then show to Claude or Grok
does go to that service, so look before sending a capture that contains secrets.

Transcripts use Clipy's English model. For other languages, download its
`multilingual` model and run `clipy local setup --transcribe local-multilingual`.

## Settings

Optional `%USERPROFILE%\.snip\config.json`; restart the watcher after editing.

```json
{
  "watch": ["C:/Users/you/Pictures/Screenshots"],
  "inbox": "C:/Users/you/ai-snips",
  "hotkey_send": "ctrl+alt+s",
  "hotkey_pick": "ctrl+alt+p",
  "popup_seconds": 15,
  "max_frames": 16
}
```

If you change `inbox`, run `snip install-command` again.
The watcher log is `%USERPROFILE%\.snip\watch.log`.

## Tests

    python -m unittest discover -s tests -t .
