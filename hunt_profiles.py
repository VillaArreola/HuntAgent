"""Perfiles locales de configuracion del panel de caza."""

from __future__ import annotations

import json
import logging
from pathlib import Path


LOGGER = logging.getLogger("hunt_agent")
PROFILE_FIELDS = {
    "monster_level",
    "target_mode",
    "teleport_from_bag",
    "distance",
    "max_hunts",
    "max_teleports",
    "max_searches",
    "daily_goal",
}


def valid_fields(values: dict[str, object]) -> bool:
    required = PROFILE_FIELDS - {"teleport_from_bag"}
    flags = {"randomize_actions", "vary_formation", "visit_city", "pan_map"}
    optional = {"hits_per_monster", "spear_cost"} | flags
    return (required <= set(values) <= PROFILE_FIELDS | optional
            and all(isinstance(values.get(flag, False), bool) for flag in flags))


class HuntProfileStore:
    def __init__(self, path: Path):
        self.path = path

    def load(self) -> dict[str, dict[str, object]]:
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("la raiz no es un objeto")
            profiles: dict[str, dict[str, object]] = {}
            for name, values in data.items():
                if not isinstance(name, str) or not isinstance(values, dict):
                    raise ValueError("perfil invalido")
                if not valid_fields(values):
                    raise ValueError(f"campos inesperados en {name}")
                profiles[name] = {**values, "teleport_from_bag": values.get("teleport_from_bag", False)}
            return profiles
        except (OSError, UnicodeError, ValueError, json.JSONDecodeError) as exc:
            LOGGER.error("No se pudieron cargar los perfiles: %s", exc)
            return {}

    def save_all(self, profiles: dict[str, dict[str, object]]) -> bool:
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary.write_text(
                json.dumps(profiles, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            temporary.replace(self.path)
            return True
        except (OSError, UnicodeError, TypeError, ValueError) as exc:
            LOGGER.error("No se pudieron guardar los perfiles: %s", exc)
            return False

    def save(self, name: str, values: dict[str, object]) -> bool:
        clean_name = name.strip()
        if not clean_name or not valid_fields(values):
            return False
        profiles = self.load()
        profiles[clean_name] = {**values, "teleport_from_bag": values.get("teleport_from_bag", False)}
        return self.save_all(profiles)

    def delete(self, name: str) -> bool:
        profiles = self.load()
        if name not in profiles:
            return False
        del profiles[name]
        return self.save_all(profiles)
