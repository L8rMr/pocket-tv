"""Records what's going on to the Pi's own memory card: video with sound, sound alone, or one picture. Nothing goes to Google from here.
His screen shows a red REC the whole time, and he beeps when it starts and stops, so nobody is recorded in secret."""
import asyncio, os, re, shutil, subprocess, time, wave
from pathlib import Path

FOLDER = Path.home() / "recordings"
NAME = re.compile(r"\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d(-\d)?\.(mp4|m4a|wav|jpg)")
KEEP_FREE = 1.0         # GB he always leaves on the card
RATE = 16000


def free_gb(folder=FOLDER):
    s = os.statvfs(folder if folder.exists() else folder.parent)
    return s.f_bavail * s.f_frsize / 1e9


def fresh_name(folder):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    base = name = time.strftime("%Y-%m-%d_%H-%M-%S")
    n = 1
    while any(folder.glob(name + ".*")):
        n += 1
        name = f"{base}-{n}"
    return name


def picture_rate(times, seconds):
    """How many pictures a second he really got, so the video and the sound stay together."""
    n = len([x for x in times.read_text().split("\n") if re.match(r"\d", x)]) if times.exists() else 0
    return max(1.0, min(60.0, n / seconds)) if n > 1 and seconds > 0 else 15.0


def finish(folder, name):
    """Turns the raw parts into one file any phone can play. The parts stay until that works."""
    raw = {k: folder / f".{name}.{k}" for k in ("h264", "wav", "pts")}
    if not raw["wav"].exists():
        return None
    data = max(0, raw["wav"].stat().st_size - 44)
    with open(raw["wav"], "r+b") as f:      # a power cut leaves the wrong length in the file
        f.seek(4), f.write((data + 36).to_bytes(4, "little"))
        f.seek(40), f.write(data.to_bytes(4, "little"))
    video = raw["h264"].exists() and raw["h264"].stat().st_size > 1000
    out, new = folder / f"{name}.{'mp4' if video else 'm4a'}", folder / f".{name}.making.{'mp4' if video else 'm4a'}"
    words = ["ffmpeg", "-y", "-v", "error", "-nostdin"]
    if video:
        words += ["-framerate", f"{picture_rate(raw['pts'], data / 2 / RATE):.3f}", "-i", str(raw["h264"])]
    words += ["-i", str(raw["wav"])] + (["-map", "0:v", "-map", "1:a", "-c:v", "copy"] if video else [])
    words += ["-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", str(new)]
    try:
        subprocess.run(["nice", "-n", "15", *words], check=True, timeout=1800, stdin=subprocess.DEVNULL, capture_output=True)
        os.replace(new, out)
    except (OSError, subprocess.SubprocessError) as e:
        new.unlink(missing_ok=True)
        if video or not data:
            raise RuntimeError("The recording is safe, but he couldn't finish the file. " + str(getattr(e, "stderr", b"") or e)[:120])
        out = folder / f"{name}.wav"        # sound can be kept as it is
        os.replace(raw["wav"], out)
    out.chmod(0o600)
    for p in raw.values():
        p.unlink(missing_ok=True)
    return out.name


