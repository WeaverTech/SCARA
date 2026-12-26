"""SCARA Web Control - backend FastAPI.

Uruchomienie (z katalogu webapp/):
    uvicorn backend.main:app --host 127.0.0.1 --port 8000

GUI: http://localhost:8000
Polaczenie z robotem jest przewodowe (USB/port szeregowy) - przegladarka
rozmawia z lokalnym backendem, backend z Arduino przez pyserial.
Port "sim" uruchamia wbudowany symulator (praca bez sprzetu).
"""

from __future__ import annotations

import asyncio
import ipaddress
import mimetypes
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Deque, Mapping, Optional, Set
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import kinematics_mm as kin
from .geometry import GEOMETRY
from .models import (CartesianJogRequest, ConnectRequest, GripRequest, HomeRequest,
                     JawRequest, JogRelativeRequest, JogRequest, MoveRequest, Point,
                     Program, RawCommandRequest, SetHomeRequest, SpeedRequest)
from .robot_manager import RobotError, RobotManager
from .storage import Storage
from .transport import J2_SETHOME_ALL_DEG, list_serial_ports

FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
MODEL_DIR = Path(__file__).resolve().parents[2] / GEOMETRY.model_dir
# Chwytak (cad/v3/model.json: narzedzie), rysowany tylko, gdy jest zalozony.
GRIPPER_PARTS = ("chwytak_korpus", "chwytak_szczeka_a", "chwytak_szczeka_b")

# Windows bierze typy z rejestru i .js bywa tam "text/plain" - przegladarka
# odrzuca wtedy moduly (widok 3D).
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    global _loop
    _loop = asyncio.get_running_loop()
    manager.set_event_handler(_broadcast)
    yield
    if manager.connected:
        await asyncio.to_thread(manager.disconnect)
    _loop = None


app = FastAPI(title="SCARA Web Control", lifespan=_lifespan)
storage = Storage()
manager = RobotManager(storage)

MAX_QUEUED_EVENTS = 500


class _Client:
    """Kolejka zdarzen jednej karty.

    Uspiona albo wolna karta nie moze gromadzic zaleglosci bez konca: ze statusow
    liczy sie tylko najnowszy, a nadmiar linii konsoli jest porzucany.
    """

    def __init__(self) -> None:
        self._events: Deque[dict] = deque()
        self._ready = asyncio.Event()

    def put(self, event: dict) -> None:
        if event["type"] == "status":
            for i, queued in enumerate(self._events):
                if queued["type"] == "status":
                    del self._events[i]
                    break
        elif len(self._events) >= MAX_QUEUED_EVENTS:
            for i, queued in enumerate(self._events):
                if queued["type"] == "log":
                    del self._events[i]
                    break
        self._events.append(event)
        self._ready.set()

    async def get(self) -> dict:
        while not self._events:
            self._ready.clear()
            await self._ready.wait()
        return self._events.popleft()


_ws_clients: Set[_Client] = set()
_loop: Optional[asyncio.AbstractEventLoop] = None


def _broadcast(event: dict) -> None:
    """Wolane z watkow menedzera - przekazuje zdarzenie do klientow WS."""
    loop = _loop
    if loop is None or loop.is_closed():
        return
    for client in list(_ws_clients):
        loop.call_soon_threadsafe(client.put, event)


def _trusted_request(headers: Mapping[str, str]) -> bool:
    """Odrzuca zadania z obcych stron otwartych w tej samej przegladarce.

    Origin musi byc adresem panelu. Host musi byc adresem IP albo nazwa lokalna:
    obca domena wskazujaca na 127.0.0.1 (DNS rebinding) mialaby zgodny Origin.
    """
    host = headers.get("host", "").lower()
    origin = headers.get("origin")
    try:
        name = urlsplit(f"//{host}").hostname or ""
        if origin is not None and urlsplit(origin.lower()).netloc != host:
            return False
    except ValueError:
        return False
    try:
        ipaddress.ip_address(name)
        return True
    except ValueError:
        return bool(name) and ("." not in name or name.endswith(".local"))


@app.middleware("http")
async def _reject_foreign_pages(request, call_next):
    if not _trusted_request(request.headers):
        return JSONResponse(status_code=403, content={"detail": {
            "code": "FORBIDDEN",
            "message": "zadanie spoza panelu - otworz panel przez localhost albo adres IP"}})
    return await call_next(request)


def _robot_call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except RobotError as exc:
        raise HTTPException(status_code=409,
                            detail={"code": exc.code, "message": exc.message})
    except TimeoutError as exc:  # przed OSError - to jego podklasa
        raise HTTPException(status_code=504,
                            detail={"code": "TIMEOUT", "message": str(exc)})
    except OSError as exc:  # pyserial: SerialException przy zerwanym USB
        raise HTTPException(status_code=409,
                            detail={"code": "PORT_ERROR", "message": str(exc)})


