#!/usr/bin/python3 -I
"""The only part of Pocket TV that may change the Pi's Wi-Fi. tv-update installs it as /usr/local/sbin/pocket-tv-net, owned by root.
It takes one request as JSON on stdin, so a password never shows up in the list of running programs. It can add and remove its own
networks, switch between saved ones, and start a small network for setting up. It never shows a password."""
import fcntl, hashlib, json, os, re, subprocess, sys, time

NMCLI, WLAN = "/usr/bin/nmcli", "wlan0"
FOLDER = "/etc/NetworkManager/system-connections"
PHONE, SETUP = "poopsik-phone", "poopsik-setup"


class No(Exception):
    pass


def nm(*words, timeout=60, must=True):
    p = subprocess.run([NMCLI, *words], capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL, env={"LC_ALL": "C.UTF-8", "PATH": "/usr/sbin:/usr/bin:/sbin:/bin"})
    if p.returncode and must:
        raise No((p.stderr or p.stdout).strip().split("\n")[-1][:160] or "nmcli failed")
    return p.stdout


def rows(text):
    """nmcli puts : between columns, and a backslash before any : or backslash inside one."""
    out = []
    for line in text.splitlines():
        if line:
            cols = [""]
            for bit in re.findall(r"\\.|[^\\]", line):
                if bit == ":":
                    cols.append("")
                else:
                    cols[-1] += bit[-1]
            out.append(cols)
    return out


def name_ok(v):
    v = str(v or "")
    if not 1 <= len(v.encode()) <= 32 or re.search(r"[\x00-\x1f\x7f]", v):
        raise No("That network name doesn't work. Check it, and try again.")
    return v


def pass_ok(v):
    v = str(v or "")
    if not re.fullmatch(r"[\x20-\x7e]{8,63}", v):
        raise No("A Wi-Fi password has 8 to 63 letters, numbers, or symbols.")
    return v


def write(id_, ssid, password, wifi="", rest="", priority=0):
    """Written as a file only root can read. The name goes in as numbers, so apostrophes and emoji can't break it."""
    psk = password.replace("\\", "\\\\")
    psk = re.sub(r"^ ", r"\\s", psk)
    psk = re.sub(r" $", r"\\s", psk)
    text = f"""[connection]
id={id_}
uuid={uuid(id_)}
type=wifi
interface-name={WLAN}
autoconnect={'false' if id_ == SETUP else 'true'}
autoconnect-priority={priority}
autoconnect-retries=0

[wifi]
ssid={''.join(f'{b};' for b in ssid.encode())}
powersave=2
{wifi}
[wifi-security]
key-mgmt=wpa-psk
psk={psk}
{rest}"""
    path = f"{FOLDER}/{id_}.nmconnection"
    new = f"{FOLDER}/.{id_}.new"
    with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write(text)
    os.replace(new, path)
    nm("connection", "load", path)


def uuid(id_):
    h = hashlib.md5(b"pocket-tv " + id_.encode()).hexdigest()
    return f"{h[:8]}-{h[8:12]}-4{h[13:16]}-8{h[17:20]}-{h[20:]}"


def on_now():
    return next((r[2] for r in rows(nm("-t", "-f", "DEVICE,STATE,CONNECTION", "device")) if r[0] == WLAN and r[1].startswith("connected")), None)


def saved():
    """Every Wi-Fi the Pi knows, by its id: the name it looks for."""
    ids = [r[1] for r in rows(nm("-t", "-f", "TYPE,NAME", "connection")) if r[0] in ("802-11-wireless", "wifi")]
    return {i: nm("-g", "802-11-wireless.ssid", "-e", "no", "connection", "show", "id", i, must=False).strip("\n") for i in ids if i != SETUP}


def scan():
    best = {}
    for ssid, signal, safe in rows(nm("-t", "-f", "SSID,SIGNAL,SECURITY", "device", "wifi", "list", "ifname", WLAN, "--rescan", "yes", timeout=40)):
        if ssid and int(signal or 0) > best.get(ssid, (0,))[0]:
            best[ssid] = (int(signal), bool(safe.strip("- ")))
    return best


