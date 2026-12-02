#!/usr/bin/env python3
"""Copy a real DualSense's feature reports so the Pi can answer like it.

Plug the PS5 controller into a USB-A port on the Pi, then run:
    sudo python3 capture_dualsense.py /opt/pi-gamepad/dualsense_features.json
    sudo systemctl restart pi-gamepad

The file holds your controller's calibration, serial/MAC and firmware info,
so it stays on the Pi and is not committed to git.
"""

import fcntl
import glob
import json
import os
import sys
from pathlib import Path

DUALSENSE_HID_ID = "0000054C:00000CE6"
# Feature reports Steam / SDL read from a DualSense: id -> size including the id.
FEATURES = {0x05: 41, 0x09: 20, 0x20: 64}


def hidiocgfeature(size):
    return (3 << 30) | (size << 16) | (ord("H") << 8) | 0x07


def find_dualsense():
    for sys_path in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        uevent = Path(sys_path, "device", "uevent").read_text()
        if DUALSENSE_HID_ID in uevent.upper():
            return "/dev/" + os.path.basename(sys_path)
    return None


def read_features(device):
    fd = os.open(device, os.O_RDWR)
    try:
        reports = {}
        for report_id, size in FEATURES.items():
            buf = bytearray([report_id] + [0] * (size - 1))
            length = fcntl.ioctl(fd, hidiocgfeature(size), buf, True)
            reports[f"{report_id:02x}"] = bytes(buf[:length]).hex()
        return reports
    finally:
        os.close(fd)


def main():
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    device = find_dualsense()
    if device is None:
        print("no DualSense found: plug it into the Pi with a data cable", file=sys.stderr)
        return 1
    try:
        reports = read_features(device)
    except OSError as exc:
        print(f"cannot read {device}: {exc} (run with sudo)", file=sys.stderr)
        return 1
    Path(sys.argv[1]).write_text(json.dumps(reports, indent=2) + "\n", encoding="utf-8")
    print(f"saved {len(reports)} feature reports from {device} to {sys.argv[1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
