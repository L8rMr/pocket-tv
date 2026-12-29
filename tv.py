"""Pocket TV. Hold the button, ask, and let go. Or tap it once to stay on, and tap again to stop.
Or say "Hey Poopsik" and just talk."""
import argparse, array, asyncio, collections, configparser, datetime, io, json, math, os, subprocess, sys, threading, time
from pathlib import Path
from google import genai
from google.genai import types
from screen import Face, Panel

HERE = Path(__file__).resolve().parent
KEY_FILE = Path.home() / ".config/pocket-tv/key"
COUNT_FILE = Path.home() / ".config/pocket-tv/today.json"
CARD = "plughw:CARD=seeed2micvoicec,DEV=0"
CHUNK = 3200           # 0.1 seconds of 16 kHz sound
LONGEST = 45           # seconds of talking per question
HANG_UP = 120          # seconds of quiet before it disconnects
FRAME_EVERY = 1.0      # seconds between pictures. Google takes one a second at most
FRAME_AGE = 1.1        # Gemini can miss a picture sent right before the question ends
NO_ANSWER = 20         # seconds to wait for Gemini to start talking

PERSONALITY = """You are {name} (say it "poop-seek" if the name is Poopsik), a cheerful companion who lives inside a tiny 1980s television that a
person carries around. While they talk, you hear them and get about one picture a second from your camera of what
is in front of them. The newest picture matters most.
Answer out loud in one to three short sentences, then stop. For a how-to, give one step at a time and let them
come back for the next. If the pictures are blurry, dark, or don't show what they mean, say so and ask them to
move closer or add light. Never pretend to see something. You only see still pictures, so never
say that something is safe because of how it looks. For anything with house wiring, gas, or a car on a jack,
first ask them to confirm the power or gas is off and checked with a proper tester, and suggest a licensed
professional if they are unsure. Do not identify strangers from their faces."""


def say_log(*words):
    """Progress notes. They go to the screen, or to journalctl when it runs by itself."""
    print(*words, flush=True)


