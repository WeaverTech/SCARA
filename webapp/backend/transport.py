"""Warstwa transportu: prawdziwy port szeregowy oraz symulator robota.

Obie klasy maja identyczny interfejs liniowy (write_line/read_line), a symulator
odpowiada dokladnie tym samym protokolem co firmware (OK/ERR/DONE/READY),
wiec cala reszta backendu nie widzi roznicy.
"""

from __future__ import annotations

import math
import time
from collections import deque
from threading import Lock
from typing import Deque, List, Optional, Tuple

from . import kinematics_mm as kin

SIM_PORT_NAME = "sim"
SIM_GRIPPER_PORT_NAME = "sim-chwytak"  # jak firmware z GRIPPER_MOUNTED 1

# Stale ruchu z src/main/config.h (nie sa geometria, wiec nie ma ich w YAML).
J1_MAX_SPEED = 4000.0                          # kroki/s
J2_MAX_SPEED = 32.0 * kin.STEPS_PER_DEG_J2
Z_MAX_SPEED = 3000.0
TOOL_MAX_SPEED = 1200.0
HOMING_BACKOFF_J1_DEG = 4.5
HOMING_BACKOFF_Z_MM = 2.0
J2_AFTER_HOMING_DEG = 0.0
J2_SETHOME_ALL_DEG = 0.0
SIM_HOMING_TIME_S = 0.3


class SerialTransport:
    """Transport przez pyserial (prawdziwy robot, polaczenie przewodowe USB)."""

    def __init__(self, port: str, baud: int = 115200) -> None:
        import serial  # import lokalny - symulator nie wymaga pyserial

        # write_timeout: na Windows zajety COM potrafi zawiesic write() bez limitu.
        # exclusive: unikaj cichego wspoldzielenia portu z Serial Monitor / IDE.
        kwargs = dict(port=port, baudrate=baud, timeout=0.1, write_timeout=2.0)
        try:
            self._serial = serial.Serial(**kwargs, exclusive=True)
        except TypeError:
            self._serial = serial.Serial(**kwargs)
        # Otwarcie portu resetuje Arduino (DTR) - wyczyść smieci z bootloadera.
        time.sleep(0.05)
        try:
            self._serial.reset_input_buffer()
            self._serial.reset_output_buffer()
        except Exception:
            pass

    def write_line(self, line: str) -> None:
        self._serial.write((line + "\n").encode("ascii"))
        self._serial.flush()

    def read_line(self, timeout: float = 0.1) -> Optional[str]:
        # Nie przypisuj self._serial.timeout przy kazdym odczycie: na Windows
        # kazde przypisanie wywoluje rekonfiguracje portu (SetCommState),
        # a czesc sterownikow USB-serial porzuca wtedy dane czekajace w
        # buforze RX - odpowiedzi z Arduino ginely losowo (NO_RESPONSE/504).
        if self._serial.timeout != timeout:
            self._serial.timeout = timeout
        raw = self._serial.readline()
        if not raw:
            return None
        return raw.decode("ascii", errors="replace").strip() or None

    def close(self) -> None:
        self._serial.close()


class _SimAxis:
    """Jedna os symulatora: ruch liniowy w czasie od start do celu."""

    def __init__(self, rate_per_s: float) -> None:
        self.base_rate = rate_per_s   # deg/s albo mm/s przy 100%
        self.start = 0.0
        self.target = 0.0
        self.t0 = 0.0
        self.duration = 0.0

    def position(self, now: float) -> float:
        if self.duration <= 0.0 or now >= self.t0 + self.duration:
            return self.target
        frac = (now - self.t0) / self.duration
        return self.start + (self.target - self.start) * frac

    def moving(self, now: float) -> bool:
        return now < self.t0 + self.duration

    def time_to(self, value: float, now: float, speed_pct: int) -> float:
        return abs(value - self.position(now)) / (self.base_rate * speed_pct / 100.0)

    def move_to(self, value: float, now: float, duration: float) -> None:
        self.start = self.position(now)
        self.target = value
        self.t0 = now
        self.duration = duration

    def jump_to(self, value: float) -> None:
        self.start = self.target = value
        self.duration = 0.0


