"""Testy protokolu bez ROS: parser STATUS, MOVE i LineClient na symulatorze firmware."""

import math
import sys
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
    urdf = (REPO / "sim" / "scara.urdf").read_text()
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
