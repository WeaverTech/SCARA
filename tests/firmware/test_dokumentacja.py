"""Zgodnosc dokumentacji z kodem: piny w okablowaniu i wektory testowe kinematyki.

Piny: docs/lista_przewodow.csv, docs/img/schemat_*.svg -> src/main/config.h.
Kinematyka: config/wektory_testowe.json (policzone z modelu) -> kinematics_mm.py.
"""

import csv
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "webapp"))

from backend import kinematics_mm as kin  # noqa: E402

CONFIG = (REPO / "src" / "main" / "config.h").read_text(encoding="utf-8")
VECTORS = json.loads((REPO / "config" / "wektory_testowe.json").read_text(encoding="utf-8"))


def pin(name: str) -> int:
    return int(re.search(rf"^#define\s+{name}\s+(\d+)\b", CONFIG, re.M).group(1))


PINS = {}  # sygnal w CSV -> (sygnal w SVG, pin)
for axis, prefix, motor in (("Z", "Z", "silnik_Z"), ("J1", "J1", "silnik_J1"),
                            ("J2", "J2", "silnik_J2"), ("J3 (TOOL)", "TOOL", "silnik_J3")):
    for signal, const in (("PUL", "STEP"), ("DIR", "DIR"), ("ENA", "ENABLE")):
        PINS[f"{signal} {axis}"] = (f"{signal} {motor}", pin(f"PIN_{prefix}_{const}"))
for axis in ("Z", "J1", "J2"):
    PINS[f"krańcówka {axis} sygnał (NC)"] = (f"LIMIT {axis}", pin(f"LIMIT_PIN_{axis}"))
PINS["serwo PWM"] = ("SERWO", pin("GRIPPER_SERVO_PIN"))


def test_wire_list_pins_match_config():
    with open(REPO / "docs" / "lista_przewodow.csv", encoding="utf-8-sig") as f:
        rows = {r["sygnał"]: r["skąd (zacisk)"] for r in csv.DictReader(f, delimiter=";")}
    for signal, (_, number) in PINS.items():
        assert re.match(rf"A1:D{number}\b", rows[signal]), signal


def test_schematic_pins_match_config():
    found = {}
    for path in (REPO / "docs" / "img").glob("schemat_*.svg"):
        for el in ET.parse(path).iter("{http://www.w3.org/2000/svg}text"):
            if "data-pin" in el.attrib:
                found[el.get("data-signal")] = el.text
    assert found == {svg: f"D{number}" for svg, number in PINS.values()}


@pytest.mark.parametrize("v", VECTORS["fk"], ids=lambda v: v["id"])
def test_fk_vectors(v):
    assert kin.forward(v["J1"], v["J2"]) == pytest.approx(v["kolnierz_xyz"][:2], abs=1e-3)


@pytest.mark.parametrize("v", VECTORS["ik"], ids=lambda v: v["id"])
def test_ik_vectors(v):
    up = bool(v["E"])
    if v["J1"] is not None:
        assert kin.inverse(v["x"], v["y"], up) == pytest.approx((v["J1"], v["J2"]), abs=1e-3)
    for key, tool in (("status_bez_chwytaka", False), ("status_z_chwytakiem", True)):
        assert (kin.validate_point(v["x"], v["y"], up, tool, v["z"]) or "OK") == v[key]


def test_ik_vectors_in_firmware(tmp_path):
    """Te same wektory przez IK w main.ino (float): 0.01 st."""
    from test_firmware import build, replies, run
    for flag, key in (("GRIPPER_MOUNTED=0", "status_bez_chwytaka"),
                      ("GRIPPER_MOUNTED=1", "status_z_chwytakiem")):
        cases = [v for v in VECTORS["ik"] if v["z"] >= -88]
        out = run(build(tmp_path / flag[-1], flag),
                  [f"IK X{v['x']} Y{v['y']} E{v['E']}" for v in cases])
        for v, line in zip(cases, replies(out)):
            if v["J1"] is None:
                assert line.startswith("ERR OUT_OF_REACH"), v["id"]
                continue
            got = dict(t.split("=") for t in line.split()[1:])
            j1, j2 = float(got["J1"]), float(got["J2"])
            assert abs((j1 - v["J1"] + 180) % 360 - 180) < 0.01, v["id"]
            assert j2 == pytest.approx(v["J2"], abs=0.01), v["id"]
            assert (got["REACHABLE"] == "1") == (v[key] == "OK"), v["id"]
