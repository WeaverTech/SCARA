"""Testy src/main/main.ino na PC: g++ + atrapa Arduino + model maszyny.

Model maszyny (krancowki, kroki na stopien, tabela kolizji) dostaje liczby
WPROST z config/geometria_robota.yaml, a firmware ze swojego config.h, wiec test
wykrywa rozjazd miedzy nimi. Kroki generuje prawdziwy motion.h; przerwanie timera
zastepuje petla w host_main.cpp. Kompilacje na Mega 2560 robi osobne zadanie CI.
"""

import random
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "webapp"))

from backend import kinematics_mm as kin  # noqa: E402
from backend import transport  # noqa: E402
from backend.geometry import GEOMETRY  # noqa: E402

YAML = yaml.safe_load((REPO / "config" / "geometria_robota.yaml").read_text(encoding="utf-8"))
CONTACT = {j1: min(c for c in row if c is not None)  # rama albo wozek
           for j1, row in YAML["kolizje"][1]["pierwszy_kontakt_J2_deg"].items()
           if any(c is not None for c in row)}
LIMIT = YAML["kolizje"][1]["limit_J2_deg"]


TOOL = YAML["narzedzie"]
LOW = TOOL["nisko_nad_podstawa"]


def build(out: Path, *defines: str) -> Path:
    tool = "GRIPPER_MOUNTED=1" in defines
    contact = TOOL["pierwszy_kontakt_J2_deg"] if tool else CONTACT
    drive, sw = YAML["naped"], YAML["krancowki"]
    steps = lambda ratio: 200 * 16 * ratio / 360  # noqa: E731
    machine = {
        "Y_J1_SWITCH": sw["J1"]["kontakt_deg"],
        "Y_J2_SWITCH": -sw["J2"]["kontakt_deg_konwencja_modelu"],
        "Y_Z_SWITCH": sw["Z"]["kontakt_mm"],
        "Y_STEPS_J1": steps(drive["J1"]["przelozenie"]["wartosc"]),
        "Y_STEPS_J2": steps(drive["J2"]["kolo_osi_z"] / drive["J2"]["kolo_silnika_z"]),
        "Y_STEPS_TOOL": steps(drive["J3"]["kolo_osi_z"] / drive["J3"]["kolo_silnika_z"]),
        "Y_STEPS_Z": drive["Z"]["kroki_na_mm"]["wartosc"],
        "Y_L1": YAML["ramie"]["L1_mm"]["wartosc"],
        "Y_L2": YAML["ramie"]["L2_mm"]["wartosc"],
        "Y_LOW_Z": LOW["Z_prog_mm"],
        "Y_LOW_X": LOW["zakaz_TCP"]["x_max"],
        "Y_LOW_Y": LOW["zakaz_TCP"]["y_abs_max"],
    }
    cmd = ["g++", "-std=c++17", "-O1", "-Wall", "-I", str(HERE / "stubs"),
           *[f"-D{k}=({float(v)!r})" for k, v in machine.items()],
           "-DY_CONTACT_ROWS=" + ",".join(f"{{{a},{b}}}" for a, b in sorted(contact.items())),
           *[f"-D{d}" for d in defines], str(HERE / "host_main.cpp"), "-o", str(out)]
    subprocess.run(cmd, check=True)
    return out


@pytest.fixture(scope="session")
def firmware(tmp_path_factory):
    return build(tmp_path_factory.mktemp("fw") / "fw")


@pytest.fixture(scope="session")
def firmware_tool(tmp_path_factory):
    """Ten sam szkic z GRIPPER_MOUNTED 1; model maszyny ma wtedy chwytak."""
    return build(tmp_path_factory.mktemp("fw") / "fw_tool", "GRIPPER_MOUNTED=1")


@pytest.fixture(scope="session")
def firmware_timed(tmp_path_factory):
    """Atrapa z czasem: osie maja predkosc i przyspieszenie."""
    return build(tmp_path_factory.mktemp("fw") / "fw_timed", "STUB_TIMED=1")


def run(binary, commands, start=(0, 0, 0), motors=(1, 1, 1, 1)):
    res = subprocess.run([str(binary), *map(str, start), *map(str, motors)],
                         input="\n".join(commands) + "\n",
                         capture_output=True, text=True, timeout=60, check=True)
    return res.stdout


def replies(out):
    """Odpowiedz firmware na kazda komende (bez zdarzen modelu i DONE)."""
    blocks = re.split(r"^> .*\n", out, flags=re.M)[1:]
    return [next(line for line in b.splitlines() if line.startswith(("OK", "ERR")))
            for b in blocks]


def positions(out):
    return [tuple(map(float, m)) for m in
            re.findall(r"#POS J1=(\S+) J2=(\S+) Z=(\S+) ", out)]


def motor_steps(out):
    return [tuple(map(int, m.split(","))) for m in re.findall(r"STEPS=(\S+)", out)]


# --------------------------------------------------------------- stale
@pytest.fixture(scope="session")
def constants(firmware):
    out = subprocess.run([str(firmware), "--constants"], capture_output=True,
                         text=True, check=True).stdout
    return {k: float(v) for k, v in (line.rsplit(" ", 1) for line in out.splitlines())}


def test_config_h_matches_yaml(constants):
    """config.h == YAML przeliczony przez webapp/backend/geometry.py."""
    for name in ("ARM_L1_MM ARM_L2_MM MAX_REACH_MM MIN_REACH_MM Z_AXIS_OFFSET_MM "
                 "Z_COL_EXCLUSION_R STEPS_PER_DEG_J1 STEPS_PER_DEG_J2 "
                 "STEPS_PER_DEG_TOOL STEPS_PER_MM_Z J1_MIN_DEG J1_MAX_DEG J2_MIN_DEG "
                 "J2_MAX_DEG Z_MIN_MM Z_MAX_MM TOOL_MIN_DEG TOOL_MAX_DEG "
                 "J1_HOME_POS_DEG J2_HOME_POS_DEG Z_HOME_POS_MM "
                 "COLLISION_EPS_DEG HOMING_MAX_ABS_J1_DEG").split():
        assert constants[name] == pytest.approx(getattr(kin, name), abs=1e-3), name
    for name in ("J1_MAX_SPEED J2_MAX_SPEED Z_MAX_SPEED TOOL_MAX_SPEED "
                 "J2_AFTER_HOMING_DEG J2_SETHOME_ALL_DEG").split():
        assert constants[name] == pytest.approx(getattr(transport, name), abs=0.1), name
    assert constants["HOMING_DIR_J1"] == YAML["krancowki"]["J1"]["kierunek_bazowania"]
    assert constants["HOMING_DIR_Z"] == YAML["krancowki"]["Z"]["kierunek_bazowania"]
    assert constants["HOMING_BACKOFF_J1 / STEPS_PER_DEG_J1"] == pytest.approx(
        transport.HOMING_BACKOFF_J1_DEG, abs=0.01)
    assert constants["HOMING_BACKOFF_Z / STEPS_PER_MM_Z"] == pytest.approx(
        transport.HOMING_BACKOFF_Z_MM, abs=0.01)


