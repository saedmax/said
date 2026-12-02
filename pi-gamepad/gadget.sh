#!/bin/bash
# Make the Pi show up on the PC as a USB gamepad (/dev/hidg0).
set -euo pipefail

GADGET=/sys/kernel/config/usb_gadget/pi_gamepad
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
DESCRIPTOR_HEX="$SCRIPT_DIR/dualsense_descriptor.hex"   # copied from a real DualSense

if [ ! -s "$DESCRIPTOR_HEX" ]; then
  echo "missing $DESCRIPTOR_HEX" >&2
  exit 1
fi

modprobe libcomposite
mountpoint -q /sys/kernel/config || mount -t configfs none /sys/kernel/config

if [ -d "$GADGET" ]; then
  echo "gadget already set up"
  exit 0
fi

mkdir -p "$GADGET"
cd "$GADGET"

# DualSense USB ids, so Steam / SDL games treat the Pi as a PS5 controller.
echo 0x054c > idVendor
echo 0x0ce6 > idProduct
echo 0x0100 > bcdDevice
echo 0x0200 > bcdUSB

mkdir -p strings/0x409
echo "000000002"  > strings/0x409/serialnumber
echo "Raspberry Pi" > strings/0x409/manufacturer
echo "Pi Gamepad (DualSense mode)" > strings/0x409/product

mkdir -p configs/c.1/strings/0x409
echo "Gamepad" > configs/c.1/strings/0x409/configuration
echo 100 > configs/c.1/MaxPower

mkdir -p functions/hid.usb0
echo 0 > functions/hid.usb0/protocol
echo 0 > functions/hid.usb0/subclass
echo 64 > functions/hid.usb0/report_length

# The real DualSense USB report descriptor (289 bytes), byte for byte.
# Input report 0x01 is 64 bytes; output 0x02 is rumble/LEDs; the rest are
# feature reports that kbm2pad answers from dualsense_features.json.
python3 -c 'import sys; sys.stdout.buffer.write(bytes.fromhex(open(sys.argv[1]).read()))' \
  "$DESCRIPTOR_HEX" > functions/hid.usb0/report_desc

ln -s functions/hid.usb0 configs/c.1/

UDC_NAME=$(ls /sys/class/udc | head -n1)
if [ -z "$UDC_NAME" ]; then
  echo "no USB device controller found: is dtoverlay=dwc2 enabled and did you reboot?" >&2
  exit 1
fi
echo "$UDC_NAME" > UDC
echo "gadget ready on $UDC_NAME"
