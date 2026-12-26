"""Klient Pythona dla firmware SCARA (Arduino Mega, protokol OK/ERR/DONE).

Protokol (115200 baud, linie '\n'):
  - kazda komenda dostaje jedna linie odpowiedzi: "OK[ dane]" albo "ERR KOD opis",
  - po zakonczeniu ruchu kontroler wysyla asynchronicznie linie "DONE",
  - po resecie kontroler wysyla "READY SCARA-FW x.y".

Przyklad:
    from scara_client import ScaraClient

    with ScaraClient("/dev/ttyACM0") as robot:
        robot.home()
        robot.move(x=200.0, y=50.0, z=20.0, wait=True)
        print(robot.status())

Wymaga: pyserial (pip install pyserial).
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Dict, Optional

import serial


# Caly zakres Z przy SPEED 10% trwa ok. 355 s, pelny homing ok. 300 s.
MOTION_TIMEOUT = 600.0


class ScaraError(RuntimeError):
    """Blad zgloszony przez firmware (linia 'ERR KOD opis')."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


@dataclass
class ScaraStatus:
    state: str      # IDLE | MOVING | HOMING
    homed: bool
    x: float        # mm
    y: float        # mm
    z: float        # mm
    j1: float       # deg
    j2: float       # deg
    tool: float     # deg


