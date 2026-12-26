"""Testy kinematyki SCARA: round-trip FK/IK, limity, mapowanie krokow."""

import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import pytest
import yaml

from kinematics import (
    GEOMETRY,
    J1_STEPS_PER_DEG,
    J2_STEPS_PER_DEG,
    TOOL_STEPS_PER_DEG,
    Z_COL_EXCLUSION_R,
    Z_STEPS_PER_MM,
    JointState,
    Pose,
    ScaraKinematics,
)


HERE = Path(__file__).resolve().parent


@pytest.fixture
def kin() -> ScaraKinematics:
    return ScaraKinematics()


def test_constants_match_firmware():
    # (200 * 16 * 20) / 360 = 177.7778 (bark, cykloidalna 20:1)
    assert J1_STEPS_PER_DEG == pytest.approx(177.7778, abs=1e-3)
    # (200 * 16 * 60/16) / 360 = 33.3333 (lokiec i efektor, pasek GT2 60/16)
    assert J2_STEPS_PER_DEG == pytest.approx(33.3333, abs=1e-3)
    assert TOOL_STEPS_PER_DEG == pytest.approx(33.3333, abs=1e-3)
    # Sruba napedowa osi Z.
    assert Z_STEPS_PER_MM == pytest.approx(400.0, abs=1e-6)


def test_geometry_matches_yaml():
    kin = ScaraKinematics()
    assert kin.l1 == pytest.approx(0.139930, abs=1e-9)
    assert kin.l2 == pytest.approx(0.140000, abs=1e-9)
    # MAX_REACH = L1 + L2 = 279.930 mm, MIN_REACH = |L1 - L2| = 0.070 mm
    assert (kin.l1 + kin.l2) * 1000.0 == pytest.approx(279.930, abs=1e-6)
    assert abs(kin.l1 - kin.l2) * 1000.0 == pytest.approx(0.070, abs=1e-6)


def load_urdf(name):
    root = ET.parse(HERE / name).getroot()
    return ({x.get("name"): x for x in root.iter("link")},
            {x.get("name"): x for x in root.iter("joint")})


def xyz(element):
    return tuple(float(v) for v in element.find("origin").get("xyz").split())


def urdf_fk(joints, q, link="tool_tip"):
    """Polozenie czlonu w ukladzie world: przejscie po stawach od konca do world."""
    by_child = {j.find("child").get("link"): j for j in joints.values()}
    x, y, z = 0.0, 0.0, 0.0
    while link != "world":
        joint = by_child[link]
        angle = q.get(joint.get("name"), 0.0)
        if joint.get("type") == "prismatic":
            z += angle
        elif joint.get("type") == "revolute":
            x, y = (x * math.cos(angle) - y * math.sin(angle),
                    x * math.sin(angle) + y * math.cos(angle))
        ox, oy, oz = xyz(joint)
        x, y, z = x + ox, y + oy, z + oz
        link = joint.find("parent").get("link")
    return x, y, z


URDFS = pytest.mark.parametrize("name, tip", [("scara.urdf", "kolnierz_xyz"),
                                              ("scara_chwytak.urdf", "tcp_chwytaka_xyz")])


def test_urdf_files_are_current():
    """Po zmianie YAML trzeba uruchomic python3 sim/make_urdf.py."""
    import make_urdf
    for name, gripper in make_urdf.FILES.items():
        assert (HERE / name).read_text(encoding="utf-8") == make_urdf.build(gripper), name


@URDFS
def test_urdf_limits(kin, name, tip):
    _, joints = load_urdf(name)
    for joint, limits in (("z_lift", kin.z_limits), ("shoulder", kin.theta1_limits),
                          ("elbow", kin.theta2_limits), ("tool", kin.theta_tool_limits)):
        lim = joints[joint].find("limit")
        assert (float(lim.get("lower")), float(lim.get("upper"))) == pytest.approx(limits, abs=1e-4)


