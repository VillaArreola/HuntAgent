"""Persistencia y validacion del historial de caza."""

from __future__ import annotations

import csv
import logging
import os
import tempfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path


LOGGER = logging.getLogger("hunt_agent")
LEGACY_FIELDS = (
    "fecha_hora",
    "monstruo",
    "nivel",
    "ataque_sesion",
    "ataques_totales",
    "monstruo_contabilizado",
    "monstruos_totales",
)
HUNT_REGISTRY_FIELDS = LEGACY_FIELDS + ("golpes_por_monstruo", "lanzas_por_golpe")


def advance(partials: dict[int, tuple[int, int]], level: int, needed: int) -> int:
    """No atribuir golpes de otra configuración a la nueva estimación."""
    previous, count = partials.get(level, (needed, 0))
    hits = count + 1 if previous == needed else 1
    partials[level] = (needed, hits % needed)
    return int(hits == needed)


@dataclass(frozen=True)
class RegistryState:
    total_attacks: int
    total_monsters: int
    attacks_by_level: dict[int, int]
    daily_monsters_by_level: dict[int, int]
    daily_date: str
    partials: dict[int, tuple[int, int]] = field(default_factory=dict)
    daily_spears: int = 0
    total_spears: int = 0


@dataclass(frozen=True)
class RegistryRecord:
    state: RegistryState
    monster_completed: int