class ScaraClient:
    def __init__(self, port: str, baud: int = 115200, timeout: float = 2.0) -> None:
        self._serial = serial.Serial(port, baud, timeout=timeout)
        self._limit_error: Optional[ScaraError] = None  # asynchroniczne LIMIT_HIT
        self._done_seen = False  # DONE odebrane w trakcie innej komendy
        # Arduino resetuje sie przy otwarciu portu - czekamy na "READY".
        self._wait_for_ready(timeout=5.0)

    # ------------------------------------------------------------- context
    def __enter__(self) -> "ScaraClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def close(self) -> None:
        self._serial.close()

    # ------------------------------------------------------------ low-level
    def _wait_for_ready(self, timeout: float) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            line = self._read_line()
            if line and line.startswith("READY"):
                return
        # Kontroler mogl byc juz uruchomiony (brak resetu) - sprawdz PING.
        self._serial.reset_input_buffer()
        self.ping()

    def _read_line(self) -> str:
        return self._serial.readline().decode("ascii", errors="replace").strip()

    @staticmethod
    def _parse_error(line: str) -> ScaraError:
        parts = line.split(" ", 2)
        return ScaraError(parts[1] if len(parts) > 1 else "UNKNOWN",
                          parts[2] if len(parts) > 2 else "")

    def _start_motion(self, cmd: str) -> str:
        """Komenda ruchu: DONE i LIMIT_HIT sprzed niej juz sie nie licza."""
        self._done_seen = False
        self._limit_error = None
        return self._command(cmd)

    def _command(self, cmd: str, move_timeout: Optional[float] = None) -> str:
        """Wysyla komende i zwraca tresc odpowiedzi OK (bez prefiksu).

        Asynchroniczne "DONE" i "ERR LIMIT_HIT" to nie sa odpowiedzi na komende:
        sa zapamietywane dla wait_done(). Rzuca ScaraError przy odpowiedzi ERR.
        """
        self._serial.write((cmd + "\n").encode("ascii"))
        deadline = time.monotonic() + (move_timeout or self._serial.timeout or 2.0)
        while time.monotonic() < deadline:
            line = self._read_line()
            if line == "DONE":
                self._done_seen = True
                continue
            if not line or line.startswith("READY"):
                continue
            if line.startswith("ERR LIMIT_HIT"):
                self._limit_error = self._parse_error(line)
                continue
            if line.startswith("OK"):
                return line[2:].strip()
            if line.startswith("ERR"):
                raise self._parse_error(line)
        raise TimeoutError(f"brak odpowiedzi na komende: {cmd!r}")

    def wait_done(self, timeout: float = MOTION_TIMEOUT) -> None:
        """Czeka na asynchroniczna linie DONE (koniec ruchu)."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._limit_error is not None:
                error, self._limit_error = self._limit_error, None
                raise error
            if self._done_seen:
                self._done_seen = False
                return
            line = self._read_line()
            if line == "DONE":
                return
            if line.startswith("ERR"):
                raise self._parse_error(line)
        raise TimeoutError("ruch nie zakonczyl sie w zadanym czasie")

    # ------------------------------------------------------------- komendy
    def ping(self) -> None:
        reply = self._command("PING")
        if reply != "PONG":
            raise ScaraError("BAD_REPLY", f"nieoczekiwana odpowiedz: {reply!r}")

    def version(self) -> str:
        return self._command("VERSION")

    def status(self) -> ScaraStatus:
        fields: Dict[str, str] = {}
        for token in self._command("STATUS").split():
            key, _, value = token.partition("=")
            fields[key] = value
        return ScaraStatus(
            state=fields["STATE"],
            homed=fields["HOMED"] == "1",
            x=float(fields["X"]),
            y=float(fields["Y"]),
            z=float(fields["Z"]),
            j1=float(fields["J1"]),
            j2=float(fields["J2"]),
            tool=float(fields["TOOL"]),
        )

    def home(self, axis: Optional[str] = None, timeout: float = MOTION_TIMEOUT) -> None:
        """Homing wszystkich osi (Z -> J2 -> J2 na 0 -> J1) albo jednej ('J1'|'J2'|'Z')."""
        cmd = "HOME" if axis is None else f"HOME {axis.upper()}"
        self._command(cmd, move_timeout=timeout)

    def move(
        self,
        x: float,
        y: float,
        z: Optional[float] = None,
        tool: Optional[float] = None,
        elbow_up: bool = True,
        wait: bool = True,
        timeout: float = MOTION_TIMEOUT,
        phi: Optional[float] = None,
    ) -> Dict[str, float]:
        """Ruch IK do punktu (mm, stopnie). Zwraca rozwiazane katy J1/J2.

        phi: orientacja narzedzia wzgledem podstawy (J1 + J2 + TOOL) zamiast tool.
        """
        cmd = f"MOVE X{x:.3f} Y{y:.3f}"
        if z is not None:
            cmd += f" Z{z:.3f}"
        if tool is not None:
            cmd += f" T{tool:.3f}"
        if phi is not None:
            cmd += f" P{phi:.3f}"
        cmd += f" E{1 if elbow_up else 0}"
        reply = self._start_motion(cmd)
        joints = {
            key.lower(): float(value)
            for key, _, value in (tok.partition("=") for tok in reply.split())
        }
        if wait:
            self.wait_done(timeout=timeout)
        return joints

    def jog(self, axis: str, value: float, wait: bool = True,
            timeout: float = MOTION_TIMEOUT) -> None:
        """Ruch pojedynczej osi: J1/J2/TOOL w stopniach, Z w mm."""
        self._start_motion(f"JOG {axis.upper()} {value:.3f}")
        if wait:
            self.wait_done(timeout=timeout)

    def jog_relative(self, axis: str, delta: float, wait: bool = True,
                     timeout: float = MOTION_TIMEOUT) -> None:
        """Jog wzgledny - dziala takze przed homingiem (homing reczny)."""
        self._start_motion(f"JOGR {axis.upper()} {delta:.3f}")
        if wait:
            self.wait_done(timeout=timeout)

    def set_home(self, axis: Optional[str] = None,
                 value: Optional[float] = None) -> None:
        """Homing reczny: biezaca pozycja = pozycja krancowa z config.h.

        Bez argumentow ustawia wszystkie osie (J1 i Z musza stac na
        krancowkach, a J2 byc wyprostowane = 0). Z argumentem - jedna os, opcjonalnie
        z podana wartoscia zamiast domyslnej krancowej.
        """
        cmd = "SETHOME"
        if axis:
            cmd += f" {axis.upper()}"
            if value is not None:
                cmd += f" {value:.3f}"
        self._command(cmd)

    def solve_ik(self, x: float, y: float, elbow_up: bool = True) -> Dict[str, float]:
        """Oblicza IK w firmware bez wykonywania ruchu."""
        reply = self._command(f"IK X{x:.3f} Y{y:.3f} E{1 if elbow_up else 0}")
        return {
            key.lower(): float(value)
            for key, _, value in (tok.partition("=") for tok in reply.split())
        }

    def set_speed(self, percent: int) -> None:
        """Globalny procent predkosci wszystkich osi (10-100)."""
        self._command(f"SPEED {int(percent)}")

    def set_grip(self, closed: bool) -> None:
        """Chwytak: True = zamkniety, False = calkiem otwarty."""
        self._command(f"GRIP {1 if closed else 0}")

    def set_jaw(self, spread_mm: float) -> None:
        """Rozstaw szczek chwytaka w mm (0-40)."""
        self._command(f"JAW {spread_mm:.2f}")

    def stop(self) -> None:
        self._command("STOP")

    def emergency_stop(self) -> None:
        self._command("ESTOP")

    def enable(self) -> None:
        self._command("ENABLE")

    def disable(self) -> None:
        self._command("DISABLE")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Prosty test klienta SCARA")
    parser.add_argument("port", help="port szeregowy, np. /dev/ttyACM0 lub COM3")
    args = parser.parse_args()

    with ScaraClient(args.port) as robot:
        print("Firmware:", robot.version())
        print("Status:", robot.status())
