"""Hears someone talk over him. He knows what he's playing, so he takes his own voice out of what the mic hears,
the way a speakerphone does, and listens for anything left over."""
import collections, time
import numpy as np

RATE = 16000
STEP = 320              # 0.02 seconds
DRIFT = 0.99            # how slowly the room changes
AHEAD = 160             # room for his voice to arrive a little early
BLOCK, PARTS = 512, 8   # the echo filter covers a quarter of a second of the room
WIN = np.hanning(512).astype(np.float32)
_hz = np.fft.rfftfreq(512, 1 / RATE)
EDGES = np.geomspace(180, 4200, 25)
BANDS = np.stack([(_hz >= a) & (_hz < b) for a, b in zip(EDGES, EDGES[1:])]).astype(np.float32)
BANDS = BANDS[BANDS.sum(1) > 0]
N = len(BANDS)


def bands(frames):
    """How loud each band is, in dB. One row for each 0.02 seconds."""
    f = np.abs(np.fft.rfft(frames * WIN, axis=1)) ** 2
    return 10 * np.log10(f @ BANDS.T + 1.0)


class Overlap:
    """Keep one for as long as he runs, since it learns how his own voice sounds in this room."""

    def __init__(self):
        self.noise = np.full(N, 60.0)           # what the room sounds like when nobody's talking
        self.left = np.full(N, 0.0)             # how much of his voice still gets through, in each band
        self.filter = np.zeros((2, PARTS, BLOCK + 1), np.complex64)      # his voice, and the way a small speaker bends it
        self.doubt = np.full((2, PARTS, BLOCK + 1), 1.0, np.float32)     # how unsure it is of each part of the filter
        self.doubt *= np.exp(-0.5 * np.arange(PARTS))[None, :, None] * np.array([1.0, 0.1])[:, None, None]
        self.other = np.full(BLOCK + 1, 1e6, np.float32)                 # how much of the leftover isn't his voice
        self.taught, self.delay = 0, None       # delay is how late his voice reaches the mic, in samples
        self.strict = 1.0                       # goes up each time it was wrong
        self.start()

    def start(self):
        """A new answer."""
        self.out, self.t0 = np.zeros(0, np.float32), None       # everything he's played, from t0 on
        self.mic, self.done = np.zeros(0, np.float32), 0        # what's been heard, and how much of it is cleaned
        self.said = np.zeros((2, PARTS, BLOCK + 1), np.complex64)
        self.clean, self.rows = np.zeros(192, np.float32), collections.deque(maxlen=16)
        self.votes, self.quiet_until, self.found, self.score = collections.deque(maxlen=5), 0.0, 0.0, 0.0
        self.mic_at = None
        self.doubt = self.doubt + 0.15 * np.abs(self.filter) ** 2       # you may have moved him since

    def rest(self, pcm):
        """0.1 seconds of the room, with nobody talking."""
        a = np.frombuffer(pcm, np.int16).astype(np.float32)
        if len(a) >= 1600:
            now = bands(np.stack([a[i:i + 512] for i in (0, 512, 1024)])).max(0)
            self.noise += np.where(now > self.noise, 0.08, 0.04) * (now - self.noise)

    def play(self, pcm, at, rate):
        """What he's saying, and when it comes out of the speaker."""
        a = np.frombuffer(pcm, np.int16).astype(np.float32)
        if not len(a):
            return
        if self.t0 is None:
            self.t0, self.due, self.spare, self.last = at, at, 0.0, a[0]
        if at - self.due > 0.004:                       # a gap, because Google was slow
            self.out = np.concatenate([self.out, np.zeros(round((at - self.due) * RATE), np.float32)])
        self.due = max(self.due, at) + len(a) / rate
        step = rate / RATE
        want = np.arange(self.spare, len(a) - 1, step)      # pieces come in odd sizes, so nothing is rounded away
        self.spare = (want[-1] + step if len(want) else self.spare) - len(a)
        b = np.concatenate([[self.last], a])
        self.out = np.concatenate([self.out, np.interp(want + 1, np.arange(len(b)), b).astype(np.float32)])
        self.last = a[-1]

    def shift(self, seconds):
        """He paused, so everything not yet played comes out later."""
        if self.t0 is None:
            return
        k = int((time.monotonic() - seconds - self.t0) * RATE)
        k = max(0, min(len(self.out), k))
        self.out = np.concatenate([self.out[:k], np.zeros(int(seconds * RATE), np.float32), self.out[k:]])
        self.due += seconds
        self.found, self.done, self.mic_at = 0.0, len(self.mic), None

    def piece(self, start, n):
        """n samples of what he played, with silence where there was nothing."""
        a, z = max(0, start), min(len(self.out), start + n)
        got = np.zeros(n, np.float32)
        if z > a:
            got[a - start:z - start] = self.out[a:z]
        return got

    def find_delay(self):
        """Slides what he played along what was heard, until they line up."""
        n = 12288
        if len(self.mic) < n:
            return
        heard = self.mic[-n:]
        base = self.mic_from + len(self.mic) - n
        early, late = 1600, 8000
        said = self.piece(base - late, n + late + early)
        if np.abs(said).mean() < 60 or np.abs(heard).mean() < 30:
            return
        size = 65536
        A, B = np.fft.rfft(said, size), np.fft.rfft(heard, size)
        known = self.taught > 200
        if known:                               # it knows how he sounds from here, so it can line up to the sample
            room = np.fft.irfft(self.filter[0], axis=1)[:, :BLOCK].ravel()
            A = A * np.fft.rfft(room, size)
        C = B * np.conj(A)
        c = np.fft.irfft(C / (np.abs(C) ** 0.7 + 1e-3), size)
        # heard[i] matches said[i + late - delay]
        lags = np.arange(-early, late)
        c = np.abs(c[(lags - late) % size])
        best = int(np.argmax(c))
        sure = float(c[best] / (c.mean() + 1e-9))
        if sure > max(9.0, self.found * 1.1):
            new = int(lags[best]) + (AHEAD if known else 0)
            if self.delay is None or new != self.delay:
                self.said[:] = 0
            self.delay, self.found = new, sure

    def subtract(self, heard, start):
        """Takes his voice out of one block, and learns from what it missed."""
        x = self.piece(start - self.delay + AHEAD - BLOCK, 2 * BLOCK)
        self.said = np.roll(self.said, 1, axis=1)
        self.said[:, 0] = np.fft.rfft(np.stack([x, x * (x / 12000) ** 2]), axis=1)
        guess = np.fft.irfft((self.filter * self.said).sum((0, 1)))[BLOCK:].astype(np.float32)
        rest = heard - guess
        loud_heard, loud_rest = float((heard ** 2).mean()), float((rest ** 2).mean())
        if loud_rest > 1.5 * loud_heard:                # worse than doing nothing
            rest = heard
            self.filter *= 0.7
        if np.abs(x[BLOCK:]).mean() > 60:
            E = np.fft.rfft(np.concatenate([np.zeros(BLOCK, np.float32), rest]))
            # a Kalman filter: the less a sound could be his, the less it learns from it
            self.other = 0.6 * self.other + 0.4 * np.abs(E) ** 2
            X2 = np.abs(self.said) ** 2
            gain = self.doubt / (0.5 * (self.doubt * X2).sum((0, 1)) + self.other + 1e3)
            fix = np.fft.irfft(gain * np.conj(self.said) * E, axis=2)
            fix[:, :, BLOCK:] = 0
            self.filter = (self.filter + np.fft.rfft(fix, axis=2)).astype(np.complex64)
            self.doubt = DRIFT * (1 - 0.5 * gain * X2) * self.doubt + (1 - DRIFT) * np.abs(self.filter) ** 2 + 1e-9
            self.taught += 1
        return rest

    def hear(self, pcm, now):
        """Takes 0.1 seconds from the mic. True once someone else is talking. self.last_clean is the sound without him."""
        a = np.frombuffer(pcm, np.int16).astype(np.float32)
        self.last_clean = pcm
        if self.t0 is None:
            return False
        # The mic never skips, so its own count is the best clock. Sound that's handled late, because the Pi is busy, still lines up
        early = self.mic_at is not None and now - self.mic_at < -0.2        # it began counting at a busy moment
        if self.mic_at is None or early or now - self.mic_at > 2.5:
            if early:
                self.found = 0.0
            self.mic_from = round((now - self.t0) * RATE) - len(a)
            self.mic, self.done = np.zeros(0, np.float32), 0
            self.mic_at = now
        else:
            self.mic_at += len(a) / RATE
        self.mic = np.concatenate([self.mic, a])
        if self.found < 25:
            self.find_delay()
        if not self.found:                      # not lined up yet, so save it and catch up in a moment
            self.done = max(self.done, len(self.mic) - 32000)
            self.settle = now + 0.4
            return False
        fresh = []
        while len(self.mic) - self.done >= BLOCK:
            fresh.append(self.subtract(self.mic[self.done:self.done + BLOCK], self.mic_from + self.done))
            self.done += BLOCK
        if len(self.mic) > 40000:
            cut = len(self.mic) - 20000
            self.mic, self.done, self.mic_from = self.mic[cut:], self.done - cut, self.mic_from + cut
        if not fresh:
            return False
        fresh = np.concatenate(fresh)
        self.last_clean = np.clip(fresh, -32000, 32000).astype(np.int16).tobytes()
        end = self.mic_from + self.done
        self.clean = np.concatenate([self.clean, fresh])
        k = (len(self.clean) - 192) // STEP
        rows = bands(np.stack([self.clean[i * STEP:i * STEP + 512] for i in range(k)]))
        first = end - len(self.clean) - self.delay
        self.clean = self.clean[k * STEP:]
        said = bands(np.stack([self.piece(first + i * STEP, 512) for i in range(k)]))
        odd = []
        for i in range(k):
            self.rows.append(said[i])
            back = list(self.rows)[::-1][:12]           # his voice hangs in the room for a moment
            ref = np.max([v - 1.1 * d for d, v in enumerate(back)], axis=0)
            loud = ref > 66
            gap = rows[i] - ref
            if loud.any():
                quick = 0.3 if self.taught < 60 else 0.03 if self.score < 0.15 else 0.004
                self.left = np.where(loud, self.left + quick * np.clip(gap - self.left, -3, 12), self.left)
            extra = rows[i] - np.maximum(ref + self.left + 3, self.noise + 1)
            odd.append(float((extra > 6 * self.strict).mean()))
        self.score = sum(odd) / k
        self.votes.append(self.score > 0.2)
        return self.taught >= 60 and now > max(self.quiet_until, self.settle) and sum(self.votes) >= 3

    last_clean, settle = b"", 0.0

    def wrong(self, now):
        """It was only him, so it's harder to fool next time."""
        self.strict = min(2.5, self.strict * 1.25)
        self.quiet_until = now + 1.5
        self.votes.clear()

    def right(self):
        self.strict = max(1.0, self.strict * 0.85)
