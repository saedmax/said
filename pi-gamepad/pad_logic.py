"""Pure logic: turn keyboard/mouse state into a DualSense USB input report.

No hardware access here, so it can be unit tested on any machine.
The report layout follows the DualSense (PS5) USB input report 0x01,
which Steam and SDL read by byte offset.
"""

import struct
from dataclasses import dataclass

# Action names stay Xbox-style (config.json uses them); values are
# (byte offset in the report, bit). A=Cross, B=Circle, X=Square, Y=Triangle.
BUTTON_BITS = {
    "X": (8, 4), "A": (8, 5), "B": (8, 6), "Y": (8, 7),
    "LB": (9, 0), "RB": (9, 1), "LT": (9, 2), "RT": (9, 3),
    "BACK": (9, 4), "START": (9, 5), "LS": (9, 6), "RS": (9, 7),
    "GUIDE": (10, 0),
}
DPAD_ACTIONS = ("DPAD_UP", "DPAD_DOWN", "DPAD_LEFT", "DPAD_RIGHT")
STICK_ACTIONS = ("LEFT_UP", "LEFT_DOWN", "LEFT_LEFT", "LEFT_RIGHT")
SPECIAL_ACTIONS = ("PAUSE",)
ALL_ACTIONS = frozenset(BUTTON_BITS) | set(DPAD_ACTIONS) | set(STICK_ACTIONS) | set(SPECIAL_ACTIONS)

REPORT_ID = 0x01
REPORT_LENGTH = 64            # including the report id byte
OFFSET_LX, OFFSET_LY, OFFSET_RX, OFFSET_RY = 1, 2, 3, 4
OFFSET_L2, OFFSET_R2, OFFSET_SEQ = 5, 6, 7
OFFSET_HAT = 8                # low nibble of the first button byte
OFFSET_TOUCH = (33, 37)       # contact bytes; bit 7 set = finger not down
OFFSET_BATTERY = 53
NO_TOUCH = 0x80
BATTERY_FULL = 0x2A           # status "full" + level 10
AXIS_CENTER = 128
TRIGGER_FULL = 255
HAT_NEUTRAL = 8
RECENTER_EPSILON = 0.01

# (vertical, horizontal) -> hat value; vertical -1 = up, horizontal 1 = right.
_HAT_TABLE = {
    (-1, 0): 0, (-1, 1): 1, (0, 1): 2, (1, 1): 3,
    (1, 0): 4, (1, -1): 5, (0, -1): 6, (-1, -1): 7,
}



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
    """-1..1 -> 0..255 with 128 as centre (DualSense axes are unsigned)."""
    return min(255, int(AXIS_CENTER + clamp(value) * 127.5))


def pack_report(actions, right_stick, sequence=0):
    """actions: set of action names held. right_stick: (x, y) in -1..1.

    Returns the 64-byte DualSense USB input report (report id included).
    """
    report = bytearray(REPORT_LENGTH)
    report[0] = REPORT_ID
    left_x = axis_from_buttons("LEFT_LEFT" in actions, "LEFT_RIGHT" in actions)
    left_y = axis_from_buttons("LEFT_UP" in actions, "LEFT_DOWN" in actions)
    right_x, right_y = right_stick
    report[OFFSET_LX] = to_axis(left_x)
    report[OFFSET_LY] = to_axis(left_y)
    report[OFFSET_RX] = to_axis(right_x)
    report[OFFSET_RY] = to_axis(right_y)
    report[OFFSET_L2] = TRIGGER_FULL if "LT" in actions else 0
    report[OFFSET_R2] = TRIGGER_FULL if "RT" in actions else 0
    report[OFFSET_SEQ] = sequence % 256
    report[OFFSET_HAT] = hat_value(*(name in actions for name in DPAD_ACTIONS))
    for action in actions:
        if action in BUTTON_BITS:
            offset, bit = BUTTON_BITS[action]
            report[offset] |= 1 << bit
    for offset in OFFSET_TOUCH:
        report[offset] = NO_TOUCH
    report[OFFSET_BATTERY] = BATTERY_FULL
    return bytes(report)


NEUTRAL_REPORT = pack_report(frozenset(), (0.0, 0.0))

BT_REPORT_ID = 0x31          # full Bluetooth input report: id, tag, then the USB layout
OUTPUT_REPORT_ID = 0x02
RUMBLE_FLAGS = 0x03           # valid_flag0: compatible vibration | haptics select
AXIS_OFFSETS = (OFFSET_LX, OFFSET_LY, OFFSET_RX, OFFSET_RY)


def pad_report_from_raw(raw):
    """A real DualSense's hidraw input -> 64-byte USB-layout report, or None."""
    if len(raw) >= REPORT_LENGTH and raw[0] == REPORT_ID:
        return bytes(raw[:REPORT_LENGTH])
    if len(raw) >= REPORT_LENGTH + 1 and raw[0] == BT_REPORT_ID:
        return bytes([REPORT_ID]) + bytes(raw[2:REPORT_LENGTH + 1])
    return None


