"""Protokol firmware SCARA-FW 2.2 bez zaleznosci od ROS.

Ten modul nie importuje rclpy, wiec jego testy dzialaja zwyklym pytestem.
Transport to dowolny obiekt z metodami write_line(str) i read_line(timeout)
- tak jak SerialTransport i SimulatedTransport z webapp/backend/transport.py.

Odpowiedzi firmware:
  - kazda komenda dostaje jedna linie "OK[ dane]" albo "ERR KOD opis",
  - koniec ruchu to asynchroniczna linia "DONE",
  - po resecie przychodzi "READY SCARA-FW x.y".
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from threading import Lock
from typing import Dict, Optional, Protocol

# Nazwy stawow z sim/scara.urdf, w kolejnosci publikowania w JointState.
JOINT_NAMES = ("z_lift", "shoulder", "elbow", "tool")


class Transport(Protocol):
    def write_line(self, line: str) -> None: ...

    def read_line(self, timeout: float = 0.1) -> Optional[str]: ...


class FirmwareError(RuntimeError):
    """Odpowiedz 'ERR KOD opis' z firmware."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}".rstrip(": "))
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Status:
    state: str      # IDLE | MOVING | HOMING
    homed: bool
    x_mm: float     # TCP w ukladzie barku
    y_mm: float
    z_mm: float     # os Z (0 = pozycja 0 modelu, nie dol zakresu)
    j1_deg: float
    j2_deg: float
    tool_deg: float
    speed_pct: Optional[int] = None
    grip_closed: Optional[bool] = None

    def joint_positions(self) -> tuple:
        """Pozycje stawow w jednostkach URDF (m, rad), w kolejnosci JOINT_NAMES."""
        return (
            self.z_mm / 1000.0,
            math.radians(self.j1_deg),
            math.radians(self.j2_deg),
            math.radians(self.tool_deg),
        )


def parse_fields(payload: str) -> Dict[str, str]:
    """'A=1 B=2' -> {'A': '1', 'B': '2'}. Tokeny bez '=' sa pomijane."""
    fields: Dict[str, str] = {}
    for token in payload.split():
        key, sep, value = token.partition("=")
        if sep:
            fields[key.upper()] = value
    return fields


def parse_status(payload: str) -> Status:
    """Parsuje tresc odpowiedzi na STATUS (bez prefiksu 'OK')."""
    f = parse_fields(payload)
    try:
        return Status(
            state=f["STATE"],
            homed=f["HOMED"] == "1",
            x_mm=float(f["X"]),
            y_mm=float(f["Y"]),
            z_mm=float(f["Z"]),
            j1_deg=float(f["J1"]),
            j2_deg=float(f["J2"]),
            tool_deg=float(f["TOOL"]),
            speed_pct=int(f["SPEED"]) if "SPEED" in f else None,
            grip_closed=(f["GRIP"] == "1") if "GRIP" in f else None,
        )
    except (KeyError, ValueError) as exc:
        raise FirmwareError("BAD_REPLY", f"niepoprawny STATUS: {payload!r}") from exc


def parse_error(line: str) -> FirmwareError:
    parts = line.split(" ", 2)
    code = parts[1] if len(parts) > 1 else "UNKNOWN"
    message = parts[2] if len(parts) > 2 else ""
    return FirmwareError(code, message)


def format_move(x_mm: float, y_mm: float, z_mm: Optional[float] = None,
                tool_deg: Optional[float] = None, elbow_up: bool = True) -> str:
    cmd = f"MOVE X{x_mm:.3f} Y{y_mm:.3f}"
    if z_mm is not None:
        cmd += f" Z{z_mm:.3f}"
    if tool_deg is not None:
        cmd += f" T{tool_deg:.3f}"
    return cmd + f" E{1 if elbow_up else 0}"


class LineClient:
    """Wysyla komendy i zbiera odpowiedzi OK/ERR, pomijajac DONE i READY.

    Jeden lock na caly transport: komenda i jej odpowiedz nie przeplataja sie
    z zapytaniami STATUS z timera.
    """

    def __init__(self, transport: Transport, timeout: float = 2.0) -> None:
        self._transport = transport
        self._timeout = timeout
        self._lock = Lock()
        self.done_count = 0  # ile linii DONE przyszlo (koniec ruchu)

    def command(self, cmd: str, timeout: Optional[float] = None) -> str:
        """Zwraca tresc odpowiedzi OK bez prefiksu; rzuca FirmwareError przy ERR."""
        with self._lock:
            self._transport.write_line(cmd)
            deadline = time.monotonic() + (timeout or self._timeout)
            while time.monotonic() < deadline:
                line = self._transport.read_line(timeout=0.05)
                if not line or line.startswith("READY"):
                    continue
                if line == "DONE":
                    self.done_count += 1
                    continue
                if line.startswith("OK"):
                    return line[2:].strip()
                if line.startswith("ERR"):
                    raise parse_error(line)
            raise FirmwareError("TIMEOUT", f"brak odpowiedzi na {cmd!r}")

    def status(self) -> Status:
        return parse_status(self.command("STATUS"))