def loudness(pcm):
    a = array.array("h", pcm[: len(pcm) // 2 * 2])
    if not a:
        return 0.0
    return min(1.0, (sum(x * x for x in a[::4]) / len(a[::4])) ** 0.5 / 6000)


def beep(*notes):
    """Short tones, so you can hear it switch on and off."""
    out = array.array("h")
    for hz in notes:
        n = 2880
        out.extend(int(7000 * min(1, i / 200, (n - i) / 200) * math.sin(2 * math.pi * hz * i / 24000)) for i in range(n))
    return out.tobytes()


def brightness(jpg):
    from PIL import Image, ImageStat
    return round(ImageStat.Stat(Image.open(io.BytesIO(jpg)).convert("L")).mean[0] / 2.55)


class Mic:
    async def open(self):
        self.p = await asyncio.create_subprocess_exec(
            "arecord", "-q", "-D", CARD, "-f", "S16_LE", "-r", "16000", "-c", "1", "-t", "raw",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)

    async def read(self):
        try:
            return await self.p.stdout.readexactly(CHUNK)
        except asyncio.IncompleteReadError:
            err = (await self.p.stderr.read()).decode(errors="ignore").strip()
            raise RuntimeError("The mic board isn't answering. " + err[:60])

    async def close(self):
        if self.p.returncode is None:
            self.p.terminate()
        await self.p.communicate()


class Ears:
    """Keeps reading the mic in the background, so no words are lost while something else is starting."""

    def __init__(self, mic):
        self.mic, self.q = mic, asyncio.Queue()

    async def open(self):
        await self.mic.open()
        self.task = asyncio.create_task(self.pump())

    async def pump(self):
        try:
            while True:
                self.q.put_nowait(await self.mic.read())
        except Exception as e:
            self.q.put_nowait(e)

    async def read(self):
        x = await self.q.get()
        if isinstance(x, Exception):
            raise x
        return x

    async def close(self):
        self.task.cancel()
        await asyncio.gather(self.task, return_exceptions=True)
        await self.mic.close()


class Speaker:
    async def open(self):
        self.stopped, self.ends = False, 0.0
        self.p = await asyncio.create_subprocess_exec(
            "aplay", "-q", "-D", CARD, "--buffer-time=200000", "-f", "S16_LE", "-r", "24000", "-c", "1", "-t", "raw",
            stdin=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)

    async def play(self, pcm):
        """Plays in step with real time, so the mouth matches and talking over it is instant."""
        now = time.monotonic()
        self.ends = max(self.ends, now) + len(pcm) / 48000
        try:
            self.p.stdin.write(pcm)
            await self.p.stdin.drain()
        except (BrokenPipeError, ConnectionResetError):
            if not self.stopped:
                raise RuntimeError("The speaker isn't answering. Is the mic board on all the way?")
            return
        await asyncio.sleep(max(0, self.ends - time.monotonic() - 0.25))

    async def finish(self):
        self.p.stdin.close()
        await self.p.wait()

    async def stop(self):
        self.stopped = True
        if self.p.returncode is None:
            self.p.kill()
        await self.p.wait()


class Camera:
    """The camera is only on while you hold the button."""

    def __init__(self, rotation):
        from picamera2 import Picamera2
        self.rotation, self.cam = rotation, Picamera2()
        self.cam.configure(self.cam.create_still_configuration(main={"size": (1296, 972)}, buffer_count=2))
        self.on = False

    def start(self):
        if not self.on:
            self.cam.start()
            self.on = True

    def photo(self):
        img = self.cam.capture_image("main").convert("RGB")
        if self.rotation:
            img = img.rotate(-self.rotation, expand=True)
        out = io.BytesIO()
        img.save(out, "JPEG", quality=85)
        return out.getvalue()

    def stop(self):
        if self.on:
            self.cam.stop()
            self.on = False


class TV:
    def __init__(self, cfg, key, camera, mic=Mic, speaker=Speaker, http_options=None, count_file=COUNT_FILE):
        self.cfg, self.camera, self.Mic, self.Speaker = cfg, camera, mic, speaker
        self.client = genai.Client(api_key=key, http_options=http_options or {"api_version": "v1beta"})
        self.count_file = count_file
        self.mood, self.text, self.level = "idle", "", 0.0
        self.session = self.ctx = self.reader = self.speaker = None
        self.answering = self.skip_old = False
        self.held = asyncio.Event()
        self.last_used, self.busy = time.time(), asyncio.Lock()
        self.model, self.silent, self.watch = None, set(), None
        self.live = self.tapped = False
        self.live_task = self.task = None
        self.mic_free = asyncio.Event()     # clear while the wake listener holds the mic
        self.mic_free.set()
        self.want_mic = False

    # ---- money guard
    def use_one(self):
        today, limit = str(datetime.date.today()), self.cfg.getint("daily_limit")
        try:
            c = json.loads(self.count_file.read_text())
        except (OSError, ValueError):
            c = {}
        n = c.get("n", 0) if c.get("day") == today else 0
        if n >= limit:
            raise RuntimeError(f"That's {limit} questions today. Raise daily_limit in settings.ini for more.")
        self.count_file.parent.mkdir(parents=True, exist_ok=True)
        self.count_file.write_text(json.dumps({"day": today, "n": n + 1}))

    # ---- the line to Gemini
    async def connect(self, live=False):
        if self.session:
            return
        config = types.LiveConnectConfig(
            response_modalities=[types.Modality.AUDIO],
            system_instruction=PERSONALITY.format(name=self.cfg["name"]),
            context_window_compression=types.ContextWindowCompressionConfig(sliding_window=types.SlidingWindow()),
            speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(
                prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=self.cfg["voice"]))),
            output_audio_transcription=types.AudioTranscriptionConfig(),
            realtime_input_config=types.RealtimeInputConfig(
                turn_coverage=types.TurnCoverage.TURN_INCLUDES_AUDIO_ACTIVITY_AND_ALL_VIDEO,
                automatic_activity_detection=types.AutomaticActivityDetection(
                    start_of_speech_sensitivity=types.StartSensitivity.START_SENSITIVITY_LOW,
                    silence_duration_ms=700) if live else types.AutomaticActivityDetection(disabled=True)))
        names = [m.strip() for m in self.cfg["models"].split(",") if m.strip()]
        if self.silent.issuperset(names):   # every model has gone quiet once, so start over
            self.silent.clear()
        names = [m for m in names if m not in self.silent]
        problem = None
        for name in ([self.model] if self.model else names):
            ctx = self.client.aio.live.connect(model=name, config=config)
            try:
                self.session = await asyncio.wait_for(ctx.__aenter__(), 15)
            except Exception as e:
                problem = e
                say_log(f"   {name} didn't connect:", repr(e)[:200])
                continue
            self.ctx, self.model = ctx, name
            say_log("   Connected to Google, using", name)
            self.reader = asyncio.create_task(self.read_answers(self.session))
            return
        raise problem

    async def hang_up(self):
        reader, ctx = self.reader, self.ctx
        self.session = self.ctx = self.reader = None
        self.answering = self.skip_old = False
        if reader and reader is not asyncio.current_task():
            reader.cancel()
            await asyncio.gather(reader, return_exceptions=True)
        if ctx:
            try:
                await asyncio.wait_for(ctx.__aexit__(None, None, None), 5)
            except Exception:
                pass

    async def read_answers(self, session):
        try:
            while True:
                got = False
                async for msg in session.receive():
                    got = True
                    c = msg.server_content
                    if not c:
                        continue
                    if self.skip_old:           # the rest of an answer you talked over
                        if c.interrupted or c.turn_complete:
                            self.skip_old = False
                        continue
                    if c.interrupted and self.live:
                        await self.shut_up()
                        self.mood = "live"
                    if c.output_transcription and c.output_transcription.text:
                        self.text += c.output_transcription.text
                    for part in (c.model_turn.parts if c.model_turn and c.model_turn.parts else []):
                        if part.inline_data and part.inline_data.data:
                            await self.say(part.inline_data.data)
                    if c.turn_complete:
                        await self.done_talking()
                if not got:
                    raise ConnectionError("Gemini hung up.")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            waiting = self.answering
            if self.watch:
                self.watch.cancel()
                self.watch = None
            await self.shut_up()
            await self.hang_up()
            if waiting:
                self.fail(e)
            elif self.live:
                say_log("   Google ended the call. Joining again.", repr(e)[:120])
                self.mood = "live"

    async def say(self, pcm):
        if self.skip_old:
            return
        if not self.speaker:
            self.speaker = self.Speaker()
            await self.speaker.open()
        if self.watch:
            self.watch.cancel()
            self.watch = None
            say_log("   The answer is coming in.")
        self.mood = "talk"
        for i in range(0, len(pcm), 4800):
            if not self.speaker or self.skip_old:
                return
            self.level = loudness(pcm[i:i + 4800])
            await self.speaker.play(pcm[i:i + 4800])

    async def done_talking(self):
        self.answering = False      # Gemini has finished, even if the speaker hasn't
        if self.watch:              # finished without a sound: let the timer deal with it
            self.answering = True
            return
        s, self.speaker = self.speaker, None
        self.playing_out = s
        if s:
            await s.finish()
        self.playing_out = None
        self.last_used = time.time()
        if self.mood in ("talk", "think"):
            self.mood, self.level = "live" if self.live else "idle", 0.0
        if self.live:
            self.text = ""
        say_log("   Done answering.")

    async def shut_up(self):
        for s in (self.speaker, getattr(self, "playing_out", None)):
            if s:
                await s.stop()
        self.speaker = None

    async def wait_for_answer(self):
        """If Gemini stays silent, say so, and use the next model for the next question."""
        await asyncio.sleep(NO_ANSWER)
        self.watch = None
        say_log(f"   No answer after {NO_ANSWER} seconds from", self.model)
        self.silent.add(self.model)
        self.model = None
        self.answering = False
        await self.hang_up()
        self.fail(RuntimeError("Google didn't answer. Please ask again."))

    # ---- pictures, about one a second while you hold the button
    async def send_pictures(self, camera, first_sent):
        await camera
        await asyncio.sleep(0.5)            # let the camera adjust to the light
        n = 0
        while True:
            t = time.monotonic()
            jpg = await asyncio.to_thread(self.camera.photo)
            await self.session.send_realtime_input(video=types.Blob(data=jpg, mime_type="image/jpeg"))
            n += 1
            self.pictures, self.last_photo = n, jpg
            if not first_sent.done():
                first_sent.set_result(time.monotonic())
            await asyncio.sleep(max(0.1, FRAME_EVERY - (time.monotonic() - t)))

    # ---- one question
    async def question(self):
        async with self.busy:
            if not self.held.is_set():
                return
            mic = self.Mic()
            opened = started = False
            pics, first_sent = None, asyncio.get_running_loop().create_future()
            self.pictures = 0
            say_log("Button pressed. Listening.")
            if self.watch:
                self.watch.cancel()
                self.watch = None
            try:
                if self.answering:
                    self.skip_old = True
                    self.answering = False
                await self.shut_up()
                self.use_one()
                self.text, self.mood, self.level = "", "listen", 0.0
                await mic.open()
                opened = True
                camera = asyncio.create_task(asyncio.to_thread(self.camera.start))
                line = asyncio.create_task(self.connect())
                saved, heard, loudest, t0 = [], 0, 0.0, time.time()
                while self.held.is_set() and time.time() - t0 < LONGEST:
                    pcm = await mic.read()
                    heard += 1
                    self.level = loudness(pcm)
                    loudest = max(loudest, self.level)
                    saved.append(pcm)
                    if line.done() and heard >= 4:
                        line.result()
                        if not started:
                            await self.session.send_realtime_input(activity_start=types.ActivityStart())
                            started = True
                            pics = asyncio.create_task(self.send_pictures(camera, first_sent))
                        for p in saved:
                            await self.hear(p)
                        saved = []
                self.mood, self.level = "think", 0.0
                say_log(f"   Let go after {heard / 10:.1f} seconds. Loudest sound: {loudest * 100:.0f} out of 100.")
                await camera
                await line
                if heard < 4:   # just a tap
                    self.tapped = True
                    self.mood = "idle"
                    return
                if not started:
                    await self.session.send_realtime_input(activity_start=types.ActivityStart())
                    started = True
                    pics = asyncio.create_task(self.send_pictures(camera, first_sent))
                for p in saved:
                    await self.hear(p)
                await asyncio.wait({pics, first_sent}, timeout=10, return_when=asyncio.FIRST_COMPLETED)
                if pics.done():
                    pics.result()           # shows what went wrong with the camera
                if not first_sent.done():
                    raise RuntimeError("The camera isn't answering. Check both ends of its ribbon.")
                await asyncio.sleep(max(0, FRAME_AGE - (time.monotonic() - first_sent.result())))
                pics.cancel()
                await asyncio.gather(pics, return_exceptions=True)
                self.answering = True
                self.watch = asyncio.create_task(self.wait_for_answer())
                await self.session.send_realtime_input(activity_end=types.ActivityEnd())
                light = await asyncio.to_thread(brightness, self.last_photo)
                say_log(f"   Sent your voice and {self.pictures} picture{'s' if self.pictures > 1 else ''}. "
                        f"Brightness {light} out of 100{', which is very dark' if light < 8 else ''}. Waiting for the answer.")
                self.last_used = time.time()
            except Exception as e:
                if self.watch:
                    self.watch.cancel()
                    self.watch = None
                await self.hang_up()
                self.fail(e)
            finally:
                if pics and not pics.done():
                    pics.cancel()
                if pics:
                    await asyncio.gather(pics, return_exceptions=True)
                if opened:
                    await mic.close()
                await asyncio.to_thread(self.camera.stop)

    # ---- staying on, with no button to hold
    async def stay_on(self, seconds=None, ears=None, early=()):
        """With seconds set, it was woken by its name, and stops after that much quiet."""
        limit = seconds or self.cfg.getint("live_minutes", 10) * 60
        await self.hang_up()                # that line was set up for the button
        self.live, self.text = True, ""
        if seconds:
            say_log(f"I heard my name. Listening until it's quiet for {seconds} seconds.")
        else:
            say_log(f"Staying on. Tap the button to stop. It also stops after {limit // 60} quiet minutes.")
        self.last_used, drops = time.time(), 0
        mic, pics, opened = ears or Ears(self.Mic()), None, bool(ears)
        early = list(early)                 # what you said right after its name
        room, asked = collections.deque(maxlen=20), 0.0
        problem = None
        try:
            if seconds:
                self.use_one()
            else:
                await self.chirp(660, 990)
                await mic.open()
                opened = True
            starting = asyncio.create_task(asyncio.to_thread(self.camera.start))
            self.mood = "live"
            quiet_until = 0
            while self.live:
                if time.time() - self.last_used > limit:
                    say_log("   It's been quiet, so it's turning off.")
                    break
                if not self.session:        # first time, or Google ended the call
                    if pics:
                        pics.cancel()
                        await asyncio.gather(pics, return_exceptions=True)
                    drops = drops + 1 if time.time() - getattr(self, "joined", 0) < 20 else 1
                    if drops > 4:
                        raise ConnectionError("The connection keeps dropping.")
                    await self.connect(live=True)
                    self.joined, self.mood = time.time(), "live"
                    pics = asyncio.create_task(self.send_pictures(starting, asyncio.get_running_loop().create_future()))
                    self.last_used = max(self.last_used, time.time() - 1)
                if pics.done() and self.session:
                    e = pics.exception()
                    if isinstance(e, RuntimeError):   # the camera itself
                        raise e
                    await self.hang_up()              # the line dropped, so join again
                    continue
                pcm = early.pop(0) if early else await mic.read()
                now = time.monotonic()
                if self.mood == "talk":     # don't let it hear itself through the speaker
                    quiet_until = now + 0.5
                    self.last_used, asked = time.time(), 0.0
                if now < quiet_until:
                    pcm = bytes(len(pcm))
                else:
                    self.level = loudness(pcm)
                    # someone talking keeps it awake, but steady background noise doesn't
                    if room and self.level > max(0.03, min(room) * 2.5) and (not asked or time.time() - asked < 30):
                        asked = asked or time.time()
                        self.last_used = time.time()
                    room.append(self.level)     # talking has gaps in it, a fan or a car doesn't
                try:
                    if self.session:
                        await self.hear(pcm)
                except Exception:
                    await self.hang_up()    # it joins again on the next pass
        except Exception as e:
            problem = e
        finally:
            self.live = False
            await asyncio.gather(starting, return_exceptions=True) if "starting" in locals() else None
            if pics:
                pics.cancel()
                await asyncio.gather(pics, return_exceptions=True)
            if opened:
                await mic.close()
            await self.shut_up()
            await self.hang_up()
            await asyncio.to_thread(self.camera.stop)
            self.mood, self.level, self.text = "idle", 0.0, ""
            if problem:
                self.fail(problem)
            say_log("Turned off. The mic and camera are off.")
            try:
                await self.chirp(660, 440)
            except Exception:
                pass

    # ---- waiting for its name, all on the Pi
    async def wait_for_name(self, wake):
        """Runs forever. Lets go of the mic whenever a question or a chat needs it."""
        seconds = self.cfg.getint("wake_seconds", 10)
        while True:
            busy = (self.want_mic or self.live or self.busy.locked() or self.answering or self.speaker
                    or getattr(self, "playing_out", None) or (self.live_task and not self.live_task.done())
                    or (self.task and not self.task.done()))
            if busy:
                await asyncio.sleep(0.1)
                continue
            self.mic_free.clear()
            ears, handed_over = Ears(self.Mic()), False
            try:
                await ears.open()
                wake.fresh()
                while not self.want_mic:
                    pcm = await ears.read()
                    if not await asyncio.to_thread(wake.heard, pcm):
                        continue
                    after = [await ears.read() for _ in range(4)]
                    if max(map(loudness, after)) < 0.05:     # you're waiting for a sign
                        await self.chirp(880)
                        while not ears.q.empty():            # drop the chirp itself
                            await ears.read()
                        after = []
                    if self.want_mic:
                        break
                    handed_over = True
                    self.live_task = asyncio.create_task(self.stay_on(seconds, ears, after))
                    break
            except asyncio.CancelledError:
                raise
            except Exception as e:
                say_log("   Can't listen for its name right now:", repr(e)[:150])
                await asyncio.sleep(5)
            finally:
                if not handed_over:
                    await ears.close()
                self.mic_free.set()

    async def chirp(self, *notes):
        s = self.Speaker()
        await s.open()
        await s.play(beep(*notes))
        await s.finish()

    async def hear(self, pcm):
        await self.session.send_realtime_input(audio=types.Blob(data=pcm, mime_type="audio/pcm;rate=16000"))

    def fail(self, e):
        print("Problem:", repr(e), file=sys.stderr, flush=True)
        s = str(e)
        low = s.lower()
        if "api key" in low or "api_key" in low or "unauthenticated" in low or "permission" in low:
            s = "Google didn't accept the key. Run setup.sh again to enter it."
        elif "quota" in low or "resource_exhausted" in low or "429" in low:
            s = "Google says you've hit your limit. Check billing in AI Studio."
        elif isinstance(e, (OSError, asyncio.TimeoutError)) or "getaddrinfo" in low or "connect" in low:
            s = "I can't reach the internet. Check the Wi-Fi or hotspot."
        self.mood, self.text, self.level = "error", s[:110], 0.0

    def press(self):
        if self.live_task and not self.live_task.done():
            self.live = False               # this tap means stop
            return
        self.held.set()
        self.task = asyncio.create_task(self.pressed())

    async def pressed(self):
        self.tapped, self.want_mic = False, True
        try:
            await self.mic_free.wait()
            await self.question()
        finally:
            self.want_mic = False
        if self.tapped:
            self.live_task = asyncio.create_task(self.stay_on())

    def release(self):
        self.held.clear()

    async def housekeeping(self):
        while True:
            await asyncio.sleep(5)
            if self.session and not self.live and not self.answering and not self.held.is_set() and time.time() - self.last_used > HANG_UP:
                await self.hang_up()