def merge_reports(pad_report, keyboard_report):
    """Real pad + keyboard/mouse -> one report.

    Sticks: per axis, whichever is further from centre. Triggers: the max.
    Buttons: combined. D-pad: keyboard when pressed, else pad.
    Gyro, touchpad and battery come from the pad; the counter from the keyboard side.
    """
    if pad_report is None:
        return keyboard_report
    merged = bytearray(pad_report)
    for offset in AXIS_OFFSETS:
        pad_value, key_value = pad_report[offset], keyboard_report[offset]
        if abs(key_value - AXIS_CENTER) > abs(pad_value - AXIS_CENTER):
            merged[offset] = key_value
    for offset in (OFFSET_L2, OFFSET_R2):
        merged[offset] = max(pad_report[offset], keyboard_report[offset])
    merged[OFFSET_SEQ] = keyboard_report[OFFSET_SEQ]
    key_hat = keyboard_report[OFFSET_HAT] & 0x0F
    hat = key_hat if key_hat != HAT_NEUTRAL else pad_report[OFFSET_HAT] & 0x0F
    face = (pad_report[OFFSET_HAT] | keyboard_report[OFFSET_HAT]) & 0xF0
    merged[OFFSET_HAT] = face | hat
    for offset in (9, 10):
        merged[offset] = pad_report[offset] | keyboard_report[offset]
    return bytes(merged)


@dataclass(frozen=True)
class PadSettings:
    """How the real PS5 pad's sticks are used (for worn sticks that drift)."""
    left_deadzone: float = 0.1    # 0..1 of full tilt that counts as "not touched"
    right_deadzone: float = 0.1
    use_left_stick: bool = True
    use_right_stick: bool = True


def parse_pad_settings(raw):
    pad_raw = raw.get("pad", {})
    if not isinstance(pad_raw, dict):
        raise ValueError("'pad' must be an object")
    try:
        pad = PadSettings(**pad_raw)
    except TypeError as exc:
        raise ValueError(f"bad 'pad' settings: {exc}") from exc
    if not all(isinstance(v, bool) for v in (pad.use_left_stick, pad.use_right_stick)):
        raise ValueError("pad use_left_stick / use_right_stick must be true or false")
    if not all(isinstance(v, (int, float)) and 0 <= v < 1
               for v in (pad.left_deadzone, pad.right_deadzone)):
        raise ValueError("pad deadzones must be numbers in [0, 1)")
    return pad


def _axis_to_unit(value):
    """0..255 -> -1..1 so that both 0 and 255 reach full tilt exactly."""
    offset = value - AXIS_CENTER
    return offset / (AXIS_CENTER - 1) if offset > 0 else offset / AXIS_CENTER


def _filter_stick(x_byte, y_byte, deadzone, enabled):
    if not enabled:
        return AXIS_CENTER, AXIS_CENTER
    x = _axis_to_unit(x_byte)
    y = _axis_to_unit(y_byte)
    magnitude = (x * x + y * y) ** 0.5
    if magnitude <= deadzone:
        return AXIS_CENTER, AXIS_CENTER
    scale = min(1.0, (magnitude - deadzone) / (1.0 - deadzone)) / magnitude
    return to_axis(x * scale), to_axis(y * scale)


def filter_pad_sticks(pad_report, settings):
    """Radial deadzone / on-off per stick of the real pad, before merging."""
    if pad_report is None:
        return None
    out = bytearray(pad_report)
    out[OFFSET_LX], out[OFFSET_LY] = _filter_stick(
        pad_report[OFFSET_LX], pad_report[OFFSET_LY], settings.left_deadzone, settings.use_left_stick)
    out[OFFSET_RX], out[OFFSET_RY] = _filter_stick(
        pad_report[OFFSET_RX], pad_report[OFFSET_RY], settings.right_deadzone, settings.use_right_stick)
    return bytes(out)


def decode_report(report):
    """64-byte report -> plain dict for the web page (buttons use the config action names)."""
    if report is None:
        return None
    buttons = [name for name, (offset, bit) in BUTTON_BITS.items() if report[offset] & (1 << bit)]
    return {
        "lx": report[OFFSET_LX], "ly": report[OFFSET_LY],
        "rx": report[OFFSET_RX], "ry": report[OFFSET_RY],
        "l2": report[OFFSET_L2], "r2": report[OFFSET_R2],
        "hat": report[OFFSET_HAT] & 0x0F,
        "buttons": buttons,
        "battery": report[OFFSET_BATTERY],
    }


def parse_rumble(output_report):
    """PC output report 0x02 -> (strong, weak) motor levels 0..65535, or None.

    Byte 3 is the right (weak, high frequency) motor, byte 4 the left (strong).
    """
    if len(output_report) < 5 or output_report[0] != OUTPUT_REPORT_ID:
        return None
    if not output_report[1] & RUMBLE_FLAGS:
        return None
    weak, strong = output_report[3], output_report[4]
    return strong * 257, weak * 257


# struct usb_hidg_report from <linux/usb/g_hid.h>: id, userspace_req, length, data[64], pad[4]
GET_REPORT_STRUCT = struct.Struct("<BBH64s4x")
GET_REPORT_MAX = 64


def parse_feature_reports(raw):
    """{"05": "0500...", ...} -> {0x05: bytes}. Each payload starts with its own id."""
    if not isinstance(raw, dict):
        raise ValueError("feature reports must be an object of id -> hex")
    reports = {}
    for key, value in raw.items():
        report_id = int(key, 16)
        data = bytes.fromhex(value)
        if not data or data[0] != report_id:
            raise ValueError(f"feature {key}: data must start with its report id")
        if len(data) > GET_REPORT_MAX:
            raise ValueError(f"feature {key}: {len(data)} bytes, max {GET_REPORT_MAX}")
        reports[report_id] = data
    return reports


def pack_get_report(report_id, data):
    """Bytes for the GADGET_HID_WRITE_GET_REPORT ioctl (a standing answer)."""
    return GET_REPORT_STRUCT.pack(report_id, 0, len(data), data)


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
