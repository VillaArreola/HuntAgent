"""Estados y estructuras de datos compartidos por el agente de caza."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

class ScreenState(Enum):
    MAP = "map"
    SEARCH = "search"
    MONSTER_INFO = "monster_info"
    FORMATION = "formation"
    TELEPORT_CONFIRM = "teleport_confirm"
    ITEMS_STORE = "items_store"
    ITEMS_INVENTORY = "items_inventory"
    MARCHING = "marching"
    MARCH_QUEUE = "march_queue"
    NO_SPEARS_WARNING = "no_spears_warning"
    EXPIRING_MONSTER = "expiring_monster"
    SPEAR_INVENTORY = "spear_inventory"
    FAVORITES = "favorites"
    UNKNOWN = "unknown"


class SearchOutcome(Enum):
    MONSTER = "monster"
    NO_RESULTS = "no_results"


@dataclass(frozen=True)
class Match:
    name: str
    score: float
    x: int
    y: int
    width: int
    height: int

    @property
    def center(self) -> tuple[int, int]:
        return self.x + self.width // 2, self.y + self.height // 2


@dataclass(frozen=True)
class LiveSettings:
    monster_level: int
    catapults_only: bool
    max_distance_km: int | None
    cavalry_catapults_only: bool = False
    teleport_from_bag: bool = False
    fast_mode: bool = False
    hits_per_monster: int | None = None
    spear_cost: int | None = None
    randomize_actions: bool = False
    vary_formation: bool = False
    visit_city: bool = False
    pan_map: bool = False
