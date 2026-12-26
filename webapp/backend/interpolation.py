"""Interpolacja liniowa trasy TCP w plaszczyznie XY.

Trasa jest sprawdzana co SEGMENT_MM (zasieg, strefa wykluczenia, limity stawow)
PRZED wykonaniem ruchu, wiec nieosiagalna trasa jest odrzucana w calosci.

Robot staje po kazdym segmencie, dlatego sasiednie odcinki sa laczone, dopoki tor
rzeczywisty nie odejdzie od prostej o wiecej niz TOLERANCE_MM. Miedzy koncami
segmentu firmware (od 2.5) prowadzi osie wspolnie, czyli po prostej w katach.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Tuple

from . import kinematics_mm as kin

SEGMENT_MM = 2.0
TOLERANCE_MM = 0.2
MAX_MERGED = 25  # odcinkow w jednym segmencie (50 mm)


@dataclass
class Segment:
    x: float
    y: float
    z: Optional[float]
    j1: float
    j2: float
    phi: Optional[float] = None  # orientacja narzedzia [st.], gdy jest prowadzona


@dataclass
class Orientation:
    """Prowadzenie orientacji phi = J1 + J2 + J3 wzdluz calej prostej."""

    start_tool: float             # J3 na starcie
    phi: Optional[float] = None   # docelowa; None = utrzymaj poczatkowa
    cable_offset: float = 0.0


class PathError(ValueError):
    """Trasa liniowa niewykonalna; code = kod bledu firmware-style."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def linear_path(
    x0: float, y0: float, x1: float, y1: float,
    z0: Optional[float] = None, z1: Optional[float] = None,
    elbow_up: bool = True, segment_mm: float = SEGMENT_MM,
    start_joints: Optional[Tuple[float, float]] = None,
    tool: bool = False, orientation: Optional[Orientation] = None,
) -> List[Segment]:
    """Dzieli prosta (x0,y0)->(x1,y1) na segmenty z gotowym IK.

    Rzuca PathError, gdy ktorykolwiek punkt posredni jest nieosiagalny.
    Z (jesli podane) interpolowane liniowo razem z XY.
    start_joints: biezace (J1, J2) - pozwala sprawdzic strefe kolizji J1-J2
    takze w pierwszym segmencie (np. przy zmianie konfiguracji lokcia).
    tool: chwytak zalozony - ostrzejsze limity i zakaz nisko nad podstawa (wymaga z0).
    orientation: phi zmienia sie rownomiernie wzdluz prostej (wymaga start_joints).
    """
    dist = math.hypot(x1 - x0, y1 - y0)
    n = max(1, math.ceil(dist / segment_mm))
    segments: List[Segment] = []
    prev, prev_z = start_joints, z0
    for i in range(1, n + 1):
        t = i / n
        x = x0 + (x1 - x0) * t
        y = y0 + (y1 - y0) * t
        err = kin.validate_point(x, y, elbow_up, tool)
        if err is not None:
            raise PathError(
                err,
                f"trasa liniowa nieosiagalna w punkcie ({x:.1f}, {y:.1f}): {err}",
            )
        j1, j2 = kin.inverse(x, y, elbow_up)  # type: ignore[misc]
        if prev is not None and kin.path_hits_collision_zone(prev, (j1, j2), tool):
            raise PathError(
                "EXCLUSION_ZONE",
                f"kolizja J1-J2 z rama przed punktem ({x:.1f}, {y:.1f})",
            )
        z = None
        if z0 is not None and z1 is not None:
            z = z0 + (z1 - z0) * t
        elif z1 is not None:
            z = z1
        end_z = prev_z if z is None else z
        if tool and end_z is not None and kin.path_hits_base(
                (*(prev or (j1, j2)), prev_z if prev_z is not None else end_z),
                (j1, j2, end_z)):
            raise PathError(
                "EXCLUSION_ZONE",
                f"chwytak uderzylby w podstawe przed punktem ({x:.1f}, {y:.1f}) - podnies Z",
            )
        prev, prev_z = (j1, j2), end_z
        segments.append(Segment(x=x, y=y, z=z, j1=j1, j2=j2))
    if start_joints is None:
        return segments
    if orientation is not None:
        _orient(segments, start_joints, orientation)
    return _merge(segments, (x0, y0), (x1, y1), start_joints, z0, tool)


def _orient(segments: List[Segment], start: Tuple[float, float], o: Orientation) -> None:
    """Uzupelnia phi i sprawdza J3 = phi - J1 - J2 w kazdym punkcie trasy."""
    begin = start[0] + start[1] + o.start_tool
    turns = (0.0,) if o.phi is None else kin.shortest_turns(o.phi - begin)
    failure = ""
    for turn in turns:
        for i, seg in enumerate(segments, 1):
            seg.phi = begin + turn * i / len(segments)
            j3 = seg.phi - seg.j1 - seg.j2
            if not kin.tool_reachable(j3, o.cable_offset):
                failure = (f"orientacja wymaga TOOL = {j3:.0f} st. przy ({seg.x:.0f}, "
                           f"{seg.y:.0f}) - poza zakresem +-180, najpierw obroc TOOL")
                break
        else:
            return
    raise PathError("JOINT_LIMIT", failure)


def _merge(fine: List[Segment], a: Tuple[float, float], b: Tuple[float, float],
           start: Tuple[float, float], start_z: Optional[float],
           tool: bool) -> List[Segment]:
    """Laczy odcinki (sprawdzone co SEGMENT_MM) w mozliwie dlugie segmenty."""
    length = math.hypot(b[0] - a[0], b[1] - a[1])
    if length == 0:
        return fine

    def fits(prev: Tuple[float, float], prev_z: Optional[float], i: int, j: int) -> bool:
        end = fine[j]
        joints = (end.j1, end.j2)
        # Te same warunki, ktore firmware sprawdzi dla calego segmentu.
        if kin.path_hits_collision_zone(prev, joints, tool):
            return False
        end_z = prev_z if end.z is None else end.z
        if tool and prev_z is not None and kin.path_hits_base(
                (*prev, prev_z), (*joints, end_z)):
            return False
        n = j - i + 1
        for k in range(1, n):
            x, y = kin.forward(prev[0] + (end.j1 - prev[0]) * k / n,
                               prev[1] + (end.j2 - prev[1]) * k / n)
            off = abs((x - a[0]) * (b[1] - a[1]) - (y - a[1]) * (b[0] - a[0])) / length
            if off > TOLERANCE_MM:
                return False
        return True

    merged: List[Segment] = []
    prev, prev_z, i = start, start_z, 0
    while i < len(fine):
        j = i
        while j + 1 < len(fine) and j + 1 - i < MAX_MERGED and fits(prev, prev_z, i, j + 1):
            j += 1
        merged.append(fine[j])
        prev = (fine[j].j1, fine[j].j2)
        prev_z = prev_z if fine[j].z is None else fine[j].z
        i = j + 1
    return merged
