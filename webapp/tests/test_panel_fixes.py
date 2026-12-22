"""Jog XY, sprawdzanie programu, zapis plikow, ochrona przed obcymi stronami."""

import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from webapp.backend import kinematics_mm as kin
from webapp.backend import main, transport
from webapp.backend import robot_manager as rm
from webapp.backend.models import Point, Program, Step
from webapp.backend.storage import Storage


@pytest.fixture
def panel(tmp_path, monkeypatch):
    storage = Storage(tmp_path)
    mgr = rm.RobotManager(storage)
    monkeypatch.setattr(main, "storage", storage)
    monkeypatch.setattr(main, "manager", mgr)
    mgr.connect("sim")
    for cmd in ("SETHOME J1 0", "SETHOME J2 0", "SETHOME Z 0"):
        mgr.command(cmd)
    yield TestClient(main.app), mgr, storage
    mgr.disconnect()


def point(name, j1, j2, z=0.0, tool=0.0):
    x, y = kin.forward(j1, j2)
    return Point(name=name, x=x, y=y, z=z, tool=tool, j1=j1, j2=j2, elbow_up=j2 >= 0)


@pytest.mark.parametrize("j2", [-60, 60])
@pytest.mark.parametrize("checkbox", [True, False])
def test_cartesian_jog_keeps_elbow_side(panel, j2, checkbox):
    client, mgr, _ = panel
    mgr.jog("J2", j2, wait=True)
    r = client.post("/api/jog_cartesian", json={"dx": 5, "straight_elbow_up": checkbox})
    assert r.status_code == 200
    assert r.json()["joints"]["j2"] == pytest.approx(j2, abs=5)  # bylo: -60 -> +56
    mgr.wait_done()


@pytest.mark.parametrize("up, sign", [(True, 1), (False, -1)])
def test_cartesian_jog_from_straight_arm_uses_checkbox(panel, up, sign):
    client, _, _ = panel
    r = client.post("/api/jog_cartesian", json={"dx": -5, "straight_elbow_up": up})
    assert r.json()["joints"]["j2"] * sign > 0


@pytest.mark.parametrize("step, code", [
    (Step(type="move_z", value=999), "BAD_PROGRAM"),
    (Step(type="move_z"), "BAD_PROGRAM"),
    (Step(type="tool", value=181), "BAD_PROGRAM"),
    (Step(type="wait", value=-1), "BAD_PROGRAM"),
    (Step(type="move_joint", point="brak"), "NO_POINT"),
    (Step(type="move_joint", point="za_wysoko"), "BAD_PROGRAM"),
])
def test_bad_program_rejected_on_save_and_run(panel, step, code):
    client, mgr, storage = panel
    storage.save_point(point("za_wysoko", 0, 30, z=500))
    program = Program(name="p", steps=[Step(type="grip", value=1), step])
    r = client.post("/api/programs", json=program.model_dump())
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == code
    assert r.json()["detail"]["message"].startswith("krok 2:")
    storage.save_program(program)  # np. zapisany starsza wersja panelu
    assert client.post("/api/programs/p/run").status_code == 409
    time.sleep(0.3)
    assert mgr.status()["grip"] is False  # chwytak nie zdazyl sie zamknac


def test_collision_between_steps_found_before_start(panel):
    client, mgr, storage = panel
    storage.save_point(point("a", 100, 0))
    storage.save_point(point("b", 0, 110))
    client.post("/api/programs", json=Program(name="ab", steps=[
        Step(type="move_joint", point="a"), Step(type="move_joint", point="b")]).model_dump())
    r = client.post("/api/programs/ab/run")
    assert r.json()["detail"]["code"] == "EXCLUSION_ZONE"
    assert not mgr.program_running
    # b -> a koliduje dopiero przy powrocie do poczatku cyklu.
    program = Program(name="ba", steps=[Step(type="move_joint", point="b"),
                                        Step(type="move_z", value=0)])
    mgr.check_program(program, (0, 0))
    program.steps.append(Step(type="move_joint", point="a"))
    with pytest.raises(rm.RobotError):
        mgr.check_program(program, (0, 0))


