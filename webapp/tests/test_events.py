"""Strumien zdarzen do GUI: bez zaleglosci, bez smieci w konsoli, z wykryciem ciszy."""

import asyncio
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from webapp.backend import main
from webapp.backend import robot_manager as rm
from webapp.backend.models import Program, Step
from webapp.backend.storage import Storage


@pytest.fixture
def robot(tmp_path):
    events = []
    mgr = rm.RobotManager(Storage(tmp_path), events.append)
    mgr.connect("sim")
    yield mgr, events
    mgr.disconnect()


def of(events, kind):
    return [e for e in events if e["type"] == kind]


def test_polling_stays_out_of_console(robot):
    mgr, events = robot
    time.sleep(0.5)
    events.clear()
    time.sleep(0.6)
    assert of(events, "log") == []
    mgr.raw_command("STATUS")                       # reczny STATUS w konsoli widac
    lines = [(e["direction"], e["line"][:8]) for e in of(events, "log")]
    assert lines == [("tx", "STATUS"), ("rx", "OK STATE")]


def test_status_sent_only_on_change(robot):
    mgr, events = robot
    time.sleep(0.3)
    events.clear()
    time.sleep(1.5)
    assert 1 <= len(of(events, "status")) <= 2      # przypomnienie co sekunde
    events.clear()
    mgr.jog_relative("J1", 15, wait=True)
    assert len(of(events, "status")) >= 4           # w ruchu ok. 10/s


def test_silent_firmware_is_reported(robot, monkeypatch):
    mgr, events = robot
    wait_for = lambda f: next(  # noqa: E731
        (True for _ in range(600) if f() or time.sleep(0.01)), False)
    assert wait_for(lambda: mgr.status().get("x") is not None)
    real = mgr._transport.write_line
    monkeypatch.setattr(mgr._transport, "write_line", lambda line: None)
    assert wait_for(lambda: of(events, "alarm"))
    assert "nie odpowiada" in of(events, "alarm")[0]["detail"]
    assert "x" not in of(events, "status")[-1]["data"]
    monkeypatch.setattr(mgr._transport, "write_line", real)
    assert wait_for(lambda: mgr.status().get("x") is not None)   # sam wraca
    assert len(of(events, "alarm")) == 1


def test_slow_tab_gets_latest_status_and_no_backlog():
    async def scenario():
        client = main._Client()
        for i in range(2000):
            client.put({"type": "status", "n": i})
            client.put({"type": "log", "n": i})
        client.put({"type": "alarm"})
        got = []
        while client._events:
            got.append(await client.get())
        return got

    got = asyncio.run(scenario())
    assert len(got) <= main.MAX_QUEUED_EVENTS + 2
    assert [e["n"] for e in got if e["type"] == "status"] == [1999]
    assert got[-1] == {"type": "alarm"}


def test_reset_during_program_ends_it(robot):
    """Bez DONE program czekalby 10 minut."""
    mgr, events = robot
    for cmd in ("SETHOME J1 0", "SETHOME J2 0", "SETHOME Z 0"):
        mgr.command(cmd)
    mgr.run_program(Program(name="p", steps=[Step(type="move_z", value=100)]))
    sim = mgr._transport
    while not sim._any_moving():
        time.sleep(0.01)
    with sim._lock:
        sim._stop(time.monotonic())
        sim._done_pending = sim.homed = False
        sim._out.append("READY SCARA-FW 2.5 (SIM)")
    deadline = time.monotonic() + 2
    while mgr.program_running and time.monotonic() < deadline:
        time.sleep(0.01)
    assert of(events, "program")[-1]["state"] == "error"
    assert "ponownie" in of(events, "alarm")[0]["detail"]
    assert mgr.command("PING") == "PONG"
