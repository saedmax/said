#!/bin/bash
# Turn an Android tablet into a touch screen for Raspberry Pi 4.
# Pi does all processing; tablet only shows the desktop over VNC via USB tethering.
set -euo pipefail

RES="1280x800"               # tablet screen resolution
STATIC_IP="192.168.42.10/24" # fixed Pi address on USB tethering
CMDLINE="/boot/firmware/cmdline.txt"
[ -f "$CMDLINE" ] || CMDLINE="/boot/cmdline.txt"

echo "[1/4] Enable VNC server"
sudo raspi-config nonint do_vnc 0

echo "[2/4] Boot to desktop with auto-login"
sudo raspi-config nonint do_boot_behaviour B4

echo "[3/4] Virtual display ${RES} (works without HDMI)"
if ! grep -q "video=HDMI-A-1" "$CMDLINE"; then
  sudo sed -i "1 s/\$/ video=HDMI-A-1:${RES}@60D/" "$CMDLINE"
fi

echo "[4/4] USB tethering network with fixed IP ${STATIC_IP%/*}"
sudo nmcli connection delete tablet-usb >/dev/null 2>&1 || true
sudo nmcli connection add type ethernet ifname usb0 con-name tablet-usb \
  ipv4.method auto ipv4.addresses "$STATIC_IP" \
  ipv6.method ignore connection.autoconnect yes

echo "Done. Rebooting in 5 seconds..."
sleep 5
sudo reboot