# ------------------------------------------------------------- polaczenie
@app.get("/api/ports")
def api_ports():
    return list_serial_ports()


@app.post("/api/connect")
def api_connect(req: ConnectRequest):
    try:
        _robot_call(manager.connect, req.port)
    except HTTPException:
        raise
    except Exception as exc:
        # Ostatnia linia obrony: nie zwracaj gołego 500 bez komunikatu.
        raise HTTPException(
            status_code=500,
            detail={"code": "INTERNAL", "message": str(exc) or exc.__class__.__name__},
        )
    return {"connected": True, "port": req.port}


@app.post("/api/disconnect")
def api_disconnect():
    manager.disconnect()
    return {"connected": False}


@app.get("/api/status")
def api_status():
    return {
        "connected": manager.connected,
        "port": manager.port,
        "program_running": manager.program_running,
        "robot": manager.status(),
        "warnings": storage.warnings,
    }


# ------------------------------------------------------------------ ruch
@app.post("/api/home")
def api_home(req: HomeRequest):
    _robot_call(manager.home, req.axis)
    return {"ok": True}


@app.post("/api/jog")
def api_jog(req: JogRequest):
    _robot_call(manager.jog, req.axis, req.value)
    return {"ok": True}


@app.post("/api/jog_relative")
def api_jog_relative(req: JogRelativeRequest):
    _robot_call(manager.jog_relative, req.axis, req.delta)
    return {"ok": True}


@app.post("/api/sethome")
def api_sethome(req: SetHomeRequest):
    _robot_call(manager.set_home, req.axis, req.value)
    return {"ok": True}


@app.post("/api/move")
def api_move(req: MoveRequest):
    err = kin.validate_point(req.x, req.y, req.elbow_up, manager.tool_mounted, req.z)
    if err is not None:
        raise HTTPException(status_code=409,
                            detail={"code": err, "message": "punkt nieosiagalny"})
    phi = None
    if req.orient == "keep":
        phi = _robot_call(manager.current_phi)
    elif req.orient == "phi":
        if req.phi is None:
            raise HTTPException(status_code=422, detail={
                "code": "BAD_CMD", "message": "orientacja phi wymaga kata"})
        phi = req.phi
    if req.linear:
        # Sekwencja segmentow dziala w tle; STOP i ESTOP ja przerywaja.
        _robot_call(manager.start_linear, req.x, req.y, z=req.z, tool=req.tool,
                    elbow_up=req.elbow_up, phi=phi)
        return {"ok": True, "linear": True}
    joints = _robot_call(manager.move_joint, req.x, req.y, z=req.z,
                         tool=req.tool, elbow_up=req.elbow_up, phi=phi)
    return {"ok": True, "joints": joints}


@app.post("/api/jog_cartesian")
def api_jog_cartesian(req: CartesianJogRequest):
    joints = _robot_call(manager.jog_cartesian, req.dx, req.dy, req.straight_elbow_up,
                         req.keep_orientation)
    return {"ok": True, "joints": joints}


@app.post("/api/speed")
def api_speed(req: SpeedRequest):
    _robot_call(manager.set_speed, req.percent)
    return {"ok": True}


@app.post("/api/grip")
def api_grip(req: GripRequest):
    _robot_call(manager.set_grip, req.closed)
    return {"ok": True}


@app.post("/api/jaw")
def api_jaw(req: JawRequest):
    _robot_call(manager.set_jaw, req.spread)
    return {"ok": True}


@app.post("/api/stop")
def api_stop():
    _robot_call(manager.stop)
    return {"ok": True}


@app.post("/api/estop")
def api_estop():
    _robot_call(manager.estop)
    return {"ok": True}


@app.post("/api/enable")
def api_enable():
    _robot_call(manager.enable)
    return {"ok": True}


@app.post("/api/command")
def api_command(req: RawCommandRequest):
    reply = _robot_call(manager.raw_command, req.command.strip())
    return {"ok": True, "reply": reply}


@app.get("/api/geometry")
def api_geometry():
    """Stale do wizualizacji i opisow w GUI (z config/geometria_robota.yaml)."""
    return {
        "l1": kin.ARM_L1_MM, "l2": kin.ARM_L2_MM,
        "column_x": -kin.Z_AXIS_OFFSET_MM, "exclusion_r": kin.Z_COL_EXCLUSION_R,
        "sethome": {"j1": kin.J1_HOME_POS_DEG, "j2": J2_SETHOME_ALL_DEG,
                    "z": kin.Z_HOME_POS_MM},
        "home_j2": kin.J2_HOME_POS_DEG,
        "tip_z": GEOMETRY.tip_z_mm, "tool_tip_z": GEOMETRY.tool_tcp_z_mm,
        "jaw_max": kin.JAW_MAX_SPREAD_MM,
    }


