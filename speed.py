"""Keeps the real times: how long he takes to turn on, and to answer. The app shows them, so you can tell what helped."""
import json, os, statistics, time
from pathlib import Path

FILE = Path.home() / ".config/pocket-tv/speed.json"


def since_power():
    """Seconds since the Pi got power, not counting the few it takes before Linux begins."""
    try:
        return float(Path("/proc/uptime").read_text().split()[0])
    except (OSError, ValueError, IndexError):
        return 1e9


def boot():
    try:
        return Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    except OSError:
        return ""


def read():
    try:
        got = json.loads(FILE.read_text())
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def write(data):
    try:
        FILE.parent.mkdir(parents=True, exist_ok=True)
        new = FILE.with_suffix(".new")
        new.write_text(json.dumps(data))
        os.replace(new, FILE)
    except OSError:
        pass


def started(face, ready):
    """Only counts a real start, not a restart of his software."""
    data, me = read(), boot()
    if ready > 600 or data.get("boot") == me:
        return
    data["boot"] = me
    data["starts"] = (data.get("starts", []) + [{"face": round(face, 1), "ready": round(ready, 1), "at": int(time.time())}])[-10:]
    write(data)


def note(kind, seconds):
    if 0 < seconds < 30:
        data = read()
        data[kind] = (data.get(kind, []) + [round(seconds, 2)])[-20:]
        write(data)


def shown():
    data, out = read(), {}
    if data.get("starts"):
        out["start"] = data["starts"][-1]
    if data.get("before"):
        out["before"] = data["before"]
    for kind in ("answers", "lines", "behind"):
        if data.get(kind):
            out[kind] = round(statistics.median(data[kind]), 1)
    return out
