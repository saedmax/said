#!/bin/bash
# One-time install on a Raspberry Pi 4. Run: sudo ./setup.sh
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
  echo "run with sudo: sudo ./setup.sh" >&2
  exit 1
fi

SRC_DIR=$(cd "$(dirname "$0")" && pwd)
INSTALL_DIR=/opt/pi-gamepad

if [ -f /boot/firmware/config.txt ]; then
  BOOT_CONFIG=/boot/firmware/config.txt
else
  BOOT_CONFIG=/boot/config.txt
fi

echo "1/4 enable USB gadget mode in $BOOT_CONFIG"
# Match the exact peripheral line: Bookworm's stock config.txt already has
# "dtoverlay=dwc2,dr_mode=host" under [cm5], which must not count as enabled.
GADGET_OVERLAY='dtoverlay=dwc2,dr_mode=peripheral'
if ! grep -qx "$GADGET_OVERLAY" "$BOOT_CONFIG"; then
  cp "$BOOT_CONFIG" "$BOOT_CONFIG.bak-before-pi-gamepad"
  printf '\n[all]\n%s\n' "$GADGET_OVERLAY" >> "$BOOT_CONFIG"
fi
grep -qx 'libcomposite' /etc/modules || echo 'libcomposite' >> /etc/modules

echo "2/4 install python3-evdev"
apt-get update
apt-get install -y python3-evdev

echo "3/4 copy files to $INSTALL_DIR"
mkdir -p "$INSTALL_DIR"
cp "$SRC_DIR"/{gadget.sh,kbm2pad.py,pad_logic.py,pad_source.py,webui.py,capture_dualsense.py,dualsense_descriptor.hex} "$INSTALL_DIR"/
mkdir -p "$INSTALL_DIR/web"
cp "$SRC_DIR"/web/index.html "$INSTALL_DIR/web/"
[ -f "$INSTALL_DIR/config.json" ] || cp "$SRC_DIR/config.json" "$INSTALL_DIR"/
chmod +x "$INSTALL_DIR/gadget.sh" "$INSTALL_DIR/kbm2pad.py"

echo "4/4 install services"
cp "$SRC_DIR"/systemd/*.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable pi-gamepad-gadget.service pi-gamepad.service

echo
echo "Done. Now: sudo reboot"