def test_collision_table_matches_yaml(constants):
    """Kazdy wiersz COLLISION_TABLE w config.h == YAML, bez brakow i nadmiaru."""
    rows = {float(k[len("COLLISION_TABLE["):-1]): v for k, v in constants.items()
            if k.startswith("COLLISION_TABLE[")}
    assert rows == {float(k): float(v) for k, v in LIMIT.items()}
    assert dict(kin.COLLISION_TABLE) == rows
    assert constants["HOMING_MAX_ABS_J1_DEG"] == \
        YAML["bazowanie"]["warunek_startu"]["max_abs_J1_deg"]
    margin = YAML["kolizje"][1]["zapas_deg"]
    for j1, limit in LIMIT.items():
        assert limit <= CONTACT[j1] - margin


def test_belt_ratio_steps(constants):
    for joint, name in (("J2", "STEPS_PER_DEG_J2"), ("J3", "STEPS_PER_DEG_TOOL")):
        assert constants[name] == pytest.approx(33.3333, abs=1e-4)
        assert constants[name] == pytest.approx(
            YAML["naped"][joint]["kroki_na_stopien"]["wartosc"], abs=1e-4)


def test_limits_keep_margin(constants):
    """Kazdy limit: 2-3 st. / 2 mm od konca zakresu i przed krancowka."""
    r, sw = YAML["zakresy"], YAML["krancowki"]
    j2 = r["J2_deg_konwencja_modelu"]
    z = r["Z_mm_wzgledem_pozycji_0_modelu"]
    for lo, hi, mech_lo, mech_hi, switch, margin in (
            ("J1_MIN_DEG", "J1_MAX_DEG", r["J1_deg"]["min"], r["J1_deg"]["max"],
             sw["J1"]["kontakt_deg"], 2),
            ("J2_MIN_DEG", "J2_MAX_DEG", -j2["max"], -j2["min"],
             -sw["J2"]["kontakt_deg_konwencja_modelu"], 2),
            ("Z_MIN_MM", "Z_MAX_MM", z["min"], z["max"], sw["Z"]["kontakt_mm"], 2)):
        assert constants[lo] >= mech_lo + margin
        assert constants[hi] <= mech_hi - margin
        assert constants[lo] >= switch + 1


def test_physical_steps_j2_and_tool(firmware):
    out = run(firmware, ["SETHOME", "JOG J1 0", "JOG J2 90", "JOG TOOL 90"])
    s = motor_steps(out)
    assert s[2][1] - s[1][1] == 3000   # 90 st. * 33.3333
    assert s[3][3] - s[2][3] == 3000


# ---------------------------------------------------------- bazowanie
@pytest.mark.parametrize("start", [(0, 0, 0), (45, 110, 150), (-45, -100, -50), (45, -60, 20)])
def test_homing_order(firmware, start):
    out = run(firmware, ["HOME", "STATUS"], start)
    assert "#COLLISION" not in out
    assert replies(out)[0] == "OK"
    moves = re.findall(r"#MOVE (\w+) ([+-])", out)
    axes = [a for i, (a, _) in enumerate(moves) if i == 0 or moves[i - 1][0] != a]
    assert axes == ["Z", "J2", "J1"]
    assert moves[0] == ("Z", "-")
    # Lokiec wraca na 0, zanim ruszy J1.
    j1, j2, z = positions(out)[0]
    assert j2 == pytest.approx(0, abs=0.1)
    assert j1 == pytest.approx(-102.0, abs=0.1)
    assert z == pytest.approx(-103.0, abs=0.1)
    status = replies(out)[1]
    assert "HOMED=1" in status
    assert float(re.search(r"J1=(\S+)", status)[1]) == pytest.approx(j1, abs=0.1)


def test_home_twice_clears_shoulder_first(firmware):
    """Po homingu J1 stoi przy -102: ponowny HOME nie moze uderzyc w rame."""
    out = run(firmware, ["HOME", "HOME", "HOME J2"])
    assert replies(out) == ["OK"] * 3
    assert "#COLLISION" not in out


def test_home_refused_when_shoulder_turned_after_estop(firmware):
    out = run(firmware, ["HOME", "ESTOP", "HOME", "HOME J2", "ENABLE", "JOGR J1 60", "HOME"])
    r = replies(out)
    assert r[2].startswith("ERR HOMING_FAIL") and r[3].startswith("ERR HOMING_FAIL")
    assert r[6] == "OK"
    assert "#COLLISION" not in out


@pytest.mark.parametrize("j1, moves_away", [(-45, False), (-45.5, True), (-60, True), (50, True)])
def test_j2_homing_starts_only_below_45(firmware, j1, moves_away):
    """Powyzej 45 st. firmware najpierw odjezdza barkiem na 0, a nie od 60 st."""
    out = run(firmware, ["HOME", f"JOG J1 {j1}", "HOME J2", "ESTOP", "HOME J2"])
    r = replies(out)
    assert r[2] == "OK"
    assert positions(out)[2][0] == pytest.approx(0 if moves_away else j1, abs=0.05)
    assert "#COLLISION" not in out


def test_j2_homing_refused_above_45_when_uncertain(firmware):
    out = run(firmware, ["HOME", "JOG J1 -46", "ESTOP", "HOME J2", "ENABLE", "JOGR J1 1.5",
                         "HOME J2"])
    r = replies(out)
    assert r[3].startswith("ERR HOMING_FAIL J1 zbyt skrecone")
    assert r[6] == "OK"


def test_home_j1_requires_j2(firmware):
    out = run(firmware, ["HOME J1", "HOME J2", "HOME J1"])
    r = replies(out)
    assert r[0].startswith("ERR NOT_HOMED")
    assert r[1:] == ["OK", "OK"]


AXES = ("J1", "J2", "Z", "TOOL")


@pytest.mark.parametrize("axis", range(4), ids=AXES)
def test_direction_single_constant(tmp_path, axis):
    """Odwrocony silnik: wystarczy 1 w <OS>_DIR_INVERTED, reszta bez zmian."""
    motors = [1, 1, 1, 1]
    motors[axis] = -1
    fw = build(tmp_path / "fw_inv", f"{AXES[axis]}_DIR_INVERTED=1")
    cmds = ["HOME", "JOG J1 0", "MOVE X200 Y50 Z20 T30 E1", "JOG J1 -100"]
    out = run(fw, cmds, motors=motors)
    assert all(r.startswith("OK") for r in replies(out))
    assert no_contact(out)
    assert positions(out)[2] == pytest.approx((*kin.inverse(200, 50), 20), abs=0.1)
    # Fizyczne polozenia te same co przy silnikach krecacych zgodnie.
    straight = run(build(tmp_path / "fw"), cmds)
    assert motor_steps(out) == motor_steps(straight)


@pytest.mark.parametrize("axis", range(4), ids=AXES)
def test_wrong_direction_seen_in_jog(firmware, axis):
    """Tak operator wykrywa zla stala przed HOME: JOGR rusza os w druga strone."""
    cmd = [f"JOGR {AXES[axis]} 5"]
    motors = [1, 1, 1, 1]
    motors[axis] = -1
    good = motor_steps(run(firmware, cmd))[0][axis]
    assert good > 0
    assert motor_steps(run(firmware, cmd, motors=motors))[0][axis] == -good