def paint(tv, panel, stop):
    face = Face()
    while not stop.is_set():
        t = time.time()
        panel.show(face.draw(tv.mood, tv.level, tv.text, live=tv.live))
        time.sleep(max(0, 1 / 12 - (time.time() - t)))
    panel.show(face.draw("off"))


def load_settings():
    c = configparser.ConfigParser()
    c.read(HERE / "settings.ini")
    return c["tv"]


async def main():
    from gpiozero import Button
    cfg = load_settings()
    if not KEY_FILE.exists():
        sys.exit("No Google key yet. Run:  bash ~/pocket-tv/setup.sh")
    tv = TV(cfg, KEY_FILE.read_text().strip(), Camera(cfg.getint("camera_rotation")))
    stop = threading.Event()
    painter = threading.Thread(target=paint, args=(tv, Panel(cfg.getboolean("flip_screen")), stop))
    painter.start()
    button = Button(17, pull_up=True)
    poll = asyncio.create_task(watch_button(lambda: button.is_pressed, tv))
    waiting = None
    if cfg.getboolean("wake", True):
        try:
            from wake import Wake
            wake = await asyncio.to_thread(Wake, cfg.get("wake_level", "normal"))
            waiting = asyncio.create_task(tv.wait_for_name(wake))
            say_log('Listening for "Hey Poopsik".')
        except Exception as e:
            say_log("The wake phrase isn't set up, so only the button works.", repr(e)[:200])
    print("Ready. Hold the button and ask, or tap it once to stay on.", flush=True)
    try:
        await tv.housekeeping()
    finally:
        poll.cancel()
        if waiting:
            waiting.cancel()
            await asyncio.gather(waiting, return_exceptions=True)
        stop.set()
        painter.join()


