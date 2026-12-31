#!/usr/bin/env bash
# Gets the newest Pocket TV software and restarts it. Your key and settings stay as they are.
# If the new version doesn't start, it puts the old one back.
# Everything sits inside main() so that a half-finished download can't run.
set -euo pipefail
CONF="$HOME/.config/pocket-tv"

say() { echo "== $*"; }
news() {        # he says it out loud, and the web app shows it
  printf '%s' "$1" > "$CONF/update-result-web"
  if [ "$AUTO" = 1 ]; then printf '%s' "$1" > "$CONF/update-result"; fi
}

faster_start() {    # skips startup steps he doesn't need. Undo it with: tv-update --slow-start
  local turned_off="" s
  for s in NetworkManager-wait-online.service ModemManager.service; do
    if systemctl is-enabled -q "$s" 2>/dev/null; then
      if sudo systemctl disable -q "$s"; then turned_off="$turned_off $s"; fi
    fi
  done
  # cloud-init only matters the first time a new card starts. It stays on unless that's done and your Wi-Fi is saved elsewhere
  if [ -d /etc/cloud ] && [ ! -e /etc/cloud/cloud-init.disabled ] && [ -e /var/lib/cloud/instance/boot-finished ] \
     && sudo sh -c 'grep -rqs "wifis:" /etc/netplan || grep -rqs "type=wifi" /etc/NetworkManager/system-connections'; then
    if sudo touch /etc/cloud/cloud-init.disabled; then turned_off="$turned_off cloud-init"; fi
  fi
  if [ -n "$turned_off" ]; then
    echo "$turned_off" >> "$CONF/turned-off"
    say "Turned off at startup:$turned_off. To undo that: tv-update --slow-start"
  fi
}

slow_start() {
  local s
  for s in $(cat "$CONF/turned-off" 2>/dev/null || true); do
    case "$s" in
      cloud-init) sudo rm -f /etc/cloud/cloud-init.disabled ;;
      NetworkManager-wait-online.service|ModemManager.service) sudo systemctl enable -q "$s" ;;
    esac
  done
  rm -f "$CONF/turned-off"; touch "$CONF/slow-start"
  say "Startup is back to how it was. It counts from the next time you turn him on."
}

time_before() { # how long the old version took to turn on, so the app can compare
  [ ! -f "$CONF/speed.json" ] || return 0
  local t; t="$(journalctl -b -u pocket-tv -o short-monotonic --no-pager 2>/dev/null | grep -m1 'Ready\. Hold' | sed -n 's/^\[ *\([0-9]*\)\..*/\1/p')" || true
  if [ -n "$t" ] && [ "$t" -gt 5 ] && [ "$t" -lt 300 ]; then echo "{\"before\": $t}" > "$CONF/speed.json"; fi
}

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
  cat > "$TMP/webunit" <<UNIT
[Unit]
Description=Pocket TV web app
After=network.target
[Service]
User=$me
WorkingDirectory=$APP
ExecStart=/usr/bin/python3 -I $APP/web.py
AmbientCapabilities=CAP_NET_BIND_SERVICE
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target
UNIT
  cat > "$TMP/mainunit" <<UNIT
[Unit]
Description=Pocket TV
After=sound.target
[Service]
User=$me
WorkingDirectory=$APP
ExecStart=$APP/env/bin/python $APP/tv.py
Restart=on-failure
RestartSec=5
[Install]
WantedBy=multi-user.target
UNIT
  cat > "$TMP/rule" <<RULE
