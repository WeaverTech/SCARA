"""Kinematyka SCARA w milimetrach - zgodna 1:1 z firmware (src/main/config.h).

Uzywana przez backend do walidacji tras i interpolacji liniowej.
Stale pochodza z config/geometria_robota.yaml (geometry.py).
"""

from __future__ import annotations

import math
from typing import Optional, Tuple

from .geometry import COLLISION_EPS_DEG, GEOMETRY as _G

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

# Strefa kolizji J1-J2 i warunek startu bazowania (jak w config.h).
COLLISION_TABLE = _G.collision_table
HOMING_MAX_ABS_J1_DEG = _G.homing_max_abs_j1
in_collision_zone = _G.in_collision_zone
path_hits_collision_zone = _G.path_hits_collision_zone

# Chwytak (jak GRIPPER_MOUNTED w config.h).
TOOL_COLLISION_TABLE = _G.tool_collision_table
TOOL_LOW_Z_MM = _G.tool_low_z
TOOL_LOW_X_MAX_MM, TOOL_LOW_Y_MAX_MM = _G.tool_low_x_max, _G.tool_low_y_max
TOOL_HOMING_Z_MM = _G.tool_homing_z
TOOL_HOMING_MAX_ABS_J1_DEG = _G.tool_homing_max_abs_j1
TOOL_HOMING_MAX_ABS_J2_DEG = _G.tool_homing_max_abs_j2
TOOL_CABLE_MAX_DEG = _G.tool_cable_max
JAW_MAX_SPREAD_MM = _G.jaw_max_spread
JAW_MM_PER_DEG = _G.jaw_mm_per_deg
path_hits_base = _G.path_hits_base
tcp_distance_to_base = _G.tcp_distance_to_base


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


def tool_reachable(tool: float, cable_offset: float = 0.0) -> bool:
    """Limit osi J3 i skret przewodu (cable_offset = skret minus kat TOOL)."""
    eps = 0.5 / STEPS_PER_DEG_TOOL
    return (TOOL_MIN_DEG - eps <= tool <= TOOL_MAX_DEG + eps
            and abs(tool + cable_offset) <= TOOL_CABLE_MAX_DEG + eps)


def shortest_turns(delta: float) -> Tuple[float, ...]:
    """Najkrotszy obrot rownowazny delta; przy pol obrotu obie strony."""
    turn = math.fmod(delta, 360.0)
    if turn > 180.0:
        turn -= 360.0
    elif turn < -180.0:
        turn += 360.0
    if abs(turn) < 179.95:
        return (turn,)
    return (turn, turn - math.copysign(360.0, turn))


def tool_for_phi(phi: float, start: Tuple[float, float, float], end: Tuple[float, float],
                 cable_offset: float = 0.0) -> Optional[float]:
    """J3 = phi - J1 - J2 osiagane najkrotszym obrotem narzedzia.

    Jak toolForOrientation() w main.ino. start = (J1, J2, J3). None, gdy wymagaloby
    to J3 poza zakresem, czyli przeskoku o 360 st. w trakcie ruchu.
    """
    now = sum(start)
    for turn in shortest_turns(phi - now):
        tool = now + turn - end[0] - end[1]
        if tool_reachable(tool, cable_offset):
            return tool
    return None


def in_column_exclusion(x: float, y: float) -> bool:
    """Czy punkt lezy w strefie kolizji z kolumna Z (kolumna w (-Z_AXIS_OFFSET_MM, 0))."""
    dx = x + Z_AXIS_OFFSET_MM
    return (dx * dx + y * y) < Z_COL_EXCLUSION_R**2


def joints_within_limits(j1_deg: float, j2_deg: float) -> bool:
    return (J1_MIN_DEG <= j1_deg <= J1_MAX_DEG
            and J2_MIN_DEG <= j2_deg <= J2_MAX_DEG)


def validate_point(x: float, y: float, elbow_up: bool = True,
                   tool: bool = False, z: Optional[float] = None) -> Optional[str]:
    """Zwraca None gdy punkt jest osiagalny, inaczej kod bledu.

    tool: chwytak zalozony; z sprawdza wtedy takze zakaz nisko nad podstawa.
    """
    if in_column_exclusion(x, y):
        return "EXCLUSION_ZONE"
    ik = inverse(x, y, elbow_up)
    if ik is None:
        return "OUT_OF_REACH"
    if not joints_within_limits(*ik):
        return "JOINT_LIMIT"
    if in_collision_zone(*ik, tool):
        return "EXCLUSION_ZONE"
    if (tool and z is not None and z < TOOL_LOW_Z_MM - 0.005
            and tcp_distance_to_base(*ik) <= 0):
        return "EXCLUSION_ZONE"
    return None
