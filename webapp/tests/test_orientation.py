"""Utrzymanie orientacji narzedzia phi = J1 + J2 + J3 w panelu i programach (P12)."""

import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from webapp.backend import kinematics_mm as kin
from webapp.backend import main
from webapp.backend import robot_manager as rm
from webapp.backend.interpolation import Orientation, PathError, linear_path
from webapp.backend.models import Point, Program, Step
from webapp.backend.storage import Storage


@pytest.fixture
def panel(tmp_path, monkeypatch):
    storage = Storage(tmp_path)
    mgr = rm.RobotManager(storage)
    monkeypatch.setattr(main, "storage", storage)
    monkeypatch.setattr(main, "manager", mgr)
    mgr.connect("sim")
    for cmd in ("SETHOME J1 0", "SETHOME J2 40", "SETHOME Z 0"):
        mgr.command(cmd)
    for axis in (mgr._transport.j1, mgr._transport.j2, mgr._transport.tool):
        axis.base_rate *= 10
    sent = []
    write = mgr._transport.write_line
    mgr._transport.write_line = lambda line: (sent.append(line), write(line))
    yield TestClient(main.app), mgr, storage, sent
    mgr.disconnect()


def status(mgr):
    return mgr._parse_status(mgr.command("STATUS"))


def phi(mgr):
    s = status(mgr)
    return s["j1"] + s["j2"] + s["tool"]


def point(name, x, y, up=True, tool=0.0):
    j1, j2 = kin.inverse(x, y, up)
    return Point(name=name, x=x, y=y, z=0, tool=tool, j1=j1, j2=j2, elbow_up=up)


def run(mgr, *steps, repeat=1):
    events = []
    mgr.set_event_handler(events.append)
    mgr.run_program(Program(name="p", steps=list(steps), repeat=repeat))
    deadline = time.monotonic() + 30
    while mgr.program_running and time.monotonic() < deadline:
        time.sleep(0.01)
    return [e for e in events if e["type"] == "program"][-1]


def test_jog_keeps_orientation_without_drift(panel):
    client, mgr, _, sent = panel
    before = phi(mgr)
    for i in range(12):
        r = client.post("/api/jog_cartesian", json={
            "dx": -7.3 if i % 2 else 5.1, "dy": 3.7, "keep_orientation": True})
        assert r.status_code == 200
        mgr.wait_done()
    assert phi(mgr) == pytest.approx(before, abs=0.05)
    assert len({m.split(" P")[1].split()[0] for m in sent if " P" in m}) == 1
    client.post("/api/jog_cartesian", json={"dx": -40})         # bez trybu jak dotad
    mgr.wait_done()
    assert abs(phi(mgr) - before) > 1


def test_linear_keeps_orientation_whole_way(panel):
    _, mgr, _, _ = panel
    before = phi(mgr)
    seen = []
    move = mgr.move_joint
    mgr.move_joint = lambda *a, **k: (move(*a, **k), seen.append(phi(mgr)))
    mgr.move_linear(150, -80, phi=mgr.current_phi())
    assert len(seen) > 3
    assert seen == pytest.approx([before] * len(seen), abs=0.05)


def test_linear_without_mode_is_unchanged(panel):
    _, mgr, _, sent = panel
    mgr.move_linear(150, -80, tool=15)
    moves = [m for m in sent if m.startswith("MOVE")]
    assert not any(" P" in m for m in moves)
    assert [" T" in m for m in moves] == [False] * (len(moves) - 1) + [True]


def test_program_modes(panel):
    _, mgr, storage, _ = panel
    a, b = point("a", 200, 60, tool=10), point("b", 150, -90, tool=-20)
    storage.save_point(a)
    storage.save_point(b)
    taught = lambda p: p.j1 + p.j2 + p.tool  # noqa: E731
    go = lambda n, **k: Step(type="move_joint", point=n, **k)  # noqa: E731
    assert run(mgr, go("a"))["state"] == "finished"
    assert status(mgr)["tool"] == pytest.approx(10, abs=0.01)
    assert run(mgr, go("a"), go("b", orient="keep"))["state"] == "finished"
    assert phi(mgr) == pytest.approx(taught(a), abs=0.05)
    assert run(mgr, go("b", orient="phi"))["state"] == "finished"
    assert phi(mgr) == pytest.approx(taught(b), abs=0.05)
    line = Step(type="move_linear", point="a", orient="phi", phi=90)
    assert run(mgr, line)["state"] == "finished"
    assert phi(mgr) == pytest.approx(90, abs=0.05)


def test_program_orientation_does_not_drift(panel):
    _, mgr, storage, sent = panel
    storage.save_point(point("a", 201.37, 41.13, tool=7.77))
    storage.save_point(point("b", 187.61, 12.89))
    steps = [Step(type="move_joint", point=n, orient="keep") for n in "ab"]
    assert run(mgr, *steps, repeat=15)["state"] == "finished"
    assert len({m.split(" P")[1].split()[0] for m in sent if " P" in m}) == 1


def test_impossible_orientation_found_before_start(panel):
    client, mgr, storage, sent = panel
    storage.save_point(point("lewo", *kin.forward(80, 20)))
    storage.save_point(point("prawo", *kin.forward(-80, 20)))
    program = Program(name="p", steps=[
        Step(type="move_joint", point="lewo"), Step(type="tool", value=170),
        Step(type="move_joint", point="prawo", orient="keep")])
    assert client.post("/api/programs", json=program.model_dump()).status_code == 200
    r = client.post("/api/programs/p/run")
    assert r.status_code == 409 and r.json()["detail"]["message"].startswith("krok 3:")
    assert not any(m.startswith("MOVE") for m in sent)
    program.steps[1].value = 0
    mgr.check_program(program, (0, 40))


def test_linear_orientation_checked_along_path():
    start = kin.inverse(200, 100)
    path = dict(start_joints=start)
    for seg in linear_path(200, 100, 200, -100, orientation=Orientation(0), **path):
        assert seg.phi == pytest.approx(sum(start))
    with pytest.raises(PathError) as exc:
        linear_path(200, 100, 200, -100, orientation=Orientation(150), **path)
    assert exc.value.code == "JOINT_LIMIT"
    # Zmiana orientacji rozklada sie rowno na cala prosta.
    segs = linear_path(200, 100, 200, -100, orientation=Orientation(0, sum(start) + 60), **path)
    assert segs[-1].phi == pytest.approx(sum(start) + 60)
    mid = segs[len(segs) // 2]
    assert mid.phi - sum(start) == pytest.approx(60 * (100 - mid.y) / 200)


def test_old_firmware_refused(panel):
    """Firmware 2.5 ignoruje P i obrocilby narzedzie bez slowa."""
    client, mgr, _, sent = panel
    mgr._fw_version = "SCARA-FW 2.5 GRIPPER=0"
    r = client.post("/api/jog_cartesian", json={"dx": 5, "keep_orientation": True})
    assert r.json()["detail"]["code"] == "FW_MISMATCH"
    assert not any(m.startswith("MOVE") for m in sent)


def test_old_programs_load_unchanged():
    step = Step(**{"type": "move_joint", "point": "a", "value": None})
    assert (step.orient, step.phi) == ("joint", None)
