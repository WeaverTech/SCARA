"""Prawdziwy szkic na symulowanym ATmega2560: czy procesor nadaza z krokami.

Test na PC (tests/firmware) sprawdza logike, ale nie wie, ile trwa liczenie. Tu
liczy sie czas kazdego cyklu. Wymaga simavr, libelf i skompilowanego szkicu:

    arduino-cli compile --fqbn arduino:avr:mega --output-dir build src/main
    SCARA_ELF=build/main.ino.elf python3 -m pytest -q tests/avr
"""

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "webapp"))

from backend import kinematics_mm as kin  # noqa: E402

ELF = os.environ.get("SCARA_ELF")
ZERO = ["SETHOME J1 0", "SETHOME J2 0", "SETHOME Z 0"]


@pytest.fixture(scope="session")
def bench(tmp_path_factory):
    if not ELF or not Path("/usr/include/simavr").is_dir() or not shutil.which("gcc"):
        assert not (ELF and os.environ.get("CI")), "brak simavr w CI"
        pytest.skip("brak SCARA_ELF albo simavr")
    out = tmp_path_factory.mktemp("avr") / "bench"
    machine = {"Y_STEPS_J1": kin.STEPS_PER_DEG_J1, "Y_STEPS_J2": kin.STEPS_PER_DEG_J2,
               "Y_STEPS_Z": kin.STEPS_PER_MM_Z, "Y_J1_SWITCH": kin.J1_HOME_POS_DEG,
               "Y_J2_SWITCH": kin.J2_HOME_POS_DEG, "Y_Z_SWITCH": kin.Z_HOME_POS_MM}
    subprocess.run(["gcc", "-O2", *[f"-D{k}=({v!r})" for k, v in machine.items()],
                    str(HERE / "bench.c"), "-o", str(out), "-lsimavr", "-lelf", "-lm"], check=True)

    def run(commands, poll_ms=100, start=(0, 0, 0)):
        res = subprocess.run([str(out), ELF, str(poll_ms), *map(str, start)],
                             input="\n".join(commands) + "\n", capture_output=True,
                             text=True, timeout=110, check=True)
        return [json.loads(x) for x in res.stdout.splitlines() if x.startswith("{")]
    return run


def config(name):
    text = (REPO / "src" / "main" / "config.h").read_text(encoding="utf-8")
    return float(re.search(rf"#define {name} ([\d.]+)f", text)[1])


def test_four_axes_keep_time_and_finish_together(bench):
    """Pelna predkosc czterech osi, a panel pyta o STATUS 10 razy na sekunde."""
    r = bench(ZERO + ["MOVE X150 Y-120 Z30 T90"])[-1]
    axes = r["axes"]
    assert set(axes) == {"J1", "J2", "Z", "TOOL"}
    start = min(a["first"] for a in axes.values())
    end = max(a["last"] for a in axes.values())
    # Wspolny profil: rozbieg + stala predkosc + hamowanie w tempie osi, ktora ma
    # najciasniejszy limit wzgledem swojej drogi (tu Z).
    v = min(config(f"{n}_MAX_SPEED") / axes[n]["steps"] for n in ("J1", "Z"))
    acc = min(config(f"{n}_ACCEL") / axes[n]["steps"] for n in ("J1", "Z"))
    ideal = (1 / v + v / acc) * 1000
    assert end - start == pytest.approx(ideal, rel=0.02)
    for name, a in axes.items():
        assert end - a["last"] < 0.02 * ideal, name
        assert a["pulse_us"] >= 5, name            # TB6600: co najmniej 2.5 us
    assert axes["J1"]["rate"] < 1.1 * config("J1_MAX_SPEED")
    assert axes["J1"]["gap"] < 1.3                 # zadnego zatrzymania w srodku ruchu


def test_position_is_exact(bench):
    r = bench(ZERO + ["JOG J1 60", "MOVE X150 Y-120 Z30 T90", "JOG J1 0", "JOG J1 0.02"])
    assert r[3]["axes"]["J1"]["pos"] == round(60 * kin.STEPS_PER_DEG_J1)
    j1, j2 = kin.inverse(150, -120)
    pos = {k: a["pos"] for k, a in r[4]["axes"].items()}
    assert pos["J1"] == pytest.approx(j1 * kin.STEPS_PER_DEG_J1, abs=1)
    assert pos["J2"] == pytest.approx(j2 * kin.STEPS_PER_DEG_J2, abs=1)
    assert (pos["Z"], pos["TOOL"]) == (12000, 3000)
    assert r[5]["axes"]["J1"]["pos"] == 0
    assert r[6]["axes"]["J1"]["pos"] == 4


def test_estop_stops_within_milliseconds(bench):
    r = bench(ZERO + ["JOG J1 90 @3000 ESTOP"])[-1]
    assert r["axes"]["J1"]["rate"] > 3900          # jechal pelna predkoscia
    assert r["axes"]["J1"]["last"] - r["extra_ms"] < 5


def test_stop_and_speed_change_ramp(bench):
    stop = bench(ZERO + ["JOG J1 100 @3000 STOP"])[-1]["axes"]["J1"]
    assert stop["gap"] < 1.3 and stop["steps"] < 100 * kin.STEPS_PER_DEG_J1
    slow = bench(ZERO + ["JOG J1 60 @2500 SPEED 25"])[-1]["axes"]["J1"]
    assert slow["steps"] == round(60 * kin.STEPS_PER_DEG_J1)
    assert slow["gap"] < 1.3


def test_servo_pulse_steady_during_motion(bench):
    """Przerwanie krokow nie moze wydluzac impulsu serwa (szczeki by drgaly)."""
    r = bench(ZERO + ["MOVE X150 Y-120 Z30 T90"])[-1]
    low, high = r["servo"]
    if high == 0:
        pytest.skip("szkic zbudowany z atrapa Servo")
    # 40 us to ok. 0.5 mm rozstawu szczek.
    assert high - low < 40


def test_homing_z_latches_switch(bench):
    r = bench(["HOME Z", "JOGR Z 1"], start=(0, 0, -100))
    assert r[0]["reply"] == "OK"
    # Odjazd 2 mm od punktu zadzialania: pozycja fizyczna -103 mm.
    z = -100 + r[0]["axes"]["Z"]["pos"] / kin.STEPS_PER_MM_Z
    assert z == pytest.approx(-103, abs=0.02)
