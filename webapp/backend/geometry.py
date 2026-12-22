"""Geometria robota wczytana z config/geometria_robota.yaml.

Jedyne miejsce po stronie Pythona, ktore czyta YAML i przelicza go na konwencje
firmware. Korzystaja z niego webapp, sim (sim/kinematics.py) i ros2 (pakiet
scara_ros instaluje kopie YAML w share/). Te same wartosci ma src/main/config.h,
czego pilnuje tests/firmware/test_firmware.py.

Znak J2: w modelu dodatnie J2 = zgodnie z ruchem wskazowek zegara, w firmware
odwrotnie (FK liczy t1+t2), wiec J2_firmware = -J2_model.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import yaml

YAML_NAME = "geometria_robota.yaml"
# Zapas od mechanicznego konca zakresu (YAML: zakresy.uwaga: 2-3 st. / 2 mm)
# i co najmniej 1 st. / 1 mm przed punktem zadzialania krancowki.
MARGIN_DEG = 3.0
MARGIN_MM = 2.0
SWITCH_CLEARANCE = 1.0
# TODO geometria P3: przod wozka 39 mm od osi J1 - liczba z
# docs/pytania_geometria.md, nie ma jej w YAML.
CARRIAGE_FRONT_TO_J1_MM = 39.0
# TODO geometria P5: miedzy 60 a 85 st. tabela kolizji nie ma danych.
COLLISION_J1_NEAR_DEG = 60.0
COLLISION_J2_NEAR_MARGIN_DEG = 3.0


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
    collision_j1: float
    collision_j2_max: float
    collision_j1_near: float
    collision_j2_near_max: float

    def steps_per_deg(self, ratio: float) -> float:
        return self.motor_steps * self.microsteps * ratio / 360.0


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
    contact_90 = abs(float(
        data["kolizje"][0]["tabela_J1_deg_do_pierwszego_kontaktu_J2_konwencja_modelu"]["+90"]))
    return Geometry(
        l1_mm=float(arm["L1_mm"]["wartosc"]),
        l2_mm=float(arm["L2_mm"]["wartosc"]),
        column_offset_mm=offset,
        column_exclusion_r_mm=offset - CARRIAGE_FRONT_TO_J1_MM,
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
        z_min=max(z["min"] + MARGIN_MM, z_home + SWITCH_CLEARANCE),  # TODO geometria P6
        z_max=z["max"] - MARGIN_MM,
        tool_min=float(j3["min"]),
        tool_max=float(j3["max"]),
        j1_home=j1_home,
        j2_home=j2_home,
        z_home=z_home,
        # W YAML progi 85/90 sa tylko w tekscie pola "regula".
        collision_j1=85.0,
        collision_j2_max=90.0,
        collision_j1_near=COLLISION_J1_NEAR_DEG,
        collision_j2_near_max=contact_90 - COLLISION_J2_NEAR_MARGIN_DEG,
    )


GEOMETRY = load()
