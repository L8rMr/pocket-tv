#!/usr/bin/python3 -I
"""The only part of Pocket TV that works as root for the assistant. tv-update installs it as /usr/local/sbin/pocket-tv-root, owned by root.
It takes one request as JSON on stdin. Looking around is always allowed, but it happens in a closed room: no root, no internet, nothing can be
changed, and saved keys and passwords are hidden. Any change waits here, in this file, until someone holds the real button on the device.
The assistant can't press it, and neither can anything on the network."""
import ctypes, fcntl, hashlib, json, os, platform, pwd, re, resource, select, shutil, signal, struct, subprocess, sys, time
from pathlib import Path

PIN, HOLD, WAIT = 17, 1.5, 60
STATE = Path("/var/lib/pocket-tv")
ME = "/usr/local/sbin/pocket-tv-root"
ENV = {"PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C.UTF-8", "HOME": "/", "TERM": "dumb"}
SHOWN = 8000            # how much of a command's output is kept


class No(Exception):
    pass


def owner():
    """The person's account, which sudo says asked for this."""
    try:
        return pwd.getpwnam(os.environ.get("SUDO_USER") or "")
    except KeyError:
        raise No("This is for Pocket TV itself.")


def clip(text):
    text = text if isinstance(text, str) else text.decode(errors="replace")
    return text if len(text) <= SHOWN else text[:SHOWN // 4] + "\n[... shortened ...]\n" + text[-SHOWN * 3 // 4:]


# ---- looking around
def secrets(home):
    """Hidden from every look: keys, passwords, chats, recordings, and backups of any of them."""
    places = [f"{home}/{x}" for x in (".config/pocket-tv", ".ssh", ".gnupg", ".bash_history", ".python_history", ".netrc", ".git-credentials", ".config/gh", ".aws", ".docker", "recordings", "last-photo.jpg")]
    places += ["/root", "/etc/shadow", "/etc/shadow-", "/etc/gshadow", "/etc/gshadow-", "/etc/NetworkManager/system-connections", "/etc/netplan", "/etc/wpa_supplicant", "/etc/ssl/private",
               "/run/netplan", "/run/NetworkManager", "/run/credentials", "/var/lib/cloud", "/var/lib/tailscale", "/var/lib/NetworkManager", "/var/backups", str(STATE)]
    places += [str(p) for p in Path("/etc/ssh").glob("*_key")] if Path("/etc/ssh").exists() else []
    for boot in ("/boot", "/boot/firmware"):
        places += [f"{boot}/{x}" for x in ("user-data", "network-config", "custom.toml", "userconf.txt", "userconf", "wpa_supplicant.conf", "firstrun.sh")]
    return [p for p in places if os.path.lexists(p)]


libc = ctypes.CDLL(None, use_errno=True)


def mount(what, where, kind=None, flags=0, data=None):
    if libc.mount(*(x.encode() if x else None for x in (what, where, kind)), ctypes.c_ulong(flags), data.encode() if data else None):
        raise OSError(ctypes.get_errno(), "mount " + where)


def no_side_door():
    """Reading everything also allows opening a file by its number, which would get around the hiding. This blocks that one call."""
    arch, number = {"aarch64": (0xC00000B7, 265), "x86_64": (0xC000003E, 304)}[platform.machine()]
    step = lambda code, jt, jf, k: struct.pack("HBBI", code, jt, jf, k)
    rules = b"".join((step(0x20, 0, 0, 4), step(0x15, 1, 0, arch), step(0x06, 0, 0, 0x00050001), step(0x20, 0, 0, 0), step(0x15, 0, 1, number), step(0x06, 0, 0, 0x00050001), step(0x06, 0, 0, 0x7FFF0000)))
    buf = ctypes.create_string_buffer(rules, len(rules))

    class Prog(ctypes.Structure):
        _fields_ = [("n", ctypes.c_ushort), ("p", ctypes.c_void_p)]
    prog = Prog(len(rules) // 8, ctypes.addressof(buf))
    if libc.prctl(38, 1, 0, 0, 0) or libc.prctl(22, 2, ctypes.byref(prog), 0, 0):
        raise OSError(ctypes.get_errno(), "seccomp")


def closed_room(home, trick):
    """Runs in the child, before the command. A trick may use the internet, but it sees nobody's files at all."""
    os.setsid()
    os.unshare(os.CLONE_NEWNS | os.CLONE_NEWIPC | os.CLONE_NEWUTS | (0 if trick else os.CLONE_NEWNET))
    mount("none", "/", None, 0x4000 | 0x40000)              # private, so nothing here shows outside
    for p in ["/home", home] + [p for p in secrets("/root") if p != "/run/NetworkManager"] if trick else secrets(home):
        real = os.path.realpath(p)
        if os.path.isdir(real):
            mount("tmpfs", real, "tmpfs", 1 | 2 | 4 | 8, "size=4k,mode=000")
        elif os.path.exists(real):
            mount("/dev/null", real, None, 0x1000)
    keep = {n: os.open(f"/dev/{n}", os.O_PATH) for n in ("null", "zero", "urandom")}
    mount("tmpfs", "/dev", "tmpfs", 2 | 8, "size=64k,mode=755")     # no disks, no pins
    for n, fd in keep.items():
        Path(f"/dev/{n}").touch()
        mount(f"/proc/self/fd/{fd}", f"/dev/{n}", None, 0x1000)
        os.close(fd)
    os.symlink("/proc/self/fd", "/dev/fd")
    for p in ("/tmp", "/var/tmp"):
        mount("tmpfs", p, "tmpfs", 2 | 4, "size=16m,mode=1777")
    os.chdir("/")
    for what, most in ((resource.RLIMIT_CPU, 25), (resource.RLIMIT_AS, (400 if trick else 700) << 20), (resource.RLIMIT_FSIZE, 16 << 20), (resource.RLIMIT_CORE, 0)):
        resource.setrlimit(what, (most, most))
    os.nice(10)
    no_side_door()


def look(q):
    command = str(q.get("command") or "").strip()
    if not 0 < len(command) <= 4000:
        raise No("There's no command.")
    return inside(["/bin/bash", "-c", command])


def trick(q):
    """Runs one of his tricks: a small Python program that gets JSON, and prints JSON."""
    code = str(q.get("code") or "")
    if not 0 < len(code) <= 60_000 or "\0" in code:
        raise No("There's no program.")
    return inside(["/usr/bin/python3", "-I", "-c", code], json.dumps(q.get("input") or {})[:200_000].encode(), True)


def inside(words, given=b"", trick=False):
    home, caps = owner().pw_dir, "-all" if trick else "-all,+dac_read_search"
    p = subprocess.Popen(["/usr/bin/setpriv", "--reuid=65534", "--regid=65534", "--clear-groups", f"--bounding-set={caps}", f"--inh-caps={caps}", f"--ambient-caps={caps}", "--no-new-privs", *words],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=ENV, preexec_fn=lambda: closed_room(home, trick))
    try:
        room = os.readlink(f"/proc/{p.pid}/ns/mnt")
    except OSError:
        room = None
    late = False
    try:
        out = p.communicate(given, timeout=30)[0]
    except subprocess.TimeoutExpired:
        late = True
    finally:
        if room and room != os.readlink("/proc/self/ns/mnt"):       # nothing it started may stay behind
            for pid in filter(str.isdigit, os.listdir("/proc")):
                try:
                    if os.readlink(f"/proc/{pid}/ns/mnt") == room:
                        os.kill(int(pid), signal.SIGKILL)
                except OSError:
                    pass
    if late:
        out = (p.communicate()[0] or b"") + b"\n[It took longer than 30 seconds, so it was stopped.]"
    return {"code": p.returncode, "output": clip(out)}


def check():
    """Makes sure the closed room really is closed, on this Pi. If it isn't, looking stays off."""
    home = owner().pw_dir
    tests = {"reads ordinary files": ("head -c 5 /etc/hostname >/dev/null && ls /var/log >/dev/null && echo yes", "yes"),
             "can't read passwords": ("cat /etc/shadow | head -c 20; echo done", "done"),
             "can't read keys": (f"ls -A {home}/.config/pocket-tv 2>/dev/null | head -c 20; echo done", "done"),
             "can't change files": (f"(echo x > /etc/pocket-tv-test) 2>/dev/null && echo bad; (echo x > {home}/pocket-tv/pocket-tv-test) 2>/dev/null && echo bad; echo done", "done"),
             "can't use the internet": ("grep -c : /proc/net/dev", "1"),
             "can't become root": ("id -u; grep CapEff /proc/self/status | tr -d '\\t '", "65534\nCapEff:0000000000000004"),
             "tricks can't see files or be root": (None, "0 0000000000000000 65534 no"),
             "can't see disks": ("ls /dev | sort | tr '\\n' ' '", "fd null urandom zero")}
    bad = []
    for name, (command, want) in tests.items():
        try:
            probe = f"""import os
try:
    n = len(os.listdir("/home"))
except OSError:
    n = 0
cap = [x.split()[1] for x in open("/proc/self/status") if x.startswith("CapEff")][0]
try:
    open("/etc/pocket-tv-test", "w"); wrote = "yes"
except OSError:
    wrote = "no"
print(n if not os.path.exists({home + "/pocket-tv"!r}) else "seen", cap, os.getuid(), wrote)"""
            got = trick({"code": probe}) if command is None else look({"command": command})
            if got["output"].strip() != want:
                bad.append(name)
        except (OSError, subprocess.SubprocessError, KeyError):
            bad.append(name)
    STATE.mkdir(mode=0o755, parents=True, exist_ok=True)
    mark = STATE / "looking-is-safe"
    mark.unlink(missing_ok=True)
    if not bad:
        mark.write_text(own_print())
    return {"good": not bad, "bad": bad}


def own_print():
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest() + " " + platform.release()


def safe_to_look():
    try:
        good = (STATE / "looking-is-safe").read_text() == own_print()
    except OSError:
        good = False
    if not good:                                # a new system version gets tested again
        bad = check()["bad"]
        if bad:
            raise No("The safety check for looking around failed on this Pi, so it's off. Failed: " + ", ".join(bad) + ".")


HARDWARE = {"model": "tr -d '\\0' < /proc/device-tree/model", "processor": "lscpu | head -20", "system": "head -3 /etc/os-release; uname -r", "uptime and load": "uptime", "memory": "free -m",
            "storage": "df -h / /boot/firmware 2>/dev/null; lsblk -o NAME,SIZE,TYPE,MODEL", "memory card health": "cat /sys/block/mmcblk0/device/{name,date,life_time,pre_eol_info} 2>/dev/null; journalctl -k -b --no-pager | grep -iE 'mmc|i/o error|ext4.*error' | tail -8",
            "temperature": "vcgencmd measure_temp", "power": "vcgencmd get_throttled; vcgencmd measure_volts core", "clock speeds": "vcgencmd measure_clock arm; cat /sys/devices/system/cpu/cpu0/cpufreq/scaling_governor",
            "graphics memory": "vcgencmd get_mem gpu", "sound": "arecord -l; aplay -l", "camera": "journalctl -k -b --no-pager | grep -iE 'ov5647|unicam|imx' | tail -5; ls /dev/video* | head -20",
            "screen and pins": "ls /dev/spidev* /dev/i2c* /dev/gpiochip*; pinctrl get 8,17,24,25", "usb": "lsusb", "bluetooth": "ls /sys/class/bluetooth",
            "network": "ip -br addr; nmcli -t -f DEVICE,TYPE,STATE device; tail -1 /proc/net/wireless", "startup time": "systemd-analyze; systemd-analyze blame --no-pager | head -8",
            "failed parts": "systemctl --failed --no-legend --no-pager", "busiest programs": "ps -eo pcpu,pmem,comm --sort=-pcpu | head -8", "settings file": "grep -vE '^\\s*(#|$)' /boot/firmware/config.txt"}


def hardware():
    """A fixed list, so it can use the tools that need real access to the parts."""
    out = {}
    for name, command in HARDWARE.items():
        try:
            p = subprocess.run(["/bin/bash", "-c", command], capture_output=True, text=True, errors="replace", timeout=20, env=ENV, stdin=subprocess.DEVNULL)
            out[name] = (p.stdout.strip() or (p.stderr.strip().split("\n")[-1]) or "nothing found")[:900]
        except (OSError, subprocess.TimeoutExpired):
            out[name] = "no answer"
    return {"parts": out}


# ---- the button
def pressed():
    out = subprocess.run(["pinctrl", "get", str(PIN)], capture_output=True, text=True, timeout=3, env=ENV).stdout
    m = re.search(r"\|\s*(hi|lo)\b", out)
    if not m:
        raise No("The button couldn't be read, so nothing was changed.")
    return m[1] == "lo"


def ask_button():
    """True for a real hold, False for a tap, None if nobody answers. It has to be let go first, so a stuck button isn't a yes."""
    end, down, seen_up = time.monotonic() + WAIT, None, False
    line = select.poll()
    line.register(1, 0)
    while time.monotonic() < end or down:
        if line.poll(0):                        # whoever asked has gone away, so a hold now means nothing
            raise No("It was called off.")
        now = pressed()
        if not now:
            if down:
                return False
            seen_up = True
        elif seen_up:
            down = down or time.monotonic()
            if time.monotonic() - down >= HOLD:
                return True
        time.sleep(0.05)
    return None


def answer():
    said = ask_button()
    return None if said else {"approved": False, "why": "They tapped the button, which means no." if said is False else "Nobody held the button in time."}


# ---- changing things
NEVER = ((r"pocket-tv-(root|net)\b|sudoers|looking-is-safe|/var/lib/pocket-tv", "That would change his own safety parts, so it isn't allowed from here."),
         (r"\bmkfs|\bfdisk\b|\bsfdisk\b|\bparted\b|\bwipefs\b|\bblkdiscard\b|\bof=/dev/|>\s*/dev/(mmc|sd|nvme)|--no-preserve-root|\brm\s+(-\S+\s+)+(/|~|/(boot|etc|usr|home|var|lib|bin|sbin|opt|root)(/\w+)?)/?\*?\s*($|[;&|])",
          "That could wipe the memory card, so it isn't allowed from here."))


def tidy(q):
    """Only what's understood gets through, and it's exactly what runs later."""
    job = {"title": re.sub(r"\s+", " ", str(q.get("title") or "")).strip()[:90] or "Change something"}
    if q.get("path"):
        path = os.path.normpath(str(q["path"]))
        if not path.startswith("/") or len(path) > 300 or "\0" in path:
            raise No("That isn't a full path.")
        job.update(path=os.path.realpath(path), content=str(q.get("content") or "")[:200_000])
    else:
        job["command"] = str(q.get("command") or "").strip()
        if not 0 < len(job["command"]) <= 6000 or "\0" in job["command"]:
            raise No("There's no command.")
        job["undo"] = str(q.get("undo") or "").strip()[:4000]
    for pattern, why in NEVER:
        if any(re.search(pattern, job[k]) for k in ("command", "undo", "path") if job.get(k)):
            raise No(why)
    return job


def put(path, data, mode=0o600, uid=0):
    """Only root can read it, or root and the person whose Pi this is."""
    new = path.with_name(path.name + ".new")
    with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode), "w") as f:
        json.dump(data, f)
    os.chown(new, uid, -1)
    os.replace(new, path)


