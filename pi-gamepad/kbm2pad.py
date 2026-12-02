#!/usr/bin/env python3
"""Read keyboard + mouse on the Pi, send gamepad reports to the PC.

Runs on a Raspberry Pi 4 in USB gadget mode (/dev/hidg0).
"""

import errno
import json
import logging
import os
import selectors
import sys
import time
from pathlib import Path

import evdev
from evdev import ecodes

from pad_logic import NEUTRAL_REPORT, mouse_step, pack_report, parse_config

HID_DEVICE = "/dev/hidg0"
CONFIG_PATH = Path(__file__).with_name("config.json")
TICK_SECONDS = 0.004          # 250 reports/second
RESCAN_SECONDS = 2.0          # look for newly plugged devices
LOG = logging.getLogger("kbm2pad")


def load_keymap(path):
    with open(path, encoding="utf-8") as handle:
        keymap_by_name, mouse = parse_config(json.load(handle))
    keymap = {}
    for name, action in keymap_by_name.items():
        code = ecodes.ecodes.get(name)
        if code is None:
            raise ValueError(f"unknown key name '{name}' in {path}")
        keymap[code] = action
    return keymap, mouse


def is_input_we_want(device):
    caps = device.capabilities()
    keys = caps.get(ecodes.EV_KEY, [])
    rels = caps.get(ecodes.EV_REL, [])
    is_keyboard = ecodes.KEY_A in keys and ecodes.KEY_SPACE in keys
    is_mouse = ecodes.REL_X in rels and ecodes.BTN_LEFT in keys
    return is_keyboard or is_mouse


class Bridge:
    def __init__(self, keymap, mouse_settings, hid_fd):
        self.keymap = keymap
        self.mouse_settings = mouse_settings
        self.hid_fd = hid_fd
        self.selector = selectors.DefaultSelector()
        self.devices = {}
        self.held = set()
        self.mouse_delta = [0, 0]
        self.smoothed = (0.0, 0.0)
        self.paused = False
        self.last_report = None
        self.host_ready = True

    def rescan(self):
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

    def read_ready(self, timeout):
        for key, _ in self.selector.select(timeout):
            device = key.fileobj
            try:
                for event in device.read():
                    self.handle_event(event)
            except OSError:
                self.drop(device)

    def build_report(self):
        delta = tuple(self.mouse_delta)
        self.mouse_delta = [0, 0]
        self.smoothed, right_stick = mouse_step(
            self.smoothed, delta, TICK_SECONDS, self.mouse_settings
        )
        if self.paused:
            return NEUTRAL_REPORT
        return pack_report(self.held, right_stick)

    def send(self, report):
        if report == self.last_report:
            return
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
        self.last_report = report

    def run(self):
        next_tick = time.monotonic()
        next_rescan = 0.0
        while True:
            now = time.monotonic()
            if now >= next_rescan:
                self.rescan()
                next_rescan = now + RESCAN_SECONDS
            self.read_ready(max(0.0, next_tick - now))
            if time.monotonic() >= next_tick:
                self.send(self.build_report())
                next_tick += TICK_SECONDS
                if next_tick < time.monotonic():
                    next_tick = time.monotonic() + TICK_SECONDS


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    config_path = Path(sys.argv[1]) if len(sys.argv) > 1 else CONFIG_PATH
    try:
        keymap, mouse_settings = load_keymap(config_path)
    except (OSError, ValueError) as exc:
        LOG.error("config error: %s", exc)
        return 1
    try:
        hid_fd = os.open(HID_DEVICE, os.O_WRONLY | os.O_NONBLOCK)
    except OSError as exc:
        LOG.error("cannot open %s (is the gadget set up?): %s", HID_DEVICE, exc)
        return 1
    try:
        Bridge(keymap, mouse_settings, hid_fd).run()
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
