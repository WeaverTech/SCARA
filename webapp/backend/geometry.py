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
    # Chwytak (YAML: narzedzie) - obowiazuje, gdy firmware zglasza GRIPPER=1.
    tool_collision_table: Tuple[Tuple[float, float], ...]
    tool_low_z: float       # ponizej tego Z ...
    tool_low_x_max: float   # ... TCP nie moze byc w x <= x_max, |y| <= y_max
    tool_low_y_max: float
    tool_homing_max_abs_j1: float  # start bazowania z chwytakiem
    tool_homing_max_abs_j2: float
    tool_homing_z: float    # na tyle podnosi sie Z przed bazowaniem J2
    tool_cable_max: float   # skret J3 od zera przewodu
    jaw_max_spread: float
    jaw_mm_per_deg: float
    # Widok 3D: katalog siatek wzgledem repo, czesci, wysokosc koncowki przy Z = 0
    model_dir: str
    model_parts: Tuple[str, ...]
    tip_z_mm: float         # kolnierz J3 (bez chwytaka)
    tool_tcp_z_mm: float    # koniec palcow chwytaka

    def steps_per_deg(self, ratio: float) -> float:
        return self.motor_steps * self.microsteps * ratio / 360.0

    def collision_j2_limit(self, j1_deg: float, tool: bool = False) -> float:
        """Najwieksze |J2| po stronie ramy; inf, gdy obowiazuje zwykly limit J2.

        tool: chwytak zalozony - wtedy limity z sekcji narzedzie.
        """
        a1 = abs(j1_deg)
        table = self.tool_collision_table if tool else self.collision_table
        if a1 < table[0][0]:
            return math.inf
        for (x0, y0), (x1, y1) in zip(table, table[1:]):
            if a1 <= x1:
                return y0 + (y1 - y0) * (a1 - x0) / (x1 - x0)
        return table[-1][1]

    def in_collision_zone(self, j1_deg: float, j2_deg: float,
                          tool: bool = False) -> bool:
        """Czlon 2 zlozony w strone slupka ramy (J2 o tym samym znaku co J1)."""
        if (j1_deg > 0) != (j2_deg > 0):
            return False
        return abs(j2_deg) > self.collision_j2_limit(j1_deg, tool) + COLLISION_EPS_DEG

    def path_hits_collision_zone(self, start: Tuple[float, float],
                                 end: Tuple[float, float],
                                 tool: bool = False) -> bool:
        """Czy ruch osi start -> end moze przejsc przez strefe kolizji.

        Osie nie sa zsynchronizowane, wiec mozliwa jest kazda kombinacja katow
        z prostokata start-cel. Limit J2 maleje z |J1|, wiec najgorszy punkt
        w kazda strone to naroznik z najwiekszym |J1| i |J2|. Ruch wylacznie
        na zewnatrz strefy jest dozwolony.
        """
        if self.in_collision_zone(*end, tool):
            return True
        for pick in (max, min):
            corner = (pick(start[0], end[0]), pick(start[1], end[1]))
            if corner != tuple(start) and self.in_collision_zone(*corner, tool):
                return True
        return False

    # ------------------------------------------------ chwytak nad podstawa
    def tcp_distance_to_base(self, j1_deg: float, j2_deg: float) -> float:
        """Odleglosc TCP od prostokata zakazanego przy niskim Z (0 = w srodku)."""
        t1, t12 = math.radians(j1_deg), math.radians(j1_deg + j2_deg)
        x = self.l1_mm * math.cos(t1) + self.l2_mm * math.cos(t12)
        y = self.l1_mm * math.sin(t1) + self.l2_mm * math.sin(t12)
        return math.hypot(max(0.0, x - self.tool_low_x_max),
                          max(0.0, abs(y) - self.tool_low_y_max))

    def _range_hits_base(self, a1: float, b1: float, a2: float, b2: float) -> bool:
        """Jak tcpRangeHitsBase() w main.ino: podzial zakresu katow na pol."""
        m1, m2 = (a1 + b1) / 2, (a2 + b2) / 2
        distance = self.tcp_distance_to_base(m1, m2)
        if distance <= 0:
            return True
        dev1 = (self.l1_mm + self.l2_mm) * math.radians((b1 - a1) / 2)
        dev2 = self.l2_mm * math.radians((b2 - a2) / 2)
        if distance > dev1 + dev2 or dev1 + dev2 == 0:
            return False
        if dev1 + dev2 < 1.0:
            return True
        if dev1 > dev2:
            return (self._range_hits_base(a1, m1, a2, b2)
                    or self._range_hits_base(m1, b1, a2, b2))
        return (self._range_hits_base(a1, b1, a2, m2)
                or self._range_hits_base(a1, b1, m2, b2))

    def path_hits_base(self, start: Tuple[float, float, float],
                       end: Tuple[float, float, float]) -> bool:
        """Czy ruch (J1, J2, Z) z chwytakiem uderzylby palcami w podstawe.

        Liczy sie najnizsze Z ruchu i wszystkie katy po drodze (osie nie sa
        zsynchronizowane). Samo podnoszenie Z jest dozwolone.
        """
        if min(start[2], end[2]) >= self.tool_low_z - 0.005:
            return False
        if start[:2] == end[:2] and end[2] >= start[2]:
            return False
        return self._range_hits_base(min(start[0], end[0]), max(start[0], end[0]),
                                     min(start[1], end[1]), max(start[1], end[1]))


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


def _limit_table(rows: dict, name: str) -> Tuple[Tuple[float, float], ...]:
    table = tuple(sorted((float(j1_abs), float(j2_abs)) for j1_abs, j2_abs in rows.items()))
    # Na tym opiera sie path_hits_collision_zone (tu i w main.ino).
    if any(b[1] > a[1] for a, b in zip(table, table[1:])):
        raise ValueError(f"{name}.limit_J2_deg: limit J2 nie moze rosnac z |J1|")
    return table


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
    tool, cable = data["narzedzie"], data["przewody"]["max_obrot_od_zera_deg"]
    low = tool["nisko_nad_podstawa"]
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
        collision_table=_limit_table(data["kolizje"][1]["limit_J2_deg"], "kolizje[1]"),
        homing_max_abs_j1=float(data["bazowanie"]["warunek_startu"]["max_abs_J1_deg"]),
        tool_collision_table=_limit_table(tool["limit_J2_deg"], "narzedzie"),
        tool_low_z=float(low["Z_prog_mm"]),
        tool_low_x_max=float(low["zakaz_TCP"]["x_max"]),
        tool_low_y_max=float(low["zakaz_TCP"]["y_abs_max"]),
        tool_homing_max_abs_j1=float(tool["bazowanie"]["warunek_startu"]["max_abs_J1_deg"]),
        tool_homing_max_abs_j2=float(tool["bazowanie"]["warunek_startu"]["max_abs_J2_deg"]),
        tool_homing_z=0.0,  # krok "Z_na_0" w narzedzie.bazowanie.kolejnosc
        tool_cable_max=float(cable["J3"]),
        tool_tcp_z_mm=float(tool["TCP_z_modelu_przy_Z0_mm"]),
        jaw_max_spread=2 * float(tool["szczeka_X_mm"]["max"]),
        jaw_mm_per_deg=float(tool["serwo"]["mm_na_stopien"]),
        model_dir=str(data["model_3d"]["katalog"]),
        model_parts=tuple(data["model_3d"]["czesci"]),
        tip_z_mm=float(data["obrys_dla_TCP_mm"]["spod_czlonu_2_z_przy_Z0"]),
    )


GEOMETRY = load()
