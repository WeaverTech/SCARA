"""Generuje sim/scara.urdf i sim/scara_chwytak.urdf z config/geometria_robota.yaml.

    python3 make_urdf.py            # zapisuje oba pliki
    python3 make_urdf.py --check    # kod wyjscia 1, gdy pliki sa nieaktualne

Wysokosci: YAML kinematyka.wysokosci_przy_Z0_mm, masy i tensory: YAML masy, limity i
dlugosci: geometry.py. Gabaryty ramy i kola J3: cad/v3/model.json. Bryly sa uproszczone.

Uklad kazdego czlonu lezy na wysokosci z = 0 modelu (spod slupkow), tak jak siatki
w cad/v3 i srodki mas w YAML, wiec miedzy czlonami nie ma przesuniec w pionie.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import yaml

from kinematics import GEOMETRY as G

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
DATA = yaml.safe_load((REPO / "config" / "geometria_robota.yaml").read_text(encoding="utf-8"))
MODEL = json.loads((REPO / "cad" / "v3" / "model.json").read_text(encoding="utf-8"))
FILES = {"scara.urdf": False, "scara_chwytak.urdf": True}

J1_X = G.column_offset_mm / 1000  # os J1 wzgledem sruby Z (poczatek ukladu world)
PROFILE = 0.020                   # profil 2020


def num(value: float) -> str:
    return f"{value:.6g}"


def vec(values) -> str:
    return " ".join(num(v) for v in values)


def box(lo, hi) -> tuple:
    """Prostopadloscian od naroznika lo do hi [m] -> (srodek, geometria)."""
    center = [(a + b) / 2 for a, b in zip(lo, hi)]
    return center, f'<box size="{vec([b - a for a, b in zip(lo, hi)])}"/>'


def cylinder(radius: float, z0: float, z1: float) -> tuple:
    return [0, 0, (z0 + z1) / 2], f'<cylinder radius="{num(radius)}" length="{num(z1 - z0)}"/>'


def link(name: str, shapes=(), material: str = "", mass: str = "", shift_x: float = 0.0) -> str:
    """shift_x: przesuniecie ukladu, w ktorym YAML podaje srodek masy."""
    if not shapes and not mass:
        return f'  <link name="{name}"/>\n'
    out = [f'  <link name="{name}">']
    for tag in ("visual", "collision"):
        for origin, geometry in shapes:
            out += [f"    <{tag}>", f'      <origin xyz="{vec(origin)}" rpy="0 0 0"/>',
                    f"      <geometry>{geometry}</geometry>"]
            if tag == "visual":
                out.append(f'      <material name="{material}"/>')
            out.append(f"    </{tag}>")
    if mass:
        m = DATA["masy"][mass]
        x, y, z = m["srodek_masy_m"]
        inertia = " ".join(f'{k}="{num(float(m["bezwladnosc_kgm2"][k]))}"'
                           for k in ("ixx", "ixy", "ixz", "iyy", "iyz", "izz"))
        out += ["    <inertial>", f'      <origin xyz="{vec([x + shift_x, y, z])}" rpy="0 0 0"/>',
                f'      <mass value="{num(m["masa_kg"])}"/>', f"      <inertia {inertia}/>",
                "    </inertial>"]
    return "\n".join(out + ["  </link>\n"])


def fixed(name: str, parent: str, child: str, xyz) -> str:
    return (f'  <joint name="{name}" type="fixed">\n    <parent link="{parent}"/>\n'
            f'    <child link="{child}"/>\n    <origin xyz="{vec(xyz)}" rpy="0 0 0"/>\n  </joint>\n')


def moving(name: str, kind: str, parent: str, child: str, x: float, limits, effort: float,
           velocity: float) -> str:
    return (f'  <joint name="{name}" type="{kind}">\n    <parent link="{parent}"/>\n'
            f'    <child link="{child}"/>\n    <origin xyz="{num(x)} 0 0" rpy="0 0 0"/>\n'
            f'    <axis xyz="0 0 1"/>\n    <limit lower="{limits[0]:.4f}" upper="{limits[1]:.4f}" '
            f'effort="{effort:g}" velocity="{velocity:g}"/>\n  </joint>\n')


def build(gripper: bool) -> str:
    h = {k: v / 1000 for k, v in DATA["kinematyka"]["wysokosci_przy_Z0_mm"].items()}
    outline = DATA["obrys_dla_TCP_mm"]
    frame_lo, frame_hi = MODEL["czesci"]["rama"]["gabaryt_m"]
    j3_lo, j3_hi = MODEL["czesci"]["j3"]["gabaryt_m"]
    l1, l2 = G.l1_mm / 1000, G.l2_mm / 1000

    def arm(name: str, length: float, bottom: float, top: float):
        half = MODEL["czesci"][name]["gabaryt_m"][1][1]
        return [box((-half, -half, bottom), (length + half, half, top))]

    def outline_box(name: str, z0: float, z1: float):
        o = outline[name]
        x, y = ([v / 1000 for v in o[k]] for k in "xy")
        return box((x[0] + J1_X, y[0], z0), (x[1] + J1_X, y[1], z1))

    # Cztery slupki w naroznikach obrysu kolumny i podstawa ze stopkami.
    cx, cy = ([v / 1000 for v in outline["rama"][k]] for k in "xy")
    posts = [box((x + J1_X, y, 0), (x + J1_X + PROFILE, y + PROFILE, frame_hi[2]))
             for x in (cx[0], cx[1] - PROFILE) for y in (cy[0], cy[1] - PROFILE)]
    base = box((frame_lo[0] + J1_X, frame_lo[1], frame_lo[2]),
               (frame_hi[0] + J1_X, frame_hi[1], 0))
    carriage = [outline_box(n, *(v / 1000 for v in outline[n]["z_modelu_przy_Z0"]))
                for n in ("wozek", "przekladnia_J1")]
    deg = lambda lo, hi: (math.radians(lo), math.radians(hi))  # noqa: E731
    tip = h["kolnierz_narzedzia"]
    if gripper:
        tip = G.tool_tcp_z_mm / 1000
        parts = [v["gabaryt_m"] for v in MODEL["narzedzie"].values()]
        # Uklad chwytaka jest obrocony o 90 st. wzgledem J3 (cad/v3/README.md).
        half_x = max(max(-lo[1], hi[1]) for lo, hi in parts)
        half_y = max(max(-lo[0], hi[0]) for lo, hi in parts)
        grip = [box((-half_x, -half_y, tip), (half_x, half_y, h["kolnierz_narzedzia"]))]

    out = [f'''<?xml version="1.0"?>
<!--
  Robot SCARA{" z chwytakiem A" if gripper else ""}. PLIK GENEROWANY: sim/make_urdf.py, nie edytowac recznie.
  Dane: config/geometria_robota.yaml, wersja {DATA["wersja"]} (z modelu i obliczen, niezmierzone).

    world
      +- (fixed)      base_column          rama
      |     +- (z_lift, prismatic)  z_carriage   wozek, sruba T8x8
      |           +- (shoulder, revolute)  link1    J1, cykloidalna 20:1
      |                 +- (elbow, revolute)  link2    J2, pasek 60/16
      |                       +- (tool, revolute)  tool_link  J3, pasek 60/16
{"      |                             +- (fixed)  gripper" + chr(10) if gripper else ""}\
      |                             +- (fixed)  tool_tip   {"koniec palcow" if gripper else "kolnierz narzedzia"}
      +- (fixed)      table                blat stolu pod osia J1

  Metry, radiany. world: x, y na osi sruby Z, z = 0 modelu (spod slupkow).
  Uklady czlonow leza na z = 0 modelu przy Z = 0. Limity = limity programowe firmware.
  Masy sa szacunkiem, bez ladunku.
-->
<robot name="scara">
''']
    for name, rgba in (("alu", "0.25 0.25 0.27 1"), ("carriage", "0.85 0.85 0.88 1"),
                       ("arm", "0.90 0.90 0.92 1"), ("forearm", "0.75 0.78 0.82 1"),
                       ("tool", "0.20 0.55 0.90 1")):
        out.append(f'  <material name="{name}"><color rgba="{rgba}"/></material>\n')
    out += [
        link("world"),
        link("base_column", posts + [base], "alu", "rama", shift_x=J1_X),
        fixed("base_fixed", "world", "base_column", (0, 0, 0)),
        link("table"),
        fixed("table_fixed", "world", "table", (J1_X, 0, frame_lo[2])),
        link("z_carriage", carriage, "carriage", "wozek", shift_x=J1_X),
        moving("z_lift", "prismatic", "base_column", "z_carriage", 0,
               (G.z_min / 1000, G.z_max / 1000), 50, 0.05),
        link("link1", arm("czlon1", l1, h["czlon1_dol"], h["czlon1_gora"]), "arm", "czlon1"),
        moving("shoulder", "revolute", "z_carriage", "link1", J1_X, deg(G.j1_min, G.j1_max), 20, 1),
        link("link2", arm("czlon2", l2, h["czlon2_dol"], h["czlon2_gora"]), "forearm", "czlon2"),
        moving("elbow", "revolute", "link1", "link2", l1, deg(G.j2_min, G.j2_max), 20, 1),
        link("tool_link", [cylinder(j3_hi[0], j3_lo[2], j3_hi[2])], "tool", "j3"),
        moving("tool", "revolute", "link2", "tool_link", l2, deg(G.tool_min, G.tool_max), 10, 2),
    ]
    if gripper:
        out += [link("gripper", grip, "tool", "chwytak"),
                fixed("gripper_fixed", "tool_link", "gripper", (0, 0, 0))]
    out += [link("tool_tip"), fixed("tcp_fixed", "tool_link", "tool_tip", (0, 0, tip)), "</robot>\n"]
    return "\n".join(out)


def main() -> int:
    stale = []
    for name, gripper in FILES.items():
        path, text = HERE / name, build(gripper)
        if "--check" in sys.argv[1:]:
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                stale.append(name)
        else:
            path.write_text(text, encoding="utf-8")
            print(f"zapisano {path}")
    if stale:
        print("nieaktualne, uruchom python3 sim/make_urdf.py:", ", ".join(stale))
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