class HuntRegistry:
    """Lee y escribe el CSV sin conocer el flujo de BlueStacks."""

    def __init__(self, path: Path, attacks_per_monster: dict[int, int]):
        self.path = path
        self.attacks_per_monster = dict(attacks_per_monster)
        self.legacy = False

    def empty_state(self) -> RegistryState:
        return RegistryState(
            total_attacks=0,
            total_monsters=0,
            attacks_by_level={level: 0 for level in self.attacks_per_monster},
            daily_monsters_by_level={
                level: 0 for level in self.attacks_per_monster
            },
            daily_date=datetime.now().astimezone().date().isoformat(),
        )

    def load(self) -> RegistryState | None:
        """Valida el archivo completo y devuelve sus contadores."""
        self.legacy = False
        if not self.path.exists() or self.path.stat().st_size == 0:
            state = self.empty_state()
            LOGGER.info("Registro de caza listo: 0 ataques, 0 monstruos historicos")
            return state

        try:
            with self.path.open("r", newline="", encoding="utf-8") as handle:
                reader = csv.DictReader(handle)
                header = tuple(reader.fieldnames or ())
                if header not in (LEGACY_FIELDS, HUNT_REGISTRY_FIELDS):
                    raise ValueError("encabezado inesperado")
                self.legacy = header == LEGACY_FIELDS
                partials: dict[int, tuple[int, int]] = {}
                daily_spears = total_spears = 0
                total = 0
                monsters = 0
                attacks_by_level = {
                    level: 0 for level in self.attacks_per_monster
                }
                daily_monsters_by_level = {
                    level: 0 for level in self.attacks_per_monster
                }
                today = datetime.now().astimezone().date()
                for line_number, row in enumerate(reader, start=2):
                    total += 1
                    if not row["fecha_hora"] or not row["monstruo"]:
                        raise ValueError(
                            f"fila incompleta en la linea {line_number}"
                        )
                    if int(row["ataques_totales"]) != total:
                        raise ValueError(
                            f"total no consecutivo en la linea {line_number}"
                        )
                    if int(row["ataque_sesion"]) < 1:
                        raise ValueError(
                            f"ataque de sesion invalido en la linea {line_number}"
                        )
                    level = int(row["nivel"])
                    if level not in self.attacks_per_monster:
                        raise ValueError(f"nivel invalido en la linea {line_number}")
                    attacks_by_level[level] += 1
                    needed = int(row.get("golpes_por_monstruo", self.attacks_per_monster[level]))
                    cost = int(row.get("lanzas_por_golpe", 0))
                    if needed < 1 or cost < 0 or None in row:
                        raise ValueError(f"coste o golpes inválidos en la línea {line_number}")
                    completed = advance(partials, level, needed)
                    total_spears += cost
                    if int(row["monstruo_contabilizado"]) != completed:
                        raise ValueError(
                            f"conteo de monstruo invalido en la linea {line_number}"
                        )
                    monsters += completed
                    try:
                        record_date = datetime.fromisoformat(
                            row["fecha_hora"]
                        ).astimezone().date()
                    except ValueError as exc:
                        raise ValueError(
                            f"fecha invalida en la linea {line_number}"
                        ) from exc
                    if record_date == today:
                        daily_monsters_by_level[level] += completed
                        daily_spears += cost
                    if int(row["monstruos_totales"]) != monsters:
                        raise ValueError(
                            f"total de monstruos invalido en la linea {line_number}"
                        )
        except (OSError, UnicodeError, ValueError, KeyError, TypeError, csv.Error) as exc:
            LOGGER.error("Registro de caza invalido en %s: %s", self.path, exc)
            return None

        LOGGER.info(
            "Registro de caza cargado: %d ataques, %d monstruos historicos",
            total,
            monsters,
        )
        return RegistryState(
            total,
            monsters,
            attacks_by_level,
            daily_monsters_by_level,
            today.isoformat(),
            partials, daily_spears, total_spears,
        )

    def _upgrade(self) -> None:
        """Sólo al escribir. Los registros sin coste conservan un importe desconocido (0)."""
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=self.path.parent, delete=False,
        ) as temp:
            path = Path(temp.name)
        try:
            with self.path.open(newline="", encoding="utf-8") as source, path.open(
                "w", newline="", encoding="utf-8",
            ) as output:
                reader = csv.DictReader(source)
                if tuple(reader.fieldnames or ()) != LEGACY_FIELDS:
                    raise ValueError("El historial cambió desde su validación")
                writer = csv.DictWriter(output, fieldnames=HUNT_REGISTRY_FIELDS)
                writer.writeheader()
                for row in reader:
                    writer.writerow({
                        **row, "golpes_por_monstruo": self.attacks_per_monster[int(row["nivel"])],
                        "lanzas_por_golpe": 0,
                    })
                output.flush()
                os.fsync(output.fileno())
            path.replace(self.path)
            self.legacy = False
        finally:
            path.unlink(missing_ok=True)

    def record(
        self,
        monster_name: str,
        level: int,
        session_attack: int,
        current: RegistryState,
        hits_per_monster: int | None = None,
        spear_cost: int = 0,
    ) -> RegistryRecord | None:
        """Agrega una marcha confirmada y devuelve los nuevos contadores."""
        next_total = current.total_attacks + 1
        next_level_attacks = current.attacks_by_level[level] + 1
        attacks_needed = self.attacks_per_monster[level] if hits_per_monster is None else hits_per_monster
        if attacks_needed < 1 or spear_cost < 0:
            raise ValueError("Los golpes deben ser positivos y el coste no negativo")
        partials = dict(current.partials)
        monster_completed = advance(partials, level, attacks_needed)
        next_monsters = current.total_monsters + monster_completed
        row = {
            "fecha_hora": datetime.now().astimezone().isoformat(timespec="seconds"),
            "monstruo": monster_name.strip() or "desconocido",
            "nivel": level,
            "ataque_sesion": session_attack,
            "ataques_totales": next_total,
            "monstruo_contabilizado": monster_completed,
            "monstruos_totales": next_monsters,
            "golpes_por_monstruo": attacks_needed,
            "lanzas_por_golpe": spear_cost,
        }

        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if self.legacy:
                self._upgrade()
            write_header = not self.path.exists() or self.path.stat().st_size == 0
            with self.path.open("a", newline="", encoding="utf-8") as handle:
                writer = csv.DictWriter(handle, fieldnames=HUNT_REGISTRY_FIELDS)
                if write_header:
                    writer.writeheader()
                writer.writerow(row)
                handle.flush()
                os.fsync(handle.fileno())
        except (OSError, UnicodeError, ValueError, KeyError, TypeError, csv.Error) as exc:
            LOGGER.error("No se pudo guardar el ataque en %s: %s", self.path, exc)
            return None

        attacks_by_level = dict(current.attacks_by_level)
        attacks_by_level[level] = next_level_attacks
        today = datetime.now().astimezone().date().isoformat()
        daily_monsters_by_level = (
            dict(current.daily_monsters_by_level)
            if current.daily_date == today
            else {level: 0 for level in self.attacks_per_monster}
        )
        daily_monsters_by_level[level] += monster_completed
        state = RegistryState(
            next_total,
            next_monsters,
            attacks_by_level,
            daily_monsters_by_level,
            today,
            partials,
            (current.daily_spears if current.daily_date == today else 0) + spear_cost,
            current.total_spears + spear_cost,
        )
        LOGGER.info(
            "Registro actualizado: monstruo=%s nivel=%d | marcha=%d/%d | "
            "contabilizado=%s | monstruos_historicos=%d",
            row["monstruo"],
            level,
            partials[level][1] or attacks_needed,
            attacks_needed,
            "SI" if monster_completed else "NO",
            next_monsters,
        )
        return RegistryRecord(state, monster_completed)
