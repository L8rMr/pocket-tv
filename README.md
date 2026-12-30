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

Your Google key is kept only on the Pi, in `~/.config/pocket-tv/key`. Settings are in `~/pocket-tv/settings.ini`.

## Thanks

`respeaker-2mic-v2_0-overlay.dts` is from [Seeed Studio](https://github.com/Seeed-Studio/seeed-linux-dtoverlays) (MIT). The wake phrase uses [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) (Apache 2.0).
