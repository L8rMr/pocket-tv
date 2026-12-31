"""The web app for Poopsik. It runs on the Pi, and works on any phone or computer on your Wi-Fi: http://pockettv.local
A new phone has to type the code from his screen once, so only people who can see him can control him.
Nothing here needs anything beyond Python itself."""
import argparse, base64, configparser, datetime, hashlib, hmac, json, os, re, secrets, socket, subprocess, sys, threading, time, urllib.parse
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import changes, record, speed
HOME = Path.home() / ".config/pocket-tv"
REPO = "L8rMr/pocket-tv"
NET = Path("/usr/local/sbin/pocket-tv-net")
FILES = {"/": ("web.html", "text/html; charset=utf-8"), "/web.css": ("web.css", "text/css; charset=utf-8"),
         "/web.js": ("web.js", "text/javascript; charset=utf-8"), "/icon.png": ("web-icon.png", "image/png"),
         "/apple-touch-icon.png": ("web-icon.png", "image/png"), "/apple-touch-icon-precomposed.png": ("web-icon.png", "image/png"),
         **{f"/{n}": (n, "image/png") for n in ("web-monster-hat.png", "web-monster.png", "web-tv.png", "web-carpet.png", "web-baby.png", "web-classic.png")}}
VOICES = """Zephyr Puck Charon Kore Fenrir Leda Orus Aoede Callirrhoe Autonoe Enceladus Iapetus Umbriel Algieba Despina
Erinome Algenib Rasalgethi Laomedeia Achernar Alnilam Schedar Gacrux Pulcherrima Achird Zubenelgenubi Vindemiatrix
Sadachbia Sadaltager Sulafat""".split()
YESNO, CLOCK = ("yes", "no"), re.compile(r"$|([01]\d|2[0-3]):[0-5]\d")
# What the app may change, and what counts as a sensible value
RULES = {
    "name": re.compile(r"[^\W_][\w '\-]{0,23}"), "voice": tuple(VOICES), "depth": (0, 30), "accent": ("none", "russian", "british", "french", "italian"),
    "attitude": ("none", "clean", "spicy"), "face": ("tv", "baby", "monster", "carpet", "classic"), "hat": ("none", "ushanka"), "smoking": YESNO, "volume": (10, 100),
    "live_minutes": (1, 60), "wake": YESNO, "listen_seconds": (2, 30), "wake_level": ("low", "normal", "high"), "reply_speed": ("patient", "normal", "quick"), "interrupt": ("voice", "name", "no"), "daily_limit": (5, 1000),
    "camera_kind": ("night", "normal"), "camera_rotation": ("0", "90", "180", "270"), "flip_screen": YESNO, "viewfinder_minutes": (1, 30), "record_minutes": (1, 60), "mirror": YESNO, "nap_minutes": (1, 60), "captions": YESNO, "clean_from": CLOCK, "clean_to": CLOCK,
    "web_search": YESNO, "helper": YESNO, "helper_cents": (5, 500), "helper_model": ("claude-haiku-5-5", "claude-sonnet-5-6"), "brain_model": ("claude-haiku-5-5", "claude-sonnet-5-6"), "setup_wifi": YESNO, "history": YESNO, "auto_update": YESNO, "accent_lock": YESNO, "longest_pause": (0.0, 2.0),
    "models": re.compile(r"gemini-[a-z0-9.\-]+(, ?gemini-[a-z0-9.\-]+){0,5}")}
LOCK = threading.RLock()


def read_json(path, empty):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return empty


