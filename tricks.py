"""Things he has learned to do. Each trick is a small Python program that Claude wrote and you allowed with his button. It runs in a closed room:
it can use the internet, but it can't see your files, keys, or passwords, or change anything on the Pi."""
import json, os, re, time
from pathlib import Path

FOLDER = Path.home() / ".config/pocket-tv/tricks"
NAME = re.compile(r"[a-z][a-z0-9_]{1,29}")
MARK = "\x1eTRICK"
RUNNER = f'''

if __name__ == "__main__":
    import json as _j, sys as _s
    _q = _j.loads(_s.stdin.read() or "{{}}")
    _r = trick(_q.get("args") or {{}}, _q.get("memory") or {{}})
    _r = _r if isinstance(_r, dict) else {{"say": str(_r)}}
    print("\\n{MARK!s}" + _j.dumps(_r))
'''


class Bad(Exception):
    pass


def everything():
    out = []
    for p in sorted(FOLDER.glob("*.json")) if FOLDER.exists() else []:
        try:
            t = json.loads(p.read_text())
            if NAME.fullmatch(t["name"]) and t["code"]:
                out.append(t)
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return out


def one(name):
    return next((t for t in everything() if t["name"] == name), None)


def tidy(t):
    """Checks what Claude wrote before it's kept."""
    name, about, code = str(t.get("name", "")), " ".join(str(t.get("description", "")).split())[:300], str(t.get("code", ""))
    if not NAME.fullmatch(name):
        raise Bad("The name has to be 2 to 30 small letters, numbers, and underscores.")
    if not about:
        raise Bad("It needs a description.")
    if "def trick(" not in code or len(code) > 40_000:
        raise Bad("The code has to define trick(args, memory), and be under 40,000 characters.")
    try:
        compile(code, name, "exec")
    except (SyntaxError, ValueError) as e:
        raise Bad(f"The code has a mistake: {e}")
    asks = {}
    for k, v in list((t.get("inputs") or {}).items())[:6]:
        if re.fullmatch(r"[a-z][a-z0-9_]{0,29}", str(k)):
            v = v if isinstance(v, dict) else {"description": str(v)}
            asks[k] = {"type": v.get("type") if v.get("type") in ("string", "number", "boolean") else "string", "description": str(v.get("description", ""))[:200]}
    return {"name": name, "title": " ".join(str(t.get("title") or name.replace("_", " ")).split())[:40], "description": about, "inputs": asks, "code": code}


def keep(t):
    if len(everything()) >= 30 and not one(t["name"]):
        raise Bad("He knows 30 tricks already. Remove one first.")
    old = one(t["name"]) or {}
    FOLDER.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = FOLDER / f"{t['name']}.json"
    new = path.with_suffix(".new")
    with os.fdopen(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump({"at": int(time.time()), "memory": old.get("memory", {}), **t}, f, ensure_ascii=False)
    os.replace(new, path)


def forget(name):
    if not NAME.fullmatch(str(name)) or not one(name):
        raise Bad("He doesn't know that one.")
    (FOLDER / f"{name}.json").unlink(missing_ok=True)


async def run(root, t, args):
    """root is the way to roothelper.py. Gives back what to say and show."""
    got = await root(do="trick", code=t["code"] + RUNNER, input={"args": args, "memory": t.get("memory", {})}, timeout=60)
    text, _, last = got["output"].rpartition(MARK)
    if not last or got["code"]:
        raise Bad("It didn't work: " + got["output"].strip()[-700:])
    try:
        out = json.loads(last)
    except ValueError:
        raise Bad("It answered with something odd.")
    memory = out.get("memory")
    if isinstance(memory, dict) and len(json.dumps(memory)) < 20_000 and memory != t.get("memory") and one(t["name"]):
        keep({**t, "memory": memory})
    return {"say": str(out.get("say", ""))[:1500], "show": str(out.get("show", ""))[:120], "printed": text.strip()[-1500:]}