def change(q):
    """Waits for the button, and then hands the job to the system, so it finishes even if he restarts on the way."""
    job = tidy(q)
    return answer() or begin(job)


def begin(job):
    jobs = STATE / "jobs"
    jobs.mkdir(mode=0o755, parents=True, exist_ok=True)
    id_ = time.strftime("%Y%m%d-%H%M%S-") + os.urandom(2).hex()
    uid = owner().pw_uid
    put(jobs / f"{id_}.todo", {**job, "uid": uid})
    put(jobs / f"{id_}.json", {"id": id_, "title": job["title"], "state": "running", "at": int(time.time())}, uid=uid)
    p = subprocess.run(["systemd-run", "--quiet", "--collect", f"--unit=pocket-tv-job-{id_}", "--property=RuntimeMaxSec=1200", "/usr/bin/python3", "-I", ME, "job", id_], capture_output=True, text=True, timeout=30, env=ENV)
    if p.returncode:
        raise No("The Pi couldn't start that: " + p.stderr.strip()[-160:])
    return {"approved": True, "id": id_}


ID = r"\d{8}-\d{6}-[0-9a-f]{4}"


def undo(q):
    id_ = str(q.get("id"))
    if not re.fullmatch(ID, id_) or not (STATE / "jobs" / f"{id_}.undo").exists():
        raise No("That one can't be undone.")
    return answer() or begin({"title": "Undo: " + json.loads((STATE / "jobs" / f"{id_}.json").read_text())["title"], "undoes": id_})


