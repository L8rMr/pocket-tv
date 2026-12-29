POCKET TV: SETUP

Not yet tested on a real Pi. The logic passed tests with a pretend mic, speaker, camera, and Gemini.

1. MAKE THE CARD (on your Mac)
   Get Raspberry Pi Imager from raspberrypi.com. Choose Raspberry Pi 3, then
   "Raspberry Pi OS (64-bit)". This erases the card.
   In its settings: name it pockettv, set the username alen and a password, enter your Wi-Fi or iPhone hotspot,
   and turn on SSH. Use a 2.4 GHz network. On an iPhone hotspot, turn on
   Maximize Compatibility.
   When it finishes, take the card out, put it back in, and drag this whole
   "pocket-tv" folder onto the drive called "bootfs".

2. CONNECT THE PARTS, WITH THE POWER UNPLUGGED
   Follow the bench guide. Test the plug-in parts before you solder.

3. SET IT UP
   Turn on the Pi and wait 3 minutes. In Terminal on your Mac:
      ssh alen@pockettv.local
      bash /boot/firmware/pocket-tv/setup.sh
   It asks for a Gemini key from aistudio.google.com. Paste it only there.
   Set a spending limit in Google's billing page first. This is billed
   separately from Gemini Pro.
   Then:  sudo reboot

4. TEST EACH PART (no internet, no cost)
      sudo systemctl stop pocket-tv
      ~/pocket-tv/env/bin/python ~/pocket-tv/tv.py --test

5. USE IT
   Hold the button, ask your question while pointing the camera, and let go.
   The mic and camera are only on while you hold it, and the screen shows REC.
   Each question sends your voice and about one picture a second to Google.
   Tap the button once to stay on, and tap again to stop. While it stays on, it
   sends sound and pictures to Google the whole time.

IF SOMETHING'S WRONG
   No sound, or too quiet:  alsamixer   (press F6, pick seeed2micvoicec, raise the levels)
   See the error:           journalctl -u pocket-tv -n 30
   Undo the settings:       sudo cp /boot/firmware/config.txt.before-pocket-tv /boot/firmware/config.txt
