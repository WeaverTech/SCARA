"""Widok 3D: skladanie czesci zgodne z kinematyka, siatki przez backend, bez CDN."""

import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
FRONTEND = HERE.parent / "frontend"
sys.path.insert(0, str(REPO))

from webapp.backend import kinematics_mm as kin
from webapp.backend import main
from webapp.backend.geometry import GEOMETRY

POSES = [  # j1, j2, z, tool
    (0, 0, 0, 0), (90, 0, 0, 0), (0, 90, 50, 0), (30, 45, 162, -90),
    (-102, 0, -103, 0), (107, -114, -104, 180), (-60, -110, 12.5, 33), (45, 117, 80, -180),
]


@pytest.fixture(scope="module")
def rig():
    node = shutil.which("node")
    if node is None:
        assert not os.environ.get("CI"), "w CI ten test musi sie wykonac"
        pytest.skip("brak Node.js")
    return solve(node, [dict(zip(("j1", "j2", "z", "tool"), p)) for p in POSES])


def solve(node, poses):
    res = subprocess.run([node, str(HERE / "rig_positions.mjs")],
                         input=json.dumps({"geometry": main.api_geometry(), "poses": poses}),
                         capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, res.stderr
    return json.loads(res.stdout)


def test_j3_axis_matches_kinematics(rig):
    """Os J3 w widoku 3D == TCP z kinematics_mm.forward, z dokladnoscia 0.001 mm."""
    for (j1, j2, z, tool), got in zip(POSES, rig):
        x, y = kin.forward(j1, j2)
        assert [v * 1000 for v in got["j3"]] == pytest.approx([x, y, z], abs=1e-3)
        assert [v * 1000 for v in got["tip"]] == pytest.approx(
            [x, y, z + GEOMETRY.tip_z_mm], abs=1e-3)
        elbow = (kin.ARM_L1_MM * math.cos(math.radians(j1)),
                 kin.ARM_L1_MM * math.sin(math.radians(j1)), z)
        assert [v * 1000 for v in got["elbow"]] == pytest.approx(elbow, abs=1e-3)
        phi = math.radians(j1 + j2 + tool)
        assert got["dir"] == pytest.approx([math.cos(phi), math.sin(phi)], abs=1e-6)


def test_gripper_follows_j3(rig):
    """Korpus na kolnierzu J3, szczeki o polowe rozstawu, koncowka na koncu palcow."""
    out = solve(shutil.which("node"), [
        dict(zip(("j1", "j2", "z", "tool"), p), gripper=True, jaw=30) for p in POSES])
    for (j1, j2, z, tool), got in zip(POSES, out):
        x, y = kin.forward(j1, j2)
        assert [v * 1000 for v in got["body"]] == pytest.approx(
            [x, y, z + GEOMETRY.tip_z_mm], abs=1e-3)
        assert [v * 1000 for v in got["tip"]] == pytest.approx(
            [x, y, z + GEOMETRY.tool_tcp_z_mm], abs=1e-3)
        side = math.radians(j1 + j2 + tool + 90)   # szczeki wzdluz Y robota przy J3 = 0
        for jaw, s in (("jawA", 15), ("jawB", -15)):
            assert [v * 1000 for v in got[jaw]] == pytest.approx(
                [x + s * math.cos(side), y + s * math.sin(side), z + GEOMETRY.tip_z_mm], abs=1e-3)


def test_z_axis_points_up_on_screen(rig):
    """Three.js ma Y w gore: X zostaje, Z robota -> Y, Y robota -> -Z."""
    for got in rig:
        x, y, z = got["j3"]
        assert got["world"] == pytest.approx([x, z, -y], abs=1e-9)


def glb_bounds(data):
    """Gabaryt siatek GLB [m] z naglowka (min/max akcesorow POSITION)."""
    magic, version, length = struct.unpack("<4sII", data[:12])
    assert (magic, version, length) == (b"glTF", 2, len(data))
    size = struct.unpack("<I", data[12:16])[0]
    gltf = json.loads(data[20:20 + size])
    acc = [gltf["accessors"][p["attributes"]["POSITION"]]
           for m in gltf["meshes"] for p in m["primitives"]]
    assert not any(k in n for n in gltf["nodes"] for k in ("matrix", "translation", "rotation"))
    return ([min(a["min"][i] for a in acc) for i in range(3)],
            [max(a["max"][i] for a in acc) for i in range(3)])


def test_meshes_served_from_cad(rig):
    client = TestClient(main.app)
    assert set(GEOMETRY.model_parts) == {"rama", "wozek", "czlon1", "czlon2", "j3"}
    model = json.loads((REPO / "cad/v3/model.json").read_text(encoding="utf-8"))
    for part in GEOMETRY.model_parts:
        r = client.get(f"/api/model3d/{part}.glb")
        assert r.status_code == 200
        assert r.content == (REPO / "cad/v3/glb" / f"{part}.glb").read_bytes()
        lo, hi = glb_bounds(r.content)
        assert [lo, hi] == [pytest.approx(v, abs=2e-4)
                            for v in model["czesci"][part]["gabaryt_m"]]
    assert set(main.GRIPPER_PARTS) == set(model["narzedzie"])
    for part in main.GRIPPER_PARTS:
        r = client.get(f"/api/model3d/{part}.glb")
        assert r.status_code == 200
        assert [*glb_bounds(r.content)] == [pytest.approx(v, abs=2e-4)
                                            for v in model["narzedzie"][part]["gabaryt_m"]]
    # Poczatek ukladu j3 lezy na osi J3, a koncowka na spodzie kola.
    lo, hi = glb_bounds(client.get("/api/model3d/j3.glb").content)
    assert [lo[0] + hi[0], lo[1] + hi[1]] == pytest.approx([0, 0], abs=5e-4)
    assert lo[2] * 1000 == pytest.approx(GEOMETRY.tip_z_mm, abs=0.1)


@pytest.mark.parametrize("part", ["brak", "..%2F..%2Fmodel", "..", "%2e%2e%2fstl"])
def test_unknown_mesh_is_404(part):
    assert TestClient(main.app).get(f"/api/model3d/{part}.glb").status_code == 404


def test_frontend_works_offline():
    """Zadnych adresow spoza panelu; wszystkie importy maja plik w repo."""
    html = (FRONTEND / "index.html").read_text(encoding="utf-8")
    ours = [html] + [(FRONTEND / f).read_text(encoding="utf-8")
                     for f in ("app.js", "visualizer.js", "view3d.mjs", "robot_rig.mjs")]
    for text in ours:
        assert not re.search(r"(src|href|from|import|url)\s*[=(]?\s*[\"'(]*(https?:)?//", text)
    imports = json.loads(re.search(r'type="importmap">(.*?)</script>', html, re.S)[1])["imports"]
    client = TestClient(main.app)
    urls = {"/static/view3d.mjs", imports["three"]}
    for name in re.findall(r'from "three/addons/(\S+?)"', ours[3]):
        urls.add(imports["three/addons/"] + name)
    for url in urls:
        r = client.get(url)
        assert r.status_code == 200, url
        assert r.headers["content-type"].startswith("text/javascript")
