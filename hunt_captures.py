"""Retención local de capturas automáticas. Nunca recorre subcarpetas."""

from __future__ import annotations

import json
import logging
import re
import stat
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

LOGGER = logging.getLogger("hunt_agent")
KEEP = {"error": 10, "debug": 20}


def captures_enabled(path: Path) -> bool:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return isinstance(data, dict) and data.get("automatic_captures") is True
    except FileNotFoundError:
        return True
    except (ValueError, OSError):
        LOGGER.warning("Preferencias ilegibles. Capturas automáticas desactivadas.")
        return False


def set_captures_enabled(path: Path, enabled: bool) -> None:
    temp = path.with_suffix(".json.tmp")
    temp.write_text(json.dumps({"automatic_captures": enabled}), encoding="utf-8")
    temp.replace(path)


# Los nombres anteriores no llevaban microsegundos ni el prefijo debug.
AUTO = re.compile(
    r"(?P<stamp>[0-9]{8}_[0-9]{6})(?:_[0-9]{6})?_(?P<kind>error|debug)_[\w -]+\.png"
)
LEGACY_DEBUG = re.compile(
    r"(?P<stamp>[0-9]{8}_[0-9]{6})_(?:dry_run|resultado_busqueda_listo|radar_sin_resultados|"
    r"cola_caza_(?:activa|disponible|fuera_del_mapa)|refresco_antes|verificar_radar|"
    r"radar_tras_intervencion|antes_teleport_(?:ciudad|items)|"
    r"(?:mapa_inicial|panel_busqueda|monstruo_centrado|informacion_monstruo_punto_[123]|"
    r"mapa_tras_cerrar_cola|mapa_cola_libre|mapa_objetivo_listo|mapa_tras_intervencion|"
    r"tras_cancelar_caducidad|mapa_tras_caducidad|refresco_(?:mapa|dentro_ciudad|regreso_mapa)|"
    r"destino_tras_confirmar_sin_spears|inventario_war_spear(?:_scroll_[0-9]+)?|"
    r"inventario_tras_segundo_confirm|despues_use_war_spear|despues_confirmar_cantidad_war_spear|"
    r"volver_ficha_tras_use|mapa_para_abrir_items|mochila_abierta|pestana_items|"
    r"aviso_confirmar_teleport|mapa_tras_teleport|mapa_para_teleport_ciudad|"
    r"formacion_o_falta_spears|marcha_enviada|opciones_ciudad|random_teleport_ciudad|"
    r"despues_teleport_ciudad|ciudad_centrada_antes_teleport)_[0-9]+)\.png"
)


def capture_kind(name: str) -> str | None:
    match = AUTO.fullmatch(name) or LEGACY_DEBUG.fullmatch(name)
    if not match:
        return None
    try:
        datetime.strptime(match["stamp"], "%Y%m%d_%H%M%S")
    except ValueError:
        return None
    return match.groupdict().get("kind", "debug")


def is_link(info) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


@dataclass(frozen=True)
class Capture:
    path: Path
    kind: str
    size: int
    modified: int


class CaptureStore:
    def __init__(self, folder: Path):
        self.folder = folder

    def _safe_folder(self) -> bool:
        try:
            info = self.folder.lstat()
            return stat.S_ISDIR(info.st_mode) and not is_link(info)
        except FileNotFoundError:
            return False

    def entries(self) -> list[Capture]:
        result = []
        try:
            if not self._safe_folder():
                return []
            for path in self.folder.iterdir():
                kind = capture_kind(path.name)
                if not kind:
                    continue
                try:
                    info = path.lstat()
                except OSError:
                    continue
                if stat.S_ISREG(info.st_mode) and not is_link(info):
                    result.append(Capture(path, kind, info.st_size, info.st_mtime_ns))
        except OSError as exc:
            LOGGER.warning("No se pudo revisar la carpeta de capturas: %s", exc)
        return sorted(result, key=lambda item: (item.modified, item.path.name), reverse=True)

    def clean(self, *, clear_all: bool = False) -> tuple[int, int]:
        """Devuelve cantidad y bytes eliminados. Un fallo no interrumpe la caza."""
        kept = dict.fromkeys(KEEP, 0)
        removed = freed = 0
        for item in self.entries():
            kept[item.kind] += 1
            if not clear_all and kept[item.kind] <= KEEP[item.kind]:
                continue
            try:
                if not self._safe_folder():
                    break
                info = item.path.lstat()
                if is_link(info) or not stat.S_ISREG(info.st_mode) or info.st_mtime_ns != item.modified:
                    continue
                item.path.unlink()
                removed += 1
                freed += item.size
            except OSError as exc:
                LOGGER.warning("No se pudo retirar %s: %s", item.path.name, exc)
        if removed:
            LOGGER.info("Limpieza de capturas: %d retiradas (%.1f MB)", removed, freed / 2**20)
        return removed, freed

    def save(self, image: np.ndarray, label: str, *, error: bool) -> Path | None:
        kind = "error" if error else "debug"
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        tag = re.sub(r"[^\w-]+", "_", label)[:90] or "captura"
        path = self.folder / f"{stamp}_{kind}_{tag}.png"
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            if not self._safe_folder():
                raise OSError("La carpeta de capturas no es un directorio local válido")
            success, encoded = cv2.imencode(".png", image)
            if not success:
                raise OSError("No se pudo codificar la captura")
            with path.open("xb") as handle:
                handle.write(encoded)
        except (OSError, cv2.error) as exc:
            LOGGER.warning("No se guardó la captura: %s", exc)
            return None
        self.clean()
        return path
