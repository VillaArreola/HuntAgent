"""Registro persistente de errores y capturas relacionadas."""

from __future__ import annotations

import csv
import logging
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


LOGGER = logging.getLogger("hunt_agent")
ERROR_REGISTRY_FIELDS = ("fecha_hora", "tipo", "mensaje", "captura")


@dataclass(frozen=True)
class ErrorRecord:
    timestamp: str
    category: str
    message: str
    capture_path: str


class ErrorRegistry:
    def __init__(self, path: Path):
        self.path = path

    def record(
        self,
        category: str,
        message: str,
        capture_path: Path | None = None,
    ) -> bool:
        row = {
            "fecha_hora": datetime.now().astimezone().isoformat(timespec="seconds"),
            "tipo": category,
            "mensaje": message,
            "captura": str(capture_path or ""),
        }
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            write_header = not self.path.exists() or self.path.stat().st_size == 0
            with self.path.open("a", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=ERROR_REGISTRY_FIELDS)
                if write_header:
                    writer.writeheader()
                writer.writerow(row)
                handle.flush()
                os.fsync(handle.fileno())
        except (OSError, UnicodeError, ValueError) as exc:
            LOGGER.error("No se pudo guardar el registro de error: %s", exc)
            return False
        return True

    def load_recent(self, limit: int = 100) -> list[ErrorRecord]:
        if not self.path.exists() or self.path.stat().st_size == 0:
            return []
        try:
            with self.path.open("r", newline="", encoding="utf-8") as handle:
                reader = csv.DictReader(handle)
                if tuple(reader.fieldnames or ()) != ERROR_REGISTRY_FIELDS:
                    raise ValueError("encabezado inesperado")
                rows = list(reader)
        except (OSError, UnicodeError, ValueError) as exc:
            LOGGER.error("Registro de errores invalido en %s: %s", self.path, exc)
            return []
        return [
            ErrorRecord(
                row["fecha_hora"],
                row["tipo"],
                row["mensaje"],
                row["captura"],
            )
            for row in rows[-limit:]
        ]