@app.get("/api/model3d/{part}.glb")
def api_model3d(part: str):
    """Siatka czesci robota wprost z cad/v3 (bez kopii w webapp)."""
    path = MODEL_DIR / "glb" / f"{part}.glb"
    if part not in GEOMETRY.model_parts + GRIPPER_PARTS or not path.is_file():
        raise HTTPException(status_code=404, detail=f"brak siatki 3D: {part}")
    # no-cache: przegladarka pyta o zmiany, wiec nowy model widac od razu.
    return FileResponse(path, media_type="model/gltf-binary",
                        headers={"Cache-Control": "no-cache"})


@app.get("/api/ik")
def api_ik(x: float, y: float, elbow_up: bool = True):
    ik = kin.inverse(x, y, elbow_up)
    if ik is None:
        return {"reachable": False}
    j1, j2 = ik
    ok = (kin.joints_within_limits(j1, j2)
          and not kin.in_column_exclusion(x, y)
          and not kin.in_collision_zone(j1, j2, manager.tool_mounted))
    return {"reachable": ok, "j1": j1, "j2": j2}


# ---------------------------------------------------------------- punkty
@app.get("/api/points")
def api_points():
    return storage.list_points()


@app.post("/api/points")
def api_save_point(point: Point):
    err = kin.validate_point(point.x, point.y, point.elbow_up, manager.tool_mounted,
                             point.z)
    if err is not None:
        raise HTTPException(status_code=409,
                            detail={"code": err, "message": "punkt nieosiagalny"})
    storage.save_point(point)
    _broadcast({"type": "points_changed"})
    return {"ok": True}


@app.post("/api/points/teach/{name}")
def api_teach_point(name: str):
    status = manager.status()
    if "x" not in status:
        raise HTTPException(status_code=409,
                            detail={"code": "NO_STATUS",
                                    "message": "brak pozycji robota"})
    if not status.get("homed"):
        # Przed homingiem pozycja jest przypadkowa - punkt bylby bezuzyteczny.
        raise HTTPException(status_code=409,
                            detail={"code": "NOT_HOMED",
                                    "message": "wykonaj HOME przed zapisem punktu"})
    point = Point(name=name, x=status["x"], y=status["y"], z=status["z"],
                  tool=status["tool"], j1=status["j1"], j2=status["j2"],
                  elbow_up=status["j2"] >= 0)
    storage.save_point(point)
    _broadcast({"type": "points_changed"})
    return point


@app.delete("/api/points/{name}")
def api_delete_point(name: str):
    if not storage.delete_point(name):
        raise HTTPException(status_code=404, detail="punkt nie istnieje")
    _broadcast({"type": "points_changed"})
    return {"ok": True}


@app.post("/api/points/{name}/goto")
def api_goto_point(name: str, linear: bool = False, keep: bool = False):
    point = storage.get_point(name)
    if point is None:
        raise HTTPException(status_code=404, detail="punkt nie istnieje")
    req = MoveRequest(x=point.x, y=point.y, z=point.z, tool=point.tool,
                      elbow_up=point.elbow_up, linear=linear,
                      orient="keep" if keep else "joint")
    return api_move(req)


# --------------------------------------------------------------- programy
@app.get("/api/programs")
def api_programs():
    return storage.list_programs()


@app.post("/api/programs")
def api_save_program(program: Program):
    _robot_call(manager.check_program, program)
    storage.save_program(program)
    _broadcast({"type": "programs_changed"})
    return {"ok": True}


@app.delete("/api/programs/{name}")
def api_delete_program(name: str):
    if not storage.delete_program(name):
        raise HTTPException(status_code=404, detail="program nie istnieje")
    _broadcast({"type": "programs_changed"})
    return {"ok": True}


@app.post("/api/programs/{name}/run")
def api_run_program(name: str):
    program = storage.get_program(name)
    if program is None:
        raise HTTPException(status_code=404, detail="program nie istnieje")
    _robot_call(manager.run_program, program)
    return {"ok": True}


@app.post("/api/programs/pause")
def api_pause_program():
    manager.pause_program()
    return {"ok": True}


@app.post("/api/programs/resume")
def api_resume_program():
    manager.resume_program()
    return {"ok": True}


@app.post("/api/programs/stop")
def api_stop_program():
    _robot_call(manager.stop_program)
    return {"ok": True}


# -------------------------------------------------------------- websocket
@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    if not _trusted_request(ws.headers):
        await ws.close(code=1008)
        return
    await ws.accept()
    q = _Client()
    _ws_clients.add(q)

    async def send() -> None:
        while True:
            await ws.send_json(await q.get())

    # Odbior sluzy tylko do wykrycia rozlaczenia. Bez niego petla czekalaby na
    # zdarzenie bez konca i Ctrl+C nie zamykaloby serwera.
    sender = asyncio.create_task(send())
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        _ws_clients.discard(q)
        sender.cancel()


# --------------------------------------------------------------- frontend
@app.get("/")
def index():
    return FileResponse(FRONTEND_DIR / "index.html")


app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")
