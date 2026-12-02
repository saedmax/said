#!/usr/bin/env python3
"""Read keyboard + mouse on the Pi, send gamepad reports to the PC.

Runs on a Raspberry Pi 4 in USB gadget mode (/dev/hidg0).
"""

import errno
import fcntl
import json
import logging
import os
import selectors
import sys
import time
from collections import namedtuple
from pathlib import Path

import evdev
from evdev import ecodes

from pad_logic import (
    GET_REPORT_STRUCT, NEUTRAL_REPORT, decode_report, filter_pad_sticks, merge_reports,
    mouse_step, pack_get_report, pack_report, parse_config, parse_feature_reports,
    parse_pad_settings, parse_rumble,
)
from pad_source import PadSource, find_hidraw
from webui import start_web_ui

HID_DEVICE = "/dev/hidg0"
CONFIG_PATH = Path(__file__).with_name("config.json")
FEATURES_PATH = Path(__file__).with_name("dualsense_features.json")
# _IOW('g', 0x42, struct usb_hidg_report) from <linux/usb/g_hid.h>
GADGET_HID_WRITE_GET_REPORT = (1 << 30) | (GET_REPORT_STRUCT.size << 16) | (ord("g") << 8) | 0x42
TICK_SECONDS = 0.004          # 250 reports/second
RESCAN_SECONDS = 2.0          # look for newly plugged devices
KEEPALIVE_SECONDS = 0.1       # resend an unchanged state so the PC sees a live pad
HOST_OUTPUT_MAX = 64          # rumble/LED reports from the PC; read and dropped
LOG = logging.getLogger("kbm2pad")
Settings = namedtuple("Settings", "keymap mouse pad")


def keymap_from_config(raw):
    """Validated config dict -> Settings. Raises ValueError."""
    keymap_by_name, mouse = parse_config(raw)
    keymap = {}
    for name, action in keymap_by_name.items():
        code = ecodes.ecodes.get(name)
        if not isinstance(code, int):
            raise ValueError(f"unknown key name '{name}'")
        keymap[code] = action
    return Settings(keymap, mouse, parse_pad_settings(raw))


def load_keymap(path):
    with open(path, encoding="utf-8") as handle:
        return keymap_from_config(json.load(handle))


def preload_feature_reports(hid_fd, path):
    """Give the kernel standing answers for the PC's GET_REPORT requests.

    Without them the gadget answers zeros (no calibration, no serial).
    """
    if not path.exists():
        LOG.info("no %s: feature reports will read as zeros "
                 "(run capture_dualsense.py with your PS5 pad plugged in)", path.name)
        return 0
    try:
        with open(path, encoding="utf-8") as handle:
            reports = parse_feature_reports(json.load(handle))
    except (OSError, ValueError) as exc:
        LOG.warning("ignoring %s: %s", path, exc)
        return 0
    loaded = 0
    for report_id, data in reports.items():
        try:
            fcntl.ioctl(hid_fd, GADGET_HID_WRITE_GET_REPORT, pack_get_report(report_id, data))
            loaded += 1
        except OSError as exc:
            LOG.warning("kernel refused feature report 0x%02x: %s", report_id, exc)
    LOG.info("loaded %d feature reports from %s", loaded, path.name)
    return loaded


def is_input_we_want(device):
    caps = device.capabilities()
    keys = caps.get(ecodes.EV_KEY, [])
    rels = caps.get(ecodes.EV_REL, [])
    is_keyboard = ecodes.KEY_A in keys and ecodes.KEY_SPACE in keys
    is_mouse = ecodes.REL_X in rels and ecodes.BTN_LEFT in keys
    return is_keyboard or is_mouse


