"""Pass table: solved kicks really arrive where and how the table says."""
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kick_table as kt  # noqa: E402


def test_ground_pass_arrives_at_control_speed():
    for d in (5, 20):
        kmh, f = kt.ground_pass(d)
        assert f.reached
        assert abs(f.speed_at - kt.ARRIVE_MS) < 0.05


def test_slightly_softer_ground_pass_arrives_too_slow():
    kmh, _ = kt.ground_pass(15)
    f = kt.fly(kmh * 0.95, kt.GROUND_LIFT_DEG, 15, kt.GROUND_TOPSPIN)
    assert not f.reached or f.speed_at < kt.ARRIVE_MS


def test_lofted_pass_lands_on_target():
    for d in (10, 30):
        kmh, f = kt.lofted_pass(d)
        assert abs(f.land_x - d) < 0.1
        assert f.apex > 1.0


def test_table_is_monotone_in_distance():
    rows = kt.table([5, 15, 30])
    for key in ("GroundKmh", "GroundTimeS", "LoftKmh", "LoftApexM"):
        vals = [r[key] for r in rows]
        assert vals == sorted(vals), key


def test_csv_header_matches_datatable_fields(tmp_path, monkeypatch):
    monkeypatch.setattr(kt, "DISTANCES", [10])
    monkeypatch.setattr(kt.table, "__defaults__", ([10],))
    path = kt.write(str(tmp_path))
    with open(path) as fh:
        rows = list(csv.DictReader(fh))
    assert list(rows[0]) == kt.CSV_FIELDS and rows[0]["Name"] == "D10"
