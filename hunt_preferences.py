"""Preferencias locales compartidas por el panel y la configuración de captura."""

import json
import logging
from pathlib import Path


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"automatic_captures": True}
    except (ValueError, OSError):
        logging.getLogger("hunt_agent").warning(
            "Preferencias ilegibles. Capturas automáticas desactivadas."
        )
        return {"automatic_captures": False}
    return data if isinstance(data, dict) else {"automatic_captures": False}


def update_preferences(path: Path, **changes: bool | str) -> None:
    data = _read(path)
    data.update(changes)
    temp = path.with_suffix(".json.tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    temp.replace(path)


def panel_language(path: Path) -> str:
    return "en" if _read(path).get("language") == "en" else "es"


def captures_enabled(path: Path) -> bool:
    return _read(path).get("automatic_captures") is True


def set_captures_enabled(path: Path, enabled: bool) -> None:
    update_preferences(path, automatic_captures=enabled)
