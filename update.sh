#!/usr/bin/env bash
# Gets the newest Pocket TV software and restarts it. Your key and settings stay as they are.
# Everything sits inside main() so that a half-finished download can't run.
set -euo pipefail
main() {
  if [ "$(id -u)" = 0 ]; then echo "Run this without sudo."; exit 1; fi
  APP="$HOME/pocket-tv"; TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
  [ -x "$APP/env/bin/python" ] || { echo "Run setup.sh first."; exit 1; }

  echo "== Getting the newest version."
  curl -fsSL --retry 3 https://github.com/L8rMr/pocket-tv/archive/refs/heads/main.tar.gz | tar xz -C "$TMP" --strip-components=1
  "$APP/env/bin/python" -m py_compile "$TMP/tv.py" "$TMP/screen.py" "$TMP/wake.py"

  if ! "$APP/env/bin/python" -c "import sherpa_onnx" 2>/dev/null; then
    echo "== Adding the wake phrase engine. This can take a few minutes."
    "$APP/env/bin/pip" install -q "sherpa-onnx==2.0.4"
  fi
  if [ ! -f "$APP/wake-model/tokens.txt" ]; then
    echo "== Getting the wake phrase model (33 MB)."
    local m=sherpa-onnx-kws-zipformer-zh-en-3M-2025-12-20 e=epoch-13-avg-2-chunk-16-left-64
    curl -fsSL --retry 3 -o "$TMP/m.tar.bz2" "https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/$m.tar.bz2"
    echo "68447f4fbc67e70eee3a93961f36e81e98f47aef73ce7e7ca00885c6cd3616a6  $TMP/m.tar.bz2" | sha256sum -c --quiet
    "$APP/env/bin/python" -c "import sys, tarfile; tarfile.open(sys.argv[1]).extractall(sys.argv[2], filter='data')" "$TMP/m.tar.bz2" "$TMP"
    rm -rf "$APP/wake-model.new"; mkdir "$APP/wake-model.new"
    cp "$TMP/$m/tokens.txt" "$TMP/$m/encoder-$e.int8.onnx" "$TMP/$m/decoder-$e.onnx" "$TMP/$m/joiner-$e.int8.onnx" "$APP/wake-model.new/"
    rm -rf "$APP/wake-model"; mv "$APP/wake-model.new" "$APP/wake-model"
  fi

  mkdir -p "$APP/previous"
  cp "$APP/tv.py" "$APP/screen.py" "$APP/previous/" 2>/dev/null || true
  for f in tv.py screen.py wake.py setup.sh update.sh READ_ME_FIRST.txt respeaker-2mic-v2_0-overlay.dts; do cp "$TMP/$f" "$APP/$f"; done

  # Add any new settings without touching the ones you changed
  "$APP/env/bin/python" - "$APP/settings.ini" "$TMP/settings.ini" <<'PY'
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

  sudo ln -sf "$APP/update.sh" /usr/local/bin/tv-update
  chmod +x "$APP/update.sh"
  echo "== Restarting. Give it about 30 seconds."
  sudo systemctl restart pocket-tv
  for _ in $(seq 45); do
    if journalctl -u pocket-tv --since "-60s" --no-pager -o cat 2>/dev/null | grep -qE '^Ready|^Listening for'; then sleep 3; break; fi
    sleep 1
  done
  journalctl -u pocket-tv -n 25 --no-pager -o cat | grep -vE "INFO|systemd" | tail -4
  echo "== Done. Next time, just type:  tv-update"
}
main "$@"
