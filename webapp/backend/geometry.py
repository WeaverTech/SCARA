"""Geometria robota wczytana z config/geometria_robota.yaml.

Jedyne miejsce po stronie Pythona, ktore czyta YAML i przelicza go na konwencje
firmware. Korzystaja z niego webapp, sim (sim/kinematics.py) i ros2 (pakiet
scara_ros instaluje kopie YAML w share/). Te same wartosci ma src/main/config.h,
czego pilnuje tests/firmware/test_firmware.py.

Znak J2: w modelu dodatnie J2 = zgodnie z ruchem wskazowek zegara, w firmware
odwrotnie (FK liczy t1+t2), wiec J2_firmware = -J2_model.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple

import yaml

YAML_NAME = "geometria_robota.yaml"
# Zapas od mechanicznego konca zakresu (YAML: zakresy.uwaga: 2-3 st. / 2 mm)
# i co najmniej 1 st. / 1 mm przed punktem zadzialania krancowki.
MARGIN_DEG = 3.0
MARGIN_MM = 2.0
SWITCH_CLEARANCE = 1.0
# Zaokraglenie do krokow: 1 krok J2 = 0.03 st.
COLLISION_EPS_DEG = 0.02


@dataclass(frozen=True)
class Geometry:
    """Wartosci w mm / stopniach, znaki w konwencji firmware."""

    l1_mm: float
    l2_mm: float
    column_offset_mm: float
    column_exclusion_r_mm: float
    motor_steps: float
    microsteps: float
    j1_ratio: float
    j2_ratio: float
    tool_ratio: float
    z_steps_per_mm: float
    j1_min: float
    j1_max: float
    j2_min: float
    j2_max: float
    z_min: float
    z_max: float
    tool_min: float
    tool_max: float
    j1_home: float
    j2_home: float
    z_home: float
    # (|J1|, najwieksze |J2| przy tym samym znaku) - YAML: kolizje[1].limit_J2_deg
    collision_table: Tuple[Tuple[float, float], ...]
    homing_max_abs_j1: float
    # Widok 3D: katalog siatek wzgledem repo, czesci, wysokosc koncowki przy Z = 0
    model_dir: str
    model_parts: Tuple[str, ...]
    tip_z_mm: float

    def steps_per_deg(self, ratio: float) -> float:
        return self.motor_steps * self.microsteps * ratio / 360.0

    def collision_j2_limit(self, j1_deg: float) -> float:
        """Najwieksze |J2| po stronie ramy; inf, gdy obowiazuje zwykly limit J2."""
        a1, table = abs(j1_deg), self.collision_table
        if a1 < table[0][0]:
            return math.inf
        for (x0, y0), (x1, y1) in zip(table, table[1:]):
            if a1 <= x1:
                return y0 + (y1 - y0) * (a1 - x0) / (x1 - x0)
        return table[-1][1]

    def in_collision_zone(self, j1_deg: float, j2_deg: float) -> bool:
        """Czlon 2 zlozony w strone slupka ramy (J2 o tym samym znaku co J1)."""
        if (j1_deg > 0) != (j2_deg > 0):
            return False
        return abs(j2_deg) > self.collision_j2_limit(j1_deg) + COLLISION_EPS_DEG

    def path_hits_collision_zone(self, start: Tuple[float, float],
                                 end: Tuple[float, float]) -> bool:
        """Czy ruch osi start -> end moze przejsc przez strefe kolizji.

        Osie nie sa zsynchronizowane, wiec mozliwa jest kazda kombinacja katow
        z prostokata start-cel. Limit J2 maleje z |J1|, wiec najgorszy punkt
        w kazda strone to naroznik z najwiekszym |J1| i |J2|. Ruch wylacznie
        na zewnatrz strefy jest dozwolony.
        """
        if self.in_collision_zone(*end):
            return True
        for pick in (max, min):
            corner = (pick(start[0], end[0]), pick(start[1], end[1]))
            if corner != tuple(start) and self.in_collision_zone(*corner):
                return True
        return False


def find_yaml() -> Path:
    """SCARA_GEOMETRY, potem najblizszy katalog nadrzedny (repo albo prefiks ROS)."""
    override = os.environ.get("SCARA_GEOMETRY")
    if override:
        return Path(override)
    for parent in Path(__file__).resolve().parents:
        for sub in ("share/scara_ros/config", "config"):
            candidate = parent / sub / YAML_NAME
            if candidate.is_file():
                return candidate
    raise FileNotFoundError(
        f"nie znaleziono config/{YAML_NAME} (mozna wskazac zmienna SCARA_GEOMETRY)")


def load(path: Optional[Path] = None) -> Geometry:
    data = yaml.safe_load((path or find_yaml()).read_text(encoding="utf-8"))
    arm, drive = data["ramie"], data["naped"]
    ranges, switches = data["zakresy"], data["krancowki"]
    j1, j3 = ranges["J1_deg"], ranges["J3_deg"]
    j2_model = ranges["J2_deg_konwencja_modelu"]
    z = ranges["Z_mm_wzgledem_pozycji_0_modelu"]
    j1_home = float(switches["J1"]["kontakt_deg"])
    j2_home = -float(switches["J2"]["kontakt_deg_konwencja_modelu"])
    z_home = float(switches["Z"]["kontakt_mm"])
    offset = float(arm["os_J1_do_sruby_Z_mm"]["wartosc"])
    # Prostokat wozka: X wzgledem osi J1, przod wozka jest ujemny.
    carriage_front = -float(data["obrys_dla_TCP_mm"]["wozek"]["x"][1])
    collision_table = tuple(sorted(
        (float(j1_abs), float(j2_abs))
        for j1_abs, j2_abs in data["kolizje"][1]["limit_J2_deg"].items()))
    # Na tym opiera sie path_hits_collision_zone (tu i w main.ino).
    if any(b[1] > a[1] for a, b in zip(collision_table, collision_table[1:])):
        raise ValueError("kolizje[1].limit_J2_deg: limit J2 nie moze rosnac z |J1|")
    return Geometry(
        l1_mm=float(arm["L1_mm"]["wartosc"]),
        l2_mm=float(arm["L2_mm"]["wartosc"]),
        column_offset_mm=offset,
        column_exclusion_r_mm=offset - carriage_front,
        motor_steps=float(drive["silnik"]["kroki_na_obrot"]),
        microsteps=float(drive["mikrokrok"]["wartosc"]),
        j1_ratio=float(drive["J1"]["przelozenie"]["wartosc"]),
        j2_ratio=float(drive["J2"]["przelozenie"]["wartosc"]),
        tool_ratio=float(drive["J3"]["przelozenie"]["wartosc"]),
        z_steps_per_mm=float(drive["Z"]["kroki_na_mm"]["wartosc"]),
        j1_min=max(j1["min"] + MARGIN_DEG, j1_home + SWITCH_CLEARANCE),
        j1_max=j1["max"] - MARGIN_DEG,
        j2_min=max(-j2_model["max"] + MARGIN_DEG, j2_home + SWITCH_CLEARANCE),
        j2_max=-j2_model["min"] - MARGIN_DEG,
        z_min=max(z["min"] + MARGIN_MM, z_home + SWITCH_CLEARANCE),
        z_max=z["max"] - MARGIN_MM,
        tool_min=float(j3["min"]),
        tool_max=float(j3["max"]),
        j1_home=j1_home,
        j2_home=j2_home,
        z_home=z_home,
        collision_table=collision_table,
        homing_max_abs_j1=float(data["bazowanie"]["warunek_startu"]["max_abs_J1_deg"]),
        model_dir=str(data["model_3d"]["katalog"]),
        model_parts=tuple(data["model_3d"]["czesci"]),
        tip_z_mm=float(data["obrys_dla_TCP_mm"]["spod_czlonu_2_z_przy_Z0"]),
    )


GEOMETRY = load()