def shell(command, limit=900):
    p = subprocess.Popen(["/bin/bash", "-c", command], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True,
                         env={**ENV, "HOME": "/root", "DEBIAN_FRONTEND": "noninteractive"})
    try:
        out = p.communicate(timeout=limit)[0]
        return p.returncode, clip(out)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        return 124, clip(p.communicate()[0] + b"\n[It took too long, so it was stopped.]")


def ok(*words):
    return subprocess.run(words, capture_output=True, env=ENV).returncode == 0


def online():
    return bool(subprocess.run(["ip", "route", "show", "default"], capture_output=True, env=ENV).stdout.strip())


def put_back(id_):
    """Undoes one job: the old file goes back, or its undo command runs."""
    plan = json.loads((STATE / "jobs" / f"{id_}.undo").read_text())
    if plan.get("command"):
        return shell(plan["command"])
    path, saved = Path(plan["path"]), STATE / "jobs" / f"{id_}.before"
    if saved.exists():
        shutil.copy2(saved, path)
        os.chown(path, saved.stat().st_uid, saved.stat().st_gid)
        path.chmod(plan["mode"])
        return 0, f"The old {path} is back."
    path.unlink(missing_ok=True)
    return 0, f"{path} is gone again."


def write(id_, job):
    """Saves a file, after keeping a copy of the old one that only root can read."""
    path, folder = Path(job["path"]), STATE / "jobs"
    if path.is_dir():
        raise No("That's a folder.")
    mode = 0o644
    if path.exists():
        before = folder / f"{id_}.before"
        s = path.stat()
        mode, ids = s.st_mode & 0o7777, (s.st_uid, s.st_gid)
        shutil.copy2(path, before)
        os.chown(before, *ids)
        before.chmod(0o600)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        s = path.parent.stat()
        ids = s.st_uid, s.st_gid
    put(folder / f"{id_}.undo", {"path": str(path), "mode": mode})
    new = path.with_name(path.name + ".pocket-tv-new")
    new.write_text(job["content"])
    os.chown(new, *ids)
    new.chmod(mode)
    os.replace(new, path)
    return 0, f"Saved {path}, {len(job['content'])} characters."


