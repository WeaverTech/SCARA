"""Testy protokolu bez ROS: parser STATUS, MOVE i LineClient na symulatorze firmware."""

import math
import sys
import threading
import time
from pathlib import Path

import pytest

PKG = Path(__file__).resolve().parents[1]
REPO = PKG.parents[1]
sys.path.insert(0, str(PKG))
sys.path.insert(0, str(REPO / "webapp"))

from backend.transport import SimulatedTransport  # noqa: E402
from scara_ros.protocol import (  # noqa: E402
    JOINT_NAMES, FirmwareError, LineClient, format_move, parse_status,
)

STATUS_LINE = ("STATE=IDLE HOMED=1 X=150.000 Y=-20.500 Z=30.000 "
               "J1=10.000 J2=-45.000 TOOL=90.000 SPEED=50 GRIP=1")


def test_joint_names_match_urdf():
    for file in ("scara.urdf", "scara_chwytak.urdf"):
        urdf = (REPO / "sim" / file).read_text()
        for name in JOINT_NAMES:
            assert f'<joint name="{name}"' in urdf


def test_parse_status_units():
    st = parse_status(STATUS_LINE)
    assert st.homed and st.state == "IDLE"
    assert st.speed_pct == 50 and st.grip_closed is True
    z, j1, j2, tool = st.joint_positions()
    assert z == pytest.approx(0.030)
    assert j1 == pytest.approx(math.radians(10.0))
    assert j2 == pytest.approx(math.radians(-45.0))
    assert tool == pytest.approx(math.pi / 2)


def test_parse_status_rejects_garbage():
    with pytest.raises(FirmwareError) as err:
        parse_status("STATE=IDLE")
    assert err.value.code == "BAD_REPLY"


def test_format_move():
    assert format_move(150, -20.5, 30, elbow_up=False) == "MOVE X150.000 Y-20.500 Z30.000 E0"
    assert format_move(1, 2) == "MOVE X1.000 Y2.000 E1"


def test_client_against_simulator():
    client = LineClient(SimulatedTransport())
    assert client.command("PING") == "PONG"
    assert not client.status().homed

    with pytest.raises(FirmwareError) as err:
        client.command(format_move(150, 0, 10))
    assert err.value.code == "NOT_HOMED"

    client.command("SETHOME")
    reply = client.command(format_move(150, 50, -95))
    assert "J1=" in reply and "J2=" in reply

    deadline = time.monotonic() + 30
    while client.status().state != "IDLE" and time.monotonic() < deadline:
        time.sleep(0.05)
    st = client.status()
    assert st.state == "IDLE"
    assert st.x_mm == pytest.approx(150.0, abs=0.01)
    assert st.y_mm == pytest.approx(50.0, abs=0.01)
    assert st.z_mm == pytest.approx(-95.0, abs=0.01)


def test_client_reports_firmware_errors():
    client = LineClient(SimulatedTransport())
    client.command("SETHOME")
    with pytest.raises(FirmwareError) as err:
        client.command(format_move(500, 0))
    assert err.value.code == "OUT_OF_REACH"


@pytest.mark.parametrize("stop", ["STOP", "ESTOP"])
def test_urgent_interrupts_homing(stop):
    sim = SimulatedTransport()
    sim.homing_time = 30.0
    client = LineClient(sim)
    errors = []

    def home():
        try:
            client.command("HOME", timeout=20)
        except FirmwareError as exc:
            errors.append(exc.code)

    thread = threading.Thread(target=home)
    thread.start()
    time.sleep(0.2)
    t0 = time.monotonic()
    assert client.urgent(stop) == ""
    assert time.monotonic() - t0 < 1.0
    thread.join(1.0)
    assert errors == ["HOMING_FAIL"]
    assert client.command("PING") == "PONG"


def test_limit_hit_does_not_shift_replies():
    sim = SimulatedTransport()
    seen = []
    client = LineClient(sim, on_async_error=lambda exc: seen.append(exc.code))
    client.command("PING")
    sim._out.append("ERR LIMIT_HIT osie: J1 - wymagany ponowny HOME")
    assert client.command("PING") == "PONG"
    assert client.status().state == "IDLE"
    assert seen == ["LIMIT_HIT"]


def test_collision_with_frame_rejected():
    """Sterownik dostaje EXCLUSION_ZONE dla polozen z tabeli YAML kolizje[1]."""
    client = LineClient(SimulatedTransport())
    client.command("SETHOME J1 100")
    client.command("SETHOME J2 79")
    client.command("SETHOME Z 0")
    client.command("JOGR J2 0.5")
    time.sleep(0.1)
    with pytest.raises(FirmwareError) as err:
        client.command("JOGR J2 1")
    assert err.value.code == "EXCLUSION_ZONE"


def test_gripper_variant():
    client = LineClient(SimulatedTransport(gripper=True))
    assert client.command("VERSION").endswith("GRIPPER=1")
    client.command("JAW 15")
    assert client.status().jaw_mm == 15.0 and client.status().grip_closed is True
    with pytest.raises(FirmwareError) as err:
        client.command("HOME J2")            # najpierw Z, potem J2
    assert err.value.code == "NOT_HOMED"


def test_format_move_with_orientation():
    assert format_move(150, 20, phi_deg=45) == "MOVE X150.000 Y20.000 P45.000 E1"
    client = LineClient(SimulatedTransport())
    for cmd in ("SETHOME J1 0", "SETHOME J2 0", "SETHOME Z 0"):
        client.command(cmd)
    client.command(format_move(279, 5, phi_deg=0))
    time.sleep(0.6)
    st = client.status()
    assert st.j1_deg + st.j2_deg + st.tool_deg == pytest.approx(0, abs=0.05)
