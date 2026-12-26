"""Menedzer robota: polaczenie, kolejkowanie komend, polling stanu,
wykonywanie programow (run/pause/stop) i emisja zdarzen do GUI.

Watki:
  - reader: czyta linie z transportu, rozdziela odpowiedzi / DONE / logi,
    odpowiedzi trafiaja do komend w kolejnosci wyslania (kolejka _pending),
  - poller: cyklicznie pyta STATUS (~10 Hz) i emituje stan do GUI,
  - sekwencja: program albo ruch liniowy, najwyzej jedna naraz.

STOP i ESTOP omijaja _cmd_lock: najpierw ustawiaja _abort, potem od razu pisza na
port, a dopiero na koncu czekaja na watek sekwencji. Zapis i sprawdzenie _abort sa
pod jednym _write_lock, wiec sekwencja nie wysle juz ruchu po STOP.

Zdarzenia (callback on_event, wolany z watkow roboczych):
  {"type": "status", "data": {...}}
  {"type": "log", "direction": "tx"|"rx", "line": "..."}
  {"type": "connection", "connected": bool, "port": str|None}
  {"type": "program", "state": "running"|"paused"|"finished"|"stopped"|"error",
   "program": str, "step": int|None, "cycle": int, "detail": str|None}
"""

from __future__ import annotations

import math
import re
import time
from collections import deque
from threading import Event, Lock, Thread, get_ident
from typing import Callable, Deque, Dict, Optional, Tuple

from . import kinematics_mm as kin
from .interpolation import Orientation, PathError, linear_path
from .models import Point, Program
from .program_check import ProgramError, check_program, target_phi, travel_z
from .storage import Storage
from .transport import open_transport

STATUS_POLL_INTERVAL = 0.1
STATUS_REPEAT_INTERVAL = 1.0
MISSED_STATUS_LIMIT = 2
DEFAULT_CMD_TIMEOUT = 5.0
# Najgorszy przypadek (Z 271 mm przy 2 mm/s + J2 + J1) to ok. 4 min.
# Najwolniejszy przypadek: caly zakres Z przy SPEED 10% trwa ok. 355 s, a pelny
# homing ok. 300 s. Zerwane polaczenie wykrywa reader, nie te limity.
HOME_TIMEOUT = 600.0
STOP_TIMEOUT = 5.0
MOTION_TIMEOUT = 600.0
# Arduino Mega: DTR reset + bootloader zajmuje ~1-2 s zanim pojawi sie READY.
STRAIGHT_J2_DEG = 0.05  # ponizej tego lokiec nie ma strony (1 krok J2 = 0.03 st.)
READY_TIMEOUT = 5.0
PING_TIMEOUT = 3.0
PING_ATTEMPTS = 3
PING_RETRY_DELAY = 1.5
# Wersja firmware wymagana przez ten backend (src/main/config.h: FW_VERSION).
EXPECTED_FW = "SCARA-FW 2.6"
HELD_PHI_TOLERANCE_DEG = 0.1  # zaokraglenie J1 + J2 + J3 do krokow


class RobotError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


class SequenceAborted(Exception):
    """Program / ruch liniowy przerwany przez STOP albo ESTOP."""


class _Pending:
    """Komenda czekajaca na swoja linie OK/ERR."""

    def __init__(self, quiet: bool = False) -> None:
        self.quiet = quiet  # odpytywanie STATUS - nie trafia do konsoli GUI
        self.event = Event()
        self.line = ""
        self.abandoned = False  # minal timeout, nikt juz nie czeka

    def resolve(self, line: str) -> None:
        self.line = line
        self.event.set()


# Komendy konsoli dozwolone w trakcie programu / ruchu liniowego.
SAFE_RAW_COMMANDS = ("STATUS", "PING", "VERSION", "SPEED", "GRIP", "JAW", "IK")


