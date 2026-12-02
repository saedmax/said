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

# DualSense-shaped descriptor. Input report 0x01 is 64 bytes:
# id, LX LY RX RY L2 R2, counter, hat + 15 buttons + 13 pad bits, 52 vendor bytes.
# Output 0x02 (rumble/LEDs) and features 0x05/0x09/0x20 exist because Steam asks for them.
printf '%b' \
'\x05\x01\x09\x05\xa1\x01\x85\x01'\
'\x09\x30\x09\x31\x09\x32\x09\x35\x09\x33\x09\x34\x15\x00\x26\xff\x00\x75\x08\x95\x06\x81\x02'\
'\x06\x00\xff\x09\x20\x95\x01\x81\x02'\
'\x05\x01\x09\x39\x15\x00\x25\x07\x35\x00\x46\x3b\x01\x65\x14\x75\x04\x95\x01\x81\x42'\
'\x65\x00\x45\x00'\
'\x05\x09\x19\x01\x29\x0f\x15\x00\x25\x01\x75\x01\x95\x0f\x81\x02'\
'\x06\x00\xff\x09\x21\x95\x0d\x81\x02'\
'\x09\x22\x15\x00\x26\xff\x00\x75\x08\x95\x34\x81\x02'\
'\x85\x02\x09\x23\x95\x2f\x91\x02'\
'\x85\x05\x09\x33\x95\x28\xb1\x02'\
'\x85\x09\x09\x24\x95\x13\xb1\x02'\
'\x85\x20\x09\x26\x95\x3f\xb1\x02'\
'\xc0' > functions/hid.usb0/report_desc

ln -s functions/hid.usb0 configs/c.1/

UDC_NAME=$(ls /sys/class/udc | head -n1)
if [ -z "$UDC_NAME" ]; then
  echo "no USB device controller found: is dtoverlay=dwc2 enabled and did you reboot?" >&2
  exit 1
fi
echo "$UDC_NAME" > UDC
echo "gadget ready on $UDC_NAME"
