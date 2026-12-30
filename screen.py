"""The 1.8 inch screen (ST7735R, 160 x 128) and the face that lives on it."""
import math, random, time
from PIL import Image, ImageDraw, ImageFont
import numpy as np

W, H = 160, 128
BG, GLOW, DIM, RED, AMBER = (6, 14, 12), (150, 255, 205), (45, 100, 80), (255, 70, 60), (255, 190, 90)


def font(size):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",):
        try:
            return ImageFont.truetype(p, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


class Panel:
    """Talks to the real screen over SPI. Pins: D/C 25, RESET 24, CS 8."""

    def __init__(self, flip=False):
        import spidev
        from gpiozero import OutputDevice
        self.dc, self.rst = OutputDevice(25), OutputDevice(24, initial_value=True)
        self.spi = spidev.SpiDev()
        self.spi.open(0, 0)
        self.spi.max_speed_hz, self.spi.mode = 16_000_000, 0
        for v in (1, 0, 1):
            self.rst.value = v
            time.sleep(0.12)
        for cmd, data, wait in (
            (0x01, (), .15), (0x11, (), .25),
            (0xB1, (1, 0x2C, 0x2D), 0), (0xB2, (1, 0x2C, 0x2D), 0), (0xB3, (1, 0x2C, 0x2D, 1, 0x2C, 0x2D), 0),
            (0xB4, (7,), 0), (0xC0, (0xA2, 2, 0x84), 0), (0xC1, (0xC5,), 0), (0xC2, (0x0A, 0), 0),
            (0xC3, (0x8A, 0x2A), 0), (0xC4, (0x8A, 0xEE), 0), (0xC5, (0x0E,), 0), (0x20, (), 0),
            (0x36, (0xA0 if flip else 0x60,), 0), (0x3A, (5,), 0),
            (0xE0, (2, 0x1C, 7, 0x12, 0x37, 0x32, 0x29, 0x2D, 0x29, 0x25, 0x2B, 0x39, 0, 1, 3, 0x10), 0),
            (0xE1, (3, 0x1D, 7, 6, 0x2E, 0x2C, 0x29, 0x2D, 0x2E, 0x2E, 0x37, 0x3F, 0, 0, 2, 0x10), 0),
            (0x13, (), .01), (0x29, (), .1),
        ):
            self.cmd(cmd, data)
            time.sleep(wait)

    def cmd(self, c, data=()):
        self.dc.off()
        self.spi.writebytes([c])
        if data:
            self.dc.on()
            self.spi.writebytes(list(data))

    def show(self, img):
        a = np.asarray(img, dtype=np.uint16)
        v = ((a[..., 0] & 0xF8) << 8) | ((a[..., 1] & 0xFC) << 3) | (a[..., 2] >> 3)
        self.cmd(0x2A, (0, 0, 0, W - 1))
        self.cmd(0x2B, (0, 0, 0, H - 1))
        self.cmd(0x2C)
        self.dc.on()
        self.spi.writebytes2(v.astype(">u2").tobytes())


def wrap(text, width):
    lines, line = [], ""
    for word in text.split():
        while len(word) > width:
            if line:
                lines.append(line)
                line = ""
            lines.append(word[:width])
            word = word[width:]
        if len(line) + len(word) + (1 if line else 0) > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    return lines + ([line] if line else [])


# ---- his characters. Each is drawn at double size, so the edges come out smooth
INK = (38, 24, 44)
NAP = 120     # seconds with nobody talking to him before he falls asleep
STYLES = ("tv", "baby", "monster", "classic")


class Pen:
    """Draws in screen units, with the whole face moved and scaled as one piece."""

    def __init__(self, d, scale=1.0, dy=0.0, bob=0.0):
        self.d, self.k, self.ox, self.oy = d, 2 * scale, 160 - 160 * scale, 128 - 128 * scale + 2 * (dy + bob)

    def p(self, *xy):
        return [v * self.k + (self.ox if i % 2 == 0 else self.oy) for i, v in enumerate(xy)]

    def w(self, n):
        return max(1, round(n * self.k))

    def oval(self, x, y, rx, ry, fill=None, line=None, w=0):
        self.d.ellipse(self.p(x - rx, y - ry, x + rx, y + ry), fill=fill, outline=line, width=self.w(w) if w else 0)

    def box(self, x0, y0, x1, y1, r, fill=None, line=None, w=0):
        self.d.rounded_rectangle(self.p(x0, y0, x1, y1), self.w(r), fill=fill, outline=line, width=self.w(w) if w else 0)

    def line(self, pts, fill, w):
        q = self.p(*pts)
        self.d.line(q, fill=fill, width=self.w(w), joint="curve")
        r = self.w(w) / 2
        for x, y in ((q[0], q[1]), (q[-2], q[-1])):
            self.d.ellipse((x - r, y - r, x + r, y + r), fill=fill)

    def curve(self, x0, y0, cx, cy, x1, y1, fill, w):
        pts = []
        for i in range(13):
            t = i / 12
            pts += [(1 - t) ** 2 * x0 + 2 * t * (1 - t) * cx + t * t * x1, (1 - t) ** 2 * y0 + 2 * t * (1 - t) * cy + t * t * y1]
        self.line(pts, fill, w)

    def poly(self, pts, fill):
        self.d.polygon(self.p(*pts), fill=fill)


def antics(t):
    """What the monster does when he's bored: ducks out of sight and peeks, then sticks his tongue out.
    Gives how far down he is, and whether his tongue is out."""
    c = t % 26
    if 8 < c < 12.5:
        c -= 8
        return 105 * min(1, c / 0.35) if c < 1.2 else 105 - 57 * min(1, (c - 1.2) / 0.3) if c < 3.4 else max(0, 48 - (c - 3.4) * 160), False
    return 0, 19 < c < 21


def look(mood, t):
    """Where the eyes point. They wander a little when nothing is going on."""
    if mood == "think":
        return 4 * math.sin(t * 2.2), -5
    if mood == "listen" or mood == "live":
        return 0, 0
    if mood == "talk":
        return 1.5 * math.sin(t * 1.7), 0
    spot = random.Random(int(t / 2.6))
    return spot.choice((-4, 0, 0, 0, 4)), spot.choice((-2, 0, 0, 2))


class Motion:
    """Remembers where everything was, so nothing on his face ever snaps from one pose to another."""

    def __init__(self):
        self.now, self.dt, self.idle = {}, 0.0, 0.0      # idle is how long he's had nothing to do

    def to(self, name, goal, seconds=0.09):
        old = self.now.get(name, goal)
        self.now[name] = new = goal + (old - goal) * math.exp(-self.dt / seconds)
        return new


def lips(p, mood, level, t, x, y, w, color, dark, tongue, thick):
    """One mouth for everything. A smile is the same mouth closed, so talking is just the smile opening and closing.
    Gives a function that finds the upper lip, for hanging teeth on."""
    breath = 0.5 + 0.5 * math.sin(t * 1.6)
    loud = min(1.0, level * 2.0)
    vowel = 0.5 + 0.5 * math.sin(t * 7.3 + 2 * math.sin(t * 3.1))       # some sounds are wide, some are round
    wide, bend, gape = {
        "talk": (1.0 - 0.34 * vowel * loud, 0.85 - 0.55 * loud, loud),
        "listen": (0.3, 0.1, 0.42 + 0.4 * level),
        "think": (0.55, -0.45, 0.0),
        "sleep": (0.32, 0.1, 0.25 + 0.25 * breath)}.get(mood, (1.0, 0.9, 0.0))
    m = p.m
    wide, bend = m.to("wide", wide, 0.07), m.to("bend", bend, 0.09)
    gape = m.to("gape", gape, 0.035 if gape > m.now.get("gape", 0) else 0.075)       # opens quickly, closes softly
    half, drop = w * wide, w * 1.75 * gape
    y -= 0.18 * drop

    def curve(depth, n=16):
        return [v for i in range(n + 1) for v in (x - half + 2 * half * i / n, y + 2 * (i / n) * (1 - i / n) * depth)]

    def round_curve(depth, n=16):           # fuller at the corners than a plain curve, like a real open mouth
        out = []
        for i in range(n + 1):
            a = math.pi * i / n
            out += [x - half * math.cos(a), y + math.sin(a) * depth]
        return out

    upper = curve(w * bend)
    if drop > 1.2:
        lower = round_curve(w * bend * 0.5 + drop)
        back = [v for k in range(len(lower) - 2, -1, -2) for v in lower[k:k + 2]]
        p.poly(upper + back, dark)
        show = min(1.0, max(0.0, (gape - 0.25) * 2.2))
        if show:
            deep = w * bend * 0.5 + drop
            p.oval(x, y + deep - drop * 0.17, half * 0.52, drop * 0.17 * show, fill=tongue)
        p.line(lower, color, thick * (1 - 0.35 * min(1, gape * 2)))
    p.line(upper, color, thick * (1 - 0.35 * min(1, gape * 2)))
    return lambda k: (x - half + 2 * half * k, y + 2 * k * (1 - k) * w * bend)


def tv_set(p, mood, level, t, blink):
    """A small TV set with antenna ears that perk up when he's listening."""
    up = p.m.to("up", {"listen": 1, "live": 1, "talk": 0.6, "think": 0.35}.get(mood, 0.15), 0.12)
    wig = math.sin(t * 5) * (2 if mood in ("listen", "live", "talk") else 0.6)
    for s in (-1, 1):
        bend = 0 if mood != "think" or s < 0 else 12
        tx, ty = 80 + s * (22 + 18 * (1 - up)) + wig * s, 4 + 18 * (1 - up) + bend
        p.curve(80 + s * 8, 34, 80 + s * 14, 14, tx, ty, (230, 232, 240), 2.4)
        p.oval(tx, ty, 4, 4, fill=(255, 92, 120))
    p.box(50, 112, 60, 124, 3, fill=(120, 52, 30))
    p.box(100, 112, 110, 124, 3, fill=(120, 52, 30))
    p.box(26, 30, 134, 116, 17, fill=(214, 98, 44))
    p.box(33, 37, 127, 109, 14, fill=(255, 226, 168))
    lx, ly = look(mood, t)
    lx, ly = p.m.to("lx", lx, 0.06), p.m.to("ly", ly, 0.06)
    for x in (61, 99):
        if blink:
            p.curve(x - 10, 64, x, 70, x + 10, 64, INK, 3)
            continue
        big = p.m.to(f"eye{x}", 14 if mood in ("listen", "live") else 12.5)
        p.oval(x, 63, big, big + 2, fill=(255, 255, 255))
        p.oval(x + lx, 64 + ly, 7, 8, fill=(46, 92, 190))
        p.oval(x + lx, 64 + ly, 4, 5, fill=INK)
        p.oval(x + lx - 2.4, 61 + ly, 1.9, 1.9, fill=(255, 255, 255))
    lift = p.m.to("lift", {"listen": 4, "live": 3, "talk": 2 + 3 * level}.get(mood, 0))
    p.line((51, 45 - lift, 70, 43 - lift), (120, 52, 30), 4)
    p.line((90, 43 - lift - (4 if mood == "think" else 0), 109, 45 - lift - (4 if mood == "think" else 0)), (120, 52, 30), 4)
    lip = lips(p, mood, level, t, 80, 87, 17, INK, (120, 24, 40), (255, 120, 130), 3)
    if mood in ("idle", "live", "talk", "note"):
        (tx, ty), (ux, uy) = lip(0.36), lip(0.5)
        p.box(tx, ty, ux, uy + 5, 1, fill=(255, 255, 255), line=INK, w=1)


def baby(p, mood, level, t, blink):
    """The word itself: a pupsik is a little baby doll. One curl, big cheeks, and a pacifier for thinking."""
    skin, shade, cheek = (255, 206, 172), (240, 170, 134), (255, 134, 130)
    p.box(56, 104, 104, 134, 10, fill=(255, 236, 246))
    for s in (-1, 1):
        p.oval(80 + s * 47, 70, 9, 11, fill=shade)
        p.oval(80 + s * 46, 70, 5, 7, fill=skin)
    p.oval(80, 66, 46, 45, fill=skin)
    sway = math.sin(t * 2.4) * (3 if mood in ("listen", "live", "talk") else 1)
    p.curve(80, 24, 66 + sway, 6, 82 + sway, 6, (150, 84, 40), 4.5)
    p.curve(82 + sway, 6, 96 + sway, 8, 87 + sway, 17, (150, 84, 40), 4.5)
    lx, ly = look(mood, t)
    lx, ly = p.m.to("lx", lx, 0.06), p.m.to("ly", ly, 0.06)
    for s in (-1, 1):
        x = 80 + s * 19
        p.oval(80 + s * 31, 82, 9.5, 7, fill=cheek)
        if blink:
            p.curve(x - 9, 64, x, 71, x + 9, 64, INK, 3)
        else:
            r = p.m.to(f"eye{s}", 11 if mood in ("listen", "live") else 9.5)
            p.oval(x + lx * 0.4, 64 + ly * 0.4, r, r + 2, fill=INK)
            p.oval(x + lx * 0.7 - 3, 59.5 + ly * 0.6, 3.4, 3.8, fill=(255, 255, 255))
            p.oval(x + lx * 0.7 + 4, 69 + ly * 0.6, 1.8, 1.8, fill=(150, 200, 255))
        for i in (0, 1):
            p.line((x + s * (8 + i * 2), 57 + i * 4, x + s * (13 + i * 2), 53 + i * 5), INK, 1.8)
        lift = p.m.to(f"lift{s}", 4 if mood in ("listen", "live") else 3 * level if mood == "talk" else 0)
        p.curve(x - 7, 44 - lift, x, 40 - lift, x + 7, 44 - lift, (150, 84, 40), 2.6)
    p.oval(80, 77, 3.5, 2.5, fill=shade)
    if mood == "think":
        suck = 1.5 * math.sin(t * 6)
        p.oval(80, 93, 15 + suck, 9, fill=(70, 190, 220))
        p.oval(80, 93, 6, 6, fill=(255, 224, 90))
        p.oval(80, 103 + suck, 6, 6, line=(255, 224, 90), w=2.4)
    else:
        lips(p, mood, level, t, 80, 89, 12, (150, 30, 50), (150, 30, 50), (255, 130, 140), 3)


def ushanka(p, mood, level, t):
    """A big fur hat. The ear flaps are his ears: they fly out when he listens, and bounce when he talks."""
    fur, tip, inside, cloth = (150, 112, 82), (190, 152, 116), (226, 196, 160), (92, 62, 58)
    out = {"listen": 62 + 14 * level, "live": 38, "talk": 10 + 34 * level, "sleep": 2}.get(mood, 8 + 3 * math.sin(t * 1.8))
    out = p.m.to("flaps", out, 0.1)
    for s in (-1, 1):
        a = math.radians(out + (4 * math.sin(t * 5 + s) if mood in ("listen", "live") else 0))
        x, y = 80 + s * 47, 40
        ex, ey = x + s * 34 * math.sin(a), y + 34 * math.cos(a)
        p.line((x, y, ex, ey), fur, 21)
        p.line((x + (ex - x) * 0.3, y + (ey - y) * 0.3, ex, ey), inside, 11)
        p.line((ex + s * 7 * math.sin(a), ey + 7 * math.cos(a), ex + s * 12 * math.sin(a), ey + 13), cloth, 2)
    p.box(42, 9, 118, 46, 16, fill=cloth)
    p.curve(80, 10, 77, 20, 80, 30, (120, 84, 78), 2)
    for s, h in ((-1, 0), (1, 3)):          # his horns poke right through it
        p.poly((80 + s * 17, 14, 80 + s * 30, 17, 80 + s * (32 if mood in ("listen", "live") else 36), h - 7), (255, 214, 120))
        p.curve(80 + s * 15, 15, 80 + s * 24, 20, 80 + s * 32, 17, (64, 40, 40), 2)
    p.box(37, 24, 123, 47, 11, fill=fur)
    for i in range(11):
        w = 0.8 * math.sin(i * 2.7 + t * 2)
        p.oval(41 + i * 7.8, 46 + w, 5, 4.5, fill=fur)
        p.oval(41 + i * 7.8, 25 + w, 5, 4, fill=fur)
    for i in range(9):
        x = 45 + i * 8.6
        p.line((x, 32 + i % 2 * 5, x - 2.5, 37 + i % 2 * 5), tip, 2.2)


def monster(p, mood, level, t, blink, hat=False):
    """A shaggy thing that lives behind the couch. Mismatched eyes and one good tooth."""
    fur, dark, nose = (124, 84, 214), (88, 52, 170), (255, 166, 60)
    puff = p.m.to("puff", 2 + (3 * level if mood == "talk" else 1.2 * math.sin(t * 2)))
    pts = []
    for i in range(44):
        a = i / 44 * 2 * math.pi
        r = 1 + (0.13 if i % 2 else 0) + 0.02 * math.sin(i * 5.1 + t * 3)
        pts += [80 + (50 + puff) * r * math.cos(a), 74 + (45 + puff) * r * math.sin(a)]
    p.poly(pts, dark)
    p.poly([v if i % 2 == 0 else v + 3 for i, v in enumerate(80 + (x - 80) * 0.93 if j % 2 == 0 else 74 + (x - 74) * 0.92 for j, x in enumerate(pts))], fur)
    for s, h in () if hat else ((-1, 0), (1, 5)):
        p.poly((80 + s * 26, 38, 80 + s * 38, 44, 80 + s * (40 if mood in ("listen", "live") else 45), 14 + h), (255, 214, 120))
    lx, ly = look(mood, t)
    lx, ly = p.m.to("lx", lx, 0.06), p.m.to("ly", ly, 0.06)
    for x, y, r in ((61, 62, 17), (99, 58, 12)):
        if blink:
            p.oval(x, y, r, r, fill=dark)
            p.line((x - r * 0.8, y + 2, x + r * 0.8, y + 2), INK, 3)
            continue
        g = p.m.to(f"eye{x}", 1.12 if mood in ("listen", "live") else 1)
        p.oval(x, y, r * g, r * g, fill=(255, 252, 226))
        p.oval(x + lx * 1.1, y + ly, r * 0.46, r * 0.5, fill=INK)
        p.oval(x + lx * 1.1 - r * 0.16, y + ly - r * 0.18, r * 0.15, r * 0.15, fill=(255, 255, 255))
    p.oval(81, 76, 8, 6, fill=nose)
    p.oval(78.5, 74, 2.4, 1.6, fill=(255, 220, 160))
    lip = lips(p, mood, level, t, 80, 88, 23, INK, (60, 16, 50), (255, 110, 140), 3.4)
    if mood == "sleep":
        breath = 0.5 + 0.5 * math.sin(t * 1.6)
        p.oval(92, 84, 2 + 7 * breath, 2 + 7 * breath, fill=(170, 220, 255), line=(225, 245, 255), w=1)
    if mood == "idle" and antics(p.m.idle)[1]:
        wag = 3 * math.sin(t * 14)
        p.box(79 + wag * 0.4, 98, 93 + wag, 113, 6, fill=(255, 110, 140))
        p.line((86 + wag * 0.7, 100, 86 + wag, 107), (214, 70, 108), 1.6)
    tooth = p.m.to("tooth", 0 if mood in ("listen", "sleep", "think") else 1, 0.06)
    if tooth > 0.1:
        (ax, ay), (bx, by) = lip(0.16), lip(0.36)
        p.poly((ax, ay, bx, by, (ax + bx) / 2 - 1.5, (ay + by) / 2 + 9 * tooth), (255, 255, 255))
    if hat:
        ushanka(p, mood, level, t)


BACK = {"tv": ((22, 92, 104), (28, 110, 122)), "baby": ((52, 62, 150), (64, 76, 170)), "monster": ((196, 214, 66), (182, 200, 52))}
DRAW = {"tv": tv_set, "baby": baby, "monster": monster}


def backdrop(d, style, t):
    """Slow diagonal stripes, stars, or dots, so the set is never quite still."""
    a, b = BACK[style]
    d.rectangle((0, 0, 320, 256), fill=a)
    s = (t * 6) % 64
    if style == "tv":
        for x in range(-320, 384, 64):
            d.polygon((x + s, 256, x + 32 + s, 256, x + 288 + s, 0, x + 256 + s, 0), fill=b)
    elif style == "baby":
        for i in range(14):
            x, y = (i * 83 + 20) % 320, (i * 57 + 14) % 256
            r = 3 + 2 * math.sin(t * 2 + i)
            d.polygon((x, y - r * 2, x + r * .6, y - r * .6, x + r * 2, y, x + r * .6, y + r * .6, x, y + r * 2, x - r * .6, y + r * .6,
                       x - r * 2, y, x - r * .6, y - r * .6), fill=(255, 226, 130) if i % 3 == 0 else (130, 146, 230))
    else:
        for y in range(-1, 6):
            for x in range(-1, 7):
                cx, cy = x * 56 + (28 if y % 2 else 0), y * 52 + s * 52 / 64
                d.ellipse((cx - 11, cy - 11, cx + 11, cy + 11), fill=b)


def paint_character(d, style, mood, level, t, blink, small=0.0, jump=0.0, hat=False, motion=None):
    """small goes from 0 to 1 as he makes room for his words."""
    backdrop(d, style, t)
    m = motion or Motion()
    bob = -2.5 * abs(math.sin(t * 7)) * min(1, level * 2) if mood == "talk" else 0.8 * math.sin(t * 1.8)
    bob = m.to("bob", bob, 0.05) - 14 * jump
    if style == "monster" and mood == "idle":
        bob += antics(m.idle)[0]
    more = {"hat": True} if style == "monster" and hat else {}
    (a, da), (b, db) = ((0.9, 6), (0.76, -11)) if more else ((1.0, 0), (0.8, -13))      # room for the hat
    pen = Pen(d, a + (b - a) * small, da + (db - da) * small, bob)
    pen.m = m
    DRAW[style](pen, mood, level, t, blink, **more)


class Face:
    """Draws one frame for a mood. level is loudness, 0 to 1."""

    def __init__(self, style="classic"):
        self.style, self.hat, self.nap, self.captions = None, False, NAP, True
        self.motion, self.drawn, self.words = Motion(), time.time(), []
        self.small, self.big = font(12), font(16)
        self.next_blink, self.born = time.time() + 2, time.time()
        scan = np.ones((H, W, 1), np.float32)
        scan[::3] = 0.72
        yy, xx = np.mgrid[0:H, 0:W]
        d = ((xx - W / 2) / (W / 2)) ** 4 + ((yy - H / 2) / (H / 2)) ** 4
        self.tube = scan * np.clip(1.15 - 0.55 * d, 0, 1)[..., None]
        self.tube_soft = (0.35 + 0.65 * scan) * np.clip(1.12 - 0.5 * d, 0, 1)[..., None]   # keeps the colors bright
        self.busy_at, self.woke_at = time.time(), 0.0
        self.wear(style)

    def wear(self, style, hat=False):
        """Changes the face. A new one switches on like an old TV."""
        style, self.hat = style if style in STYLES else "classic", hat
        if style != self.style:
            self.style, self.born = style, time.time()
            self.motion = Motion()
            self.busy_at = self.born

    def eyes(self, d, y, h, dx=0, color=GLOW):
        for x in (52, 108):
            d.rounded_rectangle((x - 11 + dx, y - h, x + 11 + dx, y + h), min(8, max(1, h)), fill=color)

    def draw(self, mood, level=0.0, text="", now=None, live=False):
        t = now or time.time()
        img = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(img)
        if mood == "off":
            return img
        if mood == "error" or mood == "note":
            d.text((W / 2, 16), "NO SIGNAL" if mood == "error" else "HELLO", font=self.big, fill=AMBER, anchor="mm")
            for i, line in enumerate(wrap(text, 20)[:6]):
                d.text((W / 2, 38 + i * 15), line, font=self.small, fill=GLOW, anchor="mm")
        elif self.style != "classic":
            return self.character(mood, level, text, t, live)
        else:
            blink = 0 <= t - self.next_blink < 0.13
            if t - self.next_blink >= 0.13:
                self.next_blink = t + random.uniform(2, 5)
            caption = wrap(text, 20)[-2:] if mood == "talk" and text else []
            y = 44 if caption else 54
            if mood == "listen":
                self.eyes(d, y, 20)
                for i in range(9):
                    h = 2 + 15 * level * abs(math.sin(t * 9 + i * 1.3))
                    d.rectangle((49 + i * 7, 98 - h, 53 + i * 7, 98 + h), fill=GLOW)
                d.ellipse((140, 10, 149, 19), fill=RED)
                d.text((136, 15), "REC", font=self.small, fill=RED, anchor="rm")
            elif mood == "think":
                self.eyes(d, y - 5, 13, dx=round(9 * math.sin(t * 3)))
                for i in range(3):
                    on = int(t * 4) % 3 == i
                    d.ellipse((64 + i * 13, 92, 71 + i * 13, 99), fill=GLOW if on else DIM)
            else:
                self.eyes(d, y, 2 if blink else 16)
                if mood == "talk":
                    h = 2 + 13 * level
                    d.rounded_rectangle((62, y + 38 - h, 98, y + 38 + h), 6, fill=GLOW)
                else:
                    d.arc((60, y + 14, 100, y + 42), 25, 155, fill=GLOW, width=4)
            if mood == "live" or live:
                d.ellipse((140, 10, 149, 19), fill=RED)
                d.text((136, 15), "LIVE", font=self.small, fill=RED, anchor="rm")
            for i, line in enumerate(caption):
                d.text((W / 2, 107 + i * 14), line, font=self.small, fill=GLOW, anchor="mm")
        return self.glass(img, t, self.tube)

    def character(self, mood, level, text, t, live):
        blink = 0 <= t - self.next_blink < 0.13
        if t - self.next_blink >= 0.13:
            self.next_blink = t + random.uniform(2, 5)
        # nobody around for a while: he nods off, and jumps when someone wakes him
        if mood != "idle":
            if t - self.busy_at > self.nap:
                self.woke_at = t
            self.busy_at = t
        elif t - self.busy_at > self.nap:
            mood, blink = "sleep", True
        since = t - self.woke_at
        jump = abs(math.sin(since * 9)) * (1 - since / 0.7) if 0 <= since < 0.7 else 0.0
        caption = wrap(text, 20)[-2:] if mood == "talk" and text and self.captions else []
        self.motion.idle = t - self.busy_at
        self.motion.dt, self.drawn = max(0.0, min(0.5, t - self.drawn)), t
        small = self.motion.to("small", 1.0 if caption else 0.0, 0.1)
        self.words = caption or self.words      # the bar slides away with its words still on it
        big = Image.new("RGB", (W * 2, H * 2))
        paint_character(ImageDraw.Draw(big), self.style, mood, level, t, blink, small, jump, self.hat, self.motion)
        img = big.reduce(2)
        if mood == "sleep":
            img = img.point(lambda v: v // 2)
        d = ImageDraw.Draw(img)
        if mood == "sleep":
            for i in range(3):
                up = (t * 0.25 + i / 3) % 1
                d.text((116 + 28 * up + 3 * math.sin(up * 9), 46 - 38 * up), "Z", font=self.big if up > 0.5 else self.small, fill=(235, 240, 255), anchor="mm")
        if small > 0.04 and self.words:
            caption = self.words
            top = H - (17 * len(caption) + 2) * small
            d.rectangle((0, top, W, H), fill=(20, 14, 26))
            for i, line in enumerate(caption):
                d.text((W / 2, top + 9 + i * 16), line, font=self.small, fill=(255, 244, 214), anchor="mm")
        word = "REC" if mood == "listen" else "LIVE" if mood == "live" or live else ""
        if word:
            w = 47 if word == "LIVE" else 40
            d.rounded_rectangle((W - 5 - w, 5, W - 5, 21), 5, fill=(20, 14, 26))
            d.ellipse((W - 17, 9, W - 9, 17), fill=RED)
            d.text((W - 20, 13), word, font=self.small, fill=(255, 255, 255), anchor="rm")
        return self.glass(img, t, self.tube_soft)

    def glass(self, img, t, tube):
        """Scan lines, dark corners, and the old-TV switch-on."""
        a = np.asarray(img, np.float32) * tube
        warm = t - self.born
        if warm < 0.5:  # the old-TV switch-on: a bright line that opens up
            half = max(1, int(H / 2 * (warm / 0.5) ** 2))
            b = np.zeros_like(a)
            b[H // 2 - half:H // 2 + half] = a[H // 2 - half:H // 2 + half] + 90 * (1 - warm / 0.5)
            a = b
        return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def fit(img, rotation=0, mirror=False):
    """Trims a camera picture to the shape of the screen."""
    if rotation:
        img = img.rotate(-rotation, expand=True)
    if mirror:
        img = img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    w, h = img.size
    k = min(w / W, h / H)
    x, y = (w - W * k) / 2, (h - H * k) / 2
    return img.resize((W, H), Image.Resampling.BILINEAR, box=(x, y, x + W * k, y + H * k))


SMALL = font(12)


def viewfinder(view, mood, level, text, t, live=False):
    """What his camera sees, dressed up like an old camcorder."""
    img = view.copy()
    d = ImageDraw.Draw(img)
    caption = wrap(text, 20)[-2:] if mood == "talk" and text else []
    low = H - 17 * len(caption) - (8 if caption else 6)
    for x, sx in ((6, 1), (W - 7, -1)):                 # corner marks, with a dark edge so they show on anything
        for y, sy in ((6, 1), (low, -1)):
            for color, w in (((20, 14, 26), 4), ((255, 252, 226), 2)):
                d.line((x, y + 14 * sy, x, y, x + 14 * sx, y), fill=color, width=w, joint="curve")
    word = "REC" if mood == "listen" else "LIVE" if live or mood == "live" else ""
    if word:                                            # only while pictures and sound are going to Google
        n = 40 if word == "REC" else 47
        d.rounded_rectangle((W / 2 - n / 2, 4, W / 2 + n / 2, 20), 5, fill=(20, 14, 26))
        d.ellipse((W / 2 - n / 2 + 5, 8, W / 2 - n / 2 + 13, 16), fill=RED)
        d.text((W / 2 + 6, 12), word, font=SMALL, fill=(255, 255, 255), anchor="mm")
    if mood == "think":
        for i in range(3):
            r = 3 + 1.5 * max(0, math.sin(t * 6 - i))
            d.ellipse((W / 2 - 14 + i * 14 - r, 34 - r, W / 2 - 14 + i * 14 + r, 34 + r), fill=(255, 252, 226), outline=(20, 14, 26))
    if caption:
        d.rectangle((0, H - 17 * len(caption) - 2, W, H), fill=(20, 14, 26))
        for i, line in enumerate(caption):
            d.text((W / 2, H - 17 * len(caption) + 7 + i * 16), line, font=SMALL, fill=(255, 244, 214), anchor="mm")
    return img


def card(kind, words):
    """Something other than his face: the code for a new phone, or color bars for testing."""
    img = Image.new("RGB", (W, H), (38, 24, 44))
    d = ImageDraw.Draw(img)
    if kind == "bars":
        for i, c in enumerate(((235, 235, 235), (235, 235, 16), (16, 235, 235), (16, 235, 16), (235, 16, 235), (235, 16, 16), (16, 16, 235))):
            d.rectangle((i * W // 7, 0, (i + 1) * W // 7 - 1, H - 25), fill=c)
        d.text((W // 2, H - 12), "White on the left", font=font(12), fill=(255, 252, 226), anchor="mm")
        return img
    d.text((W // 2, 24), "New phone? Type", font=font(13), fill=(196, 214, 66), anchor="mm")
    d.text((W // 2, 64), words[:3] + " " + words[3:], font=font(32), fill=(255, 252, 226), anchor="mm")
    d.text((W // 2, 104), "Not you? Ignore it", font=font(12), fill=(170, 150, 190), anchor="mm")
    return img
