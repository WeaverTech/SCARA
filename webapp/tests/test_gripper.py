"""Panel z chwytakiem: te same limity co firmware, wykrywane przed ruchem."""

import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from webapp.backend import kinematics_mm as kin
from webapp.backend import main
from webapp.backend import robot_manager as rm
from webapp.backend.interpolation import PathError, linear_path
from webapp.backend.models import Point, Program, Step
from webapp.backend.storage import Storage


@pytest.fixture(params=["sim", "sim-chwytak"])
def panel(request, tmp_path, monkeypatch):
    storage = Storage(tmp_path)
    mgr = rm.RobotManager(storage)
    monkeypatch.setattr(main, "storage", storage)
    monkeypatch.setattr(main, "manager", mgr)
    mgr.connect(request.param)
    for cmd in ("SETHOME J1 0", "SETHOME J2 0", "SETHOME Z 0"):
        mgr.command(cmd)
    yield TestClient(main.app), mgr, storage, request.param != "sim"
    mgr.disconnect()


def point(name, j1, j2, z=0.0, tool=0.0):
    x, y = kin.forward(j1, j2)
    return Point(name=name, x=x, y=y, z=z, tool=tool, j1=j1, j2=j2, elbow_up=j2 >= 0)


def code(call):
    try:
        call()
    except rm.RobotError as exc:
        return exc.code
    return None


def test_tool_reported_to_gui(panel):
    client, mgr, _, tool = panel
    assert mgr.tool_mounted is tool
    events = []
    mgr.set_event_handler(events.append)
    deadline = time.monotonic() + 2
    while not (seen := [e["data"] for e in events if e["type"] == "status"]):
        assert time.monotonic() < deadline
        time.sleep(0.02)
    assert seen[0]["tool_mounted"] is tool         # plakietka w GUI zyje z tego strumienia
    assert client.get("/api/status").json()["robot"]["tool_mounted"] is tool
    mgr.disconnect()
    assert mgr.tool_mounted is False


def test_point_limits_depend_on_tool(panel):
    client, _, _, tool = panel
    want = 409 if tool else 200
    for p in (point("rama", 100, 78), point("podstawa", 30, 110, z=-95)):
        assert client.post("/api/points", json=p.model_dump()).status_code == want
    r = client.post("/api/move", json={"x": p.x, "y": p.y, "z": p.z})
    assert (r.status_code == 409) is tool
    assert client.post("/api/points", json=point("ok", 100, 75).model_dump()).status_code == 200


def test_program_checked_with_tool(panel):
    _, mgr, storage, tool = panel
    for p in (point("nisko", 30, 0, z=-100), point("zlozony", 30, 110, z=0)):
        storage.save_point(p)
    nisko, zlozony = (Step(type="move_joint", point=n) for n in ("nisko", "zlozony"))
    up, down = Step(type="move_z", value=0), Step(type="move_z", value=-100)
    want = "EXCLUSION_ZONE" if tool else None
    check = lambda *steps, **kw: code(  # noqa: E731
        lambda: mgr.check_program(Program(name="p", steps=list(steps)), (0, 0), **kw))
    assert check(nisko, zlozony) == want           # J2 sklada sie, zanim Z sie podniesie
    assert check(nisko, up, zlozony) is None
    assert check(zlozony, down) == want
    # W ruchu liniowym Z podnosi sie razem z XY, wiec zdazy przed podstawa.
    assert check(nisko, Step(type="move_linear", point="zlozony")) is None


def test_program_checks_cable_twist(panel):
    _, mgr, _, _ = panel
    program = Program(name="p", steps=[Step(type="tool", value=100)])
    mgr.check_program(program, (0, 0))
    assert code(lambda: mgr.check_program(program, (0, 0), cable_offset=90)) == "JOINT_LIMIT"
    mgr.command("SETHOME TOOL -90")                # przewod zostaje w tym samym skrecie
    status = mgr._parse_status(mgr.command("STATUS"))
    assert (status["tool"], status["twist"]) == (-90, 0)
    mgr.command("SETHOME TOOL 90")
    assert code(lambda: mgr.run_program(
        Program(name="p", steps=[Step(type="tool", value=-120)]))) == "JOINT_LIMIT"


def test_jaw_step_and_api(panel):
    client, mgr, _, _ = panel
    assert client.post("/api/jaw", json={"spread": 25}).status_code == 200
    assert client.post("/api/jaw", json={"spread": 41}).status_code == 409
    mgr.run_program(Program(name="p", steps=[Step(type="jaw", value=12.5)]))
    deadline = time.monotonic() + 3
    while mgr.program_running and time.monotonic() < deadline:
        time.sleep(0.02)
    status = mgr._parse_status(mgr.command("STATUS"))
    assert (status["jaw"], status["grip"]) == (12.5, True)
    assert code(lambda: mgr.check_program(
        Program(name="p", steps=[Step(type="jaw", value=50)]))) == "BAD_PROGRAM"


def test_linear_path_over_base():
    x0, y0 = kin.forward(30, 30)
    x1, y1 = kin.forward(30, 110)
    path = dict(z0=-95, elbow_up=True, start_joints=(30, 30))
    linear_path(x0, y0, x1, y1, **path)
    with pytest.raises(PathError) as exc:
        linear_path(x0, y0, x1, y1, tool=True, **path)
    assert exc.value.code == "EXCLUSION_ZONE"
    path["z0"] = 0
    linear_path(x0, y0, x1, y1, tool=True, **path)


def test_move_over_travels_high(panel):
    """Krok "z gory": w poziomie robot jedzie tylko na wysokosci przejazdu."""
    _, mgr, storage, _ = panel
    for p in (point("a", 5, 0, z=-3), point("b", -5, 0, z=-2)):
        storage.save_point(p)
    sent = []
    write = mgr._transport.write_line
    mgr._transport.write_line = lambda line: (sent.append(line), write(line))
    steps = [Step(type="move_over", point="a", value=2), Step(type="move_over", point="b", value=-3)]
    mgr.run_program(Program(name="p", steps=steps))
    deadline = time.monotonic() + 15
    while mgr.program_running and time.monotonic() < deadline:
        time.sleep(0.02)
    moves = [s for s in sent if s.startswith(("JOG", "MOVE"))]
    assert [m for m in moves if m.startswith("JOG")] == [
        "JOG Z 2.000", "JOG Z -3.000", "JOG Z -2.000", "JOG Z -2.000"]   # nigdy ponizej celu
    assert not any(" Z" in m for m in moves if m.startswith("MOVE"))


def test_move_over_checked_before_start(panel):
    _, mgr, storage, tool = panel
    storage.save_point(point("zlozony", 30, 110, z=0))
    over = lambda **kw: Step(type="move_over", point="zlozony", **kw)  # noqa: E731
    check = lambda step, z: code(lambda: mgr.check_program(  # noqa: E731
        Program(name="p", steps=[step]), (30, 0), start_z=z))
    assert check(over(value=0), -100) is None      # najpierw w gore, wiec bezpiecznie
    assert check(over(), -100) == "BAD_PROGRAM"
    assert check(over(value=500), 0) == "BAD_PROGRAM"
    storage.save_point(point("zlozony", 30, 110, z=-95))
    assert check(over(value=0), 0) == ("EXCLUSION_ZONE" if tool else None)
