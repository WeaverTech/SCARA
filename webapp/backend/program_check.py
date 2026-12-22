"""Sprawdzenie calego programu, zanim robot sie ruszy.

Bez tego blad w dalszym kroku (Z poza zakresem, usuniety punkt, kolizja na
trasie) wychodzil dopiero w trakcie pracy, np. z zamknietym chwytakiem.
"""

from __future__ import annotations

import math
from typing import Callable, Dict, Optional, Tuple

from . import kinematics_mm as kin
from .interpolation import PathError, linear_path
from .models import Point, Program, Step

POINT_ERRORS = {
    "OUT_OF_REACH": "poza zasiegiem ramienia",
    "JOINT_LIMIT": "poza limitami stawow",
    "EXCLUSION_ZONE": "w strefie kolizji",
}


class ProgramError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def travel_z(current: float, travel: float, target: float) -> float:
    """Wysokosc przejazdu kroku move_over: nigdy nizej niz start i cel."""
    return max(current, travel, target)


def _in_range(what: str, value: float, low: float, high: float) -> None:
    if not (math.isfinite(value) and low <= value <= high):
        raise ProgramError("BAD_PROGRAM", f"{what} = {value:g} poza zakresem "
                                          f"{low:g}..{high:g}")


def _check_step(step: Step, get_point: Callable[[str], Optional[Point]],
                tool: bool) -> Optional[Point]:
    """Sprawdza krok niezaleznie od pozycji robota; zwraca punkt kroku ruchu."""
    if step.type in ("move_joint", "move_linear", "move_over"):
        if not step.point:
            raise ProgramError("BAD_PROGRAM", "brak nazwy punktu")
        point = get_point(step.point)
        if point is None:
            raise ProgramError("NO_POINT", f"punkt '{step.point}' nie istnieje")
        err = kin.validate_point(point.x, point.y, point.elbow_up, tool, point.z)
        if err is not None:
            raise ProgramError(err, f"punkt '{point.name}' jest {POINT_ERRORS[err]}")
        _in_range(f"Z punktu '{point.name}'", point.z, kin.Z_MIN_MM, kin.Z_MAX_MM)
        _in_range(f"TOOL punktu '{point.name}'", point.tool,
                  kin.TOOL_MIN_DEG, kin.TOOL_MAX_DEG)
        if step.type == "move_over":
            if step.value is None:
                raise ProgramError("BAD_PROGRAM", "brak wysokosci przejazdu")
            _in_range("wysokosc przejazdu", step.value, kin.Z_MIN_MM, kin.Z_MAX_MM)
        return point
    if step.value is None:
        raise ProgramError("BAD_PROGRAM", "brak wartosci")
    if step.type == "move_z":
        _in_range("Z", step.value, kin.Z_MIN_MM, kin.Z_MAX_MM)
    elif step.type == "tool":
        _in_range("TOOL", step.value, kin.TOOL_MIN_DEG, kin.TOOL_MAX_DEG)
    elif step.type == "jaw":
        _in_range("rozstaw szczek", step.value, 0.0, kin.JAW_MAX_SPREAD_MM)
    elif step.type == "wait" and not (math.isfinite(step.value) and step.value >= 0):
        raise ProgramError("BAD_PROGRAM", "czas czekania musi byc liczba >= 0")
    return None


def _check_path(step: Step, point: Point, start: Tuple[float, float], start_z: float,
                tool: bool) -> Tuple[float, float]:
    """Sprawdza trase z polozenia start (J1, J2); zwraca polozenie koncowe."""
    end = kin.inverse(point.x, point.y, point.elbow_up)
    assert end is not None  # sprawdzone w _check_step
    end_z = point.z
    if step.type == "move_over":  # przejazd wysoko; opuszczenie sprawdza _check_step
        start_z = end_z = travel_z(start_z, step.value or 0.0, point.z)
    if step.type in ("move_joint", "move_over"):
        if kin.path_hits_collision_zone(start, end, tool):
            raise ProgramError("EXCLUSION_ZONE",
                               f"ruch do '{point.name}' przechodzi przez strefe kolizji "
                               "J1-J2 z rama - dodaj punkt posredni")
        if tool and kin.path_hits_base((*start, start_z), (*end, end_z)):
            raise ProgramError("EXCLUSION_ZONE",
                               f"w ruchu do '{point.name}' chwytak uderzylby w podstawe "
                               "- najpierw podnies Z")
        return end
    x0, y0 = kin.forward(*start)
    try:
        linear_path(x0, y0, point.x, point.y, z0=start_z, z1=point.z,
                    elbow_up=point.elbow_up, start_joints=start, tool=tool)
    except PathError as exc:
        raise ProgramError(exc.code, str(exc))
    return end


def check_program(program: Program, get_point: Callable[[str], Optional[Point]],
                  start: Optional[Tuple[float, float]] = None, start_z: float = 0.0,
                  tool: bool = False, cable_offset: float = 0.0) -> Dict[str, Point]:
    """Rzuca ProgramError z numerem pierwszego zlego kroku.

    start: biezace (J1, J2); bez niego trasy miedzy punktami nie sa sprawdzane.
    tool: chwytak zalozony; cable_offset: skret przewodu J3 minus kat TOOL.
    Zwraca punkty uzyte w programie - robot ma jechac do tych sprawdzonych,
    nawet jesli ktos zmieni je w trakcie.
    """
    points: Dict[str, Point] = {}
    joints, z = start, start_z
    # Drugi cykl zaczyna sie tam, gdzie konczy pierwszy; kolejne sa takie same.
    for cycle in range(min(program.repeat, 2) if start is not None else 1):
        for i, step in enumerate(program.steps):
            try:
                point = _check_step(step, get_point, tool)
                j3 = point.tool if point else step.value if step.type == "tool" else None
                if j3 is not None and abs(j3 + cable_offset) > kin.TOOL_CABLE_MAX_DEG + 0.01:
                    raise ProgramError("JOINT_LIMIT", f"TOOL {j3:g} st. skrecilby przewod "
                                                      "o ponad 180 st. od zera")
                if point is not None:
                    points[point.name] = point
                    if joints is not None:
                        joints = _check_path(step, point, joints, z, tool)
                    z = point.z
                elif step.type == "move_z":
                    if tool and joints is not None and kin.path_hits_base(
                            (*joints, z), (*joints, step.value)):
                        raise ProgramError("EXCLUSION_ZONE",
                                           f"Z = {step.value:g}: chwytak uderzylby w podstawe")
                    z = step.value
            except ProgramError as exc:
                where = f"krok {i + 1}" + (" (powtorzenie)" if cycle else "")
                raise ProgramError(exc.code, f"{where}: {exc.message}")
    return points