@pytest.mark.parametrize("axis", ["J1", "J2", "Z"])
def test_homing_wrong_direction_is_bounded(firmware, axis):
    """Zly kierunek: HOME konczy sie bledem po najwyzej jednym zakresie osi."""
    i = AXES.index(axis)
    motors = [1, 1, 1, 1]
    motors[i] = -1
    cmds = ["HOME J2", "HOME J1"] if axis == "J1" else [f"HOME {axis}"]
    out = run(firmware, cmds, motors=motors)
    assert replies(out)[-1].startswith("ERR HOMING_FAIL")
    travel = {"J1": 228.5 * 177.7778, "J2": 247 * 33.3334, "Z": 281 * 400}[axis]
    assert abs(motor_steps(out)[-1][i]) <= travel + 1


# ------------------------------------------------------- limity w ruchu
def test_jog_limits(firmware):
    out = run(firmware, [
        "HOME", "JOG J1 0",
        "JOG J1 107", "JOG J1 107.5", "JOG J1 -105.5", "JOG J1 -106", "JOG J1 0",
        "JOG J2 117", "JOG J2 118", "JOG J2 -114", "JOG J2 -114.5", "JOG J2 0",
        "JOG Z -104", "JOG Z -104.5", "JOG Z 162", "JOG Z 163"])
    r = replies(out)
    ok = [x == "OK" for x in r[2:]]
    assert ok == [True, False, True, False, True, True, False, True, False, True,
                  True, False, True, False]
    assert all(x.startswith("ERR JOINT_LIMIT") for x in r[2:] if x != "OK")
    # Dojazd do limitu programowego nie moze zadzialac na krancowke.
    assert "LIMIT_HIT" not in out


def test_jogr_leaves_switch_after_sethome(firmware):
    out = run(firmware, ["SETHOME", "JOGR J1 0.5", "JOGR J1 -0.5", "JOGR Z 0.2"],
              start=(-106.4, 0, -104.9))
    r = replies(out)
    assert r[1] == "OK" and r[3] == "OK"
    assert r[2].startswith("ERR JOINT_LIMIT")


# ------------------------------------------------------ strefa kolizji
@pytest.mark.parametrize("sign", [1, -1])
@pytest.mark.parametrize("j1, limit", [(100, 80), (85, 97), (87.5, 95), (102.5, 77), (60, 113)])
def test_collision_limit_from_table(firmware, sign, j1, limit):
    """J2 po stronie ramy do limitu z tabeli (liniowo miedzy wierszami)."""
    s = sign
    out = run(firmware, ["HOME", "JOG J1 0", f"JOG J1 {j1 * s}", f"JOG J2 {limit * s}",
                         f"JOG J2 {(limit + 0.5) * s}", f"JOGR J2 {0.5 * s}", "JOG J2 0",
                         f"JOG J2 {-110 * s}"])
    r = replies(out)
    assert r[2:4] == ["OK", "OK"]
    for i in (4, 5):
        assert r[i].startswith("ERR EXCLUSION_ZONE")
        assert positions(out)[i] == positions(out)[3]  # nic sie nie ruszylo
    assert r[6:] == ["OK", "OK"]                       # druga strona bez zmian
    assert "#COLLISION" not in out


def test_old_thresholds_would_hit_frame(firmware):
    """Dawne progi (60/105 i 85/90) dopuszczaly te polozenia: czlon 2 w slupku."""
    for j1, j2 in ((80, 105), (85, 105), (100, 90), (107, 90)):
        out = run(firmware, ["HOME", "JOG J1 0", f"JOG J1 {j1}", f"JOG J2 {j2}"])
        assert replies(out)[3].startswith("ERR EXCLUSION_ZONE"), (j1, j2)
        assert "#COLLISION" not in out


def test_below_50_only_joint_limit(firmware):
    out = run(firmware, ["HOME", "JOG J1 49.9", "JOG J2 117", "JOG J2 117.5", "JOG J1 60"])
    r = replies(out)
    assert r[1:3] == ["OK", "OK"]
    assert r[3].startswith("ERR JOINT_LIMIT")
    assert r[4].startswith("ERR EXCLUSION_ZONE")


def test_move_through_zone_rejected(firmware):
    """Cel jest dozwolony, ale po drodze J2 zlozylby sie przy skreconym J1."""
    x, y = kin.forward(0.0, -100.0)
    move = f"MOVE X{x:.3f} Y{y:.3f} E0"
    out = run(firmware, ["HOME", move, "JOG J1 0", move])
    r = replies(out)
    assert r[1].startswith("ERR EXCLUSION_ZONE")
    assert positions(out)[1] == positions(out)[0]
    assert r[3].startswith("OK J1=")
    assert "#COLLISION" not in out


def test_move_target_in_zone_rejected(firmware):
    x, y = kin.forward(100.0, 100.0)
    out = run(firmware, ["HOME", "JOG J1 0", f"MOVE X{x:.3f} Y{y:.3f} E1",
                         f"IK X{x:.3f} Y{y:.3f} E1"])
    r = replies(out)
    assert r[2].startswith("ERR EXCLUSION_ZONE")
    assert r[3].endswith("REACHABLE=0")


def test_leaving_zone_allowed(firmware):
    out = run(firmware, ["SETHOME J1 100", "SETHOME J2 100", "SETHOME Z", "JOG J2 80"],
              start=(0, 0, 0))
    assert replies(out)[3] == "OK"


def test_grid_never_collides(firmware):
    """Kazda zaakceptowana sekwencja MOVE/JOG omija kontakt z tabeli YAML."""
    cmds = ["HOME"]
    for j1 in (0, 107, -105, 97, -97, 90, -90, 80, -80, 65, -65, 0):
        for j2 in (0, 117, -114, 108, -108, 100, -100, 90, -90, 78, -78, 71, -71):
            cmds += [f"JOG J1 {j1}", f"JOG J2 {j2}"]
    for i, (j1, j2) in enumerate([(0, 100), (100, 79), (-100, -79), (80, 100),
                                  (0, -110), (-80, -100), (60, 110), (-100, 90)]):
        x, y = kin.forward(j1, j2)
        cmds.append(f"MOVE X{x:.2f} Y{y:.2f} E{1 if j2 >= 0 else 0}")
    out = run(firmware, cmds)
    assert "#COLLISION" not in out
    r = replies(out)
    assert any(x.startswith("ERR EXCLUSION_ZONE") for x in r)
    assert sum(x.startswith("OK") for x in r) > len(r) / 3


def test_whole_path_checked_against_brute_force():
    """Naroznik prostokata daje ten sam wynik co przeszukanie calego prostokata.

    Osie nie sa zsynchronizowane, wiec po drodze moze wystapic kazda kombinacja.
    """
    grid = [i / 12 for i in range(13)]
    j1s = (-105, -88, -62, -40, 0, 40, 62, 88, 107)
    j2s = (-114, -95, -75, 0, 75, 95, 117)
    hits = 0
    for a1 in j1s:
        for a2 in j2s:
            if kin.in_collision_zone(a1, a2):
                continue
            for b1 in j1s:
                for b2 in j2s:
                    brute = any(kin.in_collision_zone(a1 + (b1 - a1) * u, a2 + (b2 - a2) * v)
                                for u in grid for v in grid)
                    assert kin.path_hits_collision_zone((a1, a2), (b1, b2)) == brute
                    hits += brute
    assert hits > 100


