"""STOP / E-STOP: zatrzymuja robota od razu, bez wzgledu na to, co akurat trwa."""

import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from webapp.backend import robot_manager as rm
from webapp.backend.models import Point, Program, Step
from webapp.backend.robot_manager import RobotError, RobotManager
from webapp.backend.storage import Storage
from webapp.backend.transport import SimulatedTransport


class Recorder(SimulatedTransport):
    """Symulator, ktory zapisuje czas kazdej komendy."""

    def __init__(self):
        super().__init__()
        self.sent = []
        self.broken = False

    def write_line(self, line):
        self.sent.append((time.monotonic(), line))
        super().write_line(line)

    def read_line(self, timeout=0.1):
        if self.broken:
            raise OSError("USB odlaczone")
        return super().read_line(timeout)

    def times(self, prefix):
        return [t for t, line in self.sent if line.startswith(prefix)]


@pytest.fixture
def setup(tmp_path, monkeypatch):
    sims = []

    def factory(_port):
        sims.append(Recorder())
        return sims[-1]

    monkeypatch.setattr(rm, "open_transport", factory)
    events = []
    storage = Storage(tmp_path)
    mgr = RobotManager(storage, events.append)
    mgr.connect("sim")
    mgr.command("SETHOME")
    yield mgr, sims, events, storage
    mgr.disconnect()


