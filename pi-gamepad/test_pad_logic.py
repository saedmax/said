import pytest

from pathlib import Path

from pad_logic import (
    GET_REPORT_STRUCT, HAT_NEUTRAL, NEUTRAL_REPORT, REPORT_ID, REPORT_LENGTH,
    MouseSettings, apply_deadzone, hat_value, merge_reports, mouse_step,
    pack_get_report, pack_report, pad_report_from_raw, parse_config,
    parse_feature_reports, parse_rumble,
)


def test_pad_stick_inside_deadzone_is_centred():
    from pad_logic import PadSettings, filter_pad_sticks
    drifting = real_pad_report(b1=100, b2=120)        # left stick ~22% off centre
    out = filter_pad_sticks(drifting, PadSettings(left_deadzone=0.3))
    assert (out[1], out[2]) == (128, 128)
    assert out[16:22] == drifting[16:22]               # gyro untouched


def test_pad_stick_outside_deadzone_still_reaches_full():
    from pad_logic import PadSettings, filter_pad_sticks
    out = filter_pad_sticks(real_pad_report(b1=0), PadSettings(left_deadzone=0.3))
    assert out[1] == 0
    half = filter_pad_sticks(real_pad_report(b1=255 - 32), PadSettings(left_deadzone=0.3))
    assert 128 < half[1] < 255 - 32                    # rescaled, not a jump


def test_pad_stick_can_be_switched_off():
    from pad_logic import PadSettings, filter_pad_sticks
    out = filter_pad_sticks(real_pad_report(b1=0, b3=255), PadSettings(use_left_stick=False))
    assert out[1] == 128 and out[3] == 255             # left off, right still works


def test_pad_filter_leaves_missing_pad_alone():
    from pad_logic import PadSettings, filter_pad_sticks
    assert filter_pad_sticks(None, PadSettings()) is None


def test_parse_pad_settings():
    from pad_logic import PadSettings, parse_pad_settings
    assert parse_pad_settings({}) == PadSettings()
    assert parse_pad_settings({"pad": {"left_deadzone": 0.4}}).left_deadzone == 0.4
    for bad in ({"pad": {"left_deadzone": 1.0}}, {"pad": {"speed": 1}}, {"pad": []}):
        with pytest.raises(ValueError):
            parse_pad_settings(bad)


def test_decode_report_for_the_web_page():
    from pad_logic import decode_report
    state = decode_report(pack_report({"A", "LB", "GUIDE", "RT", "DPAD_LEFT", "LEFT_UP"}, (1.0, 0)))
    assert state["lx"] == 128 and state["ly"] == 0 and state["rx"] == 255
    assert state["r2"] == 255 and state["l2"] == 0
    assert state["hat"] == 6
    assert set(state["buttons"]) == {"A", "LB", "GUIDE", "RT"}
    assert decode_report(None) is None


def real_pad_report(**changes):
    """A neutral report as a real pad sends it, with gyro/battery noise in the tail."""
    report = bytearray(NEUTRAL_REPORT)
    report[16:22] = b"\x11\x22\x33\x44\x55\x66"   # gyro
    for offset, value in changes.items():
        report[int(offset[1:])] = value
    return bytes(report)


def test_usb_pad_report_is_used_as_is():
    raw = real_pad_report()
    assert pad_report_from_raw(raw) == raw


def test_bluetooth_report_0x31_is_converted_to_usb_layout():
    usb = real_pad_report(b1=10)
    bt = bytes([0x31, 0x40]) + usb[1:] + b"\x00" * 14   # 78 bytes over Bluetooth
    assert pad_report_from_raw(bt) == usb


@pytest.mark.parametrize("raw", [b"", b"\x01\x80", b"\x02" + b"\x00" * 63])
def test_unknown_or_short_pad_reports_are_ignored(raw):
    assert pad_report_from_raw(raw) is None


def test_merge_without_pad_is_keyboard_report():
    keyboard = pack_report({"A"}, (0, 0), sequence=5)
    assert merge_reports(None, keyboard) == keyboard


