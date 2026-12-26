"""Protokol firmware SCARA-FW 2.6 bez zaleznosci od ROS.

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
from collections import deque
from dataclasses import dataclass
from threading import Lock
from typing import Callable, Deque, Dict, Optional, Protocol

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
    jaw_mm: Optional[float] = None  # rozstaw szczek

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
            jaw_mm=float(f["JAW"]) if "JAW" in f else None,
        )
    except (KeyError, ValueError) as exc:
        raise FirmwareError("BAD_REPLY", f"niepoprawny STATUS: {payload!r}") from exc


def parse_error(line: str) -> FirmwareError:
    parts = line.split(" ", 2)
    code = parts[1] if len(parts) > 1 else "UNKNOWN"
    message = parts[2] if len(parts) > 2 else ""
    return FirmwareError(code, message)


def format_move(x_mm: float, y_mm: float, z_mm: Optional[float] = None,
                tool_deg: Optional[float] = None, elbow_up: bool = True,
                phi_deg: Optional[float] = None) -> str:
    """phi_deg: orientacja narzedzia J1 + J2 + TOOL zamiast kata TOOL."""
    cmd = f"MOVE X{x_mm:.3f} Y{y_mm:.3f}"
    if z_mm is not None:
        cmd += f" Z{z_mm:.3f}"
    if tool_deg is not None:
        cmd += f" T{tool_deg:.3f}"
    if phi_deg is not None:
        cmd += f" P{phi_deg:.3f}"
    return cmd + f" E{1 if elbow_up else 0}"


class _Ticket:
    """Wyslana komenda; odpowiedzi przychodza w kolejnosci wyslania."""

    def __init__(self) -> None:
        self.line: Optional[str] = None
        self.abandoned = False


class LineClient:
    """Wysyla komendy i zbiera odpowiedzi OK/ERR, pomijajac DONE i READY.

    Zwykle komendy ida po kolei (_lock). STOP i ESTOP uzywaja urgent(), ktore
    pisze na port od razu, takze gdy inny watek czeka na odpowiedz na HOME.
    Linie czyta ten watek, ktory akurat czeka, i rozdziela je wedlug kolejnosci.
    """

    def __init__(self, transport: Transport, timeout: float = 2.0,
                 on_async_error: Optional[Callable[[FirmwareError], None]] = None) -> None:
        self._transport = transport
        self._timeout = timeout
        self._lock = Lock()
        self._write_lock = Lock()
        self._read_lock = Lock()
        self._tickets: Deque[_Ticket] = deque()
        self._on_async_error = on_async_error  # LIMIT_HIT
        self.done_count = 0  # ile linii DONE przyszlo (koniec ruchu)

    def command(self, cmd: str, timeout: Optional[float] = None) -> str:
        """Zwraca tresc odpowiedzi OK bez prefiksu; rzuca FirmwareError przy ERR."""
        with self._lock:
            return self._wait(self._send(cmd, urgent=False), cmd, timeout or self._timeout)

    def urgent(self, cmd: str, timeout: float = 5.0) -> str:
        """STOP / ESTOP: bez czekania na trwajaca komende."""
        return self._wait(self._send(cmd, urgent=True), cmd, timeout)

    def _send(self, cmd: str, urgent: bool) -> _Ticket:
        ticket = _Ticket()
        with self._write_lock:
            while not urgent and self._tickets and self._tickets[0].abandoned:
                self._tickets.popleft()
            self._tickets.append(ticket)
            try:
                self._transport.write_line(cmd)
            except Exception:
                self._tickets.remove(ticket)
                raise
        return ticket

    def _wait(self, ticket: _Ticket, cmd: str, timeout: float) -> str:
        deadline = time.monotonic() + timeout
        while ticket.line is None and time.monotonic() < deadline:
            if self._read_lock.acquire(timeout=0.05):
                try:
                    if ticket.line is None:
                        self._dispatch(self._transport.read_line(timeout=0.05))
                finally:
                    self._read_lock.release()
        line = ticket.line
        if line is None:
            ticket.abandoned = True
            raise FirmwareError("TIMEOUT", f"brak odpowiedzi na {cmd!r}")
        if line.startswith("OK"):
            return line[2:].strip()
        raise parse_error(line)

    def _dispatch(self, line: Optional[str]) -> None:
        if not line:
            return
        if line == "DONE":
            self.done_count += 1
        elif line.startswith("ERR LIMIT_HIT"):
            # Asynchroniczne: potraktowane jako odpowiedz przesunelaby o jedna
            # wszystkie nastepne odpowiedzi.
            if self._on_async_error is not None:
                self._on_async_error(parse_error(line))
        elif line.startswith(("OK", "ERR")):
            with self._write_lock:
                ticket = self._tickets.popleft() if self._tickets else None
            if ticket is not None:
                ticket.line = line

    def status(self) -> Status:
        return parse_status(self.command("STATUS"))
