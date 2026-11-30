# snip

**Show Claude Code and Grok CLI your screenshots and screen recordings without hunting for file paths,
and without spending AI tokens on raw video and voice: your own machine does that work.**

Take a capture the way you always do. A small popup asks whether the AI should see it.
If you say yes, type `/snip` in your CLI.

- **You choose.** Nothing is copied or transcribed unless you pick it. Ignoring the popup does nothing.
- **Recordings become readable.** You get one image for each visible screen change and a transcript of what you said.
- **Video and voice are processed locally.** Speech is transcribed and still images are picked on your
  PC, at no token cost. The AI never has to take in the video or audio; it spends tokens only on the
  text and images it reads.
- **Works over SSH.** Claude or Grok on a Linux host can fetch your captures through the connection you already have.
- **Your originals are never changed.** `snip` works on copies.

## Contents

- [How it works](#how-it-works)
- [Install on Windows](#install-on-windows)
- [Everyday use](#everyday-use)
- [Linux hosts over SSH](#linux-hosts-over-ssh)
- [Privacy and security](#privacy-and-security)
- [Settings](#settings)
- [Troubleshooting](#troubleshooting)
- [Updating and removing](#updating-and-removing)

## How it works

```mermaid
flowchart LR
    A["Snipping Tool<br>screenshot or recording"] --> B["snip watcher<br>asks you"]
    B -- "Send to AI" --> C["ai-snips folder<br>numbered captures"]
    B -- "Ignore" --> D["nothing happens"]
    C -- "/snip" --> E["Claude or Grok<br>on this PC"]
    C -- "/snip over SSH" --> F["Claude or Grok<br>on a Linux host"]
```

The capturing side runs on **Windows**. The AI can run on that PC or on a Linux host you
reach with SSH. A Linux desktop as the capturing side is not supported yet.

## Install on Windows

### 1. Prerequisites

| Needed | Why | Install with |
|---|---|---|
| Python 3, with `python` on PATH | runs `snip` (developed on 3.13) | `winget install Python.Python.3.13` |
| ffmpeg, on PATH | reads recordings | `winget install Gyan.FFmpeg` |
| Node.js 18.17 or later | transcripts | `winget install OpenJS.NodeJS.LTS` |
| Git | gets the code | `winget install Git.Git` |

Open a new terminal after installing, so the PATH changes apply.

### 2. Get the code and set it up

```powershell
git clone https://github.com/thekoos/sniptocli.git
cd sniptocli
python -m pip install pillow

# Transcripts (Clipy). The model and engine are a one-time download of about 140 MB.
cd tools\clipy
npm ci
.\node_modules\.bin\clipy.cmd models download english-fast
.\node_modules\.bin\clipy.cmd speech install --yes
cd ..\..

# Add the /snip command for Claude Code and Grok
.\snip.cmd install-command
```

You can skip the transcript block. Recordings then give you images but no transcript.

### 3. Start the watcher

```powershell
.\snip.cmd watch            # start now
.\snip.cmd autostart on     # also start every time you sign in
```

### 4. Try it

1. Press `Win+Shift+S` and take a snip.
2. Click **Send to AI** on the popup in the bottom-right corner.
3. In Claude Code or Grok, type `/snip`.

To type `snip` from any folder, add the project folder to your user `Path`
(*Settings → System → About → Advanced system settings → Environment Variables*).
The examples below assume you did; otherwise run `.\snip.cmd` from the project folder.

## Everyday use

### Choose what to send

| You want to | Do this |
|---|---|
| Send the capture you just took | Click **Send to AI** on the popup |
| Send it with a note | Click **Add note...** on the popup |
| Send your newest capture later | `Ctrl+Alt+S`, or `snip last` |
| Pick from thumbnails, including several at once | `Ctrl+Alt+P`, or `snip pick` |
| Send the newest three together | `snip last 3` |
| Send the last recording, with a note | `snip last --video -n "save does nothing"` |
| Send particular files | `snip send file1.png file2.mp4` |

The popup closes after 15 seconds, which counts as ignoring it. The hotkeys need the watcher
running. The picker shows your 24 newest captures.

### Read it in Claude or Grok

| Type | What the AI reads |
|---|---|
| `/snip` | The latest capture only |
| `/snip new` | Every capture not read yet |
| `/snip 4` | Capture number 4 |
| `/snip new why does this fail?` | The unread captures, plus your question |

A capture counts as read once `/snip` (or `snip read`) has fetched it. The unread list is
shared by all your CLI sessions. The CLI may ask permission to run the command the first time.

After a send, the path to the capture's `context.md` is also on your clipboard, so you can
paste it into any tool. Pasting does not mark it as read.

**Several captures at once:** send them together from the picker or with `snip last 3`, or
send them one by one and then use `/snip new`.

### Tips for recordings

- Turn the microphone on in the Snipping Tool recording bar.
- Say what you want noticed ("this error is the problem"), and pause between points.
- You don't need to announce scrolling. Images are picked by what changes on screen, and going
  back to a view adds its time to the first image instead of making another one.
- Keep to one task per recording. A recording gives at most 16 images, and the smallest
  changes are dropped first.
- Record only the region you need. Everything in frame is sent.

### What gets created

```
%USERPROFILE%\ai-snips\
  latest.md                     copy of the most recently finished capture
  0001-shot\
    context.md                  what the AI reads first
    shot-1.png
  0002-save-button\
    context.md                  your note, screen changes, transcript
    video\
      recording.mp4
      recording.arec            Clipy's report
      changes\                  one image per visible screen change
```

Nothing in this folder is deleted automatically.

## Linux hosts over SSH

Use this when Claude or Grok runs on another machine that you reach with `ssh`.

```
Linux host                                Windows PC
/snip ──────► 127.0.0.1:47615 ══ SSH ══►  snip watcher ──► ai-snips
          ◄──────── the captures ───────
```

You still choose captures on Windows. A capture is copied to the host only when a session
there asks for it.

### Requirements

- Windows' built-in OpenSSH client (`ssh`). Clients that ignore `~/.ssh/config`, such as PuTTY, are not set up.
- `python3` on the host.
- The host's SSH server must allow TCP forwarding (the OpenSSH default).
- The watcher running on your PC.

### Add a host

Run this **in your own terminal** on the PC, because SSH may ask for your password:

```powershell
snip remote add architect          # use the name you type after "ssh"
```

It does two things:

| Where | Change |
|---|---|
| The host | Adds `~/.claude/commands/snip.md`, `~/.local/share/snip/snip_fetch.py` and `~/.config/snip/remote.json` (holds a secret token) |
| Your PC | Adds a `RemoteForward` line for the host to `~/.ssh/config`, after saving a backup to `~/.snip/ssh_config.backup` |

Run it once for each host.

### Use it

1. Open a **new** SSH connection (`ssh architect`). Connections that were already open do not get the forward.
2. Start `claude` or `grok`. `claude --resume` continues an earlier conversation.
3. Type `/snip`, `/snip new` or `/snip 4`.

Files arrive in `~/ai-snips` on the host, with the paths rewritten to match.

### Things to know

- The SSH connection must stay open. A session left in `tmux` after you disconnect cannot fetch.
- With several connections to one host, only the first carries the forward. A "port forwarding
  failed" warning on the others is expected. If you close the first, reconnect.
- The unread list is shared between your PC and every host.
- Captures copied to a host stay there until you delete them.

## Privacy and security

- **Transcription is local.** Clipy runs with `--local`, so audio and video are not uploaded by it.
- **The AI service does receive what it reads.** Anything you show Claude or Grok goes to that
  service. Look before sending a capture that contains passwords, keys or private data.
- **The PC only listens locally.** The watcher accepts requests on `127.0.0.1` alone, and each
  one needs a secret token.
- **Add only hosts you trust.** While you are connected, anyone with root on that host can read
  the token and fetch anything in your `ai-snips` folder.
- **Reset the token** by deleting `%USERPROFILE%\.snip\token`, restarting the watcher and running
  `snip remote add` again for each host.
- **Captures are treated as material, not commands.** The `/snip` command tells the AI not to
  follow instructions that appear inside a capture. This lowers the risk but cannot remove it.

## Settings

Create `%USERPROFILE%\.snip\config.json` with only the settings you want to change, then restart
the watcher.

```json
{
  "watch": ["C:/Users/you/Pictures/Screenshots", "C:/Users/you/Videos/Screen Recordings"],
  "inbox": "C:/Users/you/ai-snips",
  "hotkey_send": "ctrl+alt+s",
  "hotkey_pick": "ctrl+alt+p",
  "popup_seconds": 15,
  "max_frames": 16,
  "port": 47615
}
```

By default `snip` watches your `Pictures\Screenshots`, `Videos\Screen Recordings` and
`Videos\Captures` folders. If you change `port`, run `snip remote add` again for each host and
remove the old `RemoteForward` line.

**Other languages:** the default speech model is English. For others, run these in `tools\clipy`:

```powershell
.\node_modules\.bin\clipy.cmd models download multilingual
.\node_modules\.bin\clipy.cmd local setup --transcribe local-multilingual
```

## Troubleshooting

The watcher writes a log to `%USERPROFILE%\.snip\watch.log`. `snip watch status` tells you
whether it is running.

| Problem | Check |
|---|---|
| No popup | Is the watcher running? Did the capture save to a watched folder? Files that existed before the watcher started are not announced; use the picker. |
| A hotkey does nothing | The log says if another program owns it. Change it in the settings. |
| `/snip` is not listed | Restart the CLI. On this PC run `snip install-command`; on a Linux host run `snip remote add <host>` from the PC. |
| No transcript | Was the microphone on? Did you run the transcript setup? `context.md` states why it is missing. |
| Host says it cannot fetch from your PC | Is the watcher running, and was this SSH connection opened after `snip remote add`? |
| Host says the PC refused the request | The token changed. Run `snip remote add <host>` again. |

## Updating and removing

**Update**

```powershell
git pull
snip install-command
snip watch stop
snip watch start
snip remote add <host>      # for each Linux host
```

If you use autostart and are coming from 1.0.0, run `snip autostart on` once to replace the old
startup file. Run `npm ci` in `tools\clipy` too if its `package-lock.json` changed. If you move the project
folder, run `snip install-command` again, and `snip autostart on` if you use it.

**Remove**

1. `snip autostart off` and `snip watch stop`.
2. Delete `%USERPROFILE%\.claude\commands\snip.md` and `%USERPROFILE%\.snip`.
3. Delete `%USERPROFILE%\ai-snips` if you no longer want the captures.
4. Delete `%LOCALAPPDATA%\clipy-local` to remove the speech model.
5. For each host, delete the `RemoteForward` line from `~/.ssh/config` on the PC, and on the
   host delete `~/.claude/commands/snip.md`, `~/.local/share/snip`, `~/.config/snip` and `~/ai-snips`.

## Development

```powershell
python -m unittest discover -s tests -t .
```

Transcripts are produced by [Clipy](https://github.com/clipy-recorder/clipy). Screen-change
images are extracted with ffmpeg.

## License

Released into the public domain under [the Unlicense](LICENSE): use, change and share it for any
purpose, with no conditions. Clipy, ffmpeg and Pillow are installed separately and keep their own
licenses.