def write_private(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_name(path.name + ".new")
    with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write(text)
    os.replace(new, path)


def run(*words, timeout=20):
    p = subprocess.run(words, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    return p.returncode, (p.stdout + p.stderr).strip()


def root(*words):
    code, out = run("sudo", "-n", "/usr/bin/systemctl", *words, timeout=60)
    if code:
        raise Oops("The Pi didn't allow that. Type tv-update on the Pi once, then try again.")


class Oops(Exception):
    """Something to tell the person, in plain words."""


def ask(do, timeout=20, **more):
    """Sends one request to Poopsik himself."""
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(timeout)
    try:
        s.connect(str(HOME / "control.sock"))
        s.sendall(json.dumps({"do": do, **more}).encode() + b"\n")
        got = b""
        while not got.endswith(b"\n"):
            bit = s.recv(65536)
            if not bit:
                break
            got += bit
        out = json.loads(got)
    except (OSError, ValueError):
        raise Oops("He isn't running right now. Turn him on first.")
    finally:
        s.close()
    if not out.pop("ok"):
        raise Oops(out.get("error", "That didn't work."))
    return out


# ---- who's allowed in
def pairs():
    return read_json(HOME / "phones.json", [])


def hashed(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Door:
    """Hands out the code on his screen, and stops anyone from guessing it."""
    code, until, tries, asked = None, 0.0, 0, []

    @classmethod
    def new_code(cls, show=True):
        with LOCK:
            now = time.time()
            cls.asked = [t for t in cls.asked if now - t < 3600]
            if len(cls.asked) >= 12:
                raise Oops("Too many codes. Wait an hour, then try again.")
            cls.asked.append(now)
            cls.code, cls.until, cls.tries = f"{secrets.randbelow(10 ** 6):06d}", now + 300, 0
            write_private(HOME / "phone-code", f"{cls.code} {cls.until:.0f}")
        if show:
            ask("code", code=cls.code)

    @classmethod
    def check(cls, typed, phone):
        with LOCK:
            if not cls.code or time.time() > cls.until:
                raise Oops("That code is too old. Get a new one.")
            cls.tries += 1
            good = hmac.compare_digest(cls.code, re.sub(r"\D", "", str(typed))[:6].rjust(6, "x"))
            if not good:
                if cls.tries >= 5:
                    cls.code = None
                    raise Oops("Too many wrong tries. Get a new code.")
                raise Oops("That isn't the code on his screen.")
            cls.code = None
            (HOME / "phone-code").unlink(missing_ok=True)
            token, all_ = secrets.token_urlsafe(32), pairs()
            all_.append({"id": secrets.token_hex(4), "key": hashed(token), "phone": phone[:40], "since": int(time.time()), "seen": int(time.time())})
            write_private(HOME / "phones.json", json.dumps(all_[-30:]))
        try:
            ask("code")
        except Oops:
            pass
        return token


def phone_name(agent):
    for word, name in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Macintosh", "Mac"), ("Windows", "Windows PC"), ("Linux", "Linux")):
        if word in agent:
            return name
    return "Browser"


# ---- settings
def settings():
    c = configparser.ConfigParser(interpolation=None)
    c.read(HERE / "settings.ini")
    return dict(c["tv"])


def check(name, value):
    rule, v = RULES.get(name), str(value).strip()
    if rule is None:
        raise Oops(f"There's no setting called {name[:30]}.")
    if isinstance(rule, re.Pattern):
        good = rule.fullmatch(v)
    elif isinstance(rule[0], str):
        good = v in rule
    else:
        try:
            n = type(rule[0])(float(v))
            good, v = rule[0] <= n <= rule[1], str(n)
        except (ValueError, OverflowError):
            good = False
    if not good:
        raise Oops(f"That doesn't work for {name.replace('_', ' ')}.")
    return v


def change(changes):
    changes = {k: check(k, v) for k, v in changes.items()}
    try:
        ask("set", changes=changes)
    except Oops:
        if active("pocket-tv"):
            raise
        with LOCK:              # he's off, so write it down for when he's back
            path = HERE / "settings.ini"
            text = path.read_text()
            for k, v in changes.items():
                text, n = re.subn(rf"(?m)^{k}\s*=.*$", lambda _: f"{k} = {v}", text)
                if not n:
                    text = text.rstrip("\n") + f"\n{k} = {v}\n"
            new = path.with_suffix(".new")
            new.write_text(text)
            new.replace(path)


# ---- connectors. Secrets go in, but never come back out to the browser
def connectors():
    return read_json(HOME / "connectors.json", {})


def shown(c):
    home = c.get("home") or {}
    return {"weather": c.get("weather"),
            "calendars": [{"name": x["name"]} for x in c.get("calendars", [])],
            "home": {"url": home["url"], "devices": home.get("devices", [])} if home.get("token") else None,
            "hooks": [{"name": h["name"], "about": h.get("about", ""), "site": urllib.parse.urlsplit(h["url"]).hostname} for h in c.get("hooks", [])]}


def keep(c):
    write_private(HOME / "connectors.json", json.dumps(c, ensure_ascii=False))
    tell()
    return {"connectors": shown(c)}


def tell():
    try:
        ask("refresh")
    except Oops:
        pass


def words(value, most, what):
    v = " ".join(str(value or "").split())[:most]
    if not v:
        raise Oops(f"Type {what} first.")
    return v


def address(value):
    v = str(value or "").strip()
    u = urllib.parse.urlsplit(re.sub(r"^webcal://", "https://", v))
    if u.scheme not in ("http", "https") or not u.hostname:
        raise Oops("That address has to start with http:// or https://")
    return v


def outside(job, *a):
    """Runs something that depends on another service, and explains it if that fails."""
    try:
        return job(*a)
    except ImportError:
        raise Oops("The calendar reader isn't installed yet. Type tv-update on the Pi once.")
    except Exception as e:
        s = str(e)
        raise Oops("It said no. Check the token." if "401" in s or "403" in s else "Nothing's at that address." if "404" in s else "Couldn't reach it. Check the address and the internet.")


def connect(q):
    import outside as link
    c, what = connectors(), q.get("what")
    if what == "find_place":
        return {"places": outside(link.find_place, words(q.get("name"), 80, "a town"))}
    if what == "weather":
        p = q.get("place")
        c["weather"] = {"name": words(p["name"], 80, "a town"), "lat": float(p["lat"]), "lon": float(p["lon"]), "units": "c" if q.get("units") == "c" else "f"} if p else None
        return {**keep(c), "said": outside(link.weather, c["weather"], c["weather"]["units"]) if p else ""}
    if what == "calendar":
        name, url = words(q.get("name"), 30, "a name"), address(q.get("url"))
        found = outside(link.events, url, 7)
        c["calendars"] = [x for x in c.get("calendars", []) if x["name"] != name][:9] + [{"name": name, "url": url}]
        return {**keep(c), "said": "; ".join(found[:3]) or "It works. Nothing's on it this week."}
    if what == "home":
        old = c.get("home") or {}
        home = {"url": address(q.get("url") or old.get("url")), "token": str(q.get("token") or "").strip() or old.get("token", "")}
        if not home["token"]:
            raise Oops("Paste a token first.")
        if q.get("token") is None and home["url"] != old.get("url"):
            raise Oops("Paste the token again for a new address.")
        found = outside(link.home_devices, home)
        home["devices"] = [d for d in old.get("devices", []) if d in found] if home["url"] == old.get("url") else []
        c["home"] = home
        return {**keep(c), "found": sorted(found, key=lambda d: d["name"].lower())}
    if what == "devices":
        if not c.get("home"):
            raise Oops("Connect Home Assistant first.")
        good, names = [], set()
        for d in q.get("devices", [])[:60]:
            n = str(d["name"])[:60]
            if str(d["id"]).split(".")[0] in link.SAFE_KINDS and n not in names:
                names.add(n)
                good.append({"id": str(d["id"])[:120], "name": n})
        c["home"]["devices"] = good
        return keep(c)
    if what == "hook":
        name = words(q.get("name"), 30, "a name")
        c["hooks"] = [h for h in c.get("hooks", []) if h["name"].lower() != name.lower()][:19] + [
            {"name": name, "url": address(q.get("url")), "about": " ".join(str(q.get("about") or "").split())[:160]}]
        return keep(c)
    if what == "test_hook":
        h = next((h for h in c.get("hooks", []) if h["name"] == q.get("name")), None)
        if not h:
            raise Oops("That shortcut is gone.")
        outside(link.fetch, h["url"], json.dumps({"from": "Poopsik", "shortcut": h["name"], "message": "Just a test"}).encode(), {"Content-Type": "application/json"})
        return {"said": "Sent."}
    if what == "remove":
        kind, name = q.get("kind"), q.get("name")
        if kind in ("calendars", "hooks"):
            c[kind] = [x for x in c.get(kind, []) if x["name"] != name]
        elif kind in ("home", "weather"):
            c.pop(kind, None)
        return keep(c)
    raise Oops("I don't know that connector.")


# ---- updates
class News:
    at, tried, list = 0.0, 0.0, None


def quietly(job):
    try:
        job()
    except Exception:
        pass


def updates(fresh=False):
    """His version, what's in it, and anything newer on GitHub."""
    import outside as link

    def check():
        News.list, News.at = changes.latest(link.fetch), time.time()
    if fresh and time.time() - News.at > 10:
        try:
            check()
        except Exception:
            raise Oops("Couldn't reach GitHub. Check the internet.")
    elif time.time() - News.at > 1800 and time.time() - News.tried > 60:
        News.tried = time.time()                # on the side, so the app never waits for GitHub
        threading.Thread(target=quietly, args=(check,), daemon=True).start()
    have, had = changes.mine(), changes.installs()
    when = {x["v"]: x["at"] for x in had}
    return {"mine": have[0]["v"] if have else "", "at": had[-1]["at"] if had else 0, "new": changes.newer(News.list or [], have), "got": [x["v"] for x in changes.just_got()] if have else [],
            "past": [{**x, "at": when.get(x["v"], 0)} for x in have], "checked": int(News.at)}


def read_text(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ""


def active(name):
    return run("systemctl", "is-active", name)[1] in ("active", "activating", "reloading")


def update_state():
    going = active("pocket-tv-update")
    log = run("journalctl", "-u", "pocket-tv-update", "-n", "12", "-o", "cat", "--no-pager", "--since", "-15min")[1] if going or time.time() - Night.started < 900 else ""
    return {"going": going, "log": [x for x in log.split("\n") if x.startswith("==")][-6:], "result": read_text(HOME / "update-result-web")}


class Night:
    """Gets new versions at about four in the morning, if you've asked for that."""
    started, day = 0.0, None

    @classmethod
    def watch(cls):
        while True:
            time.sleep(300)
            try:
                now = datetime.datetime.now()
                if now.hour == 4 and cls.day != now.date() and Net.look()["kind"] != "phone" and settings().get("auto_update") == "yes":
                    cls.day = now.date()
                    if updates(True)["new"]:
                        cls.started = time.time()
                        root("start", "--no-block", "pocket-tv-update")
            except Exception as e:
                print("Night check:", repr(e)[:150], flush=True)


# ---- which network he's on
def net_root(do, timeout=100, **more):
    """Asks the one program that may change the Wi-Fi. Passwords go in through a pipe, so they never show up in a list of programs."""
    if not NET.exists():
        raise Oops("One step first: type tv-update on the Pi once. After that, this works from here.")
    try:
        p = subprocess.run(["sudo", "-n", str(NET)], input=json.dumps({"do": do, **more}), capture_output=True, text=True, timeout=timeout)
        out = json.loads(p.stdout)
    except subprocess.TimeoutExpired:
        raise Oops("The Wi-Fi took too long. Try again.")
    except (OSError, ValueError):
        raise Oops("The Pi didn't allow that. Type tv-update on the Pi once, then try again.")
    if not out.pop("ok"):
        raise Oops(out.get("error", "That didn't work."))
    return out


class Net:
    """Keeps him online when you're out: on your phone's hotspot, or with his own small network when there's nothing else."""
    now, at = {"kind": "none"}, 0.0
    touched = moved = asked = quiet_until = 0.0     # when someone last used the app, when he last moved, and so on
    gone = None                                     # since when he's been offline
    busy, seen, note = False, [], ""

    @classmethod
    def look(cls, most=5):
        if time.time() - cls.at > most:
            cls.now, cls.at = cls.read(), time.time()
        return cls.now

    @staticmethod
    def read():
        out = {"kind": "none"}
        try:
            code, text = run("nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device", timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            return {"kind": "unknown"}
        if code:
            return {"kind": "unknown"}
        for line in text.split("\n"):
            bits = line.split(":", 3)
            if len(bits) < 4 or not bits[2].startswith("connected") or bits[1] not in ("wifi", "ethernet"):
                continue
            kind = "wire" if bits[1] == "ethernet" else {"poopsik-phone": "phone", "poopsik-setup": "setup"}.get(bits[3], "wifi")
            if kind == "wire" and bits[2] != "connected":
                continue
            if out["kind"] in ("none", "setup") or kind == "wire":
                out = {"kind": kind, "device": bits[0], "name": re.sub(r"\\(.)", r"\1", bits[3])}
        if "device" in out:
            ip = re.search(r"inet ([\d.]+)", run("ip", "-4", "-o", "addr", "show", "dev", out["device"])[1])
            out["ip"] = ip[1] if ip else ""
        return out

    @classmethod
    def password(cls):
        """For his own network. Made once, and only ever shown on his screen."""
        old = read_text(HOME / "setup-wifi")
        if not re.fullmatch(r"[a-z2-9]{8}", old):
            old = "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(8))
            write_private(HOME / "setup-wifi", old)
        return old

    @staticmethod
    def show(kind="", text="", secs=0):
        """Puts it on his screen, unless he's off."""
        try:
            ask("net", kind=kind, text=text, secs=secs, timeout=3)
        except Oops:
            pass

    @classmethod
    def move(cls, job, *a, **k):
        """Changes networks after the app has had its answer, because the app may lose him on the way."""
        with LOCK:
            if cls.busy:
                raise Oops("He's already switching. Give him a minute.")
            cls.busy, cls.note = True, ""

        def go():
            time.sleep(1.5)
            try:
                job(*a, **k)
                cls.note = ""
            except Oops as e:
                cls.note = str(e)
            except Exception as e:
                print("Wi-Fi:", repr(e)[:200], flush=True)
                cls.note = "That didn't work. Try again."
            cls.moved, cls.at, cls.busy, cls.gone, cls.named = time.time(), 0.0, False, None, time.time() - 270
            here = cls.look(0)
            if cls.note:
                cls.show("bad", cls.note, 12)
            elif here["kind"] == "phone":
                cls.show("phone", here.get("ip", ""), 40)
            elif here["kind"] == "wifi":
                cls.show("wifi", here.get("ip", ""), 15)
        threading.Thread(target=go, daemon=True).start()

    @classmethod
    def join(cls, id_):
        if cls.look(0)["kind"] == "setup":          # one radio, so his own network has to go first
            net_root("setup_off")
            cls.show()
            time.sleep(6)
        for last in (False, True):
            try:
                return net_root("up", id=id_)
            except Oops:
                if last:
                    raise
                time.sleep(5)

    @classmethod
    def anyone(cls):
        """Is someone using the app on his own network?"""
        return time.time() - cls.touched < 300

    @classmethod
    def nudge(cls):
        """An iPhone lets go of a device that's quiet for 90 seconds. This is a few hundred bytes."""
        try:
            socket.create_connection(("generativelanguage.googleapis.com", 443), timeout=8).close()
        except OSError:
            pass

    named = 0.0

    @classmethod
    def check_name(cls, now):
        """The Pi adds -2 to its name if it thinks someone else on the network has it. Usually that was him, a moment ago, on another network."""
        if now - cls.named < 300:
            return
        cls.named = now
        try:
            said = re.search(r'"([^"]+)"', run("busctl", "--system", "call", "org.freedesktop.Avahi", "/", "org.freedesktop.Avahi.Server", "GetHostName", timeout=8)[1])
        except (OSError, subprocess.TimeoutExpired):
            return
        if said and said[1].lower() != socket.gethostname().lower():
            print(f"The network calls him {said[1]}, so he's taking his own name back.", flush=True)
            net_root("name")

    @classmethod
    def tick(cls, now):
        """Called every ten seconds."""
        if cls.busy or not NET.exists():
            return
        here = cls.look(0)
        kind = here["kind"]
        if kind != "none":
            cls.gone = None
        if kind == "phone":
            if now - cls.asked >= 30:
                cls.asked = now
                cls.nudge()
            # Back to your own Wi-Fi when it's near, but not while he's talking, or right after you chose the phone
            if now - cls.moved > 900 and now > cls.quiet_until:
                cls.quiet_until = now + 300
                try:
                    idle = ask("state", timeout=3)
                    idle = not idle["live"] and idle["mood"] in ("idle", "error")
                except Oops:
                    idle = True
                if idle:
                    try:
                        net_root("home", least=45)
                        cls.at = 0.0
                    except Oops:
                        pass
        elif kind == "none":
            cls.gone = cls.gone or now
            if now - cls.gone >= 120 and settings().get("setup_wifi", "yes") == "yes":
                try:
                    cls.seen = net_root("scan")["found"] or cls.seen
                except Oops:
                    pass
                if cls.look(0)["kind"] != "none":   # he found one while looking
                    return
                try:
                    net_root("setup_on", name="Poopsik", password=cls.password())
                    cls.moved, cls.touched = now, 0.0
                except Oops as e:
                    print("Wi-Fi:", e, flush=True)
                    cls.gone = now
        elif kind == "setup":
            if now - cls.moved > 150 and not cls.anyone():      # look for a real network again, for 45 seconds
                net_root("setup_off")
                cls.show()
                cls.gone = now - 75
            else:
                cls.show("setup", cls.password(), 25)

    @classmethod
    def asked_out_loud(cls):
        """You told him to switch networks, so he left a note here."""
        path = HOME / "net-request"
        if path.exists():
            q = read_json(path, {})
            path.unlink(missing_ok=True)
            if time.time() - float(q.get("at", 0)) < 60:
                try:
                    network({"what": "use_home"} if q["use"] == "home" else {"what": "use", "id": q["use"]})
                except (Oops, KeyError) as e:
                    cls.show("bad", str(e), 12)

    @classmethod
    def watch(cls):
        while True:
            for _ in range(10):
                time.sleep(1)
                cls.asked_out_loud()
            try:
                cls.tick(time.time())
                if NET.exists() and not cls.busy:
                    cls.check_name(time.time())
            except Exception as e:
                print("Wi-Fi check:", repr(e)[:200], flush=True)


def networks():
    """What the app shows. Never a password."""
    here = Net.look(0)
    out = {"ready": NET.exists(), "kind": here["kind"], "on": here.get("name", ""), "signal": pi().get("wifi"), "ip": here.get("ip", ""), "busy": Net.busy, "note": Net.note, "phone": None, "others": []}
    if out["ready"]:
        for x in net_root("list", timeout=20)["saved"]:
            if x["id"] == "poopsik-phone":
                out["phone"] = x["name"]
            else:
                out["others"].append(x)
    return out


def network(q):
    what = q.get("what")
    if what in ("phone", "wifi"):
        name, password = str(q.get("name") or "").strip(), str(q.get("password") or "")
        id_ = net_root(what, name=name, password=password).get("id", "poopsik-phone")
        if what == "wifi" and Net.look(0)["kind"] in ("setup", "none") or q.get("now"):
            Net.move(Net.join, id_)
            return {"moving": True, **networks()}
        return networks()
    if what == "use_phone":
        Net.move(Net.join, "poopsik-phone")
        return {"moving": True}
    if what == "use":
        Net.move(Net.join, str(q["id"]))
        return {"moving": True}
    if what == "use_home":
        Net.move(net_root, "home")
        return {"moving": True}
    if what == "forget":
        net_root("forget", id=str(q.get("id")))
        Net.at = 0.0
        return networks()
    if what == "scan":
        if Net.look(0)["kind"] == "setup":
            return {"found": Net.seen}
        return {"found": net_root("scan")["found"]}
    raise Oops("I don't know how to do that.")


# ---- how the Pi is doing
def pi():
    out = {"host": socket.gethostname()}
    try:
        out["temp"] = round(int(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) / 1000)
    except (OSError, ValueError):
        pass
    try:
        out["up"] = int(float(Path("/proc/uptime").read_text().split()[0]))
        mem = dict(re.findall(r"(\w+):\s+(\d+)", Path("/proc/meminfo").read_text()))
        out["memory"] = round(100 - 100 * int(mem["MemAvailable"]) / int(mem["MemTotal"]))
        s = os.statvfs("/")
        out["disk_free"] = round(s.f_bavail * s.f_frsize / 1e9, 1)
        wifi = re.search(r"^\s*wlan0:\s+\S+\s+([\d.]+)", Path("/proc/net/wireless").read_text(), re.M)
        if wifi:
            out["wifi"] = min(100, round(float(wifi[1]) / 70 * 100))
    except (OSError, KeyError, ValueError):
        pass
    try:
        flags = int(run("vcgencmd", "get_throttled")[1].split("=")[1], 16)
        out["power"] = "low now" if flags & 1 else "was low" if flags & 0x10000 else "good"
    except (OSError, IndexError, ValueError):
        pass
    return out


def state():
    s, today = settings(), read_json(HOME / "today.json", {})
    on = active("pocket-tv")
    him = {}
    if on:
        try:
            him = ask("state", timeout=3)
        except Oops:
            him = {"mood": "starting"}
    return {"on": on, "him": him, "settings": s, "used": today.get("n", 0) if today.get("day") == str(datetime.date.today()) else 0, "pi": pi(), "speed": speed.shown(),
            "key": (HOME / "key").exists(), "claude_key": (HOME / "claude-key").exists(), "net": Net.look()["kind"], "now": time.time()}


def alarms():
    try:
        return ask("state", timeout=3)["alarms"]
    except Oops:
        return read_json(HOME / "alarms.json", [])


def checkup():
    """Looks at everything it can without bothering him."""
    import outside as link
    out = []

    def add(what, good, more=""):
        out.append({"what": what, "good": bool(good), "more": more})
    on = active("pocket-tv")
    add("He's running", on, "" if on else "Turn him on.")
    try:
        wake = ask("state", timeout=3).get("wake")
        add("The app can reach him", True)
        if settings().get("wake", "yes") == "yes":
            add("Wake phrase", wake == "on", {"loading": "Still loading. Try again in a minute.", "deaf": "He can't hear his mic. Restart him, then check that the mic board is pressed down.",
                                              "broken": "It didn't load. The log says why."}.get(wake, ""))
    except Oops:
        add("The app can reach him", False, "If he just started, give him a minute.")
    cards = run("arecord", "-l")[1]
    add("Mic and speaker board", "seeed2micvoicec" in cards, "" if "seeed2micvoicec" in cards else "Turn him off, unplug him, and press the board down firmly.")
    add("Screen connection", Path("/dev/spidev0.0").exists())
    try:
        link.fetch("https://generativelanguage.googleapis.com/$discovery/rest?version=v1beta", limit=100)
        add("The internet", True)
    except Exception:
        add("The internet", False, "Check the Wi-Fi or your phone's hotspot.")
    key = read_text(HOME / "key")
    if key:
        try:
            link.fetch("https://generativelanguage.googleapis.com/v1beta/models?pageSize=1", headers={"x-goog-api-key": key})
            add("Your Google key", True)
        except Exception as e:
            bad = any(n in str(e) for n in ("400", "401", "403"))
            add("Your Google key", False, "Google didn't accept it. Replace it under Google and usage." if bad else "Couldn't check it.")
    else:
        add("Your Google key", False, "There isn't one yet. Paste it below.")
    p = pi()
    if "temp" in p:
        add("Temperature", p["temp"] < 75, f"{p['temp'] * 9 / 5 + 32:.0f}°F" + (", which is hot. Give his vents some air." if p["temp"] >= 75 else ""))
    if "power" in p:
        add("Power supply", p["power"] == "good", {"good": "", "was low": "It dipped earlier. Try a stronger charger or a shorter cable.", "low now": "It's too weak right now. Try a stronger charger."}[p["power"]])
    add("Storage", p.get("disk_free", 9) > 1, f"{p.get('disk_free', '?')} GB free")
    return {"checks": out}


def history():
    out = []
    for line in read_text(HOME / "history.jsonl").splitlines()[-300:]:
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out[::-1]


def do(q, me):
    what = q.get("do")
    if what == "set":
        return change(dict(q["changes"]))
    if what in ("listen", "stop", "bars", "beep"):
        return ask(what)
    if what == "say":
        return ask("say", text=str(q.get("text", ""))[:600], exact=bool(q.get("exact")), timeout=40)
    if what == "view":
        return ask("view", on=bool(q.get("on")))
    if what == "photo":
        return ask("photo")
    if what == "record":
        return ask("record", on=bool(q.get("on")), kind="sound" if q.get("kind") == "sound" else "video", timeout=40)
    if what == "picture":
        return ask("picture")
    if what == "erase":
        for n in q["names"]:
            if record.NAME.fullmatch(str(n)):
                (record.FOLDER / n).unlink(missing_ok=True)
        return {"clips": record.clips()}
    if what == "mic":
        return ask("mic", timeout=40)
    if what == "alarm":
        label, at = words(q.get("label") or ("timer" if q.get("timer") else ""), 80, "what it's for"), float(q["at"])
        if not time.time() - 60 < at < time.time() + 366 * 86400:
            raise Oops("Pick a time that's still ahead.")
        return ask("alarm", at=at, label=label, timer=bool(q.get("timer")), daily=bool(q.get("daily")))
    if what == "unalarm":
        return ask("unalarm", id=str(q["id"]))
    if what == "on":
        return root("start", "pocket-tv")
    if what == "off":
        return root("stop", "pocket-tv")
    if what == "restart":
        return root("restart", "pocket-tv")
    if what in ("reboot", "poweroff"):
        return root(what)
    if what == "notes":
        write_private(HOME / "notes.txt", str(q.get("text", ""))[:2000])
        return tell()
    if what == "connect":
        with LOCK:
            return connect(q)
    if what == "network":
        return network(q)
    if what == "check_updates":
        return updates(True)
    if what == "update":
        Night.started = time.time()
        return root("start", "--no-block", "pocket-tv-update")
    if what == "checkup":
        return checkup()
    if what == "key":
        k = str(q.get("key", "")).strip()
        if not re.fullmatch(r"[\w.\-]{20,200}", k):
            raise Oops("That doesn't look like a Google key.")
        write_private(HOME / "key", k)
        if active("pocket-tv"):
            root("restart", "pocket-tv")
        return
    if what == "claude_key":
        k = str(q.get("key", "")).strip()
        if k and not re.fullmatch(r"sk-ant-[\w\-]{20,300}", k):
            raise Oops("That doesn't look like a Claude key. It starts with sk-ant-.")
        if k:
            write_private(HOME / "claude-key", k)
        else:
            (HOME / "claude-key").unlink(missing_ok=True)
        return
    if what == "helper":
        return ask("helper", what=str(q.get("what", "list")), task=str(q.get("task", ""))[:2000], id=str(q.get("id", "")), kind=str(q.get("kind", "pi")), look=bool(q.get("look")), research=bool(q.get("research")), timeout=220)
    if what in ("tricks", "routines"):
        return ask(what, timeout=90, **{k: q[k] for k in ("what", "name", "args", "on", "at", "days", "text", "id") if k in q})
    if what == "clear_history":
        (HOME / "history.jsonl").unlink(missing_ok=True)
        return
    if what == "forget":
        with LOCK:
            write_private(HOME / "phones.json", json.dumps([p for p in pairs() if p["id"] != q["id"]]))
        return
    if what == "restore":
        b = q.get("backup") or {}
        if b.get("kind") != "poopsik-backup":
            raise Oops("That isn't one of his backups.")
        good = {}
        for k, v in (b.get("settings") or {}).items():
            try:
                good[k] = check(k, v)
            except Oops:
                pass
        write_private(HOME / "notes.txt", str(b.get("notes", ""))[:2000])
        out = change(good)
        tell()
        return {"restored": len(good), **(out or {})}
    raise Oops("I don't know how to do that.")


def look(path, me):
    if path == "/api/state":
        return state()
    if path == "/api/more":
        return {"connectors": shown(connectors()), "notes": read_text(HOME / "notes.txt"), "voices": sorted(VOICES), "updates": updates(),
                "phones": [{k: p[k] for k in ("id", "phone", "since", "seen")} | {"me": p["id"] == me["id"]} for p in pairs()]}
    if path == "/api/alarms":
        return {"alarms": alarms()}
    if path == "/api/networks":
        return networks()
    if path == "/api/clips":
        return {"clips": record.clips(), "free": round(record.free_gb(), 1)}
    if path == "/api/history":
        return {"chats": history()}
    if path == "/api/update":
        return update_state()
    if path == "/api/log":
        return {"log": run("journalctl", "-u", "pocket-tv", "-n", "150", "-o", "short", "--no-pager")[1][-30000:]}
    if path == "/api/backup":
        return {"kind": "poopsik-backup", "made": datetime.datetime.now().isoformat(timespec="minutes"),
                "settings": {k: v for k, v in settings().items() if k in RULES}, "notes": read_text(HOME / "notes.txt")}
    return None


class Page(BaseHTTPRequestHandler):
    protocol_version, server_version, sys_version, timeout = "HTTP/1.1", "Poopsik", "", 30

    def log_message(self, *a):
        pass

    def reply(self, code, body, kind="application/json", more=()):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        for k, v in (("Content-Type", kind), ("Content-Length", str(len(body))), ("X-Content-Type-Options", "nosniff"), ("X-Frame-Options", "DENY"),
                     ("Referrer-Policy", "no-referrer"), ("Cross-Origin-Resource-Policy", "same-origin"),
                     ("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"), *more):
            self.send_header(k, v)
        if not any(k == "Cache-Control" for k, _ in more):
            self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def clip(self, name, save):
        """One recording. Phones ask for a video a piece at a time."""
        file = record.FOLDER / name
        if not record.NAME.fullmatch(name) or not file.is_file():
            return self.reply(404, {"error": "That recording is gone."})
        size, a, z, code = file.stat().st_size, 0, None, 200
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        z = size - 1
        if m and (m[1] or m[2]) and size:
            a, z = (int(m[1]), min(int(m[2] or z), z)) if m[1] else (max(0, size - int(m[2])), z)
            code = 206
            if a > z:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.send_header("Content-Length", "0")
                return self.end_headers()
        self.send_response(code)
        for k, v in (("Content-Type", {"mp4": "video/mp4", "m4a": "audio/mp4", "wav": "audio/wav", "jpg": "image/jpeg"}[name.rsplit(".")[-1]]), ("Content-Length", str(z - a + 1)),
                     ("Accept-Ranges", "bytes"), ("Cache-Control", "private, max-age=3600"), ("X-Content-Type-Options", "nosniff"), ("Cross-Origin-Resource-Policy", "same-origin")):
            self.send_header(k, v)
        if code == 206:
            self.send_header("Content-Range", f"bytes {a}-{z}/{size}")
        if save:
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(file, "rb") as f:
            f.seek(a)
            left = z - a + 1
            while left > 0:
                bit = f.read(min(65536, left))
                if not bit:
                    self.close_connection = True
                    break
                self.wfile.write(bit)
                left -= len(bit)

    def good_host(self):
        """Only answers to its own names, so another website can't pretend to be it."""
        host = self.headers.get("Host", "").rsplit(":", 1)[0].strip("[]").lower().rstrip(".")
        name = socket.gethostname().lower()
        host = re.sub(rf"^{re.escape(name)}-\d+\.local$", name + ".local", host)      # what the network calls him if it thinks his name is taken
        return bool(re.fullmatch(r"[\d.]+|[0-9a-f:]+", host)) or host in ("localhost", name, name + ".local", name + ".lan", name + ".home") or (
            host.startswith(name + ".") and host.endswith(".ts.net"))

    def who(self):
        try:
            token = SimpleCookie(self.headers.get("Cookie", ""))["tv"].value
        except Exception:
            return None
        h = hashed(token)
        with LOCK:
            all_ = pairs()
            me = next((p for p in all_ if hmac.compare_digest(p["key"], h)), None)
            if me and time.time() - me["seen"] > 3600:
                me["seen"] = int(time.time())
                write_private(HOME / "phones.json", json.dumps(all_))
        return me

    def do_GET(self):
        Net.touched = time.time()
        try:
            path = urllib.parse.urlsplit(self.path).path
            if not self.good_host():
                return self.reply(421, {"error": "Use http://" + socket.gethostname() + ".local"})
            if path in FILES:
                name, kind = FILES[path]
                data = (HERE / name).read_bytes()
                tag = '"' + hashlib.sha256(data).hexdigest()[:16] + '"'
                if self.headers.get("If-None-Match") == tag:
                    return self.reply(304, b"", kind, [("ETag", tag), ("Cache-Control", "no-cache")])
                return self.reply(200, data, kind, [("ETag", tag), ("Cache-Control", "no-cache")])
            if path == "/manifest.json":
                n = settings().get("name", "Poopsik")
                return self.reply(200, {"name": n, "short_name": n, "display": "standalone", "start_url": "/", "background_color": "#f2f2f7", "theme_color": "#f2f2f7",
                                        "icons": [{"src": "/icon.png", "sizes": "512x512", "type": "image/png"}]})
            if path == "/api/hello":
                return self.reply(200, {"in": bool(self.who()), "name": settings().get("name", "Poopsik"), "on": active("pocket-tv")})
            me = self.who()
            if not me:
                return self.reply(401, {"error": "This phone isn't connected yet."})
            if path.startswith("/api/clip/"):
                return self.clip(path[10:], "save=1" in urllib.parse.urlsplit(self.path).query)
            if path == "/api/screen.png":
                return self.reply(200, base64.b64decode(ask("screen", timeout=3)["png"]), "image/png")
            out = look(path, me)
            if out is None:
                return self.reply(404, {"error": "There's nothing here."})
            more = [("Content-Disposition", 'attachment; filename="poopsik-backup.json"')] if path == "/api/backup" else []
            self.reply(200, out, more=more)
        except Oops as e:
            self.reply(409, {"error": str(e)})
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True
        except Exception as e:
            print("Problem:", self.path[:80], repr(e)[:300], flush=True)
            self.reply(500, {"error": "Something went wrong on the Pi. Try again."})

    do_HEAD = do_GET

    def do_POST(self):
        Net.touched = time.time()
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if not 0 <= size <= 200_000:
                self.close_connection = True
                return self.reply(413, {"error": "That's too big."})
            body = self.rfile.read(size)
            origin = self.headers.get("Origin")
            if not self.good_host() or self.headers.get("X-Poopsik") != "1" or (origin and urllib.parse.urlsplit(origin).netloc != self.headers.get("Host")):
                return self.reply(403, {"error": "That came from somewhere else, so it was ignored."})
            q = json.loads(body or b"{}")
            if not isinstance(q, dict):
                raise ValueError
            if self.path == "/api/code":
                Door.new_code()
                return self.reply(200, {"ok": True})
            if self.path == "/api/pair":
                token = Door.check(q.get("code", ""), phone_name(self.headers.get("User-Agent", "")))
                return self.reply(200, {"ok": True}, more=[("Set-Cookie", f"tv={token}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Strict")])
            me = self.who()
            if not me:
                return self.reply(401, {"error": "This phone isn't connected yet."})
            if self.path != "/api/do":
                return self.reply(404, {"error": "There's nothing here."})
            self.reply(200, {"ok": True, **(do(q, me) or {})})
        except Oops as e:
            self.reply(409, {"error": str(e)})
        except (KeyError, TypeError, ValueError, AttributeError):
            self.reply(400, {"error": "Something was missing. Try again."})
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True
        except Exception as e:
            print("Problem:", self.path[:80], repr(e)[:300], flush=True)
            self.reply(500, {"error": "Something went wrong on the Pi. Try again."})


class Server(ThreadingHTTPServer):
    daemon_threads, allow_reuse_address = True, True


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--port", type=int, default=80)
    a.add_argument("--code", action="store_true", help="show the code for a new phone here, if his screen isn't working")
    args = a.parse_args()
    if args.code:
        got = read_text(HOME / "phone-code").split()
        print(f"Type this in the app: {got[0]}" if len(got) == 2 and float(got[1]) > time.time() else "Tap \"Show me the code\" in the app first, then run this again.")
        return
    for port in (args.port, 8080):
        try:
            server = Server(("", port), Page)
            break
        except OSError as e:
            print(f"Port {port} isn't free:", e, flush=True)
    else:
        sys.exit(1)
    threading.Thread(target=Night.watch, daemon=True).start()
    threading.Thread(target=Net.watch, daemon=True).start()
    print(f"Open http://{socket.gethostname()}.local" + ("" if port == 80 else f":{port}"), flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
