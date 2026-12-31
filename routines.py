"""Things he does by himself at certain times: a morning briefing, and anything else you've asked for."""
import asyncio, datetime, json, os, re, subprocess, time
from pathlib import Path

HOME = Path.home() / ".config/pocket-tv"
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
GROUPS = {"every day": range(7), "weekdays": range(5), "weekends": (5, 6)}


def read_json(path, empty):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return empty


def which_days(text):
    """From words like 'weekdays', or 'Monday and Friday', to numbers. Monday is 0."""
    text = str(text or "every day").lower()
    for name, days in GROUPS.items():
        if name in text:
            return list(days)
    return [i for i, d in enumerate(DAYS) if d.lower()[:3] in text] or list(range(7))


def say_days(days):
    return next((name for name, d in GROUPS.items() if list(d) == sorted(days)), None) or ", ".join(DAYS[i] for i in sorted(days))


class Routines:
    def __init__(self, tv, folder=HOME):
        self.tv, self.path = tv, folder / "routines.json"
        d = read_json(self.path, {})
        self.briefing = {"on": False, "at": "07:30", "days": list(range(7)), "last": "", **d.get("briefing", {})}
        self.list, self.watching = d.get("list", []), d.get("watching", [])

    def keep(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        new = self.path.with_suffix(".new")
        with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            json.dump(self.state(), f, ensure_ascii=False)
        os.replace(new, self.path)

    def state(self):
        return {"briefing": self.briefing, "list": self.list, "watching": self.watching}

    def set_briefing(self, on=None, at=None, days=None):
        if at is not None:
            if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(at)):
                raise ValueError("That time didn't make sense.")
            self.briefing["at"] = str(at)
        if days is not None:
            self.briefing["days"] = sorted({int(x) for x in days if 0 <= int(x) <= 6}) or list(range(7))
        if on is not None:
            self.briefing["on"] = bool(on)
        if at is not None or on:
            self.briefing["last"] = self.today() if self.past(self.briefing["at"]) else ""      # not for a time that already went by today
        self.keep()

    @staticmethod
    def today():
        return str(datetime.date.today())

    @staticmethod
    def past(at):
        return datetime.datetime.now().strftime("%H:%M") >= at

    def add(self, what, at, days):
        what = " ".join(str(what or "").split())[:300]
        if not what or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(at)):
            raise ValueError("It needs something to do, and a time.")
        if len(self.list) >= 20:
            raise ValueError("That's 20 routines already. Remove one first.")
        r = {"id": os.urandom(4).hex(), "what": what, "at": str(at), "days": sorted({int(x) for x in days if 0 <= int(x) <= 6}) or list(range(7)), "last": self.today() if self.past(str(at)) else ""}
        self.list = sorted(self.list + [r], key=lambda x: x["at"])
        self.keep()
        return r

    def remove(self, id_=None, words=None):
        w = str(words or "").lower().strip()
        keep = [r for r in self.list if not (r["id"] == id_ or (w and (w == "all" or w in r["what"].lower())))]
        gone, self.list = len(self.list) - len(keep), keep
        self.keep()
        return gone

    def watch_for(self, topic, on=True):
        topic = " ".join(str(topic or "").split())[:120]
        if not topic:
            raise ValueError("Watch for what?")
        rest = [t for t in self.watching if t.lower() != topic.lower() and (on or topic.lower() not in t.lower())]
        gone = len(self.watching) - len(rest)
        if on and len(rest) >= 6:
            raise ValueError("That's 6 already. Remove one first.")
        self.watching = rest + ([topic] if on else [])
        self.keep()
        return gone

    async def run(self):
        while True:
            await asyncio.sleep(5)
            try:
                await self.tick(datetime.datetime.now())
            except Exception as e:
                print("   A routine didn't work:", repr(e)[:200], flush=True)

    def due(self, r, now):
        at = now.replace(hour=int(r["at"][:2]), minute=int(r["at"][3:]), second=0, microsecond=0)
        return r.get("last") != str(now.date()) and now.weekday() in r["days"] and 0 <= (now - at).total_seconds() < 900      # 15 minutes late is fine, in case he was off

    async def tick(self, now):
        if self.briefing["on"] and self.due(self.briefing, now):
            self.briefing["last"] = str(now.date())
            self.keep()
            await self.brief()
        for r in self.list:
            if self.due(r, now):
                r["last"] = str(now.date())
                self.keep()
                print("   Routine:", r["what"][:80], flush=True)
                await self.tv.say_note(f"It's time for something your owner set up to happen now: {json.dumps(r['what'])}. Do it, using your tools if it needs them.")

    async def facts(self):
        """What goes in the briefing. Anything that doesn't answer is left out."""
        link, out, c = self.tv.link, [f"It's {datetime.datetime.now().strftime('%A, %B %-d, %-I:%M %p')}."], self.tv.link.config()
        for name, need in (("get_weather", "weather"), ("get_calendar", "calendars")):
            if c.get(need):
                try:
                    out.append({"weather": "Weather: ", "calendars": "Calendar today: "}[need] + await asyncio.wait_for(link.run(name, {"days": 1}), 40))
                except Exception:
                    pass
        end = datetime.datetime.now().replace(hour=23, minute=59).timestamp()
        today = [link.say_alarm(a) for a in link.alarms if a["at"] < end]
        if today:
            out.append("Reminders today: " + "; ".join(today))
        try:
            low = int(subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, timeout=5).stdout.split("=")[1], 16) & 0x10001
            if low:
                out.append("Your power supply has been too weak since you turned on.")
        except (OSError, IndexError, ValueError, subprocess.TimeoutExpired):
            pass
        s = os.statvfs("/")
        if s.f_bavail * s.f_frsize < 2e9:
            out.append("Your memory card has less than 2 GB free.")
        if self.watching:
            try:
                job = await self.tv.helper.quiet("For a spoken morning briefing, find what's new since yesterday about each of these: " + "; ".join(self.watching) +
                                                 ". Give one short sentence for each, with the actual news, score, or price. If nothing's new, say so in a few words.", research=True)
                out.append("What they asked you to watch: " + job["answer"])
            except Exception as e:
                out.append(f"You couldn't check what they asked you to watch: {e}")
        return out

    async def brief(self):
        print("   Briefing.", flush=True)
        facts = await self.facts()
        await self.tv.say_note("It's time for the briefing. In your own style, tell them this in about 4 to 7 short sentences. Start with a greeting, and skip anything that isn't useful: " + json.dumps(facts, ensure_ascii=False))