def test_path_decisions_agree_with_firmware(firmware):
    """MOVE z tej samej pozycji: firmware i Python (webapp, sim, ros2) decyduja tak samo."""
    cmds, want = ["HOME", "JOG J1 0"], []
    for s1, s2 in ((0, 0), (80, 95), (-100, -75), (60, -110), (-30, 110)):
        for t1, t2 in ((0, 100), (90, 90), (-95, -84), (75, 103), (-60, -112), (100, -100),
                       (105, 70), (50, -90)):
            x, y = kin.forward(t1, t2)
            cmds += ["JOG J2 0", f"JOG J1 {s1}", f"JOG J2 {s2}",
                     f"MOVE X{x:.3f} Y{y:.3f} E{1 if t2 > 0 else 0}"]
            want.append(kin.path_hits_collision_zone((s1, s2), (t1, t2)))
    out = run(firmware, cmds)
    r = replies(out)
    assert r[2:] and all(x == "OK" for i, x in enumerate(r[2:]) if i % 4 != 3)
    assert [x.startswith("ERR EXCLUSION_ZONE") for x in r[5::4]] == want
    assert any(want) and not all(want)
    assert "#COLLISION" not in out


# --------------------------------------------- symulator panelu == firmware
def agree(binary, sim, cmds):
    """Ten sam scenariusz: firmware i SimulatedTransport daja te same kody."""
    for axis in (sim.j1, sim.j2, sim.z, sim.tool):
        axis.base_rate *= 1000
    sim.homing_time = 0.01
    sim.read_line()
    got = []
    for cmd in cmds:
        sim.write_line(cmd)
        got.append(sim.read_line(2.0))
        while sim._any_moving() or sim._done_pending:
            sim.read_line(0.05)
    code = lambda line: " ".join(line.split()[:2]) if line.startswith("ERR") else "OK"  # noqa: E731
    fw = replies(run(binary, cmds))
    assert list(zip(cmds, map(code, got))) == list(zip(cmds, map(code, fw)))
    return got, fw


def test_simulator_agrees_with_firmware(firmware):
    agree(firmware, transport.SimulatedTransport(), [
        "HOME J1", "HOME", "JOG J2 -98", "JOG J1 0", "JOG J2 -98", "JOG J1 -86",
        "JOG J2 0", "JOG J1 -100", "HOME J2", "ESTOP", "SETHOME", "JOGR J1 1",
        "ENABLE", "SETHOME", "JOG J1 100",
        "JOG J2 81", "JOG J2 80", "JOGR J2 1", "JOG Z -104.5", "JOG J1 0",
        "MOVE X150 Y50 E1", "MOVE X-100 Y0", "HOME J1", "ESTOP", "HOME", "HOME Z",
        "ENABLE", "SETHOME J1 ABC", "SETHOME J1 0", "JOG J1 NAN", "MOVE X150 YNAN",
        "MOVE X150 Y50 ZABC", "JOGR J1 5X", "IK X1A Y5", "MOVE X150 Y50 TINF",
        "HOME", "SETHOME", "HOME Z", "DISABLE", "JOGR Z 1", "?" + "X" * 100,
        "JAW 12.5", "JAW 41", "JAW X", "GRIP 1", "GRIP 2", "ENABLE", "SETHOME", "JOG J1 0",
        "JOG TOOL 170", "SETHOME TOOL", "JOG TOOL 11", "JOG TOOL -90", "JOGR TOOL 101"])


def test_simulator_agrees_with_firmware_with_gripper(firmware_tool):
    got, fw = agree(firmware_tool, transport.SimulatedTransport(gripper=True), [
        "HOME J2", "HOME J1", "HOME", "STATUS", "JOG J1 30", "JOG J2 110", "JOG Z -100",
        "JOG Z -87", "HOME Z", "HOME", "JOG J1 0", "JOG J2 0", "JOG Z -100", "JOG J2 100", "JOGR J2 60",
        "JOGR J2 -30", "MOVE X60 Y100 Z-95", "MOVE X60 Y100 Z0", "JOG Z -90", "JOG Z -80",
        "HOME Z", "JOG J1 0", "JOG J2 0", "HOME J2", "JOG J1 100", "JOG J2 77", "JOG J2 76",
        "SETHOME J1 0", "SETHOME J2 110", "SETHOME Z -100", "JOGR J2 -5", "JOGR Z 5", "JOGR Z -1"])
    fields = lambda line: dict(t.split("=") for t in line.split() if "=" in t)  # noqa: E731
    assert fields(got[3]).keys() == fields(fw[3]).keys()
    assert float(fields(got[3])["Z"]) == float(fields(fw[3])["Z"]) == 0.0


def test_geometry_sign_of_j2():
    """Model: J2 dodatnie zgodnie z zegarem -> w firmware znak odwrotny."""
    assert GEOMETRY.j2_home == -115.0
    assert GEOMETRY.j2_min < 0 < GEOMETRY.j2_max


# ------------------------------------------------------- STOP / E-STOP
def all_replies(out):
    return [x for x in out.splitlines() if x.startswith(("OK", "ERR"))]


@pytest.mark.parametrize("trigger, axis", [("@Z=-50", 2), ("@J2=-60", 1), ("@J1=-60", 0)])
@pytest.mark.parametrize("stop", ["STOP", "ESTOP"])
def test_stop_interrupts_homing(firmware, trigger, axis, stop):
    out = run(firmware, ["HOME", f"{trigger} {stop}", "STATUS"])
    r = all_replies(out)
    assert r[0].startswith("ERR HOMING_FAIL przerwane")
    assert r[1] == "OK"                      # odpowiedz na STOP po odpowiedzi na HOME
    assert "STATE=IDLE HOMED=0" in r[2]
    sent = re.search(r"#SENT .* J1=(\S+) J2=(\S+) Z=(\S+)", out)
    # ESTOP w miejscu (kilka krokow na odebranie komendy), STOP z rampa.
    travelled = abs(positions(out)[0][axis] - float(sent[axis + 1]))
    assert travelled < (0.25 if stop == "ESTOP" else 3)


def test_other_commands_during_homing_are_busy(firmware):
    out = run(firmware, ["HOME", "@Z=-20 STATUS", "@Z=-30 JOGR J1 5", "@Z=-40 estop", "PING"])
    r = all_replies(out)
    assert r[0].startswith("ERR HOMING_FAIL")
    assert [x[:8] for x in r[1:]] == ["ERR BUSY", "ERR BUSY", "OK", "OK PONG"]


def test_home_single_axis_survives_serial_traffic(firmware):
    """Komenda odebrana w trakcie HOME nadpisuje bufor linii - HOME ma dokonczyc."""
    out = run(firmware, ["HOME Z", "@Z=-50 STATUS"])
    assert all_replies(out)[0] == "OK"
    assert "#MOVE J" not in out


def test_home_after_estop_enables_drivers(firmware):
    out = run(firmware, ["HOME", "JOG J1 0", "ESTOP", "HOME"])
    assert replies(out)[3] == "OK"
    assert "#LOST_STEPS" not in out and "#COLLISION" not in out


def test_no_motion_with_disabled_drivers(firmware):
    out = run(firmware, ["ESTOP", "JOGR J1 5", "SETHOME", "ENABLE", "JOGR J1 5"])
    r = replies(out)
    assert r[1].startswith("ERR AXIS_DISABLED") and r[2].startswith("ERR AXIS_DISABLED")
    assert r[4] == "OK"
    assert "#LOST_STEPS" not in out