def wait_for(predicate, timeout=5.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def states(events, kind="program"):
    return [e["state"] for e in events if e["type"] == kind]


@pytest.mark.parametrize("action, cmd", [("estop", "ESTOP"), ("stop", "STOP"),
                                         ("stop_program", "STOP")])
def test_stop_during_program_is_immediate(setup, action, cmd):
    mgr, (sim,), events, _ = setup
    mgr.run_program(Program(name="p", steps=[Step(type="move_z", value=100)]))
    assert wait_for(lambda: sim.z.moving(time.monotonic()))
    t0 = time.monotonic()
    getattr(mgr, action)()
    assert time.monotonic() - t0 < 1.0
    assert sim.times(cmd)[0] - t0 < 0.2          # wczesniej: 5 s
    assert not sim._any_moving()
    assert not mgr.program_running
    assert states(events)[-1] == "stopped"       # nie "finished"


@pytest.mark.parametrize("action", ["stop", "estop"])
def test_stop_during_linear(setup, action):
    mgr, (sim,), events, _ = setup
    mgr.move_joint(200, 50, wait=True)
    mgr.start_linear(200, -50)
    assert wait_for(lambda: len(sim.times("MOVE")) > 3)
    getattr(mgr, action)()
    count = len(sim.times("MOVE"))
    time.sleep(0.5)
    assert len(sim.times("MOVE")) == count       # wczesniej: kolejne segmenty
    assert not sim._any_moving()
    assert not mgr.sequence_running
    assert states(events, "linear") == ["stopped"]


@pytest.mark.parametrize("action, cmd", [("estop", "ESTOP"), ("stop", "STOP")])
def test_stop_during_homing(setup, action, cmd):
    mgr, (sim,), _, _ = setup
    sim.homing_time = 30.0
    errors = []

    def home():
        try:
            mgr.home()
        except RobotError as exc:
            errors.append(exc.code)

    thread = threading.Thread(target=home)
    thread.start()
    assert wait_for(lambda: sim.times("HOME"))
    t0 = time.monotonic()
    getattr(mgr, action)()
    assert sim.times(cmd)[0] - t0 < 0.2
    thread.join(1.0)
    assert not thread.is_alive()
    assert errors == ["HOMING_FAIL"]             # odpowiedzi sie nie zamienily
    assert mgr.command("PING") == "PONG"
    assert "HOMED=0" in mgr.command("STATUS")


def test_stop_while_paused(setup):
    mgr, (sim,), events, _ = setup
    mgr.run_program(Program(name="p", repeat=100, steps=[Step(type="wait", value=0.05)]))
    mgr.pause_program()
    assert wait_for(lambda: "paused" in states(events))
    mgr.stop()
    assert not mgr.program_running
    assert states(events)[-1] == "stopped"


def test_stop_interrupts_wait_step(setup):
    mgr, _, events, _ = setup
    mgr.run_program(Program(name="p", steps=[Step(type="wait", value=30)]))
    time.sleep(0.1)
    t0 = time.monotonic()
    mgr.stop()
    assert time.monotonic() - t0 < 1.0
    assert states(events)[-1] == "stopped"


def test_restart_after_stop(setup):
    mgr, _, events, _ = setup
    program = Program(name="p", steps=[Step(type="wait", value=0.2)])
    mgr.run_program(program)
    mgr.stop()
    mgr.run_program(program)
    assert wait_for(lambda: not mgr.program_running)
    assert states(events)[-1] == "finished"


def test_manual_motion_refused_during_sequence(setup):
    mgr, _, _, _ = setup
    mgr.run_program(Program(name="p", steps=[Step(type="wait", value=30)]))
    for call in (lambda: mgr.jog_relative("J1", 1), lambda: mgr.home(),
                 lambda: mgr.set_home(), lambda: mgr.start_linear(200, 0),
                 lambda: mgr.raw_command("JOGR J1 1")):
        with pytest.raises(RobotError) as exc:
            call()
        assert exc.value.code == "PROGRAM_RUNNING"
    mgr.raw_command("stop")                      # STOP z konsoli tez przerywa program
    assert not mgr.program_running


def test_limit_hit_fails_program(setup):
    mgr, (sim,), events, _ = setup
    mgr.run_program(Program(name="p", steps=[Step(type="move_z", value=100)]))
    assert wait_for(lambda: sim.z.moving(time.monotonic()))
    with sim._lock:                              # jak checkLimitFlags() w firmware
        sim._estop(time.monotonic())
        sim._out.append("ERR LIMIT_HIT osie: Z - wymagany ponowny HOME")
    assert wait_for(lambda: not mgr.program_running)
    assert states(events)[-1] == "error"         # wczesniej: "finished"
    assert mgr.command("PING") == "PONG"         # LIMIT_HIT nie zjadl odpowiedzi


def test_estop_then_enable_and_home(setup):
    mgr, _, _, _ = setup
    mgr.jog("J1", 0, wait=True)
    mgr.estop()
    with pytest.raises(RobotError) as exc:
        mgr.jog_relative("J1", 5)
    assert exc.value.code == "AXIS_DISABLED"
    mgr.enable()
    mgr.jog_relative("J1", 5, wait=True)
    mgr.home()
    assert "HOMED=1" in mgr.command("STATUS")


def test_lost_connection_releases_waiters_and_allows_reconnect(setup):
    mgr, sims, events, _ = setup
    mgr.run_program(Program(name="p", steps=[Step(type="move_z", value=100)]))
    assert wait_for(lambda: sims[0].z.moving(time.monotonic()))
    sims[0].broken = True
    assert wait_for(lambda: not mgr.program_running)
    assert not mgr.connected
    with pytest.raises(RobotError) as exc:
        mgr.estop()
    assert exc.value.code == "NOT_CONNECTED"
    mgr.connect("sim")                           # wczesniej: ALREADY_CONNECTED
    assert mgr.command("PING") == "PONG"


def test_disconnect_stops_program(setup):
    mgr, (sim,), _, _ = setup
    mgr.run_program(Program(name="p", steps=[Step(type="move_z", value=100)]))
    assert wait_for(lambda: sim.z.moving(time.monotonic()))
    mgr.disconnect()
    assert sim.times("STOP") and not sim._any_moving()


def test_teach_requires_homing(setup, monkeypatch):
    from fastapi import HTTPException

    from webapp.backend import main
    mgr, _, _, storage = setup
    monkeypatch.setattr(main, "manager", mgr)
    monkeypatch.setattr(main, "storage", storage)
    assert wait_for(lambda: mgr.status().get("homed"))
    assert isinstance(main.api_teach_point("a"), Point)
    mgr.estop()
    assert wait_for(lambda: mgr.status().get("homed") is False)
    with pytest.raises(HTTPException) as exc:
        main.api_teach_point("b")
    assert exc.value.detail["code"] == "NOT_HOMED"