class SimulatedTransport:
    """Symulator firmware SCARA-FW 2.6 na poziomie protokolu liniowego.

    gripper: chwytak zalozony (GRIPPER_MOUNTED w config.h).
    """

    def __init__(self, gripper: bool = False) -> None:
        self.gripper = gripper
        self._out: Deque[str] = deque(["READY SCARA-FW 2.6 (SIM)"])
        self._lock = Lock()
        # Bazowe tempo osi przy 100% (zgodne z config.h: kroki/s / przelicznik).
        self.j1 = _SimAxis(J1_MAX_SPEED / kin.STEPS_PER_DEG_J1)
        self.j2 = _SimAxis(J2_MAX_SPEED / kin.STEPS_PER_DEG_J2)
        self.z = _SimAxis(Z_MAX_SPEED / kin.STEPS_PER_MM_Z)
        self.tool = _SimAxis(TOOL_MAX_SPEED / kin.STEPS_PER_DEG_TOOL)
        self.j1_referenced = False  # jak j1Referenced w main.ino
        self.j2_referenced = False
        self.homed_j1 = False
        self.homed_j2 = False
        self.homed_z = False
        self.jaw_spread = kin.JAW_MAX_SPREAD_MM
        self.cable_offset = 0.0  # jak toolCableOffset w main.ino [st.]
        self.speed_pct = 100
        self._done_pending = False
        self.enabled = True
        # Homing w toku: (os, czas konca) i odpowiedzi odlozone do jego konca.
        self._homing: Optional[Tuple[str, float]] = None
        self._deferred: List[str] = []
        self.homing_time = SIM_HOMING_TIME_S

    @property
    def homed(self) -> bool:
        return self.homed_j1 and self.homed_j2 and self.homed_z

    @homed.setter
    def homed(self, value: bool) -> None:
        self.homed_j1 = self.homed_j2 = self.homed_z = value

    # ------------------------------------------------------------ interfejs
    def write_line(self, line: str) -> None:
        with self._lock:
            self._process(line.strip().upper())

    def read_line(self, timeout: float = 0.1) -> Optional[str]:
        deadline = time.monotonic() + timeout
        while True:
            with self._lock:
                if self._homing and time.monotonic() >= self._homing[1]:
                    self._finish_homing()
                if self._out:
                    return self._out.popleft()
                if self._done_pending and not self._any_moving():
                    self._done_pending = False
                    return "DONE"
            if time.monotonic() >= deadline:
                return None
            time.sleep(0.01)

    def close(self) -> None:
        pass

    # ------------------------------------------------------------- protokol
    def _any_moving(self) -> bool:
        now = time.monotonic()
        return any(a.moving(now) for a in (self.j1, self.j2, self.z, self.tool))

    def _reply(self, line: str) -> None:
        self._out.append(line)

    def _err(self, code: str, msg: str) -> None:
        self._reply(f"ERR {code} {msg}")

    def _path_collides(self, now: float, j1: float, j2: float) -> bool:
        """Odrzuca ruch wchodzacy w strefe kolizji J1-J2 (blad jak w firmware)."""
        start = (self.j1.position(now), self.j2.position(now))
        if not kin.path_hits_collision_zone(start, (j1, j2), self.gripper):
            return False
        self._err("EXCLUSION_ZONE", "kolizja J1-J2 z rama na trasie - najpierw "
                                    "wyprostuj J2 albo zmniejsz |J1|")
        return True

    def _hits_base(self, now: float, j1: Optional[float] = None,
                   j2: Optional[float] = None, z: Optional[float] = None) -> bool:
        """rejectBaseHit() z firmware; None = os stoi."""
        start = (self.j1.position(now), self.j2.position(now), self.z.position(now))
        end = tuple(s if v is None else v for s, v in zip(start, (j1, j2, z)))
        if not self.gripper or not kin.path_hits_base(start, end):
            return False
        self._err("EXCLUSION_ZONE",
                  "chwytak uderzylby w podstawe - najpierw podnies Z powyzej -88")
        return True

    def _twists_cable(self, target: float) -> bool:
        if abs(target + self.cable_offset) <= kin.TOOL_CABLE_MAX_DEG + 0.01:
            return False
        self._err("JOINT_LIMIT", "TOOL: przewod skrecony o ponad 180 st. od zera")
        return True

    def _set_tool_position(self, value: float) -> None:
        self.cable_offset += self.tool.position(time.monotonic()) - value
        self.tool.jump_to(value)

    def _collides(self, now: float, axis: str, target: float) -> bool:
        if axis == "J1":
            return self._path_collides(now, target, self.j2.position(now))
        return self._path_collides(now, self.j1.position(now), target)

    @staticmethod
    def _number(text: str) -> float:
        """Jak parseNumber() w firmware: NAN/INF to blad, nie liczba."""
        value = float(text)
        if not math.isfinite(value):
            raise ValueError(text)
        return value

    def _parse_param(self, args: str, key: str) -> Optional[float]:
        """None = brak parametru; niepoprawna liczba rzuca ValueError."""
        for token in args.split():
            if token.startswith(key):
                return self._number(token[len(key):])
        return None

    def _process(self, cmd: str) -> None:
        now = time.monotonic()
        if self._homing:
            self._process_during_homing(cmd)
            return
        busy = self._any_moving()
        head = cmd.split(" ", 1)[0]
        if busy and head not in ("STOP", "ESTOP", "STATUS", "PING", "SPEED", "GRIP", "JAW"):
            self._err("BUSY", "ruch w toku - uzyj STOP lub poczekaj na DONE")
            return

        if cmd == "PING":
            self._reply("OK PONG")
        elif cmd == "VERSION":
            self._reply(f"OK SCARA-FW 2.6 (SIM) GRIPPER={int(self.gripper)}")
        elif cmd == "STATUS":
            self._status(now)
        elif cmd == "SETHOME" or cmd.startswith("SETHOME "):
            self._sethome(cmd[7:].strip())
        elif cmd == "HOME" or cmd.startswith("HOME "):
            self._home(cmd[4:].strip())
        elif cmd.startswith("MOVE "):
            try:
                self._move(cmd[5:], now)
            except ValueError:
                self._err("BAD_CMD", "niepoprawna liczba")
        elif cmd.startswith("JOGR "):
            self._jog_relative(cmd[5:], now)
        elif cmd.startswith("JOG "):
            self._jog(cmd[4:], now)
        elif cmd.startswith("IK "):
            try:
                self._ik(cmd[3:])
            except ValueError:
                self._err("BAD_CMD", "niepoprawna liczba")
        elif cmd.startswith("SPEED "):
            self._speed(cmd[6:])
        elif cmd.startswith("GRIP "):
            self._grip(cmd[5:])
        elif cmd.startswith("JAW "):
            self._jaw(cmd[4:])
        elif cmd == "STOP":
            self._stop(now)
            self._reply("OK")
        elif cmd == "ESTOP":
            self._estop(now)
            self._reply("OK")
        elif cmd == "ENABLE":
            self.enabled = True
            self._reply("OK")
        elif cmd == "DISABLE":
            self.homed = False
            self.enabled = False
            self._reply("OK")
        else:
            self._err("BAD_CMD", "nieznana komenda")

    def _status(self, now: float) -> None:
        j1 = self.j1.position(now)
        j2 = self.j2.position(now)
        x, y = kin.forward(j1, j2)
        state = "MOVING" if self._any_moving() else "IDLE"
        self._reply(
            f"OK STATE={state} HOMED={1 if self.homed else 0} "
            f"X={x:.3f} Y={y:.3f} Z={self.z.position(now):.3f} "
            f"J1={j1:.3f} J2={j2:.3f} TOOL={self.tool.position(now):.3f} "
            f"SPEED={self.speed_pct} GRIP={int(self.jaw_spread < kin.JAW_MAX_SPREAD_MM)} "
            f"JAW={self.jaw_spread:.1f}"
            + (f" TWIST={self.tool.position(now) + self.cable_offset:.1f}"
               if abs(self.cable_offset) > 0.01 else "")
        )

    def _home(self, axis: str) -> None:
        # Homing w firmware jest blokujacy; w symulatorze krotkie opoznienie.
        if axis not in ("", "J1", "J2", "Z"):
            self._err("BAD_CMD", "uzycie: HOME [J1|J2|Z]")
            return
        # Te same warunki co commandHome() w main.ino.
        if axis in ("", "J2") and self.j1_referenced:
            j1 = self.j1.position(time.monotonic())
            if (abs(j1) > kin.HOMING_MAX_ABS_J1_DEG + kin.COLLISION_EPS_DEG
                    and not (self.homed_j1 and self.homed_j2)):
                self._err("HOMING_FAIL", "J1 zbyt skrecone, J2 uderzyloby w rame - "
                                         "ENABLE i odjedz JOGR J1 do |J1| <= 45")
                return
        if axis == "J1" and not self.homed_j2:
            self._err("NOT_HOMED", "najpierw HOME J2 (lokiec musi byc na 0)")
            return
        if self.gripper:
            if axis in ("J1", "J2") and not self.homed_z:
                self._err("NOT_HOMED", "najpierw HOME Z (chwytak musi byc nad podstawa)")
                return
            if (axis in ("", "Z") and not self._arm_clear_for_tool_homing()
                    and not (axis == "" and self.homed)):
                self._err("HOMING_FAIL", "chwytak: ENABLE i ustaw JOGR J1 i J2 w +-45 st., "
                                         "zanim Z zjedzie")
                return
        self.enabled = True
        self._homing = (axis, time.monotonic() + self.homing_time)

    def _arm_clear_for_tool_homing(self) -> bool:
        now, eps = time.monotonic(), kin.COLLISION_EPS_DEG
        j1, j2 = abs(self.j1.position(now)), abs(self.j2.position(now))
        return ((not self.j1_referenced or j1 <= kin.TOOL_HOMING_MAX_ABS_J1_DEG + eps)
                and (not self.j2_referenced or j2 <= kin.TOOL_HOMING_MAX_ABS_J2_DEG + eps))

    def _finish_homing(self) -> None:
        # Kolejnosc jak w firmware: Z -> [chwytak: Z na 0] -> J2 -> J2 na 0 -> J1.
        assert self._homing is not None
        axis = self._homing[0]
        if axis in ("", "Z"):
            self.z.jump_to(kin.Z_HOME_POS_MM + HOMING_BACKOFF_Z_MM)
            self.homed_z = True
        if self.gripper:
            self.z.jump_to(max(self.z.position(time.monotonic()), kin.TOOL_HOMING_Z_MM))
        if axis in ("", "J2"):
            if (self.j1_referenced and abs(self.j1.position(time.monotonic()))
                    > kin.HOMING_MAX_ABS_J1_DEG + kin.COLLISION_EPS_DEG):
                self.j1.jump_to(0.0)
            self.j2.jump_to(J2_AFTER_HOMING_DEG)
            self.homed_j2 = self.j2_referenced = True
        if axis in ("", "J1"):
            self.j2.jump_to(J2_AFTER_HOMING_DEG)
            self.j1.jump_to(kin.J1_HOME_POS_DEG + HOMING_BACKOFF_J1_DEG)
            self.homed_j1 = self.j1_referenced = True
        self._end_homing("OK")

    def _end_homing(self, reply: str) -> None:
        self._homing = None
        self._reply(reply)
        for line in self._deferred:
            self._reply(line)
        self._deferred.clear()

    def _process_during_homing(self, cmd: str) -> None:
        """Jak pollHomingSerial() w firmware: dzialaja tylko STOP i ESTOP."""
        assert self._homing is not None
        if cmd not in ("STOP", "ESTOP"):
            self._deferred.append("ERR BUSY homing w toku - dziala tylko STOP i ESTOP")
            return
        # Przerwana jest pierwsza os sekwencji (w pelnym HOME: Z).
        axis = self._homing[0]
        if axis in ("", "Z"):
            self.homed_z = False
        elif axis == "J2":
            self.homed_j2 = False
            if not self.j2_referenced:
                self.j2.jump_to(0.0)  # licznik od polozenia startowego
                self.j2_referenced = True
        else:
            self.homed_j1 = False
            if not self.j1_referenced:
                self.j1.jump_to(kin.J1_HOME_POS_DEG)
                self.j1_referenced = True
        if cmd == "ESTOP":
            self._estop(time.monotonic())
        self._deferred.append("OK")
        self._end_homing("ERR HOMING_FAIL przerwane przez STOP/ESTOP")

    def _reject_when_disabled(self) -> bool:
        if self.enabled:
            return False
        self._err("AXIS_DISABLED", "sterowniki odlaczone - ENABLE albo HOME")
        return True

    def _sethome(self, args: str) -> None:
        if self._reject_when_disabled():
            return
        parts = args.split()
        axis = parts[0] if parts else ""
        value: Optional[float] = None
        if len(parts) > 1:
            try:
                value = self._number(parts[1])
            except ValueError:
                self._err("BAD_CMD", "niepoprawna wartosc")
                return
        if axis == "":
            self.j1.jump_to(kin.J1_HOME_POS_DEG)
            self.j2.jump_to(J2_SETHOME_ALL_DEG)
            self.z.jump_to(kin.Z_HOME_POS_MM)
            self._set_tool_position(0.0)
            self.homed = self.j1_referenced = self.j2_referenced = True
        elif axis == "J1":
            self.j1.jump_to(kin.J1_HOME_POS_DEG if value is None else value)
            self.homed_j1 = self.j1_referenced = True
        elif axis == "J2":
            self.j2.jump_to(kin.J2_HOME_POS_DEG if value is None else value)
            self.homed_j2 = self.j2_referenced = True
        elif axis == "Z":
            self.z.jump_to(kin.Z_HOME_POS_MM if value is None else value)
            self.homed_z = True
        elif axis == "TOOL":
            self._set_tool_position(0.0 if value is None else value)
        else:
            self._err("BAD_CMD", "uzycie: SETHOME [J1|J2|Z|TOOL] [wartosc]")
            return
        self._reply("OK")

    def _jog_relative(self, args: str, now: float) -> None:
        if self._reject_when_disabled():
            return
        parts = args.split()
        if len(parts) != 2:
            self._err("BAD_CMD", "uzycie: JOGR J1|J2|Z|TOOL <delta>")
            return
        axis_name, raw = parts
        try:
            delta = self._number(raw)
        except ValueError:
            self._err("BAD_CMD", "niepoprawna wartosc")
            return
        table = {
            "J1": (kin.J1_MIN_DEG, kin.J1_MAX_DEG, self.j1, self.homed_j1),
            "J2": (kin.J2_MIN_DEG, kin.J2_MAX_DEG, self.j2, self.homed_j2),
            "Z": (kin.Z_MIN_MM, kin.Z_MAX_MM, self.z, self.homed_z),
            "TOOL": (kin.TOOL_MIN_DEG, kin.TOOL_MAX_DEG, self.tool, True),
        }
        if axis_name not in table:
            self._err("BAD_CMD", "nieznana os (J1|J2|Z|TOOL)")
            return
        lo, hi, sim_axis, axis_homed = table[axis_name]
        target = sim_axis.position(now) + delta
        # Zjazd z krancowki w strone zakresu jest dozwolony (jak w firmware).
        if axis_homed and ((target < lo and delta < 0) or (target > hi and delta > 0)):
            self._err("JOINT_LIMIT", "cel poza zakresem osi")
            return
        if (self.homed_j1 and self.homed_j2 and axis_name in ("J1", "J2")
                and self._collides(now, axis_name, target)):
            return
        if self.homed and axis_name != "TOOL" and self._hits_base(
                now, **{axis_name.lower(): target}):
            return
        if axis_name == "TOOL" and self._twists_cable(target):
            return
        self._start_move(now, (sim_axis, target))
        self._reply("OK")

    def _start_move(self, now: float, *moves: Tuple[_SimAxis, Optional[float]]) -> None:
        """Jak startCoordinatedMove(): wszystkie osie koncza razem z najwolniejsza."""
        active = [(axis, value) for axis, value in moves if value is not None]
        duration = max(axis.time_to(value, now, self.speed_pct) for axis, value in active)
        for axis, value in active:
            axis.move_to(value, now, duration)
        self._done_pending = True

    def _move(self, args: str, now: float) -> None:
        if not self.homed:
            self._err("NOT_HOMED", "wykonaj HOME przed ruchem")
            return
        x = self._parse_param(args, "X")
        y = self._parse_param(args, "Y")
        z = self._parse_param(args, "Z")
        tool = self._parse_param(args, "T")
        phi = self._parse_param(args, "P")
        elbow = self._parse_param(args, "E")
        if x is None or y is None or (tool is not None and phi is not None):
            self._err("BAD_CMD", "uzycie: MOVE X<mm> Y<mm> [Z<mm>] [T<deg>|P<deg>] [E0|E1]")
            return
        if kin.in_column_exclusion(x, y):
            self._err("EXCLUSION_ZONE", "punkt w strefie kolizji z kolumna Z")
            return
        ik = kin.inverse(x, y, elbow is None or elbow >= 0.5)
        if ik is None:
            self._err("OUT_OF_REACH", "punkt poza zasiegiem ramienia")
            return
        j1, j2 = ik
        if not kin.joints_within_limits(j1, j2):
            self._err("JOINT_LIMIT", "rozwiazanie IK poza limitami stawow")
            return
        if z is not None and not (kin.Z_MIN_MM <= z <= kin.Z_MAX_MM):
            self._err("JOINT_LIMIT", "Z poza zakresem")
            return
        if tool is not None and not (kin.TOOL_MIN_DEG <= tool <= kin.TOOL_MAX_DEG):
            self._err("JOINT_LIMIT", "TOOL poza zakresem")
            return
        if self._path_collides(now, j1, j2) or self._hits_base(now, j1, j2, z):
            return
        if tool is not None and self._twists_cable(tool):
            return
        if phi is not None:
            start = (self.j1.position(now), self.j2.position(now), self.tool.position(now))
            tool = kin.tool_for_phi(phi, start, (j1, j2), self.cable_offset)
            if tool is None:
                self._err("JOINT_LIMIT", "orientacja wymaga TOOL poza +-180 st. - "
                                         "najpierw obroc JOG TOOL")
                return
        self._start_move(now, (self.j1, j1), (self.j2, j2), (self.z, z), (self.tool, tool))
        self._reply(f"OK J1={j1:.3f} J2={j2:.3f}"
                    + (f" TOOL={tool:.3f}" if phi is not None else ""))

    def _jog(self, args: str, now: float) -> None:
        if not self.homed:
            self._err("NOT_HOMED", "wykonaj HOME przed ruchem")
            return
        parts = args.split()
        if len(parts) != 2:
            self._err("BAD_CMD", "uzycie: JOG J1|J2|Z|TOOL <wartosc>")
            return
        axis, raw = parts
        try:
            value = self._number(raw)
        except ValueError:
            self._err("BAD_CMD", "niepoprawna wartosc")
            return
        limits = {
            "J1": (kin.J1_MIN_DEG, kin.J1_MAX_DEG, self.j1),
            "J2": (kin.J2_MIN_DEG, kin.J2_MAX_DEG, self.j2),
            "Z": (kin.Z_MIN_MM, kin.Z_MAX_MM, self.z),
            "TOOL": (kin.TOOL_MIN_DEG, kin.TOOL_MAX_DEG, self.tool),
        }
        if axis not in limits:
            self._err("BAD_CMD", "nieznana os (J1|J2|Z|TOOL)")
            return
        lo, hi, sim_axis = limits[axis]
        if not (lo <= value <= hi):
            self._err("JOINT_LIMIT", f"{axis} poza zakresem")
            return
        if axis in ("J1", "J2") and self._collides(now, axis, value):
            return
        if axis != "TOOL" and self._hits_base(now, **{axis.lower(): value}):
            return
        if axis == "TOOL" and self._twists_cable(value):
            return
        self._start_move(now, (sim_axis, value))
        self._reply("OK")

    def _ik(self, args: str) -> None:
        x = self._parse_param(args, "X")
        y = self._parse_param(args, "Y")
        elbow = self._parse_param(args, "E")
        if x is None or y is None:
            self._err("BAD_CMD", "uzycie: IK X<mm> Y<mm> [E0|E1]")
            return
        ik = kin.inverse(x, y, elbow is None or elbow >= 0.5)
        if ik is None:
            self._err("OUT_OF_REACH", "punkt poza zasiegiem ramienia")
            return
        j1, j2 = ik
        reachable = int(kin.joints_within_limits(j1, j2)
                        and not kin.in_column_exclusion(x, y)
                        and not kin.in_collision_zone(j1, j2, self.gripper))
        self._reply(f"OK J1={j1:.4f} J2={j2:.4f} REACHABLE={reachable}")

    def _speed(self, args: str) -> None:
        try:
            pct = int(args)
        except ValueError:
            pct = -1
        if not 10 <= pct <= 100:
            self._err("BAD_CMD", "uzycie: SPEED <10-100>")
            return
        self.speed_pct = pct
        self._reply("OK")

    def _grip(self, args: str) -> None:
        if args == "0":
            self.jaw_spread = kin.JAW_MAX_SPREAD_MM
        elif args == "1":
            self.jaw_spread = 0.0
        else:
            self._err("BAD_CMD", "uzycie: GRIP 0|1")
            return
        self._reply("OK")

    def _jaw(self, args: str) -> None:
        try:
            spread = self._number(args)
        except ValueError:
            self._err("BAD_CMD", "uzycie: JAW <rozstaw mm>")
            return
        if not 0 <= spread <= kin.JAW_MAX_SPREAD_MM:
            self._err("JOINT_LIMIT", "rozstaw szczek poza zakresem")
            return
        self.jaw_spread = spread
        self._reply("OK")

    def _stop(self, now: float) -> None:
        for axis in (self.j1, self.j2, self.z, self.tool):
            axis.jump_to(axis.position(now))
        # Po STOP firmware konczy hamowanie i wysyla DONE - _done_pending zostaje.

    def _estop(self, now: float) -> None:
        self._stop(now)
        self._done_pending = False  # po ESTOP firmware nie wysyla DONE
        self.homed = False
        self.enabled = False


def list_serial_ports() -> List[dict]:
    """Lista dostepnych portow szeregowych + wirtualny port symulatora."""
    ports = [{"device": SIM_PORT_NAME, "description": "Symulator robota (bez sprzetu)"},
             {"device": SIM_GRIPPER_PORT_NAME, "description": "Symulator z chwytakiem"}]
    try:
        from serial.tools import list_ports

        for p in list_ports.comports():
            ports.append({"device": p.device, "description": p.description})
    except ImportError:
        pass
    return ports


def open_transport(port: str):
    if not port or not str(port).strip():
        raise ValueError("nie wybrano portu szeregowego")
    if port in (SIM_PORT_NAME, SIM_GRIPPER_PORT_NAME):
        return SimulatedTransport(gripper=port == SIM_GRIPPER_PORT_NAME)
    return SerialTransport(port)