@pytest.mark.parametrize("stop", ["STOP", "ESTOP"])
def test_home_refused_after_interrupted_j1_homing(firmware, stop):
    """Bark zatrzymany w drodze do krancowki: kolejny HOME nie moze ruszyc J2."""
    out = run(firmware, ["HOME", f"@J1=-95 {stop}", "HOME", "ENABLE", "JOGR J1 62", "HOME"])
    assert "#COLLISION" not in out
    r = all_replies(out)
    assert r[2].startswith("ERR HOMING_FAIL J1 zbyt skrecone")
    assert r[-1] == "OK"


def test_homing_from_behind_switch(firmware):
    """Start gleboko za krancowka nie moze przesunac zera osi."""
    out = run(firmware, ["HOME", "STATUS"], start=(0, 0, -108.8))
    z_reported = float(re.search(r" Z=(\S+)", replies(out)[1])[1])
    assert z_reported == pytest.approx(positions(out)[1][2], abs=0.02)


def test_stop_during_move(firmware):
    out = run(firmware, ["HOME", "JOG J1 0", "JOG J1 90", "@J1=30 STOP", "STATUS"])
    # Droga hamowania z pelnej predkosci: v^2 / 2a = 4000 krokow = 22.5 st.
    assert positions(out)[2][0] == pytest.approx(30 + 22.5, abs=0.5)
    assert out.count("DONE") == 2
    assert "HOMED=1" in all_replies(out)[-1]


def test_estop_during_move(firmware):
    out = run(firmware, ["HOME", "JOG J1 0", "JOG J1 90", "@J1=30 ESTOP", "STATUS"])
    assert positions(out)[2][0] == pytest.approx(30, abs=0.5)
    assert out.count("DONE") == 1            # po ESTOP nie ma DONE
    assert "HOMED=0" in all_replies(out)[-1]


@pytest.mark.parametrize("cmd", ["MOVE X150 YNAN", "MOVE X150 Y50 ZABC", "JOG J1 NAN",
                                 "JOG J1 5ABC", "SETHOME J1 ABC", "JOGR J1 INF",
                                 "MOVE X150 Y50 " + " " * 90 + "Z1"])
def test_bad_numbers_rejected(firmware, cmd):
    out = run(firmware, ["SETHOME", cmd])
    assert replies(out)[1].startswith("ERR BAD_CMD")
    assert positions(out)[1] == positions(out)[0]


# --------------------------------------------------- filtr krancowek
@pytest.mark.parametrize("axis", ["J1", "J2", "Z"])
def test_short_pulse_on_limit_is_ignored(firmware, axis):
    out = run(firmware, ["HOME", "JOG J1 0", "JOG Z 0", f"@Z=-50 !{axis}", "STATUS"])
    assert f"#SENT !{axis}" in out
    assert "LIMIT_HIT" not in out
    assert positions(out)[2][2] == pytest.approx(0, abs=0.01)
    assert "HOMED=1" in replies(out)[-1]


def test_real_limit_still_stops_quickly(firmware):
    """Jog przed homingiem wprost na krancowke Z."""
    out = run(firmware, ["JOGR Z -50", "STATUS"], start=(0, 0, -90))
    assert "ERR LIMIT_HIT osie: Z" in out
    assert positions(out)[0][2] == pytest.approx(-105, abs=0.1)
    assert "HOMED=0" in replies(out)[-1]


# ------------------------------------------------- chwytak (YAML: narzedzie)
def no_contact(out):
    return "#COLLISION" not in out and "#BASE_HIT" not in out and "#LOST_STEPS" not in out


def test_gripper_constants_match_yaml(firmware_tool, constants):
    out = subprocess.run([str(firmware_tool), "--constants"], capture_output=True,
                         text=True, check=True).stdout
    c = {k: float(v) for k, v in (line.rsplit(" ", 1) for line in out.splitlines())}
    rows = {float(k[16:-1]): v for k, v in c.items() if k.startswith("COLLISION_TABLE[")}
    assert rows == {float(k): float(v) for k, v in TOOL["limit_J2_deg"].items()}
    assert dict(kin.TOOL_COLLISION_TABLE) == rows
    for j1, limit in TOOL["limit_J2_deg"].items():
        assert limit <= TOOL["pierwszy_kontakt_J2_deg"][j1] - 5
        assert limit <= LIMIT[j1]                # z chwytakiem nigdy luzniej
    assert (c["GRIPPER_MOUNTED"], constants["GRIPPER_MOUNTED"]) == (1, 0)
    assert c["TOOL_LOW_Z_MM"] == LOW["Z_prog_mm"] == kin.TOOL_LOW_Z_MM
    assert c["TOOL_LOW_X_MAX_MM"] == LOW["zakaz_TCP"]["x_max"] == kin.TOOL_LOW_X_MAX_MM
    assert c["TOOL_LOW_Y_MAX_MM"] == LOW["zakaz_TCP"]["y_abs_max"] == kin.TOOL_LOW_Y_MAX_MM
    assert c["JAW_MAX_SPREAD_MM"] == 2 * TOOL["szczeka_X_mm"]["max"] == kin.JAW_MAX_SPREAD_MM
    assert c["JAW_MM_PER_DEG"] == pytest.approx(TOOL["serwo"]["mm_na_stopien"])
    assert TOOL["bazowanie"]["kolejnosc"][:2] == ["Z", "Z_na_0"]
    start = TOOL["bazowanie"]["warunek_startu"]
    assert c["TOOL_HOMING_MAX_ABS_J1_DEG"] == start["max_abs_J1_deg"]
    assert c["TOOL_HOMING_MAX_ABS_J2_DEG"] == start["max_abs_J2_deg"]
    assert kin.TOOL_HOMING_MAX_ABS_J2_DEG == start["max_abs_J2_deg"]
    assert c["TOOL_HOMING_Z_MM"] == kin.TOOL_HOMING_Z_MM == 0
    # Limity osi mieszcza sie w dopuszczalnym skrecie przewodow.
    turn = YAML["przewody"]["max_obrot_od_zera_deg"]
    assert c["TOOL_CABLE_MAX_DEG"] == turn["J3"] == kin.TOOL_CABLE_MAX_DEG
    assert max(-c["J1_MIN_DEG"], c["J1_MAX_DEG"]) <= turn["J1"]
    assert max(-c["J2_MIN_DEG"], c["J2_MAX_DEG"]) <= turn["J2"]


@pytest.mark.parametrize("sign", [1, -1])
@pytest.mark.parametrize("j1, limit", [(60, 109), (85, 97), (90, 89), (97.5, 79), (105, 70)])
def test_gripper_j2_limit(firmware_tool, sign, j1, limit):
    s = sign
    out = run(firmware_tool, ["HOME", "JOG J1 0", f"JOG J1 {j1 * s}", f"JOG J2 {limit * s}",
                              f"JOG J2 {(limit + 0.5) * s}", "JOG J2 0", f"JOG J2 {-110 * s}"])
    r = replies(out)
    assert r[3] == "OK" and r[4].startswith("ERR EXCLUSION_ZONE")
    assert r[5:] == ["OK", "OK"]
    assert no_contact(out)


@pytest.mark.parametrize("start", [(0, 0, 0), (45, -45, 150), (-45, -45, -80), (-30, 20, 20),
                                   (45, 45, -60), (-45, 45, 100)])