def up(id_):
    """Switches, and goes back to where he was if that doesn't work."""
    before = on_now()
    if before == id_:
        return
    try:
        nm("--wait", "40", "connection", "up", "id", id_)
    except No as e:
        if before:
            nm("--wait", "40", "connection", "up", "id", before, must=False)
        raise No("The password was wrong." if "ecrets" in str(e) else "He couldn't find it, or it didn't let him in.")


def do(q):
    what = q.get("do")
    if what == "list":
        return {"saved": [{"id": i, "name": n, "mine": i.startswith("poopsik-")} for i, n in saved().items()]}
    if what == "scan":
        return {"found": [{"name": n, "signal": s, "locked": k} for n, (s, k) in sorted(scan().items(), key=lambda x: -x[1][0])][:25]}
    if what == "phone":
        write(PHONE, name_ok(q.get("name")), pass_ok(q.get("password")), priority=-10, rest="\n[ipv4]\nmethod=auto\n\n[ipv6]\nmethod=auto\n")
        return {}
    if what == "wifi":
        ssid = name_ok(q.get("name"))
        id_ = "poopsik-wifi-" + hashlib.md5(ssid.encode()).hexdigest()[:8]
        write(id_, ssid, pass_ok(q.get("password")), rest="\n[ipv4]\nmethod=auto\n\n[ipv6]\nmethod=auto\n")
        return {"id": id_}
    if what == "forget":
        id_ = str(q.get("id"))
        if not id_.startswith("poopsik-") or id_ not in saved():
            raise No("That one wasn't added here, so it stays.")
        nm("connection", "delete", "id", id_)
        return {}
    if what == "up":
        id_ = str(q.get("id"))
        if id_ not in saved():
            raise No("He doesn't know that network.")
        up(id_)
        return {}
    if what == "home":              # the strongest known network that isn't the phone
        seen, known = scan(), {n: i for i, n in saved().items() if i != PHONE}
        near = sorted(((s, known[n]) for n, (s, _) in seen.items() if n in known and s >= int(q.get("least", 1))), reverse=True)
        if not near:
            raise No("None of your other networks are close enough.")
        up(near[0][1])
        return {}
    if what == "setup_on":
        if not os.path.exists("/usr/sbin/dnsmasq"):
            raise No("The Pi is missing dnsmasq-base.")
        write(SETUP, name_ok(q.get("name")), pass_ok(q.get("password")), "mode=ap\nband=bg\nchannel=6\n", "proto=rsn;\npairwise=ccmp;\n\n[ipv4]\nmethod=shared\naddress1=10.42.0.1/24\n\n[ipv6]\nmethod=disabled\n")
        nm("--wait", "30", "connection", "up", "id", SETUP)
        return {}
    if what == "name":              # takes his own name back, after the network thought someone else had it
        subprocess.run(["/usr/bin/systemctl", "restart", "avahi-daemon"], timeout=60, capture_output=True)
        return {}
    if what == "setup_off":
        nm("connection", "down", "id", SETUP, must=False)
        nm("device", "set", WLAN, "autoconnect", "yes", must=False)
        nm("device", "wifi", "rescan", "ifname", WLAN, must=False)
        return {}
    raise No("Unknown request.")


def main():
    if os.geteuid() or len(sys.argv) > 1:
        sys.exit("This is for Pocket TV itself.")
    with open("/run/pocket-tv-net.lock", "w") as lock:
        for _ in range(900):        # one at a time
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                time.sleep(0.1)
        else:
            return print(json.dumps({"ok": False, "error": "The Wi-Fi is busy. Try again in a minute."}))
        try:
            q = json.loads(sys.stdin.read(4000))
            out = {"ok": True, **do(q if isinstance(q, dict) else {})}
        except No as e:
            out = {"ok": False, "error": str(e)}
        except (ValueError, subprocess.TimeoutExpired):
            out = {"ok": False, "error": "That took too long, or didn't make sense. Try again."}
    print(json.dumps(out))


if __name__ == "__main__":
    main()