@URDFS
def test_urdf_tip_matches_model_vectors(name, tip):
    """Koncowka URDF == wektory policzone z modelu (x, y i wysokosc), 0.01 mm."""
    _, joints = load_urdf(name)
    vectors = json.loads((HERE.parent / "config" / "wektory_testowe.json").read_text("utf-8"))
    for v in vectors["fk"]:
        q = {"z_lift": v["Z"] / 1000, "shoulder": math.radians(v["J1"]),
             "elbow": math.radians(v["J2"]), "tool": math.radians(v["J3"])}
        x, y, z = (c * 1000 for c in urdf_fk(joints, q))
        assert (x - GEOMETRY.column_offset_mm, y, z) == pytest.approx(v[tip], abs=0.01), v["id"]
    assert urdf_fk(joints, {}, "table")[2] == pytest.approx(-0.020)


@URDFS
def test_urdf_masses_from_yaml(name, tip):
    links, joints = load_urdf(name)
    masses = yaml.safe_load(
        (HERE.parent / "config" / "geometria_robota.yaml").read_text("utf-8"))["masy"]
    names = {"base_column": "rama", "z_carriage": "wozek", "link1": "czlon1",
             "link2": "czlon2", "tool_link": "j3"}
    if "chwytak" in name:
        names["gripper"] = "chwytak"
    total = 0.0
    for link, key in names.items():
        inertial, want = links[link].find("inertial"), masses[key]
        mass = float(inertial.find("mass").get("value"))
        assert mass == want["masa_kg"]
        total += mass
        # Srodek masy wzgledem osi, od ktorej liczy go YAML (rama i wozek: os J1).
        shift = GEOMETRY.column_offset_mm / 1000 if key in ("rama", "wozek") else 0.0
        x, y, z = xyz(inertial)
        assert (x - shift, y, z) == pytest.approx(want["srodek_masy_m"], abs=1e-6)
        i = {k: float(v) for k, v in inertial.find("inertia").attrib.items()}
        assert i == pytest.approx({k: float(v) for k, v in want["bezwladnosc_kgm2"].items()})
        # Tensor fizycznie mozliwy: dodatni i z nierownoscia trojkata.
        tensor = np.array([[i["ixx"], i["ixy"], i["ixz"]], [i["ixy"], i["iyy"], i["iyz"]],
                           [i["ixz"], i["iyz"], i["izz"]]])
        e = sorted(np.linalg.eigvalsh(tensor))
        assert e[0] > 0 and e[0] + e[1] > e[2] * 0.999, key
    if "chwytak" in name:
        assert total == pytest.approx(masses["razem_kg"], abs=0.002)


def test_new_limits(kin):
    assert (GEOMETRY.j1_min, GEOMETRY.j1_max) == (-105.5, 107.0)
    assert (GEOMETRY.j2_min, GEOMETRY.j2_max) == (-114.0, 117.0)
    assert (GEOMETRY.z_min, GEOMETRY.z_max) == (-104.0, 162.0)
    assert not kin.within_limits(JointState(theta1=math.radians(110)))
    assert not kin.within_limits(JointState(theta2=math.radians(-116)))


def test_collision_zone_from_yaml(kin):
    """Czlon 2 / slupek ramy: J2 o znaku J1 najwyzej wg YAML kolizje[1]."""
    q = lambda j1, j2: JointState(theta1=math.radians(j1), theta2=math.radians(j2))  # noqa: E731
    for s in (1, -1):
        assert not kin.in_collision_zone(q(s * 100, s * 79.9))
        assert kin.in_collision_zone(q(s * 100, s * 80.1))
        assert kin.in_collision_zone(q(s * 87.5, s * 95.1))
        assert not kin.in_collision_zone(q(s * 100, -s * 110))
        assert not kin.in_collision_zone(q(s * 49, s * 114))
    # Oba konce dobre, ale osie nie sa zsynchronizowane.
    assert kin.path_hits_collision_zone(q(100, 0), q(0, 110))
    assert not kin.path_hits_collision_zone(q(40, 0), q(0, 110))


def test_gripper_limits():
    """Z chwytakiem: limity z sekcji narzedzie i zakaz nisko nad podstawa."""
    q = lambda j1, j2, z=0.0: JointState(  # noqa: E731
        theta1=math.radians(j1), theta2=math.radians(j2), z=z)
    bare, tool = ScaraKinematics(), ScaraKinematics(tool=True)
    assert not bare.in_collision_zone(q(100, 79)) and tool.in_collision_zone(q(100, 79))
    assert not tool.in_collision_zone(q(100, 75))
    for z, hit in ((-0.095, True), (0.0, False)):
        assert not bare.path_hits_collision_zone(q(30, 0, z), q(30, 110, z))
        assert tool.path_hits_collision_zone(q(30, 0, z), q(30, 110, z)) == hit