def test_gripper_homing_order(firmware_tool, start):
    """Z -> Z na 0 -> J2 -> J2 na 0 -> J1 (YAML: narzedzie.bazowanie.kolejnosc)."""
    out = run(firmware_tool, ["HOME", "STATUS"], start)
    assert replies(out)[0] == "OK"
    assert no_contact(out)
    moves = re.findall(r"#MOVE (\w+) ([+-])", out)
    axes = [a for i, (a, _) in enumerate(moves) if i == 0 or moves[i - 1][0] != a]
    assert axes == ["Z", "J2", "J1"]
    assert [d for a, d in moves if a == "Z"][-1] == "+"   # ostatni ruch Z: w gore
    j1, j2, z = positions(out)[0]
    assert (j1, j2, z) == pytest.approx((-102, 0, 0), abs=0.1)


@pytest.mark.parametrize("axis, moved", [("J2", (0, 0, 0)), ("J1", (-102, 0, 0))])
def test_gripper_single_axis_homing_raises_z(firmware_tool, axis, moved):
    out = run(firmware_tool, ["HOME", "JOG J1 0", "JOG Z -100", f"HOME {axis}"])
    assert replies(out)[-1] == "OK"
    assert positions(out)[-1] == pytest.approx(moved, abs=0.1)
    assert no_contact(out)


def test_gripper_homing_j2_needs_known_z(firmware_tool, firmware):
    for cmd in ("HOME J2", "HOME J1"):
        assert replies(run(firmware_tool, [cmd]))[0].startswith("ERR NOT_HOMED")
    assert replies(run(firmware, ["HOME J2"]))[0] == "OK"      # bez chwytaka jak dotad


def test_tool_start_condition_keeps_fingers_off_base():
    """Cale |J1|, |J2| <= 45 poza zakazem; nad podstawe TCP trafia od |J2| = 91."""
    j1s = [i / 2 for i in range(-90, 91)]
    assert min(kin.forward(a, b)[0] for a in j1s for b in j1s) > kin.TOOL_LOW_X_MAX_MM + 10
    assert all(kin.tcp_distance_to_base(a, b / 2) > 0 for a in j1s for b in range(-181, 182))


@pytest.mark.parametrize("j1, j2", [(30, 110), (0, 46), (-46, 0), (60, -80), (-102, 0)])
def test_gripper_rehoming_straightens_arm_first(firmware_tool, j1, j2):
    """Zbazowany robot sam ustawia J2 i J1 na 0, zanim Z zjedzie."""
    out = run(firmware_tool, ["HOME", "JOG J1 0", f"JOG J1 {j1}", f"JOG J2 {j2}", "HOME"])
    assert replies(out)[1:] == ["OK"] * 4 and no_contact(out)
    last = out.split("> HOME")[-1]
    moves = re.findall(r"#MOVE (\w+) ([+-])", last)
    down = moves.index(("Z", "-"))
    before = {a for a, _ in moves[:down]}
    assert before == ({"J1"} if j1 else set()) | ({"J2"} if j2 else set())


def test_gripper_rehoming_from_low_folded_arm(firmware_tool):
    """Nisko i ze zlozonym ramieniem: najpierw Z w gore."""
    out = run(firmware_tool, ["HOME", "JOG J1 0", "JOG Z -100", "JOG J2 60", "HOME"])
    assert replies(out)[-1] == "OK" and no_contact(out)
    assert re.findall(r"#MOVE (\w+ [+-])", out.split("> HOME")[-1])[:2] == ["Z +", "J2 -"]


@pytest.mark.parametrize("cmd", ["HOME", "HOME Z"])
@pytest.mark.parametrize("j1, j2, back", [(0, 60, "JOGR J2 -20"), (-50, 0, "JOGR J1 10")])
def test_gripper_homing_refused_when_uncertain(firmware_tool, cmd, j1, j2, back):
    out = run(firmware_tool, ["HOME", "JOG J1 0", f"JOG J1 {j1}", f"JOG J2 {j2}", "ESTOP",
                              cmd, "ENABLE", back, cmd])
    r = replies(out)
    assert r[5].startswith("ERR HOMING_FAIL")
    assert positions(out)[5] == positions(out)[4]
    assert r[8] == "OK" and no_contact(out)


def test_gripper_home_z_alone_needs_straight_arm(firmware_tool, firmware):
    cmds = ["HOME", "JOG J1 0", "JOG J2 60", "HOME Z"]
    assert replies(run(firmware_tool, cmds))[-1].startswith("ERR HOMING_FAIL")
    assert replies(run(firmware, cmds))[-1] == "OK"            # bez chwytaka jak dotad


@pytest.mark.parametrize("start_j2", [-45, 0, 45])
@pytest.mark.parametrize("stop", ["STOP", "ESTOP"])
def test_gripper_first_homing_interrupted_in_j2(firmware_tool, start_j2, stop):
    """J2 stanelo w nieznanym miejscu: HOME czeka na JOGR, a potem jest bezpieczny."""
    out = run(firmware_tool, ["HOME", f"@J2=-85 {stop}", "HOME", "ENABLE", "JOGR J2 45", "HOME",
                              "JOGR J2 45", "HOME"], start=(20, start_j2, -50))
    r = all_replies(out)
    assert r[0].startswith("ERR HOMING_FAIL przerwane")
    assert no_contact(out)
    assert r[-1] == "OK"
    if start_j2 > -45:
        assert r[2].startswith("ERR HOMING_FAIL chwytak")


def test_machine_model_detects_base_hit(firmware_tool):
    """Kontrola samego testu: jog przed bazowaniem nie ma limitow i uderza."""
    assert "#BASE_HIT" in run(firmware_tool, ["JOGR Z -20"], start=(30, 110, -80))


def test_low_zone_over_base(firmware_tool, firmware):
    x, y = kin.forward(30, 110)
    cmds = ["HOME", "JOG J1 30", "JOG J2 110", "JOG Z -88", "JOG Z -88.5",
            "JOG Z 0", "JOG J2 0", "JOG Z -100", "JOG J2 110",
            f"MOVE X{x:.2f} Y{y:.2f} Z0", "JOG J2 30", "JOG Z 0"]
    out = run(firmware_tool, cmds)
    r = replies(out)
    bad = [i for i, x in enumerate(r) if x.startswith("ERR EXCLUSION_ZONE")]
    # 9: cel wysoko, ale Z moze nie zdazyc podniesc sie przed J2.
    assert bad == [4, 8, 9]
    assert all(x.startswith("OK") for i, x in enumerate(r) if i not in bad)
    assert no_contact(out)
    assert all(x.startswith("OK") for x in replies(run(firmware, cmds)))   # bez chwytaka


def test_gripper_random_moves_never_touch(firmware_tool):
    """300 losowych MOVE/JOG, polowa nisko: nic nie dotyka ramy ani podstawy."""
    rng = random.Random(4)
    cmds = ["HOME", "JOG J1 0"]
    for _ in range(300):
        z = rng.choice((rng.uniform(-104, -86), rng.uniform(-104, 160)))
        if rng.random() < 0.6:
            j2 = rng.uniform(-114, 117)
            x, y = kin.forward(rng.uniform(-105, 107), j2)
            cmds.append(f"MOVE X{x:.2f} Y{y:.2f} Z{z:.2f} E{int(j2 > 0)}")
        else:
            cmds.append(rng.choice((f"JOG J1 {rng.uniform(-105, 107):.2f}",
                                    f"JOG J2 {rng.uniform(-114, 117):.2f}", f"JOG Z {z:.2f}")))
    out = run(firmware_tool, cmds)
    r = replies(out)
    assert no_contact(out)
    assert sum(x.startswith("OK") for x in r) > 60
    assert sum("podstawe" in x for x in r) > 10


