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


def _in_range(what: str, value: float, low: float, high: float) -> None:
    if not (math.isfinite(value) and low <= value <= high):
        raise ProgramError("BAD_PROGRAM", f"{what} = {value:g} poza zakresem "
                                          f"{low:g}..{high:g}")


def _check_step(step: Step, get_point: Callable[[str], Optional[Point]]) -> Optional[Point]:
    """Sprawdza krok niezaleznie od pozycji robota; zwraca punkt kroku ruchu."""
    if step.type in ("move_joint", "move_linear"):
        if not step.point:
            raise ProgramError("BAD_PROGRAM", "brak nazwy punktu")
        point = get_point(step.point)
        if point is None:
            raise ProgramError("NO_POINT", f"punkt '{step.point}' nie istnieje")
        err = kin.validate_point(point.x, point.y, point.elbow_up)
        if err is not None:
            raise ProgramError(err, f"punkt '{point.name}' jest {POINT_ERRORS[err]}")
        _in_range(f"Z punktu '{point.name}'", point.z, kin.Z_MIN_MM, kin.Z_MAX_MM)
        _in_range(f"TOOL punktu '{point.name}'", point.tool,
                  kin.TOOL_MIN_DEG, kin.TOOL_MAX_DEG)
        return point
    if step.value is None:
        raise ProgramError("BAD_PROGRAM", "brak wartosci")
    if step.type == "move_z":
        _in_range("Z", step.value, kin.Z_MIN_MM, kin.Z_MAX_MM)
    elif step.type == "tool":
        _in_range("TOOL", step.value, kin.TOOL_MIN_DEG, kin.TOOL_MAX_DEG)
    elif step.type == "wait" and not (math.isfinite(step.value) and step.value >= 0):
        raise ProgramError("BAD_PROGRAM", "czas czekania musi byc liczba >= 0")
    return None


def _check_path(step: Step, point: Point,
                start: Tuple[float, float]) -> Tuple[float, float]:
    """Sprawdza trase z polozenia start (J1, J2); zwraca polozenie koncowe."""
    end = kin.inverse(point.x, point.y, point.elbow_up)
    assert end is not None  # sprawdzone w _check_step
    if step.type == "move_joint":
        if kin.path_hits_collision_zone(start, end):
            raise ProgramError("EXCLUSION_ZONE",
                               f"ruch do '{point.name}' przechodzi przez strefe kolizji "
                               "J1-J2 z wozkiem Z - dodaj punkt posredni")
        return end
    x0, y0 = kin.forward(*start)
    try:
        linear_path(x0, y0, point.x, point.y, elbow_up=point.elbow_up, start_joints=start)
    except PathError as exc:
        raise ProgramError(exc.code, str(exc))
    return end


def check_program(program: Program, get_point: Callable[[str], Optional[Point]],
                  start: Optional[Tuple[float, float]] = None) -> Dict[str, Point]:
    """Rzuca ProgramError z numerem pierwszego zlego kroku.

    start: biezace (J1, J2); bez niego trasy miedzy punktami nie sa sprawdzane.
    Zwraca punkty uzyte w programie - robot ma jechac do tych sprawdzonych,
    nawet jesli ktos zmieni je w trakcie.
    """
    points: Dict[str, Point] = {}
    joints = start
    # Drugi cykl zaczyna sie tam, gdzie konczy pierwszy; kolejne sa takie same.
    for cycle in range(min(program.repeat, 2) if start is not None else 1):
        for i, step in enumerate(program.steps):
            try:
                point = _check_step(step, get_point)
                if point is None:
                    continue
                points[point.name] = point
                if joints is not None:
                    joints = _check_path(step, point, joints)
            except ProgramError as exc:
                where = f"krok {i + 1}" + (" (powtorzenie)" if cycle else "")
                raise ProgramError(exc.code, f"{where}: {exc.message}")
    return points
