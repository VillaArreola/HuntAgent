"""Escenas de prueba sin capturas de cuentas ni dependencias de otros proyectos."""

import numpy as np

from hunt_vision import Vision


# Los recortes son los mismos que se usan en producción. El fondo es sintético.
LAYOUT = (
    ("base", "search_icon", 17, 1172),
    ("base", "go_home_label", 15, 1860),
    ("base", "location_marker", 310, 1425),
    ("base", "my_city_label", 480, 1030),
    ("search", "search_button", 765, 1688),
    ("search", "monster_tab", 72, 1459),
    ("search", "level_handle", 284, 1715),
    ("monster_info", "attack_button", 184, 1405),
    ("formation", "challenge_button", 358, 1704),
    ("marching", "march_indicator", 25, 244),
    ("marching", "hunt_queue_icon", 945, 395),
    ("base", "items_bag", 785, 1545),
    ("items_store", "store_tab_selected", 20, 160),
    ("items_inventory", "items_tab_selected", 540, 160),
    ("items_inventory", "random_teleport_row", 50, 1590),
    ("items_inventory", "random_teleport_use", 775, 1705),
    ("teleport_notice", "teleport_notice_text", 205, 820),
    ("teleport_notice", "teleport_confirm", 595, 1190),
    ("teleport_notice", "cancel_button", 205, 1190),
    ("city_teleport_dialog", "city_teleport_use", 385, 1065),
    ("city_teleport_dialog", "city_teleport_title", 390, 755),
    ("no_spears_warning", "no_spears_confirm", 380, 1190),
    ("no_spears_warning", "no_spears_text", 285, 821),
    ("no_spears", "get_spears_button", 650, 1390),
    ("spear_inventory", "spear_inventory_title", 300, 20),
    ("spear_inventory", "spear_use_button", 775, 475),
    ("cerberus_info", "catapult_fear", 620, 627),
    ("cerberus_info", "cavalry_fear", 540, 627),
    ("monster_info", "catapult_restraint", 620, 708),
    ("no_monsters", "no_monsters_notice", 65, 460),
)


def scenes(vision: Vision) -> dict[str, np.ndarray]:
    frames = {name: np.zeros((1920, 1080, 3), np.uint8) for name in (
        "base", "search", "monster", "cerberus", "monster_info", "cerberus_info",
        "formation", "marching", "no_spears", "no_spears_warning", "spear_inventory",
        "items_store", "items_inventory", "teleport_notice", "city_teleport_dialog",
        "no_monsters",
    )}

    def paste(key, template, x, y):
        crop = vision.templates[template]
        h, w = crop.shape[:2]
        frames[key][y:y+h, x:x+w] = crop

    for placement in LAYOUT:
        paste(*placement)
    for key in ("cerberus", "monster", "marching", "no_monsters"):
        paste(key, "search_icon", 17, 1172)
        paste(key, "go_home_label", 15, 1860)
    for key in ("cerberus_info", "no_spears"):
        paste(key, "attack_button", 184, 1405)
    frames["search"][1440:1570, 49:56] = (50, 180, 236)
    return frames