def test_column_exclusion_zone():
    kin = ScaraKinematics()
    # Punkt w srodku kolumny (x = -z_offset) - zabroniony.
    assert kin.in_column_exclusion(-kin.z_offset, 0.0)
    # 1 mm przed i 1 mm za brzegiem strefy.
    r = Z_COL_EXCLUSION_R
    assert kin.in_column_exclusion(-kin.z_offset + r - 0.001, 0.0)
    assert not kin.in_column_exclusion(-kin.z_offset + r + 0.001, 0.0)
    # Typowy punkt roboczy przed robotem - poza strefa.
    assert not kin.in_column_exclusion(0.200, 0.050)


@pytest.mark.parametrize(
    "t1_deg,t2_deg,tool_deg,z",
    [
        (30, 45, 0, 0.10),
        (0, 90, 15, 0.0),
        (-45, -60, -30, 0.20),
        (120, -90, 45, 0.05),
        (10, 5, 0, 0.30),
    ],
)
def test_fk_ik_roundtrip(kin, t1_deg, t2_deg, tool_deg, z):
    q = JointState(
        z=z,
        theta1=math.radians(t1_deg),
        theta2=math.radians(t2_deg),
        theta_tool=math.radians(tool_deg),
    )
    pose = kin.forward(q)
    elbow = "up" if t2_deg >= 0 else "down"
    q_back = kin.inverse(pose, elbow=elbow)
    assert q_back is not None

    pose_back = kin.forward(q_back)
    assert pose_back.x == pytest.approx(pose.x, abs=1e-6)
    assert pose_back.y == pytest.approx(pose.y, abs=1e-6)
    assert pose_back.z == pytest.approx(pose.z, abs=1e-9)
    # Orientacja narzedzia (z dokladnoscia do 2*pi).
    dphi = math.atan2(
        math.sin(pose_back.phi - pose.phi), math.cos(pose_back.phi - pose.phi)
    )
    assert dphi == pytest.approx(0.0, abs=1e-6)


def test_out_of_reach_returns_none(kin):
    pose = Pose(x=kin.l1 + kin.l2 + 0.05, y=0.0, z=0.1, phi=0.0)
    assert kin.inverse(pose) is None


def test_inner_limit_out_of_reach():
    kin = ScaraKinematics(l1=0.150, l2=0.100)
    # Punkt blizej niz |L1 - L2| = 0.05 m.
    pose = Pose(x=0.01, y=0.0, z=0.1, phi=0.0)
    assert kin.inverse(pose) is None


def test_elbow_up_down_differ(kin):
    pose = Pose(x=0.15, y=0.10, z=0.1, phi=0.0)
    up = kin.inverse(pose, elbow="up")
    down = kin.inverse(pose, elbow="down")
    assert up is not None and down is not None
    assert up.theta2 * down.theta2 <= 0  # przeciwne znaki
    # Obie konfiguracje musza dawac ten sam TCP.
    for q in (up, down):
        pb = kin.forward(q)
        assert pb.x == pytest.approx(pose.x, abs=1e-6)
        assert pb.y == pytest.approx(pose.y, abs=1e-6)


def test_step_mapping(kin):
    q = JointState(z=0.010, theta1=math.radians(1.0),
                   theta2=math.radians(1.0), theta_tool=0.0)
    steps = kin.joint_to_steps(q)
    assert steps["z"] == round(10.0 * Z_STEPS_PER_MM)  # 10 mm
    assert steps["shoulder"] == round(J1_STEPS_PER_DEG)  # 1 deg (20:1)
    assert steps["elbow"] == round(J2_STEPS_PER_DEG)  # 1 deg (pasek 60/16)


def test_within_limits(kin):
    ok = JointState(z=0.1, theta1=0.0, theta2=0.0, theta_tool=0.0)
    assert kin.within_limits(ok)
    too_high = JointState(z=0.5, theta1=0.0, theta2=0.0, theta_tool=0.0)
    assert not kin.within_limits(too_high)
