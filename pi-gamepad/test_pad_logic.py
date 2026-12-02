import struct

import pytest

from pad_logic import (
    HAT_NEUTRAL, NEUTRAL_REPORT, REPORT_LENGTH, MouseSettings,
    apply_deadzone, hat_value, mouse_step, pack_report, parse_config,
)


def unpack(report):
    return struct.unpack("<HBbbbb", report)


def test_neutral_report_when_nothing_held():
    report = pack_report(set(), (0.0, 0.0))
    assert report == NEUTRAL_REPORT
    assert len(report) == REPORT_LENGTH


def test_buttons_set_their_bits():
    buttons, *_ = unpack(pack_report({"A", "RT", "START"}, (0, 0)))
    assert buttons == (1 << 0) | (1 << 7) | (1 << 9)


def test_wasd_moves_left_stick_fully():
    _, _, lx, ly, _, _ = unpack(pack_report({"LEFT_UP", "LEFT_RIGHT"}, (0, 0)))
    assert (lx, ly) == (127, -127)


def test_opposite_keys_cancel():
    _, _, lx, _, _, _ = unpack(pack_report({"LEFT_LEFT", "LEFT_RIGHT"}, (0, 0)))
    assert lx == 0


def test_hat_directions():
    assert hat_value(True, False, False, False) == 0
    assert hat_value(False, True, True, False) == 5
    assert hat_value(False, False, False, False) == HAT_NEUTRAL
    assert hat_value(True, True, False, False) == HAT_NEUTRAL


def test_right_stick_is_clamped():
    *_, rx, ry = unpack(pack_report(set(), (5.0, -5.0)))
    assert (rx, ry) == (127, -127)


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