def test_merge_takes_stronger_stick_per_axis():
    pad = real_pad_report(b1=60, b2=150)          # pad LX left a bit, LY down a bit
    keyboard = pack_report({"LEFT_RIGHT"}, (0, 0))  # LX full right, LY centre
    merged = merge_reports(pad, keyboard)
    assert merged[1] == 255     # keyboard is further from centre on X
    assert merged[2] == 150     # pad wins on Y


def test_merge_triggers_take_the_max_and_buttons_combine():
    pad = real_pad_report(b5=90, b8=HAT_NEUTRAL | 0x20)  # L2 half, Cross held
    keyboard = pack_report({"Y", "RT"}, (0, 0))
    merged = merge_reports(pad, keyboard)
    assert (merged[5], merged[6]) == (90, 255)
    assert merged[8] >> 4 == 0b1010          # Cross + Triangle
    assert merged[9] & 0b1000                # R2 bit from keyboard


def test_merge_hat_prefers_keyboard_when_it_is_pressed():
    pad = real_pad_report(b8=4)               # pad D-pad down
    assert merge_reports(pad, pack_report(set(), (0, 0)))[8] & 0x0F == 4
    assert merge_reports(pad, pack_report({"DPAD_UP"}, (0, 0)))[8] & 0x0F == 0


def test_merge_keeps_pad_gyro_and_uses_keyboard_sequence():
    merged = merge_reports(real_pad_report(), pack_report(set(), (0, 0), sequence=77))
    assert merged[16:22] == b"\x11\x22\x33\x44\x55\x66"
    assert merged[7] == 77


def test_parse_rumble_reads_both_motors():
    report = bytes([0x02, 0x03, 0x00, 40, 200]) + b"\x00" * 43
    assert parse_rumble(report) == (200 * 257, 40 * 257)   # (strong=left, weak=right)


@pytest.mark.parametrize("report", [
    b"",
    bytes([0x02, 0x00, 0x00, 40, 200]) + b"\x00" * 43,  # LED-only update, no rumble flag
    bytes([0x05, 0x03, 0x00, 40, 200]),
])
def test_parse_rumble_ignores_other_reports(report):
    assert parse_rumble(report) is None


def test_descriptor_file_is_the_289_byte_dualsense_one():
    hex_text = Path(__file__).with_name("dualsense_descriptor.hex").read_text()
    descriptor = bytes.fromhex(hex_text.strip())
    assert len(descriptor) == 289
    assert descriptor.startswith(bytes.fromhex("05010905a1018501"))
    assert descriptor.endswith(b"\xc0")


def test_get_report_struct_matches_kernel_layout():
    assert GET_REPORT_STRUCT.size == 72
    packed = pack_get_report(0x09, b"\x09\xaa\xbb")
    assert packed[:4] == bytes([0x09, 0, 3, 0])
    assert packed[4:7] == b"\x09\xaa\xbb"


def test_parse_feature_reports_accepts_valid():
    assert parse_feature_reports({"20": "20ff"}) == {0x20: b"\x20\xff"}


@pytest.mark.parametrize("raw", [
    [],
    {"05": "0600"},          # payload id does not match key
    {"05": ""},
    {"05": "05" + "00" * 64},  # 65 bytes
])
def test_parse_feature_reports_rejects_invalid(raw):
    with pytest.raises(ValueError):
        parse_feature_reports(raw)

# Byte offsets inside the 64-byte DualSense USB input report.
LX, LY, RX, RY, L2, R2, SEQ, BTN0, BTN1, BTN2 = range(1, 11)
TOUCH1, TOUCH2 = 33, 37


def test_report_shape_and_neutral_state():
    report = pack_report(set(), (0.0, 0.0))
    assert report == NEUTRAL_REPORT
    assert len(report) == REPORT_LENGTH == 64
    assert report[0] == REPORT_ID == 0x01
    assert report[LX:R2 + 1] == bytes([128, 128, 128, 128, 0, 0])
    assert report[BTN0] & 0x0F == HAT_NEUTRAL == 8


