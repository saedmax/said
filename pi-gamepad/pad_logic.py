"""Pure logic: turn keyboard/mouse state into a gamepad HID report.

No hardware access here, so it can be unit tested on any machine.
"""

import struct
from dataclasses import dataclass

BUTTON_BITS = {
    "A": 0, "B": 1, "X": 2, "Y": 3,
    "LB": 4, "RB": 5, "LT": 6, "RT": 7,
    "BACK": 8, "START": 9, "LS": 10, "RS": 11, "GUIDE": 12,
}
DPAD_ACTIONS = ("DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT")
STICK_ACTIONS = ("LEFT_UP", "LEFT_DOWN", "LEFT_LEFT", "LEFT_RIGHT")
SPECIAL_ACTIONS = ("PAUSE",)
ALL_ACTIONS = frozenset(BUTTON_BITS) | set(DPAD_ACTIONS) | set(STICK_ACTIONS) | set(SPECIAL_ACTIONS)

REPORT_LENGTH = 7
AXIS_MAX = 127
HAT_NEUTRAL = 0x0F
RECENTER_EPSILON = 0.01

# (vertical, horizontal) -> hat value; vertical -1 = up, horizontal 1 = right.
_HAT_TABLE = {
    (-1, 0): 0, (-1, 1): 1, (0, 1): 2, (1, 1): 3,
    (1, 0): 4, (1, -1): 5, (0, -1): 6, (-1, -1): 7,
}

NEUTRAL_REPORT = struct.pack("<HBbbbb", 0, HAT_NEUTRAL, 0, 0, 0, 0)


@dataclass(frozen=True)
class MouseSettings:
    sensitivity: float = 1.0
    full_speed: float = 2500.0  # mouse counts/second that give a full stick
    smoothing: float = 0.5      # 0 = raw, 0.9 = very smooth
    deadzone: float = 0.15      # skip the game's own stick deadzone


def clamp(value, low=-1.0, high=1.0):
    return max(low, min(high, value))


def axis_from_buttons(negative, positive):
    """Two opposite keys -> -1, 0 or 1. Both held cancel out."""
    return int(bool(positive)) - int(bool(negative))


def hat_value(up, down, left, right):
    key = (axis_from_buttons(up, down), axis_from_buttons(left, right))
    return _HAT_TABLE.get(key, HAT_NEUTRAL)


def to_axis(value):
    return round(clamp(value) * AXIS_MAX)


def pack_report(actions, right_stick):
    """actions: set of action names held. right_stick: (x, y) in -1..1."""
    buttons = 0
    for action in actions:
        if action in BUTTON_BITS:
            buttons |= 1 << BUTTON_BITS[action]
    hat = hat_value(*(name in actions for name in DPAD_ACTIONS))
    left_x = axis_from_buttons("LEFT_LEFT" in actions, "LEFT_RIGHT" in actions)
    left_y = axis_from_buttons("LEFT_UP" in actions, "LEFT_DOWN" in actions)
    right_x, right_y = right_stick
    return struct.pack(
        "<HBbbbb", buttons, hat,
        to_axis(left_x), to_axis(left_y), to_axis(right_x), to_axis(right_y),
    )


def apply_deadzone(value, deadzone):
    if abs(value) < RECENTER_EPSILON:
        return 0.0
    sign = 1.0 if value > 0 else -1.0
    return sign * (deadzone + (1.0 - deadzone) * min(abs(value), 1.0))


def mouse_step(previous, delta, dt, settings):
    """One tick of mouse -> right stick.

    previous: smoothed (x, y) from the last tick.
    delta: mouse (dx, dy) counts since the last tick.
    Returns (smoothed, stick_output).
    """
    if dt <= 0:
        raise ValueError("dt must be positive")
    smoothed = []
    output = []
    for prev, counts in zip(previous, delta):
        target = clamp(counts / dt / settings.full_speed * settings.sensitivity)
        value = prev * settings.smoothing + target * (1.0 - settings.smoothing)
        if abs(value) < RECENTER_EPSILON:
            value = 0.0
        smoothed.append(value)
        output.append(apply_deadzone(value, settings.deadzone))
    return tuple(smoothed), tuple(output)


def parse_config(raw):
    """Validate config dict -> (keymap {key_name: action}, MouseSettings)."""
    keys = raw.get("keys")
    if not isinstance(keys, dict) or not keys:
        raise ValueError("config needs a non-empty 'keys' object")
    keymap = {}
    for key_name, action in keys.items():
        if action not in ALL_ACTIONS:
            raise ValueError(f"unknown action '{action}' for key '{key_name}'")
        keymap[key_name] = action

    mouse_raw = raw.get("mouse", {})
    try:
        mouse = MouseSettings(**mouse_raw)
    except TypeError as exc:
        raise ValueError(f"bad 'mouse' settings: {exc}") from exc
    if mouse.full_speed <= 0 or mouse.sensitivity <= 0:
        raise ValueError("mouse full_speed and sensitivity must be positive")
    if not 0 <= mouse.smoothing < 1 or not 0 <= mouse.deadzone < 1:
        raise ValueError("mouse smoothing and deadzone must be in [0, 1)")
    return keymap, mouse
