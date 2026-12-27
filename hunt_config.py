"""Configuracion del agente independiente de caza de monstruos."""

import sys
from dataclasses import dataclass
from pathlib import Path


ROOT_DIR = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent
)
VERSION = "1.3.2"
# PyInstaller sitúa los recursos empaquetados junto al módulo, no al ejecutable.
ASSETS_DIR = Path(__file__).resolve().parent / "assets"
HUNT_LOG_DIR = ROOT_DIR / "logs"
ATTACKS_PER_MONSTER = {1: 1, 2: 1, 3: 1, 4: 2, 5: 3, 6: 3}
SPEARS_PER_ATTACK = {3: 2190, 5: 5194}
RADAR_LEVEL_X = (165, 261, 358, 454, 551, 647)
# El control se ajusta a la marca al soltarlo. No desplazar el centro visual.
RADAR_INPUT_X = (165, 271, 373, 469, 566, 657)


@dataclass(frozen=True)
class HuntConfig:
    assets_dir: Path = ASSETS_DIR
    automatic_captures: bool = True
    preferences_path: Path = ROOT_DIR / "preferencias.json"
    adb_path: Path = Path(r"C:\Program Files\BlueStacks_nxt\HD-Adb.exe")
    device: str = "127.0.0.1:5555"
    bluestacks_conf: Path = Path(r"C:\ProgramData\BlueStacks_nxt\bluestacks.conf")
    portable_ocr: Path = ROOT_DIR / "tesseract" / "tesseract.exe"
    tesseract_path: Path = Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe")
    captures_dir: Path = ROOT_DIR / "capturas_caza"
    hunt_registry_path: Path = ROOT_DIR / "registro_caza.csv"
    error_registry_path: Path = ROOT_DIR / "registro_errores.csv"
    profiles_path: Path = ROOT_DIR / "perfiles_caza.json"

    monster_level: int = 3
    hits_per_monster: int | None = None
    spear_cost: int | None = None
    catapults_only: bool = True
    cavalry_catapults_only: bool = False
    teleport_from_bag: bool = False
    fast_mode: bool = False
    randomize_actions: bool = False
    vary_formation: bool = False
    visit_city: bool = False
    pan_map: bool = False
    max_distance_km: int | None = None
    # Cero desactiva la meta diaria y conserva el comportamiento anterior.
    daily_monster_goal: int = 0

    screen_width: int = 1080
    screen_height: int = 1920

    # Puntos medidos en las capturas 1080x1920 suministradas.
    search_icon_point: tuple[int, int] = (72, 1230)
    search_button_point: tuple[int, int] = (885, 1750)
    centered_monster_point: tuple[int, int] = (540, 940)
    centered_monster_retry_points: tuple[tuple[int, int], ...] = (
        (540, 980),
        (500, 930),
    )
    single_attack_point: tuple[int, int] = (307, 1455)
    challenge_point: tuple[int, int] = (540, 1775)
    go_home_point: tuple[int, int] = (90, 1840)
    location_marker_roi: tuple[int, int, int, int] = (250, 1350, 470, 1580)
    my_city_label_roi: tuple[int, int, int, int] = (340, 980, 740, 1130)
    items_bag_point: tuple[int, int] = (845, 1610)
    items_tab_point: tuple[int, int] = (800, 215)
    random_teleport_use_point: tuple[int, int] = (890, 1765)
    teleport_confirm_point: tuple[int, int] = (730, 1255)
    no_spears_confirm_point: tuple[int, int] = (540, 1255)
    spear_quantity_confirm_point: tuple[int, int] = (540, 1230)
    spear_inventory_warning_confirm_point: tuple[int, int] = (535, 1130)
    get_spears_point: tuple[int, int] = (775, 1450)
    spear_scroll_start: tuple[int, int] = (540, 1450)
    spear_scroll_end: tuple[int, int] = (540, 1080)
    spear_scroll_duration_ms: int = 350

    # Regiones de verificacion. El icono de catapulta se busca solamente en
    # la fila "fear"; encontrarlo en "restraint" significa monstruo malo.
    fear_roi: tuple[int, int, int, int] = (490, 610, 745, 705)
    cavalry_fear_roi: tuple[int, int, int, int] = (520, 610, 620, 705)
    restraint_roi: tuple[int, int, int, int] = (490, 695, 745, 790)
    attack_button_roi: tuple[int, int, int, int] = (150, 1380, 475, 1530)
    challenge_button_roi: tuple[int, int, int, int] = (330, 1680, 750, 1860)
    search_button_roi: tuple[int, int, int, int] = (735, 1650, 1030, 1830)
    items_bag_roi: tuple[int, int, int, int] = (720, 1480, 950, 1740)
    items_tab_roi: tuple[int, int, int, int] = (500, 130, 1080, 300)
    random_teleport_row_roi: tuple[int, int, int, int] = (20, 1500, 1060, 1910)
    random_teleport_use_roi: tuple[int, int, int, int] = (720, 1650, 1040, 1870)
    teleport_confirm_roi: tuple[int, int, int, int] = (560, 1140, 910, 1370)
    city_teleport_dialog_roi: tuple[int, int, int, int] = (80, 250, 1000, 1450)
    city_teleport_use_roi: tuple[int, int, int, int] = (300, 950, 780, 1260)
    no_spears_confirm_roi: tuple[int, int, int, int] = (350, 1150, 730, 1370)
    spear_inventory_warning_confirm_roi: tuple[int, int, int, int] = (420, 1060, 650, 1190)
    get_spears_roi: tuple[int, int, int, int] = (620, 1360, 930, 1540)
    spear_items_roi: tuple[int, int, int, int] = (720, 300, 1040, 1870)
    spear_50k_icon_roi: tuple[int, int, int, int] = (60, 1500, 250, 1840)
    spear_50k_button_roi: tuple[int, int, int, int] = (720, 1550, 1040, 1870)
    monster_distance_roi: tuple[int, int, int, int] = (440, 1390, 580, 1445)

    template_threshold: float = 0.72
    catapult_threshold: float = 0.72
    queue_indicator_threshold: float = 0.72

    action_delay: float = 0.25
    monster_ready_delay: float = 0.75
    queue_start_grace: float = 5.0
    queue_poll_interval: float = 0.5
    queue_clear_confirmations: int = 2
    queue_refresh_after: float = 120.0
    max_queue_refreshes: int = 3
    max_queue_wait: float = 900.0

    adb_retries: int = 3
    state_retries: int = 3
    fast_state_retries: int = 6
    state_poll_interval: float = 0.05
    # Este limite cuenta ataques/marchas enviados, no monstruos muertos.
    # Un monstruo que queda al 50% se encontrara y atacara otra vez.
    max_hunts: int = 10
    max_teleports: int = 3
    max_searches: int = 30
    max_spear_uses_per_attack: int = 5
    max_spear_scrolls: int = 2
    max_intervention_retries: int = 3

    @property
    def attacks_per_monster(self) -> int:
        return self.hits_per_monster or ATTACKS_PER_MONSTER[self.monster_level]

    @property
    def spears_per_attack(self) -> int:
        return SPEARS_PER_ATTACK.get(self.monster_level, 0) if self.spear_cost is None else self.spear_cost


CONFIG = HuntConfig()