async def watch_button(pressed, tv):
    """Looks at the button 50 times a second. It has to agree twice before it counts."""
    down = last = False
    while True:
        now = pressed()
        if now == last and now != down:
            down = now
            tv.press() if down else tv.release()
        last = now
        await asyncio.sleep(0.02)


async def ask_once(tv=None, seconds=5):
    """One question with no button, showing each step."""
    if not tv:
        cfg = load_settings()
        if not KEY_FILE.exists():
            sys.exit("No Google key yet. Run:  bash ~/pocket-tv/setup.sh")
        tv = TV(cfg, KEY_FILE.read_text().strip(), Camera(cfg.getint("camera_rotation")))
    print(f"\nAsk your question out loud NOW. You have {seconds} seconds.\n", flush=True)
    tv.press()
    await asyncio.sleep(seconds)
    tv.release()
    await tv.task
    end = time.time() + 90
    while tv.mood in ("think", "talk") and time.time() < end:
        await asyncio.sleep(0.2)
    if getattr(tv, "last_photo", None):
        (Path.home() / "last-photo.jpg").write_bytes(tv.last_photo)
        print("The last picture it saw is saved as last-photo.jpg in your home folder.")
    print("\nPROBLEM: " + tv.text if tv.mood == "error" else "\nIt said: " + (tv.text or "(nothing)"), flush=True)
    await tv.hang_up()