$me ALL=(root) NOPASSWD: $ctl restart pocket-tv, $ctl start pocket-tv, $ctl stop pocket-tv, $ctl restart pocket-tv-web, $ctl reboot, $ctl poweroff, $ctl start --no-block pocket-tv-update, /usr/local/sbin/pocket-tv-net "", /usr/local/sbin/pocket-tv-root ""
RULE
  local want; want="$(cat "$TMP/unit" "$TMP/webunit" "$TMP/mainunit" "$TMP/rule" "$TMP/new/nethelper.py" "$TMP/new/roothelper.py" | sha256sum)"
  if [ "$(cat "$CONF/allowed" 2>/dev/null || true)" = "$want" ] && [ -L /usr/local/bin/tv-update ] && [ -x /usr/local/sbin/pocket-tv-net ] && [ -x /usr/local/sbin/pocket-tv-root ] && command -v ffmpeg >/dev/null; then return; fi
  if [ "$AUTO" = 1 ]; then news "This update needs you to type tv-update on the Pi once."; say "Run tv-update by hand once."; exit 1; fi
  say "Letting it update, restart, and turn off by voice, adding the web app and the Wi-Fi switcher, making him start sooner, and adding the assistant. This may ask for your Pi password."
  sudo visudo -cqf "$TMP/rule"
  sudo install -m 755 -o root -g root "$TMP/new/nethelper.py" /usr/local/sbin/pocket-tv-net
  sudo install -m 755 -o root -g root "$TMP/new/roothelper.py" /usr/local/sbin/pocket-tv-root
  # His own setup network hands out addresses with this. Without it, everything else still works
  if [ ! -x /usr/sbin/dnsmasq ]; then sudo apt-get install -y -qq dnsmasq-base >/dev/null || say "Couldn't add dnsmasq-base, so he can't make his own network yet."; fi
  if ! command -v ffmpeg >/dev/null; then say "Adding ffmpeg, so he can save recordings. This can take a few minutes."; sudo apt-get install -y -qq ffmpeg >/dev/null || say "Couldn't add ffmpeg, so video recording is off for now."; fi
  sudo install -m 440 -o root -g root "$TMP/rule" /etc/sudoers.d/pocket-tv
  sudo install -m 644 -o root -g root "$TMP/unit" /etc/systemd/system/pocket-tv-update.service
  sudo install -m 644 -o root -g root "$TMP/webunit" /etc/systemd/system/pocket-tv-web.service
  sudo install -m 644 -o root -g root "$TMP/mainunit" /etc/systemd/system/pocket-tv.service
  sudo ln -sf "$APP/update.sh" /usr/local/bin/tv-update
  sudo systemctl daemon-reload
  sudo systemctl enable -q pocket-tv-web
  [ -f "$CONF/slow-start" ] || faster_start
  printf '%s\n' "$want" > "$CONF/allowed"
  # The assistant may only look around if the Pi passes this: no changes, no internet, and no keys or passwords from in there
  if echo '{"do": "check"}' | sudo -n /usr/local/sbin/pocket-tv-root 2>/dev/null | grep -q '"good": true'; then say "The assistant's safety check passed."; else say "The assistant's safety check didn't pass, so it can't look around yet. Everything else works."; fi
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

web() {         # the web app starts over last, so it can show you how the update went
  if sudo -n /usr/bin/systemctl restart pocket-tv-web; then say "The app is at http://$(hostname).local"; else say "The web app didn't start."; fi
}

main() {
  if [ "$(id -u)" = 0 ]; then echo "Run this without sudo."; exit 1; fi
  AUTO=0; [ "${1:-}" = --auto ] && AUTO=1
  APP="$HOME/pocket-tv"; TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
  mkdir -p "$CONF"
  if [ "${1:-}" = --slow-start ]; then slow_start; return; fi
  [ -x "$APP/env/bin/python" ] || { echo "Run setup.sh first."; exit 1; }
  trap 'news "The update did not finish, so nothing changed. Check the internet, and try again."' ERR

  say "Getting the newest version."
  mkdir "$TMP/new"
  curl -fsSL --retry 3 --max-time 120 -o "$TMP/new.tar.gz" https://github.com/L8rMr/pocket-tv/archive/refs/heads/main.tar.gz
  tar xzf "$TMP/new.tar.gz" -C "$TMP/new" --strip-components=1
  local version; version="$("$APP/env/bin/python" -c "import sys, tarfile; print(tarfile.open(sys.argv[1]).pax_headers.get('comment', ''))" "$TMP/new.tar.gz")"
  "$APP/env/bin/python" -m py_compile "$TMP"/new/*.py
  rm -rf "$TMP/new/__pycache__"
  local FILES; mapfile -t FILES < <(cd "$TMP/new" && ls -- *.py *.sh *.txt *.dts web.html web.css web.js web-*.png)
  [ -s "$TMP/new/tv.py" ]
  bash -n "$TMP/new/update.sh"
  time_before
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

  # The calendar reader is optional, so a problem here doesn't stop the update
  if ! /usr/bin/python3 -I -c "import sys; sys.path.insert(0, '$APP/extras'); import recurring_ical_events" 2>/dev/null; then
    say "Adding the calendar reader."
    "$APP/env/bin/pip" install -q --target "$APP/extras" "recurring-ical-events>=3,<4" "icalendar>=6,<7" || say "That didn't work, so calendars are off for now."
  fi

  local same=1 f
  for f in "${FILES[@]}"; do cmp -s "$TMP/new/$f" "$APP/$f" || same=0; done
  if [ "$same" = 1 ]; then
    say "You already have the newest version."
    printf '%s' "$version" > "$CONF/version"
    news "You already have the newest version, so nothing changed."
    if [ "$AUTO" = 0 ]; then sudo -n /usr/bin/systemctl restart pocket-tv || true; web; fi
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
    printf '%s' "$version" > "$CONF/version"
    news "The update worked, and you are running the newest version."
    say "Done. It's running. Next time, say \"Hey Poopsik, update yourself,\" or type:  tv-update"
    web
  else
    say "The new version didn't start, so I'm putting the old one back."
    journalctl -u pocket-tv -n 15 --no-pager -o cat 2>/dev/null | grep -v INFO > "$CONF/last-problem.txt" || true
    cp -p "$APP/previous/"* "$APP/"
    news "The update had a problem, so you are back on the version that worked."
    sudo -n /usr/bin/systemctl restart pocket-tv || true
    web
    cat "$CONF/last-problem.txt"; exit 1
  fi
}
main "$@"; exit