class Bridge:
    def __init__(self, settings, hid_fd):
        self.keymap, self.mouse_settings, self.pad_settings = settings
        self.hid_fd = hid_fd
        self.selector = selectors.DefaultSelector()
        self.devices = {}
        self.held = set()
        self.mouse_delta = [0, 0]
        self.smoothed = (0.0, 0.0)
        self.paused = False
        self.last_state = None
        self.last_sent_at = 0.0
        self.sequence = 0
        self.host_ready = True
        self.pad = None
        self.last_report = None
        self.pending_settings = None   # set by the web page thread, applied in run()
        self.selector.register(hid_fd, selectors.EVENT_READ)

    def request_settings(self, settings):
        self.pending_settings = settings

    def apply_pending_settings(self):
        pending, self.pending_settings = self.pending_settings, None
        if pending is None:
            return
        self.keymap, self.mouse_settings, self.pad_settings = pending
        self.held.clear()
        LOG.info("settings updated from the web page")

    def snapshot(self):
        """Read-only view for the web page (called from another thread)."""
        return {
            "report": decode_report(self.last_report),
            "pad_raw": decode_report(self.pad.report if self.pad is not None else None),
            "pc_connected": self.host_ready,
            "pad_connected": self.pad is not None,
            "paused": self.paused,
            "devices": sorted(device.name for device in list(self.devices.values())),
        }

    def rescan_pad(self):
        if self.pad is not None:
            return
        path = find_hidraw()
        if path is None:
            return
        try:
            self.pad = PadSource(path)
        except OSError as exc:
            LOG.warning("cannot open PS5 pad %s: %s", path, exc)
            return
        self.selector.register(self.pad, selectors.EVENT_READ)

    def drop_pad(self):
        LOG.info("PS5 pad gone")
        self.selector.unregister(self.pad)
        self.pad.close()
        self.pad = None

    def rescan(self):
        self.rescan_pad()
        for path in evdev.list_devices():
            if path in self.devices:
                continue
            try:
                device = evdev.InputDevice(path)
                if not is_input_we_want(device):
                    device.close()
                    continue
                device.grab()
            except OSError as exc:
                LOG.warning("cannot open %s: %s", path, exc)
                continue
            self.devices[path] = device
            self.selector.register(device, selectors.EVENT_READ)
            LOG.info("using %s (%s)", device.name, path)

    def drop(self, device):
        LOG.info("device gone: %s", device.path)
        self.selector.unregister(device)
        self.devices.pop(device.path, None)
        self.held.clear()

    def handle_event(self, event):
        if event.type == ecodes.EV_REL:
            if event.code == ecodes.REL_X:
                self.mouse_delta[0] += event.value
            elif event.code == ecodes.REL_Y:
                self.mouse_delta[1] += event.value
            return
        if event.type != ecodes.EV_KEY or event.value == 2:  # ignore auto-repeat
            return
        action = self.keymap.get(event.code)
        if action is None:
            return
        if action == "PAUSE":
            if event.value == 1:
                self.paused = not self.paused
                LOG.info("paused" if self.paused else "resumed")
            return
        if event.value == 1:
            self.held.add(action)
        else:
            self.held.discard(action)

    def drain_host_output(self):
        """Read the PC's LED/rumble output reports; pass rumble on to the real pad."""
        try:
            data = os.read(self.hid_fd, HOST_OUTPUT_MAX)
        except (BlockingIOError, InterruptedError):
            return
        except OSError as exc:
            if exc.errno not in (errno.ESHUTDOWN, errno.EPIPE, errno.EAGAIN):
                raise
            return
        rumble = parse_rumble(data)
        if rumble is not None and self.pad is not None:
            self.pad.rumble(*rumble)

    def read_ready(self, timeout):
        for key, _ in self.selector.select(timeout):
            if key.fileobj == self.hid_fd:
                self.drain_host_output()
                continue
            if key.fileobj is self.pad:
                try:
                    self.pad.read()
                except OSError:
                    self.drop_pad()
                continue
            device = key.fileobj
            try:
                for event in device.read():
                    self.handle_event(event)
            except OSError:
                self.drop(device)

    def build_state(self):
        """State without the counter: (actions, right_stick, real pad report or None).

        F12 pause only silences keyboard/mouse; a real pad keeps working.
        """
        delta = tuple(self.mouse_delta)
        self.mouse_delta = [0, 0]
        self.smoothed, right_stick = mouse_step(
            self.smoothed, delta, TICK_SECONDS, self.mouse_settings
        )
        raw_pad = self.pad.report if self.pad is not None else None
        pad_report = filter_pad_sticks(raw_pad, self.pad_settings)
        if self.paused:
            return frozenset(), (0.0, 0.0), pad_report
        return frozenset(self.held), right_stick, pad_report

    def send(self, state):
        now = time.monotonic()
        if state == self.last_state and now - self.last_sent_at < KEEPALIVE_SECONDS:
            return
        actions, right_stick, pad_report = state
        report = merge_reports(pad_report, pack_report(actions, right_stick, self.sequence))
        self.last_report = report
        try:
            os.write(self.hid_fd, report)
        except BlockingIOError:
            return  # PC not reading right now; try next tick
        except OSError as exc:
            if exc.errno in (errno.ESHUTDOWN, errno.EPIPE, errno.EAGAIN):
                if self.host_ready:
                    LOG.warning("PC not connected yet (%s)", exc.strerror)
                self.host_ready = False
                return
            raise
        if not self.host_ready:
            LOG.info("PC connected")
        self.host_ready = True
        self.last_state = state
        self.last_sent_at = now
        self.sequence = (self.sequence + 1) % 256

    def run(self):
        next_tick = time.monotonic()
        next_rescan = 0.0
        while True:
            self.apply_pending_settings()
            now = time.monotonic()
            if now >= next_rescan:
                self.rescan()
                next_rescan = now + RESCAN_SECONDS
            self.read_ready(max(0.0, next_tick - now))
            if time.monotonic() >= next_tick:
                self.send(self.build_state())
                next_tick += TICK_SECONDS
                if next_tick < time.monotonic():
                    next_tick = time.monotonic() + TICK_SECONDS


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    config_path = Path(sys.argv[1]) if len(sys.argv) > 1 else CONFIG_PATH
    try:
        settings = load_keymap(config_path)
    except (OSError, ValueError) as exc:
        LOG.error("config error: %s", exc)
        return 1
    try:
        hid_fd = os.open(HID_DEVICE, os.O_RDWR | os.O_NONBLOCK)
    except OSError as exc:
        LOG.error("cannot open %s (is the gadget set up?): %s", HID_DEVICE, exc)
        return 1
    preload_feature_reports(hid_fd, FEATURES_PATH)
    bridge = Bridge(settings, hid_fd)
    start_web_ui(bridge, config_path, keymap_from_config)
    try:
        bridge.run()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            os.write(hid_fd, NEUTRAL_REPORT)
        except OSError:
            pass
        os.close(hid_fd)
    return 0


if __name__ == "__main__":
    sys.exit(main())