def test_base_check_against_brute_force():
    """Podzial zakresu katow nie przepuszcza niczego, co znajdzie gesta siatka."""
    rng = random.Random(1)
    hits = blocked = 0
    for _ in range(400):
        a = (rng.uniform(-105, 107), rng.uniform(-114, 117), -95)
        b = (a[0] + rng.uniform(-60, 60), a[1] + rng.uniform(-60, 60), -95)
        brute = min(kin.tcp_distance_to_base(a[0] + (b[0] - a[0]) * u / 25,
                                             a[1] + (b[1] - a[1]) * v / 25)
                    for u in range(26) for v in range(26))
        got = kin.path_hits_base(a, b)
        blocked += got
        hits += brute <= 0
        assert got or brute > 0                    # nigdy nie przepuszcza
        assert not got or brute < 8                # i nie blokuje na wyrost
    assert 0 < hits <= blocked < 400


# ----------------------------------------------------------- przewod J3
def test_j3_cable_limit_survives_rezeroing(firmware):
    out = run(firmware, ["SETHOME", "JOG J1 0", "JOG TOOL 170", "SETHOME TOOL", "STATUS",
                         "JOG TOOL 10", "JOG TOOL 11", "JOGR TOOL 1", "SETHOME",
                         "JOGR TOOL 5", "JOG TOOL -180", "JOGR TOOL -1"])
    r = replies(out)
    assert "TOOL=0.000" in r[4] and "TWIST=170.0" in r[4]
    assert r[5] == "OK"
    for i in (6, 7, 9, 11):
        assert r[i].startswith("ERR JOINT_LIMIT"), i
    assert r[10] == "OK"
    twist = [s[3] / kin.STEPS_PER_DEG_TOOL for s in motor_steps(out)]
    assert max(map(abs, twist)) <= 180.05


def test_j3_limit_in_move_after_rezeroing(firmware):
    out = run(firmware, ["SETHOME", "JOG J1 0", "JOG TOOL -90", "SETHOME TOOL 0",
                         "MOVE X200 Y50 T-91", "MOVE X200 Y50 T-90", "MOVE X200 Y50 T180"])
    r = replies(out)
    assert r[4].startswith("ERR JOINT_LIMIT")
    assert positions(out)[4] == positions(out)[3]
    assert r[5].startswith("OK") and r[6].startswith("OK")


# -------------------------------------------------------------- szczeki
def servo_deg(out):
    return [(int(us) - 544) * 180 / 1856 for us in re.findall(r"#SERVO (\d+)", out)]


def test_jaw_spread_in_mm(firmware):
    spreads = (0, 40, 20, 12.5)
    out = run(firmware, [f"JAW {s}" for s in spreads] + ["GRIP 1", "GRIP 0", "STATUS"])
    deg = servo_deg(out)
    assert deg[0] == pytest.approx(deg[2], abs=0.01)       # start: otwarte
    closed = deg[1]
    for s, d in zip(spreads, deg[1:]):
        assert (d - closed) * TOOL["serwo"]["mm_na_stopien"] * 2 == pytest.approx(s, abs=0.05)
    assert deg[2] - closed == pytest.approx(TOOL["serwo"]["zakres_deg"], abs=0.3)
    assert deg[5:] == pytest.approx([deg[1], deg[2]])      # GRIP 1 = 0 mm, GRIP 0 = 40 mm
    assert all(0 <= d <= 180 for d in deg)
    assert replies(out)[-1].endswith("GRIP=0 JAW=40.0")


@pytest.mark.parametrize("cmd, code", [("JAW 40.5", "JOINT_LIMIT"), ("JAW -1", "JOINT_LIMIT"),
                                       ("JAW NAN", "BAD_CMD"), ("JAW ", "BAD_CMD")])
def test_jaw_rejects_bad_values(firmware, cmd, code):
    out = run(firmware, [cmd])
    assert replies(out)[0].startswith(f"ERR {code}")
    assert len(servo_deg(out)) == 1                        # tylko ustawienie przy starcie


def test_jaw_works_during_motion(firmware):
    out = run(firmware, ["SETHOME", "JOG J1 0", "@J1=-50 JAW 10"])
    assert "ERR" not in out and "DONE" in out


# ---------------------------------------------------- Z pod pradem (P8)
def enabled(out):
    return re.findall(r"EN=(\d{4})", out)                  # J1, J2, Z, TOOL


def test_z_stays_powered_after_estop(firmware):
    out = run(firmware, ["SETHOME", "JOG Z 50", "@Z=0 ESTOP", "JOGR Z 1", "ENABLE",
                         "JOGR Z 1", "DISABLE"])
    en = enabled(out)
    assert en[1] == "0010"
    assert positions(out)[1][2] == pytest.approx(0, abs=0.1)
    assert replies(out)[2].startswith("ERR AXIS_DISABLED")
    assert en[3:] == ["1111", "1111", "0000"]              # DISABLE odlacza takze Z


def test_z_stays_powered_after_limit_hit(firmware):
    out = run(firmware, ["JOGR J2 -50"], start=(0, -100, 0))
    assert "ERR LIMIT_HIT osie: J2" in out
    assert enabled(out) == ["0010"]


def test_z_stays_powered_after_estop_in_homing(firmware):
    out = run(firmware, ["HOME", "@Z=-50 ESTOP"])
    assert enabled(out) == ["0010"]


def test_version_reports_gripper(firmware, firmware_tool):
    assert replies(run(firmware, ["VERSION"])) == ["OK SCARA-FW 2.6 GRIPPER=0"]
    assert replies(run(firmware_tool, ["VERSION"])) == ["OK SCARA-FW 2.6 GRIPPER=1"]


# ------------------------------------------------- ruch wszystkich osi razem
SETUP = ["SETHOME J1 0", "SETHOME J2 0", "SETHOME Z 0"]


def timing(out):
    return [tuple(map(float, m)) for m in
            re.findall(r"#TIME ms=(\S+) desync=(\S+) stall=(\S+)", out)]


def test_axes_start_and_finish_together(firmware_timed):
    moves = ["MOVE X150 Y100 Z20 T90", "MOVE X200 Y-50 Z18 T85", "MOVE X120 Y130 Z60 T0"]
    out = run(firmware_timed, SETUP + moves)
    assert all(x.startswith("OK") for x in replies(out))
    for (_, desync, _), cmd in list(zip(timing(out), SETUP + moves))[3:]:
        assert desync < 0.02, cmd
    for cmd, pos in zip(moves, positions(out)[3:]):
        x, y = map(float, re.findall(r"[XY](\S+)", cmd)[:2])
        assert kin.forward(*pos[:2]) == pytest.approx((x, y), abs=0.1)


def test_coordinated_move_not_slower_than_slowest_axis(firmware_timed):
    """Czas calego ruchu = czas najwolniejszej osi jadacej samodzielnie."""
    x, y = kin.forward(40, 50)
    solo = timing(run(firmware_timed, SETUP + ["JOG J1 40", "JOG J2 50", "JOG Z 20"]))[3:]
    both = timing(run(firmware_timed, SETUP + [f"MOVE X{x:.3f} Y{y:.3f} Z20"]))[3]
    slowest = max(t for t, _, _ in solo)
    assert slowest * 0.99 <= both[0] <= slowest * 1.15