def run_job(id_):
    """Runs on its own, apart from him, and looks afterward whether he and the network survived it."""
    folder = STATE / "jobs"
    todo = folder / f"{id_}.todo"
    job = json.loads(todo.read_text())
    todo.unlink()
    note = {"id": id_, "title": job["title"], "at": int(time.time()), "state": "running"}
    was, plan = (ok("systemctl", "is-active", "-q", "pocket-tv"), online()), folder / f"{id_}.undo"
    try:
        if job.get("undoes"):
            code, out = put_back(job["undoes"])
            (folder / f"{job['undoes']}.undo").unlink(missing_ok=True)
        elif job.get("path"):
            code, out = write(id_, job)
        else:
            if job.get("undo"):
                put(plan, {"command": job["undo"]})
            code, out = shell(job["command"])
        hurt = []
        for i in range(12):
            time.sleep(1 if i == 0 else 5)
            hurt = [n for n, before, now in (("Poopsik stopped working", was[0], ok("systemctl", "is-active", "-q", "pocket-tv")), ("the network went away", was[1], online())) if before and not now]
            if not hurt:
                break
        if hurt and plan.exists():
            _, more = put_back(id_)
            plan.unlink(missing_ok=True)
            ok("systemctl", "restart", "pocket-tv")
            code, out = code or 1, out + f"\n[After that, {' and '.join(hurt)}, so it was undone.] " + more
        elif hurt:
            code, out = code or 1, out + f"\n[After that, {' and '.join(hurt)}. There was no way to undo it.]"
        note.update(state="done" if code == 0 else "failed", code=code, output=clip(out))
    except Exception as e:
        note.update(state="failed", code=1, output=str(e)[:500])
    note.update(undo=plan.exists(), took=round(time.time() - note["at"]))
    put(folder / f"{id_}.json", note, uid=job["uid"])
    for p in sorted(folder.glob("*.json"))[:-60]:   # old ones go
        for q in folder.glob(p.stem + ".*"):
            q.unlink(missing_ok=True)


