"""Which version he is, what each one changed, and when he got it. changes.txt has the words, newest first."""
import datetime, json, os, re, time
from pathlib import Path

FILE = Path(__file__).resolve().parent / "changes.txt"
KEPT = Path.home() / ".config/pocket-tv/installs.json"
FRESH = "https://api.github.com/repos/L8rMr/pocket-tv/contents/changes.txt?ref=main"


def parse(text):
    out = []
    for line in text.splitlines():
        m = re.fullmatch(r"(\d+(?:\.\d+)+) \| (\d{4}-\d\d-\d\d) \| (.{1,80})", line.strip())
        if m:
            out.append({"v": m[1], "date": m[2], "title": m[3], "notes": []})
        elif line.startswith("- ") and out and len(out[-1]["notes"]) < 12:
            out[-1]["notes"].append(line[2:].strip()[:160])
    return out[:60]


def rank(v):
    return tuple(int(x) for x in str(v).split("."))


def mine():
    try:
        return parse(FILE.read_text())
    except OSError:
        return []


def installs():
    try:
        got = json.loads(KEPT.read_text())
        return got if isinstance(got, list) else []
    except (OSError, ValueError):
        return []


def started():
    """Called each time he starts. Writes down a version he hasn't had before."""
    have, old = mine(), installs()
    if not have or (old and old[-1]["v"] == have[0]["v"]):
        return
    old = (old + [{"v": have[0]["v"], "at": int(time.time())}])[-40:]
    try:
        KEPT.parent.mkdir(parents=True, exist_ok=True)
        new = KEPT.with_suffix(".new")
        new.write_text(json.dumps(old))
        os.replace(new, KEPT)
    except OSError:
        pass


def latest(fetch):
    """What GitHub has. fetch gets a page from the internet."""
    text = fetch(FRESH, None, {"Accept": "application/vnd.github.raw+json"})
    return parse(text.decode() if isinstance(text, bytes) else text)


def newer(theirs, have):
    return [x for x in theirs if not have or rank(x["v"]) > rank(have[0]["v"])]


def just_got():
    """Everything that came with the last update, even if it skipped a few versions."""
    have, had = mine(), installs()
    before = had[-2]["v"] if len(had) > 1 else None
    if not before:
        return have[:1]
    return [x for x in have if rank(x["v"]) > rank(before)][:6] or have[:1]


def say(x):
    return f"Version {x['v']}, {x['title']}: " + "; ".join(x["notes"]) + "."


def about(fetch=None):
    """For him to answer from, in words."""
    have, had = mine(), installs()
    if not have:
        return "You don't know which version you are."
    when = datetime.datetime.fromtimestamp(had[-1]["at"]).strftime(" It was installed on %A, %B %-d, at %-I:%M %p.") if had else ""
    out = f"You're running version {have[0]['v']}.{when} The newest things you got: " + " ".join(map(say, just_got()))
    rest = [x for x in have if x not in just_got()][:4]
    if rest:
        out += " Before that: " + " ".join(map(say, rest))
    if fetch:
        try:
            new = newer(latest(fetch), have)
            out += (" A newer version is ready, and they can ask you to update: " + " ".join(map(say, new[:3]))) if new else " There's nothing newer, so you're up to date."
        except Exception:
            out += " You couldn't check for anything newer, because GitHub didn't answer."
    return out
