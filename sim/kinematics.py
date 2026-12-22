"""Analityczna kinematyka robota SCARA (bark + lokiec + efektor + os Z).

Konwencja:
  - Uklad planarny (X, Y) ma poczatek w osi BARKU (shoulder).
  - theta1 - kat barku, theta2 - kat lokcia (wzgledny), theta_tool - kat efektora.
  - Pozycja TCP w plaszczyznie:
        x = L1*cos(t1) + L2*cos(t1+t2)
        y = L1*sin(t1) + L2*sin(t1+t2)
  - Orientacja narzedzia (absolutna): phi = t1 + t2 + theta_tool
  - Wysokosc Z pochodzi bezposrednio z osi prismatic (niezalezna od planaru).

Stale pochodza z config/geometria_robota.yaml (te same ma src/main/config.h):
cykloidalna 20:1 (bark), pasek GT2 60/16 = 3.75 (lokiec i efektor), sruba Z T8x8.
Czyta je webapp/backend/geometry.py - jeden loader dla calego Pythona.
"""

from __future__ import annotations

import importlib.util
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple


def _load_geometry():
    path = Path(__file__).resolve().parents[1] / "webapp" / "backend" / "geometry.py"
    spec = importlib.util.spec_from_file_location("scara_geometry", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # wymagane przez dataclasses
    spec.loader.exec_module(module)
    return module.GEOMETRY


GEOMETRY = _load_geometry()

# --- Stale napedu ---
STEPS_PER_REV = GEOMETRY.motor_steps * GEOMETRY.microsteps  # 3200
J1_GEAR_RATIO = GEOMETRY.j1_ratio
J2_BELT_RATIO = GEOMETRY.j2_ratio
TOOL_BELT_RATIO = GEOMETRY.tool_ratio
J1_STEPS_PER_DEG = GEOMETRY.steps_per_deg(J1_GEAR_RATIO)      # 177.7778
J2_STEPS_PER_DEG = GEOMETRY.steps_per_deg(J2_BELT_RATIO)      # 33.3333
TOOL_STEPS_PER_DEG = GEOMETRY.steps_per_deg(TOOL_BELT_RATIO)  # 33.3333
Z_STEPS_PER_MM = GEOMETRY.z_steps_per_mm

# Strefa wykluczenia wokol kolumny Z (m) - kolumna w (-z_offset, 0).
Z_COL_EXCLUSION_R = GEOMETRY.column_exclusion_r_mm / 1000.0


def _rad(lo: float, hi: float) -> Tuple[float, float]:
    return (math.radians(lo), math.radians(hi))


@dataclass
class JointState:
    """Stan osi robota."""

    z: float = 0.0           # m (os prismatic)
    theta1: float = 0.0      # rad (bark)
    theta2: float = 0.0      # rad (lokiec)
    theta_tool: float = 0.0  # rad (efektor, kat wzgledny)

    def as_tuple(self) -> Tuple[float, float, float, float]:
        return (self.z, self.theta1, self.theta2, self.theta_tool)


@dataclass
class Pose:
    """Pozycja TCP w ukladzie barku."""

    x: float          # m
    y: float          # m
    z: float          # m
    phi: float        # rad - absolutna orientacja narzedzia w plaszczyznie


@dataclass
class ScaraKinematics:
    """Model kinematyczny SCARA. Dlugosci w metrach, katy w radianach."""

    l1: float = GEOMETRY.l1_mm / 1000.0
    l2: float = GEOMETRY.l2_mm / 1000.0
    z_offset: float = GEOMETRY.column_offset_mm / 1000.0
    tool: bool = False  # chwytak zalozony: limity z sekcji narzedzie w YAML
    # Limity programowe (rad / m) - te same co w URDF i config.h.
    theta1_limits: Tuple[float, float] = _rad(GEOMETRY.j1_min, GEOMETRY.j1_max)
    theta2_limits: Tuple[float, float] = _rad(GEOMETRY.j2_min, GEOMETRY.j2_max)
    theta_tool_limits: Tuple[float, float] = _rad(GEOMETRY.tool_min, GEOMETRY.tool_max)
    z_limits: Tuple[float, float] = (GEOMETRY.z_min / 1000.0, GEOMETRY.z_max / 1000.0)

    # ------------------------------------------------------------------ FK
    def forward(self, q: JointState) -> Pose:
        """Kinematyka prosta: stan osi -> pozycja TCP."""
        t1, t2 = q.theta1, q.theta2
        x = self.l1 * math.cos(t1) + self.l2 * math.cos(t1 + t2)
        y = self.l1 * math.sin(t1) + self.l2 * math.sin(t1 + t2)
        phi = t1 + t2 + q.theta_tool
        return Pose(x=x, y=y, z=q.z, phi=phi)

    # ------------------------------------------------------------------ IK
    def inverse(
        self,
        pose: Pose,
        elbow: str = "up",
    ) -> Optional[JointState]:
        """Kinematyka odwrotna: pozycja TCP -> stan osi.

        elbow: "up" lub "down" - wybor konfiguracji lokcia.
        Zwraca None, jesli punkt jest poza zasiegiem.
        """
        x, y = pose.x, pose.y
        r2 = x * x + y * y
        r = math.sqrt(r2)

        # Zasieg ramienia.
        if r > (self.l1 + self.l2) + 1e-9 or r < abs(self.l1 - self.l2) - 1e-9:
            return None

        cos_t2 = (r2 - self.l1 ** 2 - self.l2 ** 2) / (2.0 * self.l1 * self.l2)
        cos_t2 = max(-1.0, min(1.0, cos_t2))
        t2 = math.acos(cos_t2)
        if elbow == "down":
            t2 = -t2

        t1 = math.atan2(y, x) - math.atan2(
            self.l2 * math.sin(t2), self.l1 + self.l2 * math.cos(t2)
        )

        theta_tool = pose.phi - (t1 + t2)
        theta_tool = _wrap_angle(theta_tool)

        return JointState(z=pose.z, theta1=t1, theta2=t2, theta_tool=theta_tool)

    # ------------------------------------------------------------- limity
    def within_limits(self, q: JointState) -> bool:
        return (
            _in_range(q.z, self.z_limits)
            and _in_range(q.theta1, self.theta1_limits)
            and _in_range(q.theta2, self.theta2_limits)
            and _in_range(q.theta_tool, self.theta_tool_limits)
        )

    # ------------------------------------------------ strefa wykluczenia
    def in_column_exclusion(self, x: float, y: float) -> bool:
        """Czy punkt (m) lezy w strefie kolizji z kolumna Z."""
        dx = x + self.z_offset
        return (dx * dx + y * y) < Z_COL_EXCLUSION_R ** 2

    def in_collision_zone(self, q: JointState) -> bool:
        """Czy czlon 2 uderza w slupek ramy (YAML: kolizje[1])."""
        return GEOMETRY.in_collision_zone(math.degrees(q.theta1), math.degrees(q.theta2),
                                          self.tool)

    def path_hits_collision_zone(self, start: JointState, end: JointState) -> bool:
        """To samo dla calego ruchu (z chwytakiem takze podstawa przy niskim Z)."""
        a, b = ((math.degrees(q.theta1), math.degrees(q.theta2), q.z * 1000.0)
                for q in (start, end))
        return (GEOMETRY.path_hits_collision_zone(a[:2], b[:2], self.tool)
                or (self.tool and GEOMETRY.path_hits_base(a, b)))

    # ---------------------------------------------------- mapowanie krokow
    @staticmethod
    def joint_to_steps(q: JointState) -> dict:
        """Mapuje stan osi na kroki silnikow (jak w firmware)."""
        return {
            "z": round(q.z * 1000.0 * Z_STEPS_PER_MM),
            "shoulder": round(math.degrees(q.theta1) * J1_STEPS_PER_DEG),
            "elbow": round(math.degrees(q.theta2) * J2_STEPS_PER_DEG),
            "tool": round(math.degrees(q.theta_tool) * TOOL_STEPS_PER_DEG),
        }


def _wrap_angle(a: float) -> float:
    """Sprowadza kat do zakresu (-pi, pi]."""
    return math.atan2(math.sin(a), math.cos(a))


def _in_range(v: float, limits: Tuple[float, float]) -> bool:
    return limits[0] - 1e-9 <= v <= limits[1] + 1e-9


def reachable_workspace(
    kin: ScaraKinematics, samples: int = 60
) -> List[Tuple[float, float]]:
    """Zwraca punkty (x, y) brzegu obszaru roboczego (do wizualizacji)."""
    pts: List[Tuple[float, float]] = []
    r_out = kin.l1 + kin.l2
    r_in = abs(kin.l1 - kin.l2)
    for i in range(samples + 1):
        a = -math.pi + 2.0 * math.pi * i / samples
        pts.append((r_out * math.cos(a), r_out * math.sin(a)))
    if r_in > 1e-6:
        for i in range(samples + 1):
            a = -math.pi + 2.0 * math.pi * i / samples
            pts.append((r_in * math.cos(a), r_in * math.sin(a)))
    return pts


if __name__ == "__main__":
    kin = ScaraKinematics()
    print("=== SCARA - parametry ===")
    print(f"L1={kin.l1} m, L2={kin.l2} m, Z_offset={kin.z_offset} m")
    print(f"J1_STEPS_PER_DEG = {J1_STEPS_PER_DEG:.4f}")
    print(f"J2_STEPS_PER_DEG = {J2_STEPS_PER_DEG:.4f}")
    print(f"Z_STEPS_PER_MM   = {Z_STEPS_PER_MM:.4f}")
    print()

    q = JointState(z=0.1, theta1=math.radians(30), theta2=math.radians(45),
                   theta_tool=math.radians(0))
    pose = kin.forward(q)
    print("FK:", q.as_tuple())
    print(f"  -> TCP x={pose.x:.4f} y={pose.y:.4f} z={pose.z:.4f} "
          f"phi={math.degrees(pose.phi):.2f} deg")

    q2 = kin.inverse(pose, elbow="up")
    print("IK (elbow up):", None if q2 is None else
          tuple(round(v, 4) for v in q2.as_tuple()))
    if q2 is not None:
        print("  kroki silnikow:", kin.joint_to_steps(q2))
