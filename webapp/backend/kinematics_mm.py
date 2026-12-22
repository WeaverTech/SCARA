"""Kinematyka SCARA w milimetrach - zgodna 1:1 z firmware (src/main/config.h).

Uzywana przez backend do walidacji tras i interpolacji liniowej.
Stale pochodza z config/geometria_robota.yaml (geometry.py).
"""

from __future__ import annotations

import math
from typing import Optional, Tuple

from .geometry import GEOMETRY as _G

ARM_L1_MM = _G.l1_mm
ARM_L2_MM = _G.l2_mm
Z_AXIS_OFFSET_MM = _G.column_offset_mm
MAX_REACH_MM = ARM_L1_MM + ARM_L2_MM
MIN_REACH_MM = abs(ARM_L1_MM - ARM_L2_MM)
Z_COL_EXCLUSION_R = _G.column_exclusion_r_mm

STEPS_PER_DEG_J1 = _G.steps_per_deg(_G.j1_ratio)
STEPS_PER_DEG_J2 = _G.steps_per_deg(_G.j2_ratio)
STEPS_PER_DEG_TOOL = _G.steps_per_deg(_G.tool_ratio)
STEPS_PER_MM_Z = _G.z_steps_per_mm

J1_MIN_DEG, J1_MAX_DEG = _G.j1_min, _G.j1_max
J2_MIN_DEG, J2_MAX_DEG = _G.j2_min, _G.j2_max
Z_MIN_MM, Z_MAX_MM = _G.z_min, _G.z_max
TOOL_MIN_DEG, TOOL_MAX_DEG = _G.tool_min, _G.tool_max

# Pozycje zadzialania krancowek.
J1_HOME_POS_DEG, J2_HOME_POS_DEG, Z_HOME_POS_MM = _G.j1_home, _G.j2_home, _G.z_home

# Strefa kolizji J1-J2 (jak COLLISION_* w config.h).
COLLISION_J1_DEG, COLLISION_J2_MAX_DEG = _G.collision_j1, _G.collision_j2_max
COLLISION_J1_NEAR_DEG = _G.collision_j1_near
COLLISION_J2_NEAR_MAX_DEG = _G.collision_j2_near_max
COLLISION_EPS_DEG = 0.02


def forward(j1_deg: float, j2_deg: float) -> Tuple[float, float]:
    """Kinematyka prosta: katy [deg] -> (x, y) [mm] w ukladzie barku."""
    t1 = math.radians(j1_deg)
    t12 = math.radians(j1_deg + j2_deg)
    x = ARM_L1_MM * math.cos(t1) + ARM_L2_MM * math.cos(t12)
    y = ARM_L1_MM * math.sin(t1) + ARM_L2_MM * math.sin(t12)
    return x, y


def inverse(x: float, y: float, elbow_up: bool = True) -> Optional[Tuple[float, float]]:
    """Kinematyka odwrotna: (x, y) [mm] -> (j1, j2) [deg] albo None poza zasiegiem."""
    r2 = x * x + y * y
    r = math.sqrt(r2)
    if r > MAX_REACH_MM + 0.001 or r < MIN_REACH_MM - 0.001:
        return None
    cos_t2 = (r2 - ARM_L1_MM**2 - ARM_L2_MM**2) / (2.0 * ARM_L1_MM * ARM_L2_MM)
    cos_t2 = max(-1.0, min(1.0, cos_t2))
    t2 = math.acos(cos_t2)
    if not elbow_up:
        t2 = -t2
    t1 = math.atan2(y, x) - math.atan2(
        ARM_L2_MM * math.sin(t2), ARM_L1_MM + ARM_L2_MM * math.cos(t2)
    )
    return math.degrees(t1), math.degrees(t2)


def in_column_exclusion(x: float, y: float) -> bool:
    """Czy punkt lezy w strefie kolizji z kolumna Z (kolumna w (-Z_AXIS_OFFSET_MM, 0))."""
    dx = x + Z_AXIS_OFFSET_MM
    return (dx * dx + y * y) < Z_COL_EXCLUSION_R**2


def joints_within_limits(j1_deg: float, j2_deg: float) -> bool:
    return (J1_MIN_DEG <= j1_deg <= J1_MAX_DEG
            and J2_MIN_DEG <= j2_deg <= J2_MAX_DEG)


def in_collision_zone(j1_deg: float, j2_deg: float) -> bool:
    """Czlon 2 zlozony w strone wozka Z przy skreconym barku."""
    if (j1_deg > 0) != (j2_deg > 0):
        return False  # J2 skierowane od wozka
    a1, a2 = abs(j1_deg), abs(j2_deg)
    if a1 > COLLISION_J1_DEG + COLLISION_EPS_DEG:
        return a2 > COLLISION_J2_MAX_DEG + COLLISION_EPS_DEG
    if a1 > COLLISION_J1_NEAR_DEG + COLLISION_EPS_DEG:
        return a2 > COLLISION_J2_NEAR_MAX_DEG + COLLISION_EPS_DEG
    return False


def path_hits_collision_zone(start: Tuple[float, float],
                             end: Tuple[float, float]) -> bool:
    """Czy ruch osi start -> end moze przejsc przez strefe kolizji.

    Osie nie sa zsynchronizowane, wiec liczy sie najgorsza kombinacja katow
    z prostokata start-cel. Ruch wylacznie na zewnatrz strefy jest dozwolony.
    """
    if in_collision_zone(*end):
        return True
    for pick in (max, min):
        corner = (pick(start[0], end[0]), pick(start[1], end[1]))
        if corner != tuple(start) and in_collision_zone(*corner):
            return True
    return False


def validate_point(x: float, y: float, elbow_up: bool = True) -> Optional[str]:
    """Zwraca None gdy punkt jest osiagalny, inaczej kod bledu."""
    if in_column_exclusion(x, y):
        return "EXCLUSION_ZONE"
    ik = inverse(x, y, elbow_up)
    if ik is None:
        return "OUT_OF_REACH"
    if not joints_within_limits(*ik):
        return "JOINT_LIMIT"
    if in_collision_zone(*ik):
        return "EXCLUSION_ZONE"
    return None
