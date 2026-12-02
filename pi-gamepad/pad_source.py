"""A real DualSense plugged into (or paired with) the Pi.

Reads its raw input reports from hidraw so gyro, touchpad and battery pass
through untouched, and plays the PC's rumble on it through evdev.
"""

import glob
import logging
import os
from pathlib import Path

import evdev
from evdev import ecodes, ff

from pad_logic import pad_report_from_raw

LOG = logging.getLogger("kbm2pad.pad")
SONY_VENDOR = "054C"
DUALSENSE_PRODUCT = "0CE6"
RAW_READ_SIZE = 128
RUMBLE_MS = 2000              # the PC refreshes rumble well before this ends


def find_hidraw():
    for sys_path in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        uevent = Path(sys_path, "device", "uevent").read_text().upper()
        hid_id = next((line for line in uevent.splitlines() if line.startswith("HID_ID=")), "")
        if SONY_VENDOR in hid_id and DUALSENSE_PRODUCT in hid_id:
            return "/dev/" + os.path.basename(sys_path)
    return None


def find_rumble_device():
    """The pad's gamepad evdev node (the one with force feedback)."""
    for path in evdev.list_devices():
        device = evdev.InputDevice(path)
        if "DualSense" in device.name and ecodes.EV_FF in device.capabilities():
            return device
        device.close()
    return None


class Rumbler:
    def __init__(self, device):
        self.device = device
        self.effect_id = -1
        self.last = None

    def play(self, strong, weak):
        if (strong, weak) == self.last:
            return
        self.last = (strong, weak)
        try:
            if strong == 0 and weak == 0:
                if self.effect_id >= 0:
                    self.device.write(ecodes.EV_FF, self.effect_id, 0)
                return
            effect = ff.Effect(
                ecodes.FF_RUMBLE, self.effect_id, 0,
                ff.Trigger(0, 0), ff.Replay(RUMBLE_MS, 0),
                ff.EffectType(ff_rumble_effect=ff.Rumble(strong_magnitude=strong,
                                                          weak_magnitude=weak)),
            )
            self.effect_id = self.device.upload_effect(effect)
            self.device.write(ecodes.EV_FF, self.effect_id, 1)
        except OSError as exc:
            LOG.warning("rumble failed: %s", exc)

    def close(self):
        try:
            if self.effect_id >= 0:
                self.device.erase_effect(self.effect_id)
        except OSError:
            pass
        self.device.close()


class PadSource:
    """Holds the latest report from the real pad, if one is connected."""

    def __init__(self, hidraw_path):
        self.path = hidraw_path
        self.fd = os.open(hidraw_path, os.O_RDONLY | os.O_NONBLOCK)
        self.report = None
        rumble_device = find_rumble_device()
        self.rumbler = Rumbler(rumble_device) if rumble_device else None
        LOG.info("PS5 pad found on %s (rumble %s)", hidraw_path,
                 "on" if self.rumbler else "off")

    def fileno(self):
        return self.fd

    def read(self):
        """Read one raw report. Raises OSError when the pad goes away."""
        try:
            raw = os.read(self.fd, RAW_READ_SIZE)
        except BlockingIOError:
            return
        report = pad_report_from_raw(raw)
        if report is not None:
            self.report = report

    def rumble(self, strong, weak):
        if self.rumbler:
            self.rumbler.play(strong, weak)

    def close(self):
        if self.rumbler:
            self.rumbler.close()
        os.close(self.fd)
