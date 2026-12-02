#!/bin/bash
# Make the Pi show up on the PC as a USB gamepad (/dev/hidg0).
set -euo pipefail

GADGET=/sys/kernel/config/usb_gadget/pi_gamepad

modprobe libcomposite
mountpoint -q /sys/kernel/config || mount -t configfs none /sys/kernel/config

if [ -d "$GADGET" ]; then
  echo "gadget already set up"
  exit 0
fi

mkdir -p "$GADGET"
cd "$GADGET"

echo 0x1d6b > idVendor    # Linux Foundation
echo 0x0104 > idProduct   # Multifunction Composite Gadget
echo 0x0100 > bcdDevice
echo 0x0200 > bcdUSB

mkdir -p strings/0x409
echo "000000001"  > strings/0x409/serialnumber
echo "Raspberry Pi" > strings/0x409/manufacturer
echo "Pi Gamepad" > strings/0x409/product

mkdir -p configs/c.1/strings/0x409
echo "Gamepad" > configs/c.1/strings/0x409/configuration
echo 100 > configs/c.1/MaxPower

mkdir -p functions/hid.usb0
echo 0 > functions/hid.usb0/protocol
echo 0 > functions/hid.usb0/subclass
echo 7 > functions/hid.usb0/report_length

# Gamepad: 16 buttons, 1 hat (D-pad), 4 axes (LX, LY, RX, RY), 7 bytes total.
printf '%b' \
'\x05\x01\x09\x05\xa1\x01'\
'\x05\x09\x19\x01\x29\x10\x15\x00\x25\x01\x75\x01\x95\x10\x81\x02'\
'\x05\x01\x09\x39\x15\x00\x25\x07\x35\x00\x46\x3b\x01\x65\x14\x75\x04\x95\x01\x81\x42'\
'\x65\x00\x75\x04\x95\x01\x81\x03'\
'\x09\x30\x09\x31\x09\x32\x09\x35\x15\x81\x25\x7f\x75\x08\x95\x04\x81\x02'\
'\xc0' > functions/hid.usb0/report_desc

ln -s functions/hid.usb0 configs/c.1/

UDC_NAME=$(ls /sys/class/udc | head -n1)
if [ -z "$UDC_NAME" ]; then
  echo "no USB device controller found: is dtoverlay=dwc2 enabled and did you reboot?" >&2
  exit 1
fi
echo "$UDC_NAME" > UDC
echo "gadget ready on $UDC_NAME"