def stop():
    for u in subprocess.run(["systemctl", "list-units", "--no-legend", "--plain", "pocket-tv-job-*"], capture_output=True, text=True, env=ENV).stdout.split("\n"):
        m = re.match(rf"pocket-tv-job-({ID})\.service", u)
        if m:
            ok("systemctl", "stop", f"pocket-tv-job-{m[1]}")
            put(STATE / "jobs" / f"{m[1]}.json", {"id": m[1], "title": "Stopped", "state": "failed", "at": int(time.time()), "code": 130, "output": "It was stopped partway through.", "undo": (STATE / "jobs" / f"{m[1]}.undo").exists()}, uid=owner().pw_uid)
    return {}


def do(q):
    what = q.get("do")
    if what == "look":
        safe_to_look()
        return look(q)
    simple = {"hardware": hardware, "check": check, "stop": stop}
    if what in simple:
        return simple[what]()
    if what == "trick":
        safe_to_look()
        return trick(q)
    if what == "ask":               # only the question. Nothing happens here if they say yes
        return answer() or {"approved": True}
    if what == "change":
        return change(q)
    if what == "undo":
        return undo(q)
    raise No("Unknown request.")


def main():
    if os.geteuid():
        sys.exit("This is for Pocket TV itself.")
    if len(sys.argv) == 3 and sys.argv[1] == "job" and not os.environ.get("SUDO_USER"):
        return run_job(sys.argv[2])
    if len(sys.argv) > 1:
        sys.exit("This is for Pocket TV itself.")
    try:
        q = json.loads(sys.stdin.read(400_000))
        q = q if isinstance(q, dict) else {}
        with open("/run/pocket-tv-root.lock", "w") as lock:
            if q.get("do") in ("change", "undo", "ask"):
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)        # one question at a time
                except OSError:
                    raise No("He's already waiting for an answer about something else.")
            out = {"ok": True, **do(q)}
    except No as e:
        out = {"ok": False, "error": str(e)}
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as e:
        out = {"ok": False, "error": "That didn't work on the Pi. " + str(e)[:200]}
    print(json.dumps(out))


if __name__ == "__main__":
    main()
