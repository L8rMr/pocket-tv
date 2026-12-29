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


class Face:
    """Draws one frame for a mood. level is loudness, 0 to 1."""

    def __init__(self):
        self.small, self.big = font(12), font(16)
        self.next_blink, self.born = time.time() + 2, time.time()
        scan = np.ones((H, W, 1), np.float32)
        scan[::3] = 0.72
        yy, xx = np.mgrid[0:H, 0:W]
        d = ((xx - W / 2) / (W / 2)) ** 4 + ((yy - H / 2) / (H / 2)) ** 4
        self.tube = scan * np.clip(1.15 - 0.55 * d, 0, 1)[..., None]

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
        a = np.asarray(img, np.float32) * self.tube
        warm = t - self.born
        if warm < 0.5:  # the old-TV switch-on: a bright line that opens up
            half = max(1, int(H / 2 * (warm / 0.5) ** 2))
            b = np.zeros_like(a)
            b[H // 2 - half:H // 2 + half] = a[H // 2 - half:H // 2 + half] + 90 * (1 - warm / 0.5)
            a = b
        return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