@pytest.mark.parametrize("pct", [10, 50])
def test_speed_change_keeps_axes_together(firmware_timed, pct):
    out = run(firmware_timed, SETUP + ["MOVE X100 Y120 Z40", f"@Z=15 SPEED {pct}", "SPEED 100",
                                       "MOVE X200 Y0 Z0"])
    slow, _, full = timing(out)[3:]
    assert slow[1] < 0.03 and full[1] < 0.02
    assert slow[0] > full[0]


def test_stop_during_coordinated_move(firmware_timed):
    out = run(firmware_timed, SETUP + ["MOVE X100 Y120 Z40", "@Z=15 STOP", "JOG Z 0"])
    assert "DONE" in out and replies(out)[-1] == "OK"


def test_homing_speed_not_changed_by_previous_move(firmware_timed):
    """Ruch skoordynowany zmniejsza przyspieszenia; HOME ma ich nie odziedziczyc."""
    direct = timing(run(firmware_timed, SETUP + ["HOME Z"]))[3][0]
    after = timing(run(firmware_timed, SETUP + ["MOVE X150 Y100 Z1", "JOG Z 0", "HOME Z"]))[5][0]
    assert after == pytest.approx(direct, rel=0.01)


def test_status_does_not_stall_steps(firmware_timed):
    """STATUS ma ponad 100 znakow, bufor nadawczy 63: kroki nie moga na niego czekac."""
    out = run(firmware_timed, SETUP + ["JOG J1 60", "@J1=10 STATUS", "@J1=20 STATUS",
                                       "@J1=30 ESTOP"])
    line = next(x for x in out.splitlines() if x.startswith("OK STATE=MOVING"))
    assert len(line) > 90
    assert timing(out)[3][2] == 0
    status = dict(t.split("=") for t in line.split()[1:])
    assert kin.forward(float(status["J1"]), float(status["J2"])) == pytest.approx(
        (float(status["X"]), float(status["Y"])), abs=0.01)


def test_replies_stay_in_order_after_status(firmware):
    out = run(firmware, SETUP + ["JOG J1 60", "@J1=10 STATUS", "@J1=10.1 PING",
                                 "@J1=10.2 VERSION"])
    got = [x for x in all_replies(out)[4:]]
    assert [g[:8] for g in got] == ["OK STATE", "OK PONG", "ERR BUSY"]


def test_limit_hit_message_waits_for_status_line(firmware):
    out = run(firmware, ["JOGR J2 -50", "@J2=-114.9 STATUS"], start=(0, -100, 0))
    lines = [x for x in out.splitlines() if x.startswith(("OK", "ERR"))]
    assert lines[1].startswith("OK STATE") and " JAW=" in lines[1]
    assert lines[2].startswith("ERR LIMIT_HIT osie: J2")


# ------------------------------------------------ orientacja narzedzia (P12)
def tool_deg(out):
    return [s[3] / kin.STEPS_PER_DEG_TOOL for s in motor_steps(out)]


def phis(out):
    return [j1 + j2 + t for (j1, j2, _), t in zip(positions(out), tool_deg(out))]


def wrapped(a, b):
    return abs((a - b + 180) % 360 - 180)


def test_move_with_orientation(firmware):
    """MOVE ... P<phi>: J3 = phi - J1 - J2, takze przy zmianie strony lokcia."""
    targets = [(200, 50, 1, 0), (150, -120, 1, 0), (200, 0, 0, 0), (180, 60, 0, 90),
               (120, 150, 1, 90), (240, 0, 1, -30)]
    out = run(firmware, SETUP + [f"MOVE X{x} Y{y} P{phi} E{e}" for x, y, e, phi in targets])
    for (x, y, e, phi), pos, got, t, line in zip(
            targets, positions(out)[3:], phis(out)[3:], tool_deg(out)[3:], replies(out)[3:]):
        assert line.startswith("OK J1=") and " TOOL=" in line
        assert kin.forward(*pos[:2]) == pytest.approx((x, y), abs=0.1)
        assert wrapped(got, phi) < 0.06
        assert abs(t) <= 180.02


def test_orientation_constant_during_move(firmware_timed):
    """Osie jada wspolnie, wiec detal nie obraca sie takze w srodku ruchu."""
    out = run(firmware_timed, SETUP + ["MOVE X150 Y-120 P0", "MOVE X200 Y100 P0"])
    assert all(x.startswith("OK") for x in replies(out))
    worst = [float(x) for x in re.findall(r"#PHI min=\S+ max=\S+ span=(\S+)", out)]
    assert worst[4] < 0.1


def test_orientation_rejected_instead_of_360_jump(firmware):
    start = ["SETHOME J1 60", "SETHOME J2 0", "SETHOME Z 0"]
    ok = run(firmware, start + ["JOG TOOL -60", "MOVE X270 Y-60 P0"])
    assert replies(ok)[-1].startswith("OK") and wrapped(phis(ok)[-1] + 60, 0) < 0.06
    # J3 = 170, a obrot ramienia o ok. -65 wymagalby J3 = 235.
    out = run(firmware, start + ["JOG TOOL 170", "MOVE X270 Y-60 P230", "MOVE X270 Y-60 T-100"])
    r = replies(out)
    assert r[4].startswith("ERR JOINT_LIMIT orientacja")
    assert positions(out)[4] == positions(out)[3]
    assert r[5].startswith("OK")                       # T dziala jak dotad


def test_orientation_respects_cable_twist(firmware):
    """Po SETHOME TOOL limit liczy sie od zera przewodu, nie od wspolrzednej."""
    out = run(firmware, SETUP + ["JOG TOOL 150", "SETHOME TOOL 0", "MOVE X270 Y0 P60",
                                 "MOVE X270 Y0 P20"])
    r = replies(out)
    assert r[5].startswith("ERR JOINT_LIMIT") and r[6].startswith("OK")


def test_half_turn_uses_free_side(firmware):
    out = run(firmware, SETUP + ["JOG TOOL 90", "MOVE X279.9 Y0 P270"])
    assert replies(out)[-1].startswith("OK")
    assert tool_deg(out)[-1] == pytest.approx(-90, abs=2)


@pytest.mark.parametrize("args", ["X200 Y50 T10 P10", "X200 Y50 PNAN", "X200 Y50 PX"])
def test_orientation_bad_arguments(firmware, args):
    assert replies(run(firmware, SETUP + [f"MOVE {args}"]))[-1].startswith("ERR BAD_CMD")


def test_orientation_agrees_with_simulator(firmware):
    rng = random.Random(12)
    cmds = list(SETUP)
    for _ in range(60):
        j2 = rng.uniform(-110, 110)
        x, y = kin.forward(rng.uniform(-70, 70), j2)
        cmds.append(f"MOVE X{x:.2f} Y{y:.2f} P{rng.uniform(-360, 360):.1f} E{int(j2 > 0)}")
        if rng.random() < 0.3:
            cmds.append(f"JOG TOOL {rng.uniform(-180, 180):.1f}")
    got, fw = agree(firmware, transport.SimulatedTransport(), cmds)
    assert any(x.startswith("ERR JOINT_LIMIT orientacja") for x in fw)
    for a, b in zip(got, fw):
        if " TOOL=" in b:
            ta, tb = (float(x.split("TOOL=")[1]) for x in (a, b))
            assert ta == pytest.approx(tb, abs=0.1)