def _port_open_error(port: str, exc: BaseException) -> RobotError:
    """Mapuje wyjatki pyserial/OS na czytelny RobotError dla GUI."""
    text = str(exc) or exc.__class__.__name__
    lower = text.lower()
    busy_hints = (
        "permission", "access is denied", "busy", "in use", "resource temporarily",
        "odmowa dostepu", "being used", "permissionerror",
    )
    missing_hints = ("no such file", "not found", "filenotfound", "cannot find")
    if any(h in lower for h in busy_hints) or isinstance(exc, PermissionError):
        return RobotError(
            "PORT_BUSY",
            f"port {port} zajęty lub niedostępny — zamknij Serial Monitor / "
            f"Arduino IDE (i inne programy używające tego COM) i spróbuj ponownie "
            f"({text})",
        )
    if isinstance(exc, FileNotFoundError) or any(h in lower for h in missing_hints):
        return RobotError(
            "PORT_ERROR",
            f"port {port} nie istnieje — odśwież listę portów (⟳) i wybierz "
            f"ten sam COM co w Arduino IDE ({text})",
        )
    return RobotError("PORT_ERROR", f"nie można otworzyć portu {port}: {text}")


class RobotManager:
    def __init__(self, storage: Storage,
                 on_event: Optional[Callable[[dict], None]] = None) -> None:
        self._storage = storage
        self._on_event = on_event or (lambda event: None)

        self._transport = None
        self._port: Optional[str] = None
        self._cmd_lock = Lock()          # jedna komenda na raz
        self._write_lock = Lock()        # zapis na port + kolejka _pending
        self._pending: Deque[_Pending] = deque()
        self._done_event = Event()
        self._ready_event = Event()
        self._moving = False
        self._alive = Event()

        self._reader_thread: Optional[Thread] = None
        self._poller_thread: Optional[Thread] = None

        self._status: Dict = {}
        self._status_lock = Lock()
        self._fw_version: Optional[str] = None

        # Program albo ruch liniowy ("program" / "linear"), najwyzej jeden naraz.
        self._seq_lock = Lock()
        self._sequence: Optional[str] = None
        self._sequence_ident: Optional[int] = None
        self._sequence_thread: Optional[Thread] = None
        self._abort = Event()
        self._run_pause = Event()
        # Zadane (nie zaokraglone) katy J1, J2, J3 w trakcie programu.
        self._run_pose: Tuple[float, float, float] = (0.0, 0.0, 0.0)
        self._held_phi: Optional[float] = None
        self._run_points: Dict[str, Point] = {}  # punkty sprawdzone przy starcie
        self._motion_error: Optional[str] = None  # LIMIT_HIT / ESTOP / rozlaczenie

    # ------------------------------------------------------------ zdarzenia
    def set_event_handler(self, handler: Callable[[dict], None]) -> None:
        self._on_event = handler

    def _emit(self, event: dict) -> None:
        try:
            self._on_event(event)
        except Exception:
            pass

    # ---------------------------------------------------------- polaczenie
    @property
    def connected(self) -> bool:
        return self._transport is not None and self._alive.is_set()

    @property
    def port(self) -> Optional[str]:
        return self._port

    def connect(self, port: str) -> None:
        if self.connected:
            raise RobotError("ALREADY_CONNECTED", f"polaczono z {self._port}")
        if self._transport is not None:
            self.disconnect()  # sprzatanie po zerwanym polaczeniu
        if not port or not str(port).strip():
            raise RobotError("PORT_ERROR", "nie wybrano portu — odśwież listę (⟳)")

        try:
            transport = open_transport(port)
        except RobotError:
            raise
        except Exception as exc:
            raise _port_open_error(port, exc) from exc

        self._transport = transport
        self._port = port
        self._alive.set()
        with self._write_lock:
            self._pending.clear()
        self._motion_error = None
        self._done_event.clear()
        self._ready_event.clear()
        self._moving = False
        with self._status_lock:
            self._status = {}

        # Tylko reader podczas handshake — poller STATUS nie może startować
        # zanim Arduino skończy boot (inaczej gubi się READY / PING).
        self._reader_thread = Thread(target=self._reader_loop, daemon=True)
        self._reader_thread.start()

        self._ready_event.wait(timeout=READY_TIMEOUT)
        # PING z ponawianiem: po resecie DTR bootloader Megi potrafi jeszcze
        # przez kilka sekund polykac dane z portu - pierwszy PING wyslany za
        # wczesnie ginie bez odpowiedzi (a Arduino IDE "dziala od razu", bo po
        # otwarciu monitora niczego nie wysyla i po prostu czeka).
        ping_ok = False
        for attempt in range(PING_ATTEMPTS):
            if attempt > 0:
                # Daj bootloaderowi czas na oddanie sterowania firmware'owi;
                # w miedzyczasie reader moze jeszcze zlapac READY.
                self._ready_event.wait(timeout=PING_RETRY_DELAY)
            try:
                self.command("PING", timeout=PING_TIMEOUT)
                ping_ok = True
                break
            except (RobotError, TimeoutError):
                continue
        if not ping_ok:
            self.disconnect()
            raise RobotError(
                "NO_RESPONSE",
                "port otwarty, ale brak odpowiedzi z Arduino. Sprawdź: "
                f"firmware {EXPECTED_FW} wgrany z tego repo, baud 115200, "
                "Serial Monitor zamknięty, wybrany ten sam port COM co w IDE",
            )

        # Weryfikacja firmware: stary/obcy szkic potrafi znac PING, ale nie
        # STATUS/JOGR/SETHOME/GRIP - wtedy GUI dostawaloby lawine BAD_CMD.
        try:
            fw = self.command("VERSION", timeout=PING_TIMEOUT)
        except (RobotError, TimeoutError):
            self.disconnect()
            raise RobotError(
                "FW_MISMATCH",
                "Arduino odpowiada, ale nie zna komendy VERSION — na płytce "
                "jest inny lub stary szkic. Wgraj firmware z tego repo "
                f"(src/main/main.ino, {EXPECTED_FW}) przez Arduino IDE",
            )
        if "SCARA-FW" not in fw:
            self.disconnect()
            raise RobotError(
                "FW_MISMATCH",
                f"nieznany firmware na płytce ('{fw}'). Wgraj firmware z tego "
                f"repo (src/main/main.ino, {EXPECTED_FW}) przez Arduino IDE",
            )
        self._fw_version = fw
        if not fw.startswith(EXPECTED_FW):
            self._emit({
                "type": "alarm",
                "detail": (
                    f"Firmware {fw}, oczekiwano {EXPECTED_FW} — część funkcji "
                    "(SETHOME/JOGR/GRIP/SPEED) może nie działać. Wgraj "
                    "aktualny src/main/main.ino"
                ),
            })

        self._poller_thread = Thread(target=self._poller_loop, daemon=True)
        self._poller_thread.start()
        self._emit({"type": "connection", "connected": True, "port": port})

    def disconnect(self) -> None:
        if self.connected and self.sequence_running:
            # Inaczej robot dokonczylby ostatni wyslany ruch bez nadzoru.
            try:
                self.stop_program()
            except (RobotError, TimeoutError, OSError):
                pass
        self._alive.clear()
        self._fail_pending()
        self._ready_event.clear()
        transport = self._transport
        self._transport = None
        self._port = None
        self._fw_version = None
        if self._reader_thread is not None:
            self._reader_thread.join(timeout=1.0)
            self._reader_thread = None
        if self._poller_thread is not None:
            self._poller_thread.join(timeout=1.0)
            self._poller_thread = None
        if transport is not None:
            try:
                transport.close()
            except Exception:
                pass
        with self._status_lock:
            self._status = {}
        self._emit({"type": "connection", "connected": False, "port": None})

    # --------------------------------------------------------------- watki
    def _reader_loop(self) -> None:
        while self._alive.is_set():
            transport = self._transport
            if transport is None:
                return
            try:
                line = transport.read_line(timeout=0.1)
            except Exception:
                if self._alive.is_set():
                    self._alive.clear()
                    self._abort.set()
                    self._fail_pending()
                    self._emit({"type": "connection", "connected": False,
                                "port": None, "detail": "utracono polaczenie"})
                return
            if not line:
                continue
            pending = None
            if line.startswith(("OK", "ERR")) and not line.startswith("ERR LIMIT_HIT"):
                with self._write_lock:
                    pending = self._pending.popleft() if self._pending else None
            if pending is None or not pending.quiet:
                self._emit({"type": "log", "direction": "rx", "line": line})
            if line == "DONE":
                self._moving = False
                self._done_event.set()
            elif line.startswith("READY"):
                with self._status_lock:
                    self._status = {"fw": line}
                self._ready_event.set()
                if self._poller_thread is not None:
                    # Reset w trakcie pracy (spadek napiecia, zaklocenie): robot stoi,
                    # stracil pozycje i nie wysle DONE.
                    self._fail_pending("RESET Arduino uruchomilo sie ponownie - wymagany HOME")
                    self._emit({"type": "alarm", "detail": "Arduino uruchomilo sie ponownie "
                                "w trakcie pracy - wymagany HOME"})
            elif line.startswith("ERR LIMIT_HIT"):
                # Asynchroniczne - to nie jest odpowiedz na zadna komende.
                self._end_motion(line[4:])
                self._emit({"type": "alarm", "detail": line})
            elif pending is not None:
                pending.resolve(line)

    def _end_motion(self, error: str) -> None:
        """Ruch przerwany bez DONE: budzi wait_done()."""
        self._motion_error = error
        self._moving = False
        self._done_event.set()

    def _fail_pending(self, reason: str = "NOT_CONNECTED polaczenie zakonczone") -> None:
        """Odpowiedzi juz nie przyjda: nikt nie moze czekac na nie do timeoutu."""
        with self._write_lock:
            waiting = list(self._pending)
            self._pending.clear()
        for pending in waiting:
            pending.resolve(f"ERR {reason}")
        self._end_motion(reason)

    def _poller_loop(self) -> None:
        missed, sent, sent_at = 0, None, 0.0
        while self._alive.is_set():
            time.sleep(STATUS_POLL_INTERVAL)
            if not self._alive.is_set() or self._transport is None:
                return
            # Nie wchodz w droge trwajacej komendzie (np. HOME).
            if not self._cmd_lock.acquire(blocking=False):
                continue
            try:
                reply = self._send_and_wait("STATUS", timeout=2.0, quiet=True)
            except TimeoutError:
                missed += 1
                if missed == MISSED_STATUS_LIMIT:
                    # Port dziala, ale firmware milczy: ostatnia pozycja jest stara.
                    with self._status_lock:
                        self._status = {}
                    sent = None
                    self._emit({"type": "status", "data": self.status()})
                    self._emit({"type": "alarm", "detail": "Robot nie odpowiada na STATUS "
                                "- uzyj wylacznika 24 V, jesli sie rusza"})
                continue
            except (RobotError, OSError):
                continue
            finally:
                self._cmd_lock.release()
            status = self._parse_status(reply)
            with self._status_lock:
                self._status = status
            missed = 0
            # W bezruchu wystarczy przypomnienie co sekunde.
            data, now = self.status(), time.monotonic()
            if data != sent or now - sent_at >= STATUS_REPEAT_INTERVAL:
                sent, sent_at = data, now
                self._emit({"type": "status", "data": data})

    # -------------------------------------------------------------- komendy
    def _write(self, cmd: str, urgent: bool = False, quiet: bool = False) -> _Pending:
        pending = _Pending(quiet)
        with self._write_lock:
            transport = self._transport
            if transport is None or not self._alive.is_set():
                raise RobotError("NOT_CONNECTED", "brak polaczenia z robotem")
            if not urgent:
                if self._in_sequence() and self._abort.is_set():
                    raise SequenceAborted()
                # Komendy po timeoucie: odpowiedz juz raczej nie przyjdzie,
                # a zostawiona przesunelaby wszystkie nastepne.
                while self._pending and self._pending[0].abandoned:
                    self._pending.popleft()
            self._pending.append(pending)
            try:
                transport.write_line(cmd)
            except Exception:
                self._pending.remove(pending)
                raise
        if not quiet:
            self._emit({"type": "log", "direction": "tx", "line": cmd})
        return pending

    @staticmethod
    def _wait_reply(pending: _Pending, cmd: str, timeout: float) -> str:
        if not pending.event.wait(timeout):
            pending.abandoned = True
            raise TimeoutError(f"brak odpowiedzi na komende: {cmd!r}")
        line = pending.line
        if line.startswith("OK"):
            return line[2:].strip()
        parts = line.split(" ", 2)
        raise RobotError(parts[1] if len(parts) > 1 else "UNKNOWN",
                         parts[2] if len(parts) > 2 else "")

    def _send_and_wait(self, cmd: str, timeout: float, quiet: bool = False) -> str:
        """Wysyla komende, zwraca tresc odpowiedzi OK. Wolac pod _cmd_lock."""
        return self._wait_reply(self._write(cmd, quiet=quiet), cmd, timeout)

    def command(self, cmd: str, timeout: float = DEFAULT_CMD_TIMEOUT) -> str:
        with self._cmd_lock:
            return self._send_and_wait(cmd, timeout)

    def urgent_command(self, cmd: str, timeout: float = STOP_TIMEOUT) -> str:
        """Komenda poza kolejka (STOP/ESTOP) - nie czeka na trwajaca, np. HOME."""
        return self._wait_reply(self._write(cmd, urgent=True), cmd, timeout)

    def raw_command(self, cmd: str) -> str:
        """Komenda z konsoli GUI."""
        words = cmd.upper().split()
        head = words[0] if words else ""
        if head == "STOP":
            self.stop()
            return ""
        if head == "ESTOP":
            self.estop()
            return ""
        if head not in SAFE_RAW_COMMANDS:
            self._require_free()
        return self.command(cmd, timeout=HOME_TIMEOUT if head == "HOME"
                            else DEFAULT_CMD_TIMEOUT)

    def motion_command(self, cmd: str, timeout: float = DEFAULT_CMD_TIMEOUT) -> str:
        """Komenda rozpoczynajaca ruch: po OK ustawia flage moving."""
        with self._cmd_lock:
            self._done_event.clear()
            self._motion_error = None
            self._moving = True
            try:
                return self._send_and_wait(cmd, timeout)
            except BaseException:
                self._moving = False
                raise

    def wait_done(self, timeout: float = MOTION_TIMEOUT) -> None:
        if self._moving and not self._done_event.wait(timeout):
            raise TimeoutError("ruch nie zakonczyl sie w zadanym czasie")
        if self._in_sequence() and self._abort.is_set():
            raise SequenceAborted()
        if self._motion_error:
            code, _, message = self._motion_error.partition(" ")
            raise RobotError(code, message)

    # ----------------------------------------------------------- sekwencje
    @property
    def sequence_running(self) -> bool:
        return self._sequence is not None

    def _in_sequence(self) -> bool:
        return self._sequence_ident == get_ident()

    def _require_free(self) -> None:
        """Reczny ruch nie moze wejsc miedzy kroki programu / ruchu liniowego."""
        if self.sequence_running and not self._in_sequence():
            raise RobotError("PROGRAM_RUNNING",
                             "trwa program albo ruch liniowy - najpierw STOP")

    def _claim_sequence(self, kind: str) -> None:
        with self._seq_lock:
            if self._sequence is not None:
                raise RobotError("PROGRAM_RUNNING", "program albo ruch liniowy juz dziala")
            self._abort.clear()
            self._run_pause.clear()
            self._sequence = kind

    def _start_sequence(self, kind: str, body: Callable[[], None]) -> None:
        self._claim_sequence(kind)

        def run() -> None:
            self._sequence_ident = get_ident()
            try:
                body()
            finally:
                self._sequence_ident = None
                self._sequence = None

        self._sequence_thread = Thread(target=run, daemon=True)
        self._sequence_thread.start()

    def _join_sequence(self, timeout: float = 5.0) -> None:
        thread = self._sequence_thread
        if self.sequence_running and thread is not None and not self._in_sequence():
            thread.join(timeout=timeout)

    def _pause_point(self) -> None:
        """Miejsce, w ktorym sekwencja czeka na wznowienie albo sie przerywa."""
        while self._run_pause.is_set() and not self._abort.is_set():
            time.sleep(0.05)
        if self._abort.is_set():
            raise SequenceAborted()

    # --------------------------------------------------------------- status
    @staticmethod
    def _parse_status(reply: str) -> Dict:
        fields: Dict[str, str] = {}
        for token in reply.split():
            key, _, value = token.partition("=")
            fields[key] = value
        try:
            return {
                "state": fields["STATE"],
                "homed": fields["HOMED"] == "1",
                "x": float(fields["X"]),
                "y": float(fields["Y"]),
                "z": float(fields["Z"]),
                "j1": float(fields["J1"]),
                "j2": float(fields["J2"]),
                "tool": float(fields["TOOL"]),
                # Skret przewodu J3; firmware podaje go, gdy jest inny niz TOOL.
                "twist": float(fields.get("TWIST", fields["TOOL"])),
                "speed": int(fields.get("SPEED", "100")),
                "grip": fields.get("GRIP", "0") == "1",
                "jaw": float(fields["JAW"]) if "JAW" in fields else None,
            }
        except (KeyError, ValueError):
            return {"raw": reply}

    @property
    def tool_mounted(self) -> bool:
        """Czy firmware ma GRIPPER_MOUNTED 1 (limity i bazowanie dla chwytaka)."""
        return "GRIPPER=1" in (self._fw_version or "").split()

    def status(self) -> Dict:
        with self._status_lock:
            status = dict(self._status)
        if self._fw_version:
            status["fw"] = self._fw_version
            status["tool_mounted"] = self.tool_mounted
        return status

    # ------------------------------------------------------------ operacje
    def home(self, axis: Optional[str] = None) -> None:
        self._require_free()
        cmd = "HOME" if not axis else f"HOME {axis}"
        self.command(cmd, timeout=HOME_TIMEOUT)

    def jog(self, axis: str, value: float, wait: bool = False) -> None:
        self._require_free()
        self.motion_command(f"JOG {axis} {value:.3f}")
        if wait:
            self.wait_done()

    def jog_relative(self, axis: str, delta: float, wait: bool = False) -> None:
        """Jog wzgledny - dziala takze przed homingiem (homing reczny)."""
        self._require_free()
        self.motion_command(f"JOGR {axis} {delta:.3f}")
        if wait:
            self.wait_done()

    def set_home(self, axis: Optional[str] = None,
                 value: Optional[float] = None) -> None:
        """Homing reczny: biezaca pozycja = pozycja krancowa (lub podana)."""
        self._require_free()
        cmd = "SETHOME"
        if axis:
            cmd += f" {axis}"
            if value is not None:
                cmd += f" {value:.3f}"
        self.command(cmd)

    def enable(self) -> None:
        """Zalacza sterowniki po ESTOP / LIMIT_HIT (pozycja dalej niepewna)."""
        self._require_free()
        self.command("ENABLE")

    def set_speed(self, percent: int) -> None:
        self.command(f"SPEED {percent}")

    def set_grip(self, closed: bool) -> None:
        self.command(f"GRIP {1 if closed else 0}")

    def set_jaw(self, spread_mm: float) -> None:
        """Rozstaw szczek chwytaka w mm."""
        self.command(f"JAW {spread_mm:.2f}")

    def move_joint(self, x: float, y: float, z: Optional[float] = None,
                   tool: Optional[float] = None, elbow_up: bool = True,
                   wait: bool = False, phi: Optional[float] = None) -> Dict[str, float]:
        """phi: orientacja narzedzia zamiast kata TOOL (firmware liczy J3)."""
        cmd = f"MOVE X{x:.3f} Y{y:.3f}"
        if z is not None:
            cmd += f" Z{z:.3f}"
        if phi is not None:
            self._require_orientation()
            cmd += f" P{phi:.3f}"
        elif tool is not None:
            cmd += f" T{tool:.3f}"
        cmd += f" E{1 if elbow_up else 0}"
        self._require_free()
        reply = self.motion_command(cmd)
        joints = {k.lower(): float(v) for k, _, v in
                  (t.partition("=") for t in reply.split())}
        if wait:
            self.wait_done()
        return joints

    def _require_orientation(self) -> None:
        # Starszy firmware ignoruje nieznany parametr P i obrocilby narzedzie.
        version = re.search(r"SCARA-FW (\d+)\.(\d+)", self._fw_version or "")
        if version is None or tuple(map(int, version.groups())) < (2, 6):
            raise RobotError("FW_MISMATCH", "utrzymanie orientacji wymaga firmware 2.6")

    def current_phi(self, status: Optional[Dict] = None) -> float:
        """Orientacja phi = J1 + J2 + J3 do utrzymania w ruchu recznym.

        Katy ze STATUS sa zaokraglone do krokow. Dopoki orientacja zgadza sie z
        poprzednio trzymana, liczy sie tamta - inaczej seria jogow by ja przesuwala.
        """
        status = status or self._parse_status(self.command("STATUS"))
        if "x" not in status:
            raise RobotError("NO_STATUS", "brak aktualnej pozycji robota")
        phi = status["j1"] + status["j2"] + status["tool"]
        if (self._held_phi is None
                or abs(math.remainder(phi - self._held_phi, 360.0)) > HELD_PHI_TOLERANCE_DEG):
            self._held_phi = phi
        return self._held_phi

    def jog_cartesian(self, dx: float, dy: float, straight_elbow_up: bool = True,
                      keep_orientation: bool = False) -> Dict[str, float]:
        """Przesuniecie TCP o (dx, dy) bez zmiany strony lokcia.

        Zmiana strony przy malym kroku to duzy, niespodziewany ruch obu ramion.
        straight_elbow_up liczy sie tylko przy wyprostowanym lokciu (J2 = 0).
        """
        now = self._parse_status(self.command("STATUS"))
        if "x" not in now:
            raise RobotError("NO_STATUS", "brak aktualnej pozycji robota")
        elbow_up = straight_elbow_up if abs(now["j2"]) < STRAIGHT_J2_DEG else now["j2"] > 0
        return self.move_joint(now["x"] + dx, now["y"] + dy, elbow_up=elbow_up,
                               phi=self.current_phi(now) if keep_orientation else None)

    def move_linear(self, x: float, y: float, z: Optional[float] = None,
                    tool: Optional[float] = None, elbow_up: bool = True,
                    phi: Optional[float] = None) -> None:
        """Ruch liniowy TCP, blokujacy. Przerwany przez STOP konczy sie bez bledu."""
        if self._in_sequence():
            self._run_linear(x, y, z, tool, elbow_up, phi)
            return
        self._claim_sequence("linear")
        self._sequence_ident = get_ident()
        self._sequence_thread = None
        try:
            self._run_linear(x, y, z, tool, elbow_up, phi)
        except SequenceAborted:
            pass
        finally:
            self._sequence_ident = None
            self._sequence = None

    def start_linear(self, x: float, y: float, z: Optional[float] = None,
                     tool: Optional[float] = None, elbow_up: bool = True,
                     phi: Optional[float] = None) -> None:
        """Ruch liniowy w tle; wynik przychodzi zdarzeniem "linear"."""
        def body() -> None:
            try:
                self._run_linear(x, y, z, tool, elbow_up, phi)
                self._emit({"type": "linear", "state": "finished"})
            except SequenceAborted:
                self._emit({"type": "linear", "state": "stopped"})
            except Exception as exc:
                self._emit({"type": "linear", "state": "error", "detail": str(exc)})

        self._start_sequence("linear", body)

    def _run_linear(self, x: float, y: float, z: Optional[float],
                    tool: Optional[float], elbow_up: bool,
                    phi: Optional[float] = None) -> None:
        """Walidacja calej trasy, potem segmenty MOVE.

        phi: orientacja prowadzona wzdluz calej prostej; bez niej TOOL obraca sie
        dopiero w ostatnim segmencie.
        """
        current = self._parse_status(self.command("STATUS"))
        if "x" not in current:
            raise RobotError("NO_STATUS", "brak aktualnej pozycji robota")
        try:
            segments = linear_path(current["x"], current["y"], x, y,
                                   z0=current["z"], z1=z, elbow_up=elbow_up,
                                   start_joints=(current["j1"], current["j2"]),
                                   tool=self.tool_mounted,
                                   orientation=None if phi is None else Orientation(
                                       current["tool"], phi,
                                       current["twist"] - current["tool"]))
        except PathError as exc:
            raise RobotError(exc.code, str(exc))
        for i, seg in enumerate(segments):
            self._pause_point()
            self.move_joint(seg.x, seg.y, z=seg.z,
                            tool=tool if i == len(segments) - 1 else None,
                            elbow_up=elbow_up, wait=True, phi=seg.phi)

    def stop(self) -> None:
        """STOP: hamowanie z rampa i przerwanie programu / ruchu liniowego."""
        self._abort.set()
        self.urgent_command("STOP")
        self._join_sequence()

    def estop(self) -> None:
        """ESTOP: natychmiast, bez czekania na trwajaca komende ani program."""
        self._abort.set()
        pending = self._write("ESTOP", urgent=True)
        self._end_motion("ESTOP zatrzymanie awaryjne")  # po ESTOP nie ma DONE
        self._wait_reply(pending, "ESTOP", STOP_TIMEOUT)
        self._join_sequence()

    # ------------------------------------------------------------- programy
    @property
    def program_running(self) -> bool:
        return self._sequence == "program"

    def run_program(self, program: Program) -> None:
        if not self.connected:
            raise RobotError("NOT_CONNECTED", "brak polaczenia z robotem")
        self._require_free()
        # Swiezy STATUS (cache moglby byc sprzed homingu).
        status = self._parse_status(self.command("STATUS"))
        with self._status_lock:
            self._status = status
        if not status.get("homed"):
            raise RobotError("NOT_HOMED", "wykonaj HOME przed startem programu")
        if status.get("state") != "IDLE":
            raise RobotError("BUSY", "ruch w toku - poczekaj na jego koniec")
        self._run_points = self.check_program(
            program, (status["j1"], status["j2"]), status["z"],
            cable_offset=status["twist"] - status["tool"], start_tool=status["tool"])
        self._run_pose = (status["j1"], status["j2"], status["tool"])
        self._start_sequence("program", lambda: self._run_steps(program))

    def check_program(self, program: Program,
                      start: Optional[Tuple[float, float]] = None, start_z: float = 0.0,
                      cable_offset: float = 0.0,
                      start_tool: float = 0.0) -> Dict[str, Point]:
        try:
            return check_program(program, self._storage.get_point, start, start_z,
                                 self.tool_mounted, cable_offset, start_tool)
        except ProgramError as exc:
            raise RobotError(exc.code, exc.message)

    def pause_program(self) -> None:
        if self.program_running:
            self._run_pause.set()

    def resume_program(self) -> None:
        self._run_pause.clear()

    def stop_program(self) -> None:
        """Zatrzymuje program razem z trwajacym ruchem."""
        if self.sequence_running:
            self.stop()

    def _run_steps(self, program: Program) -> None:
        step_index, cycle = None, 0

        def emit(state: str, detail: Optional[str] = None) -> None:
            self._emit({"type": "program", "state": state, "program": program.name,
                        "step": step_index, "cycle": cycle, "detail": detail})

        try:
            for cycle in range(1, program.repeat + 1):
                for step_index, step in enumerate(program.steps):
                    if self._run_pause.is_set():
                        emit("paused")
                    self._pause_point()
                    emit("running")
                    self._execute_step(step)
            step_index = None
            emit("finished")
        except SequenceAborted:
            emit("stopped")
        except Exception as exc:  # takze utrata portu - GUI musi sie dowiedziec
            emit("error", str(exc))

    def _execute_step(self, step) -> None:
        if step.type in ("move_joint", "move_linear", "move_over"):
            p = self._run_points[step.point]
            phi = target_phi(step, p, self._run_pose)
            if step.type == "move_linear":
                self.move_linear(p.x, p.y, z=p.z, tool=p.tool, elbow_up=p.elbow_up, phi=phi)
            elif step.type == "move_joint":
                self.move_joint(p.x, p.y, z=p.z, tool=p.tool, elbow_up=p.elbow_up,
                                wait=True, phi=phi)
            else:
                travel = travel_z(self._parse_status(self.command("STATUS"))["z"],
                                  step.value, p.z)
                self.jog("Z", travel, wait=True)
                self.move_joint(p.x, p.y, tool=p.tool, elbow_up=p.elbow_up,
                                wait=True, phi=phi)
                self.jog("Z", p.z, wait=True)
            joints = kin.inverse(p.x, p.y, p.elbow_up)
            j3 = p.tool if phi is None else phi - joints[0] - joints[1]
            self._run_pose = (*joints, j3)
        elif step.type == "move_z":
            if step.value is None:
                raise RobotError("BAD_PROGRAM", "krok move_z bez wartosci")
            self.jog("Z", step.value, wait=True)
        elif step.type == "tool":
            if step.value is None:
                raise RobotError("BAD_PROGRAM", "krok tool bez wartosci")
            self.jog("TOOL", step.value, wait=True)
            self._run_pose = (*self._run_pose[:2], step.value)
        elif step.type == "grip":
            self.set_grip(bool(step.value))
            self._abort.wait(0.4)  # czas na ruch serwa chwytaka
        elif step.type == "jaw":
            if step.value is None:
                raise RobotError("BAD_PROGRAM", "krok jaw bez wartosci")
            self.set_jaw(step.value)
            self._abort.wait(0.4)
        elif step.type == "wait":
            self._abort.wait(max(0.0, float(step.value or 0.0)))
        else:
            raise RobotError("BAD_PROGRAM", f"nieznany typ kroku: {step.type}")
        if self._abort.is_set():
            raise SequenceAborted()
