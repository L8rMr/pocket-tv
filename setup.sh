#!/usr/bin/env bash
# Sets up the Pocket TV. Safe to run more than once.
set -euo pipefail
if [ "$(id -u)" = 0 ]; then echo "Run this without sudo. It asks for it when needed."; exit 1; fi
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP="$HOME/pocket-tv"
if [ "$SRC" != "$APP" ]; then
  mkdir -p "$APP"
  for f in $(cd "$SRC" && ls -- *.py *.sh *.txt *.dts web.html web.css web.js web-*.png web-*.woff2); do cp "$SRC/$f" "$APP/$f"; done
  [ -f "$APP/settings.ini" ] || cp "$SRC/settings.ini" "$APP/settings.ini"
fi
cd "$APP"

echo "== 1 of 5: Installing what it needs. This can take 20 minutes, and it looks frozen while it works. Do not type anything."
sudo apt-get update -qq
sudo apt-get install -y -qq python3-venv python3-picamera2 python3-pil python3-numpy python3-spidev \
  python3-gpiozero python3-lgpio alsa-utils device-tree-compiler fonts-dejavu-core
python3 -m venv --system-site-packages env
./env/bin/pip install -q "google-genai>=3,<4"

echo "== 2 of 5: Setting up the mic board and screen."
BOOT=/boot/firmware; [ -d "$BOOT/overlays" ] || BOOT=/boot
dtc -q -@ -I dts -O dtb -o /tmp/respeaker-2mic-v2_0.dtbo respeaker-2mic-v2_0-overlay.dts
sudo cp /tmp/respeaker-2mic-v2_0.dtbo "$BOOT/overlays/"
[ -f "$BOOT/config.txt.before-pocket-tv" ] || sudo cp "$BOOT/config.txt" "$BOOT/config.txt.before-pocket-tv"
if ! grep -q "^# Pocket TV" "$BOOT/config.txt"; then
  printf '\n[all]\n# Pocket TV\ndtparam=i2c_arm=on\ndtparam=spi=on\ndtoverlay=respeaker-2mic-v2_0\n' | sudo tee -a "$BOOT/config.txt" >/dev/null
fi
sudo usermod -aG spi,i2c,gpio,audio,video "$USER"

echo "== 3 of 5: Your Google key."
KEY="$HOME/.config/pocket-tv/key"
mkdir -p "$(dirname "$KEY")"; chmod 700 "$(dirname "$KEY")"
ask=y
if [ -s "$KEY" ]; then read -r -p "There's already a key saved. Replace it? (y/N) " ask; fi
if [[ "$ask" =~ ^[Yy] ]]; then
  while read -r -t 0.2 _; do :; done   # throw away anything typed while it was busy
  read -r -s -p "Paste the key from aistudio.google.com and press Enter. Nothing will show: " k; echo
  if [ -n "$k" ]; then (umask 077; printf '%s' "$k" > "$KEY"); echo "Saved on this Pi only."; else echo "Skipped."; fi
fi

cat > "$APP/volume.sh" <<'VOL'
#!/usr/bin/env bash
# The mic board starts out almost silent. These levels make the speaker easy to hear.
C="amixer -q -c seeed2micvoicec sset"
$C 'PCM' 127; $C 'Line' 7 unmute; $C 'Line DAC' 105 unmute; $C 'Left Line Mixer DACL1' on; $C 'PGA' 32
sudo alsactl store
VOL
echo "== 4 of 5: Making it start by itself when the Pi turns on."
sudo tee /etc/systemd/system/pocket-tv.service >/dev/null <<UNIT
[Unit]
Description=Pocket TV
After=sound.target network.target
[Service]
User=$USER
WorkingDirectory=$APP
ExecStart=$APP/env/bin/python $APP/tv.py
Restart=on-failure
RestartSec=5
[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl daemon-reload
sudo systemctl enable -q pocket-tv

echo "== 5 of 5: Done."
echo "Restart now with:   sudo reboot"
echo "Then add the wake phrase:  bash ~/pocket-tv/update.sh"
echo "Then set the volume:  bash ~/pocket-tv/volume.sh"
echo "Then test the parts: sudo systemctl stop pocket-tv; ~/pocket-tv/env/bin/python ~/pocket-tv/tv.py --test"