class Recorder:
    def __init__(self, tv, folder=FOLDER):
        self.tv, self.folder = tv, folder
        self.kind = self.name = self.wav = self.problem = None
        self.since, self.until, self.making = 0.0, 0.0, 0
        self.lock = asyncio.Lock()

    @property
    def on(self):
        return bool(self.kind)

    def state(self):
        return {"on": self.on, "kind": self.kind, "since": self.since, "until": self.until, "making": self.making, "problem": self.problem}

    async def start(self, kind="video", minutes=None):
        async with self.lock:
            if self.on:
                return False
            if free_gb(self.folder) < KEEP_FREE + 0.3:
                raise RuntimeError("The memory card is almost full. Delete some recordings first.")
            most = self.tv.cfg.getint("record_minutes", 10)
            minutes = max(0.1, min(most, float(minutes or most)))
            self.name, self.problem = fresh_name(self.folder), None
            if not (self.tv.speaker or getattr(self.tv, "playing_out", None)):      # one sound at a time
                await self.tv.chirp(1175, 1175)
            part = lambda k: self.folder / f".{self.name}.{k}"
            old = os.umask(0o177)           # only you can read them
            try:
                if kind == "video":
                    await self.tv.camera_on("record")
                    try:
                        await asyncio.to_thread(self.tv.camera.film, part("h264"), part("pts"))
                    except BaseException:
                        await self.tv.camera_off("record")
                        raise
                self.wav = wave.open(str(part("wav")), "wb")
            finally:
                os.umask(old)
            self.wav.setparams((1, 2, RATE, 0, "NONE", ""))
            self.began, self.samples = time.monotonic(), 0
            self.kind, self.since, self.until = kind, time.time(), time.time() + minutes * 60
            self.watcher = asyncio.create_task(self.watch())
            print(f"   Recording {kind} for up to {minutes:g} minutes.", flush=True)
            return True

    def hear(self, pcm):
        """Every bit of sound his mic picks up, whatever else he's doing with it. Any gap becomes silence."""
        if not self.on:
            return
        due = int((time.monotonic() - self.began) * RATE) - len(pcm) // 2
        if due - self.samples > RATE // 3:
            self.quiet(due - self.samples)
        self.wav.writeframesraw(pcm)
        self.samples += len(pcm) // 2

    def quiet(self, n):
        self.samples += n
        while n > 0:
            self.wav.writeframesraw(bytes(2 * min(n, RATE)))
            n -= RATE

    async def watch(self):
        while self.on:
            await asyncio.sleep(1)
            full = free_gb(self.folder) < KEEP_FREE
            if time.time() >= self.until or full:
                self.problem = "It stopped early, because the memory card is almost full." if full else None
                asyncio.create_task(self.stop())
                return

    async def stop(self):
        async with self.lock:
            if not self.on:
                return None
            kind, name, self.kind = self.kind, self.name, None
            self.quiet(max(0, int((time.monotonic() - self.began) * RATE) - self.samples))
            if kind == "video":
                try:
                    await asyncio.to_thread(self.tv.camera.film_stop)
                finally:
                    await self.tv.camera_off("record")
            self.wav.close()
            took = time.monotonic() - self.began
            print(f"   Stopped recording after {took:.0f} seconds.", flush=True)
        self.job = asyncio.create_task(self.make(name))
        if not self.tv.is_busy():
            await self.tv.chirp(1175, 880)
        return took

    async def make(self, name):
        self.making += 1
        try:
            await asyncio.to_thread(finish, self.folder, name)
        except Exception as e:
            self.problem = str(e)
            print("  ", e, flush=True)
        finally:
            self.making -= 1

    async def catch_up(self):
        """Finishes anything a power cut interrupted."""
        await asyncio.sleep(20)
        for p in sorted(self.folder.glob(".*.wav")):
            name = p.name[1:-4]
            if name != self.name:
                await self.make(name)

    timer = None

    def series(self, every, many):
        """A picture every so often. His camera is only on for a moment each time."""
        self.stop_series()

        async def go():
            for i in range(many):
                at = time.monotonic()
                try:
                    await self.picture()
                except Exception as e:
                    print("   Missed a picture:", repr(e)[:120], flush=True)
                    if "full" in str(e):
                        return
                if i < many - 1:
                    await asyncio.sleep(max(1, every * 60 - (time.monotonic() - at)))
        self.timer = asyncio.create_task(go())

    def stop_series(self):
        was = bool(self.timer and not self.timer.done())
        if was:
            self.timer.cancel()
        return was

    async def picture(self):
        """One picture, kept on the card."""
        if free_gb(self.folder) < KEEP_FREE:
            raise RuntimeError("The memory card is almost full. Delete some recordings first.")
        name, was = fresh_name(self.folder), self.tv.camera.on
        await self.tv.camera_on("picture")
        try:
            if not was:
                await asyncio.sleep(0.8)
            jpg = await asyncio.to_thread(self.tv.camera.photo)
        finally:
            await self.tv.camera_off("picture")
        with os.fdopen(os.open(self.folder / f"{name}.jpg", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
            f.write(jpg)
        return f"{name}.jpg"


def clips(folder=FOLDER):
    """What the app lists, newest first."""
    out = []
    for p in folder.glob("[0-9]*") if folder.exists() else []:
        if NAME.fullmatch(p.name):
            s = p.stat()
            out.append({"name": p.name, "kind": {"mp4": "video", "jpg": "picture"}.get(p.suffix[1:], "sound"), "size": s.st_size,
                        "at": time.mktime(time.strptime(p.name[:19], "%Y-%m-%d_%H-%M-%S"))})
    return sorted(out, key=lambda c: c["name"], reverse=True)
