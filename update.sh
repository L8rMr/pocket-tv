#!/usr/bin/env bash
# Gets the newest Pocket TV software and restarts it. Your key and settings stay as they are.
# If the new version doesn't start, it puts the old one back.
# Everything sits inside main() so that a half-finished download can't run.
set -euo pipefail
FILES=(tv.py screen.py wake.py setup.sh update.sh READ_ME_FIRST.txt respeaker-2mic-v2_0-overlay.dts)
CONF="$HOME/.config/pocket-tv"

say() { echo "== $*"; }
news() { if [ "$AUTO" = 1 ]; then printf '%s' "$1" > "$CONF/update-result"; fi; }

root_bits() {   # the few things that need your password, only when they've changed
  local ctl=/usr/bin/systemctl me; me="$(id -un)"
  cat > "$TMP/unit" <<UNIT
[Unit]
Description=Update Pocket TV
[Service]
Type=oneshot
User=$me
ExecStart=/bin/bash $APP/update.sh --auto
UNIT
  cat > "$TMP/rule" <<RULE
$me ALL=(root) NOPASSWD: $ctl restart pocket-tv, $ctl poweroff, $ctl start --no-block pocket-tv-update
RULE
  local want; want="$(cat "$TMP/unit" "$TMP/rule" | sha256sum)"
  if [ "$(cat "$CONF/allowed" 2>/dev/null || true)" = "$want" ] && [ -L /usr/local/bin/tv-update ]; then return; fi
  if [ "$AUTO" = 1 ]; then news "This update needs you to type tv-update on the Pi once."; say "Run tv-update by hand once."; exit 1; fi
  say "Letting it update, restart, and turn off by voice. This may ask for your Pi password."
  sudo visudo -cqf "$TMP/rule"
  sudo install -m 440 -o root -g root "$TMP/rule" /etc/sudoers.d/pocket-tv
  sudo install -m 644 -o root -g root "$TMP/unit" /etc/systemd/system/pocket-tv-update.service
  sudo ln -sf "$APP/update.sh" /usr/local/bin/tv-update
  sudo systemctl daemon-reload
  printf '%s\n' "$want" > "$CONF/allowed"
}

starts() {      # restarts it, and checks that it gets going and stays up
  rm -f "$CONF/ready"
  sudo -n /usr/bin/systemctl restart pocket-tv || sudo /usr/bin/systemctl restart pocket-tv
  for _ in $(seq 90); do
    if [ -f "$CONF/ready" ]; then sleep 6; systemctl is-active -q pocket-tv; return; fi
    sleep 1
  done
  return 1
}

main() {
  if [ "$(id -u)" = 0 ]; then echo "Run this without sudo."; exit 1; fi
  AUTO=0; [ "${1:-}" = --auto ] && AUTO=1
  APP="$HOME/pocket-tv"; TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
  mkdir -p "$CONF"
  [ -x "$APP/env/bin/python" ] || { echo "Run setup.sh first."; exit 1; }
  trap 'news "The update did not finish, so nothing changed. Check the internet, and try again."' ERR

  say "Getting the newest version."
  mkdir "$TMP/new"
  curl -fsSL --retry 3 --max-time 120 https://github.com/L8rMr/pocket-tv/archive/refs/heads/main.tar.gz | tar xz -C "$TMP/new" --strip-components=1
  "$APP/env/bin/python" -m py_compile "$TMP/new/tv.py" "$TMP/new/screen.py" "$TMP/new/wake.py"
  bash -n "$TMP/new/update.sh"
  root_bits

  if ! "$APP/env/bin/python" -c "import sherpa_onnx" 2>/dev/null; then
    say "Adding the wake phrase engine. This can take a few minutes."
    "$APP/env/bin/pip" install -q "sherpa-onnx==2.0.4"
  fi
  if [ ! -f "$APP/wake-model/tokens.txt" ]; then
    say "Getting the wake phrase model (33 MB)."
    local m=sherpa-onnx-kws-zipformer-zh-en-3M-2025-12-20 e=epoch-13-avg-2-chunk-16-left-64
    curl -fsSL --retry 3 -o "$TMP/m.tar.bz2" "https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/$m.tar.bz2"
    echo "68447f4fbc67e70eee3a93961f36e81e98f47aef73ce7e7ca00885c6cd3616a6  $TMP/m.tar.bz2" | sha256sum -c --quiet
    "$APP/env/bin/python" -c "import sys, tarfile; tarfile.open(sys.argv[1]).extractall(sys.argv[2], filter='data')" "$TMP/m.tar.bz2" "$TMP"
    rm -rf "$APP/wake-model.new"; mkdir "$APP/wake-model.new"
    cp "$TMP/$m/tokens.txt" "$TMP/$m/encoder-$e.int8.onnx" "$TMP/$m/decoder-$e.onnx" "$TMP/$m/joiner-$e.int8.onnx" "$APP/wake-model.new/"
    rm -rf "$APP/wake-model"; mv "$APP/wake-model.new" "$APP/wake-model"
  fi

  local same=1 f
  for f in "${FILES[@]}"; do cmp -s "$TMP/new/$f" "$APP/$f" || same=0; done
  if [ "$same" = 1 ]; then
    say "You already have the newest version."
    news "You already have the newest version, so nothing changed."
    if [ "$AUTO" = 0 ]; then sudo -n /usr/bin/systemctl restart pocket-tv || true; fi
    return
  fi

  rm -rf "$APP/previous"; mkdir "$APP/previous"
  for f in "${FILES[@]}" settings.ini; do if [ -f "$APP/$f" ]; then cp -p "$APP/$f" "$APP/previous/"; fi; done
  for f in "${FILES[@]}"; do cp "$TMP/new/$f" "$APP/$f.tmp"; mv "$APP/$f.tmp" "$APP/$f"; done
  chmod +x "$APP/update.sh"

  # Add any new settings without touching the ones you changed
  "$APP/env/bin/python" - "$APP/settings.ini" "$TMP/new/settings.ini" <<'PY'
import configparser, sys
mine, new = sys.argv[1:]
a, b = configparser.ConfigParser(), configparser.ConfigParser()
a.read(mine); b.read(new)
text = open(mine).read().rstrip("\n")
text = "\n".join("name = Poopsik" if l.strip() == "name = Tubey" else l for l in text.split("\n"))
missing = [f"{k} = {v}" for k, v in b["tv"].items() if k not in a["tv"]]
open(mine, "w").write(text + "\n" + "".join(m + "\n" for m in missing))
if missing: print("   New settings:", ", ".join(missing))
PY

  say "Restarting, and checking that it works. This takes about a minute."
  if starts; then
    news "The update worked, and you are running the newest version."
    say "Done. It's running. Next time, say \"Hey Poopsik, update yourself,\" or type:  tv-update"
  else
    say "The new version didn't start, so I'm putting the old one back."
    journalctl -u pocket-tv -n 15 --no-pager -o cat 2>/dev/null | grep -v INFO > "$CONF/last-problem.txt" || true
    cp -p "$APP/previous/"* "$APP/"
    news "The update had a problem, so you are back on the version that worked."
    sudo -n /usr/bin/systemctl restart pocket-tv || true
    cat "$CONF/last-problem.txt"; exit 1
  fi
}
main "$@"; exit