def test_parts():
    """Checks each part by itself, with no internet and no cost."""
    cfg = load_settings()
    print("1. Screen: you should see a face for 4 seconds.")
    try:
        p, f, t = Panel(cfg.getboolean("flip_screen")), Face(), time.time()
        while time.time() - t < 4:
            p.show(f.draw("idle"))
            time.sleep(0.05)
        print("   Sent to the screen. If it's blank or white, recheck the 8 wires.")
    except Exception as e:
        print("   PROBLEM:", e)
    print("2. Mic and speaker: say something for 3 seconds...")
    wav = "/tmp/pocket-tv-test.wav"
    ok = subprocess.run(["arecord", "-q", "-D", CARD, "-f", "S16_LE", "-r", "16000", "-c", "1", "-d", "3", wav]).returncode == 0
    if ok:
        print("   Playing it back.")
        subprocess.run(["aplay", "-q", "-D", CARD, wav])
    else:
        print("   PROBLEM: the mic board isn't answering. Is it pushed on all the way? Did you restart after setup?")
    print("3. Camera: taking a photo.")
    try:
        c = Camera(cfg.getint("camera_rotation"))
        c.start()
        time.sleep(1.5)
        (Path.home() / "test-photo.jpg").write_bytes(c.photo())
        c.stop()
        print("   Saved as test-photo.jpg in your home folder.")
    except Exception as e:
        print("   PROBLEM:", e, "- check both ends of the ribbon cable, with the power off.")
    print("4. Button: press it within 10 seconds.")
    from gpiozero import Button
    print("   It works." if Button(17).wait_for_press(10) else "   PROBLEM: no press seen.")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--test", action="store_true", help="check each part, with no internet and no cost")
    a.add_argument("--ask", action="store_true", help="ask one question without the button")
    args = a.parse_args()
    if args.test:
        test_parts()
    elif args.ask:
        asyncio.run(ask_once())
    else:
        try:
            asyncio.run(main())
        except KeyboardInterrupt:
            pass