def test_touchpad_reports_no_fingers():
    report = pack_report(set(), (0, 0))
    assert report[TOUCH1] & 0x80 and report[TOUCH2] & 0x80


def test_face_buttons_use_playstation_layout():
    # Xbox-style names: A = Cross, B = Circle, X = Square, Y = Triangle.
    report = pack_report({"A", "B", "X", "Y"}, (0, 0))
    assert report[BTN0] >> 4 == 0b1111
    assert pack_report({"A"}, (0, 0))[BTN0] >> 4 == 0b0010
    assert pack_report({"X"}, (0, 0))[BTN0] >> 4 == 0b0001


def test_shoulders_menu_and_stick_clicks():
    report = pack_report({"LB", "RB", "BACK", "START", "LS", "RS"}, (0, 0))
    assert report[BTN1] == 0b11110011
    assert pack_report({"GUIDE"}, (0, 0))[BTN2] == 0b001


def test_triggers_set_bit_and_full_analog():
    report = pack_report({"LT", "RT"}, (0, 0))
    assert report[BTN1] & 0b1100 == 0b1100
    assert (report[L2], report[R2]) == (255, 255)


def test_wasd_moves_left_stick_fully():
    report = pack_report({"LEFT_UP", "LEFT_RIGHT"}, (0, 0))
    assert (report[LX], report[LY]) == (255, 0)


def test_opposite_keys_cancel():
    assert pack_report({"LEFT_LEFT", "LEFT_RIGHT"}, (0, 0))[LX] == 128


def test_dpad_goes_into_hat_nibble():
    assert pack_report({"DPAD_RIGHT"}, (0, 0))[BTN0] & 0x0F == 2


def test_hat_directions():
    assert hat_value(True, False, False, False) == 0
    assert hat_value(False, True, True, False) == 5
    assert hat_value(False, False, False, False) == HAT_NEUTRAL
    assert hat_value(True, True, False, False) == HAT_NEUTRAL


def test_right_stick_is_clamped():
    report = pack_report(set(), (5.0, -5.0))
    assert (report[RX], report[RY]) == (255, 0)


def test_sequence_byte_is_written():
    assert pack_report(set(), (0, 0), sequence=300)[SEQ] == 300 % 256


def test_deadzone_jumps_past_game_deadzone():
    assert apply_deadzone(0.0, 0.2) == 0.0
    assert apply_deadzone(0.1, 0.2) == pytest.approx(0.28)
    assert apply_deadzone(-1.0, 0.2) == pytest.approx(-1.0)


def test_mouse_motion_moves_then_recenters():
    settings = MouseSettings(full_speed=1000.0, smoothing=0.0, deadzone=0.0)
    state, out = mouse_step((0.0, 0.0), (5, -5), 0.01, settings)
    assert out == pytest.approx((0.5, -0.5))
    state, out = mouse_step(state, (0, 0), 0.01, settings)
    assert out == (0.0, 0.0)


def test_mouse_smoothing_blends_with_previous():
    settings = MouseSettings(full_speed=1000.0, smoothing=0.5, deadzone=0.0)
    _, out = mouse_step((0.0, 0.0), (10, 0), 0.01, settings)
    assert out[0] == pytest.approx(0.5)


def test_mouse_step_rejects_bad_dt():
    with pytest.raises(ValueError):
        mouse_step((0, 0), (1, 1), 0, MouseSettings())


def test_parse_config_accepts_valid():
    keymap, mouse = parse_config({"keys": {"KEY_SPACE": "A"}, "mouse": {"sensitivity": 2}})
    assert keymap == {"KEY_SPACE": "A"}
    assert mouse.sensitivity == 2


@pytest.mark.parametrize("raw", [
    {},
    {"keys": {"KEY_SPACE": "JUMP"}},
    {"keys": {"KEY_SPACE": "A"}, "mouse": {"speed": 1}},
    {"keys": {"KEY_SPACE": "A"}, "mouse": {"smoothing": 1.5}},
])
def test_parse_config_rejects_invalid(raw):
    with pytest.raises(ValueError):
        parse_config(raw)
