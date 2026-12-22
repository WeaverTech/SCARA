"""Trwaly zapis punktow i programow w plikach JSON (webapp/data/)."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from threading import Lock
from typing import Any, Dict, List, Optional

from .models import Point, Program

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"


class Storage:
    def __init__(self, data_dir: Path = DEFAULT_DATA_DIR) -> None:
        self._dir = Path(data_dir)
        self._dir.mkdir(parents=True, exist_ok=True)
        self._points_file = self._dir / "points.json"
        self._programs_file = self._dir / "programs.json"
        self._lock = Lock()
        self._points: Dict[str, Point] = {}
        self._programs: Dict[str, Program] = {}
        self.warnings: List[str] = []  # pokazywane w GUI
        self._load()

    # ------------------------------------------------------------------ IO
    def _load(self) -> None:
        self._points = self._read(self._points_file, Point)
        self._programs = self._read(self._programs_file, Program)

    def _read(self, path: Path, model: Any) -> Dict[str, Any]:
        """Uszkodzony plik odklada na bok (nie kasuje) i zaczyna od pustej listy."""
        if not path.exists():
            return {}
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return {p["name"]: model(**p) for p in data}
        except (ValueError, TypeError, KeyError):  # takze ValidationError i Unicode
            aside = path.with_name(f"{path.name}.uszkodzony-{time.strftime('%Y%m%d-%H%M%S')}")
            path.replace(aside)
            self.warnings.append(f"plik {path.name} byl uszkodzony - kopia: {aside.name}")
            return {}

    @staticmethod
    def _write(path: Path, payload: list) -> None:
        """Przez plik tymczasowy: zanik pradu zostawia stary albo nowy plik w calosci."""
        tmp = path.with_name(path.name + ".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(json.dumps(payload, indent=2, ensure_ascii=False))
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)

    def _save_points(self) -> None:
        self._write(self._points_file, [p.model_dump() for p in self._points.values()])

    def _save_programs(self) -> None:
        self._write(self._programs_file, [p.model_dump() for p in self._programs.values()])

    # -------------------------------------------------------------- punkty
    def list_points(self) -> List[Point]:
        with self._lock:
            return list(self._points.values())

    def get_point(self, name: str) -> Optional[Point]:
        with self._lock:
            return self._points.get(name)

    def save_point(self, point: Point) -> None:
        with self._lock:
            self._points[point.name] = point
            self._save_points()

    def delete_point(self, name: str) -> bool:
        with self._lock:
            if name not in self._points:
                return False
            del self._points[name]
            self._save_points()
            return True

    # ------------------------------------------------------------ programy
    def list_programs(self) -> List[Program]:
        with self._lock:
            return list(self._programs.values())

    def get_program(self, name: str) -> Optional[Program]:
        with self._lock:
            return self._programs.get(name)

    def save_program(self, program: Program) -> None:
        with self._lock:
            self._programs[program.name] = program
            self._save_programs()

    def delete_program(self, name: str) -> bool:
        with self._lock:
            if name not in self._programs:
                return False
            del self._programs[name]
            self._save_programs()
            return True
