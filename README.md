# Pocket TV

A tiny 1980s-style TV that sees, hears, and talks back. It runs on a Raspberry Pi 3B with a camera, a reSpeaker 2-Mics Pi HAT V2.0, a small speaker, and a 1.8 inch screen. Google's Gemini Live does the thinking.

- **Say "Hey Poopsik"** and talk. It keeps listening for 4 seconds after each answer. The phrase is recognized on the Pi, so nothing is sent until you say it.
- **Hold the button**, ask, and let go.
- **Tap the button** to stay on, and tap again to stop.

**Hear its voices:** `python tv.py --voices` says one line in several voices, and `--accents` tries the accent on each Google model.

**Ask it to change itself:** "talk louder," "use the Fenrir voice," "talk with a Russian accent," "talk deeper," "the kids are here, no swearing," "put on your monster face," "go to sleep," "update yourself," and "turn yourself off." It asks "are you sure?" before the last two.

While it's listening to you, it sends sound and about one picture a second to Google.

## Update

```
tv-update
```

It only downloads from this project, and goes back to the last version if the new one doesn't start. The first time, use:

```
curl -fsSL https://raw.githubusercontent.com/L8rMr/pocket-tv/main/update.sh -o /tmp/u.sh && bash /tmp/u.sh
```

**If you'd rather have the normal startup:** updating also turns off a few Raspberry Pi startup steps he doesn't need (cloud-init once it has done its job, ModemManager, and waiting for the network). `tv-update --slow-start` puts them back.

Your Google key is kept only on the Pi, in `~/.config/pocket-tv/key`. Settings are in `~/pocket-tv/settings.ini`.

## Thanks

`respeaker-2mic-v2_0-overlay.dts` is from [Seeed Studio](https://github.com/Seeed-Studio/seeed-linux-dtoverlays) (MIT). The wake phrase uses [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) (Apache 2.0).

## What's new

`changes.txt` lists what each version changed. Ask him "what's new," or look under Software update in the app.

## The app

Open **http://pockettv.local** on any phone or computer on the same Wi-Fi. The first time, type the code from his screen. On an iPhone,
tap Share, then Add to Home Screen.

It shows his screen live, and has his character, settings, timers, connectors (weather, calendar, Home Assistant, and webhooks), updates, and tests.
It runs on the Pi and nowhere else. Keys and tokens stay in `~/.config/pocket-tv`, and the app never shows them again. Don't open it to the internet:
use Tailscale if you want it away from home.

`web.py` is the app, `link.py` connects it to him, and `outside.py` is everything he reaches beyond the Pi.

## The viewfinder

Say "show me what you see" to put his camera on his screen, and "show your face" to close it. It also closes by itself after two minutes.
It works like a mirror, so ask him to flip it if you want to read writing. The picture on his screen stays on your own network. Google only gets pictures while he's
listening to you, when the screen says REC or LIVE.

## Recording

Say "record what's going on," "record a voice memo," or "take a picture," or use Recordings in the app. Everything stays in `~/recordings` on the Pi, and the app plays it.
He beeps, and shows REC on his screen the whole time. He stops after 10 minutes (`record_minutes`), or when the card gets down to 1 GB free. `record.py` does the work, with ffmpeg.
Some places require everyone's permission to record their voice.

## Talking over him

Just start talking, and he stops. He takes his own voice out of what the mic hears (`overlap.py`), pauses for half a second if he thinks someone
else is talking, and carries on if it was only him. If he keeps stopping for no reason, set `interrupt = name`, and say "Hey Poopsik" to cut him off.
A tap on the button works too: one tap hushes him, and another ends the chat.

## Away from home

In the app, open Settings, then Wi-Fi, and add your phone's hotspot. On an iPhone, turn on Allow Others to Join and Maximize Compatibility
first, because a Pi 3 only has 2.4 GHz Wi-Fi. You can also say "switch to my phone's hotspot," or "go back to the home Wi-Fi." He picks your own Wi-Fi when it's near, and your phone when it isn't. An iPhone can hide its hotspot until you
open the Personal Hotspot screen. While he's on it, he sends a tiny signal every 30 seconds, since iPhones drop quiet devices.

If he finds nothing for two minutes, his screen shows his own network and its password. Join it, open http://10.42.0.1, and add a network.
Set `setup_wifi = no` if you don't want that.

`nethelper.py` is the only part that can change the Wi-Fi. tv-update installs it for root, and it never shows a password.

## The assistant, tricks, and routines

Google hears you, and hands over anything about the Pi itself. Claude works out what to do (`helper.py`). It needs its own key, which you add in the app, and stops at `helper_cents` a day.

`roothelper.py` is the only part with root. It can look at almost anything, from a closed room with no internet, no way to change anything, and no view of saved keys, passwords, chats, or recordings.
Any change waits until someone holds his button for a second and a half. That's read by the root part itself, so neither Claude nor anything on your network can answer for you.
It keeps the old version of each file it saves, and undoes a change by itself if he or the network stops working. tv-update tests the closed room, and looking stays off if the test fails.

The same assistant answers hard questions, searches the web, and studies a photo (`ask_claude`). It also writes tricks (`tricks.py`): small programs that run in a second closed room, with the internet but with no view of anyone's files.
`routines.py` has the briefing, and anything he does at a set time.