def test_collision_on_second_cycle_found(panel):
    _, mgr, storage = panel
    for p in (point("a", 100, 0), point("m", 0, 0), point("b", 0, 110)):
        storage.save_point(p)
    steps = [Step(type="move_joint", point=n) for n in ("b", "m", "a")]
    mgr.check_program(Program(name="p", steps=steps), (0, 0))
    with pytest.raises(rm.RobotError) as exc:
        mgr.check_program(Program(name="p", steps=steps, repeat=5), (0, 0))
    assert "powtorzenie" in exc.value.message


def test_deleting_point_during_program_is_safe(panel):
    client, mgr, storage = panel
    storage.save_point(point("a", 5, 0))
    events = []
    mgr.set_event_handler(events.append)
    mgr.run_program(Program(name="p", steps=[Step(type="wait", value=0.3),
                                             Step(type="move_joint", point="a")]))
    client.delete("/api/points/a")
    deadline = time.monotonic() + 5
    while mgr.program_running and time.monotonic() < deadline:
        time.sleep(0.02)
    assert [e["state"] for e in events if e["type"] == "program"][-1] == "finished"


def test_foreign_page_cannot_command_robot(panel):
    client, _, _ = panel
    for headers in ({"Origin": "https://evil.example"}, {"Origin": "null"},
                    {"Origin": "http://localhost:9999", "Host": "localhost:8000"},
                    {"Origin": "http://evil.example", "Host": "evil.example"}):
        assert client.post("/api/enable", headers=headers).status_code == 403
    for headers in ({}, {"Origin": "http://localhost:8000", "Host": "localhost:8000"},
                    {"Origin": "http://192.168.1.5:8000", "Host": "192.168.1.5:8000"},
                    {"Origin": "http://[::1]:8000", "Host": "[::1]:8000"}):
        assert client.post("/api/enable", headers=headers).status_code == 200


def test_websocket_notices_closed_browser(panel):
    """Bez tego kazda zamknieta karta wisiala w serwerze, a Ctrl+C go nie konczylo."""
    client, _, _ = panel
    with client.websocket_connect("/ws"):
        assert len(main._ws_clients) == 1
    deadline = time.monotonic() + 2
    while main._ws_clients and time.monotonic() < deadline:
        time.sleep(0.01)
    assert not main._ws_clients


def test_foreign_page_cannot_open_websocket(panel):
    from starlette.websockets import WebSocketDisconnect
    client, _, _ = panel
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws", headers={"Origin": "https://evil.example"}):
            pass
    with client.websocket_connect("/ws", headers={"Origin": "http://testserver"}):
        pass


@pytest.mark.parametrize("content", ['[{"name"', "{}x", '[{"name": "a"}]', "[1]", "\x00"])
def test_damaged_file_is_set_aside(tmp_path, content):
    (tmp_path / "points.json").write_text(content, encoding="utf-8")
    storage = Storage(tmp_path)
    assert storage.list_points() == []
    copies = list(tmp_path.glob("points.json.uszkodzony-*"))
    assert [c.read_text(encoding="utf-8") for c in copies] == [content]
    assert copies[0].name in storage.warnings[0]
    storage.save_point(point("a", 0, 0))
    assert [p.name for p in Storage(tmp_path).list_points()] == ["a"]


def test_interrupted_write_keeps_old_file(tmp_path, monkeypatch):
    storage = Storage(tmp_path)
    storage.save_point(point("a", 0, 0))
    monkeypatch.setattr("webapp.backend.storage.os.fsync",
                        lambda _fd: (_ for _ in ()).throw(OSError("brak pradu")))
    with pytest.raises(OSError):
        storage.save_point(point("b", 0, 0))
    assert [p.name for p in Storage(tmp_path).list_points()] == ["a"]


def test_motion_timeout_covers_slowest_move():
    slowest = max(
        (kin.Z_MAX_MM - kin.Z_MIN_MM) * kin.STEPS_PER_MM_Z / transport.Z_MAX_SPEED,
        (kin.J1_MAX_DEG - kin.J1_MIN_DEG) * kin.STEPS_PER_DEG_J1 / transport.J1_MAX_SPEED,
        (kin.J2_MAX_DEG - kin.J2_MIN_DEG) * kin.STEPS_PER_DEG_J2 / transport.J2_MAX_SPEED,
        (kin.TOOL_MAX_DEG - kin.TOOL_MIN_DEG) * kin.STEPS_PER_DEG_TOOL / transport.TOOL_MAX_SPEED,
    ) / 0.10  # SPEED 10%
    assert rm.MOTION_TIMEOUT > 1.2 * slowest
