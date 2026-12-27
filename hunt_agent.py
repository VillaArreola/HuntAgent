"""Agente seguro para buscar y cazar monstruos en BlueStacks.

Verifica la categoría y el nivel en el radar antes de buscar. Solo envía
marchas tras comprobar los filtros y la formación.

Ejemplos:
    python hunt_agent.py --check-assets
    python hunt_agent.py --analyze captura.png
    python hunt_agent.py --live --max-hunts 1 --max-teleports 3
"""

from __future__ import annotations

import argparse
import logging
import random
from logging.handlers import RotatingFileHandler
import sys
import threading
import time
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np

from hunt_config import ATTACKS_PER_MONSTER, CONFIG, HUNT_LOG_DIR, RADAR_INPUT_X, VERSION, HuntConfig
from hunt_captures import CaptureStore
from hunt_adb import AdbController
from hunt_errors import ErrorRegistry
from hunt_models import LiveSettings, ScreenState, SearchOutcome
from hunt_registry import HuntRegistry
from hunt_settings import build_config
from hunt_stats import SessionClock, clock_text
from hunt_vision import Vision


LOGGER = logging.getLogger("hunt_agent")

class HuntAgent:
    def __init__(self, config: HuntConfig, live: bool, debug: bool):
        self.config = config
        self.live = live
        self.debug = debug
        self.adb = AdbController(config)
        self.captures = CaptureStore(config.captures_dir)
        self.vision = Vision(config)
        self.hunts_done = 0
        self.teleports_done = 0
        self.searches_done = 0
        self.spear_items_used = 0
        self.historical_hunts = 0
        self.monsters_done = 0
        self.historical_monsters = 0
        self.historical_attacks_by_level = {level: 0 for level in ATTACKS_PER_MONSTER}
        self.daily_monsters_by_level = {level: 0 for level in ATTACKS_PER_MONSTER}
        self.daily_date = datetime.now().astimezone().date().isoformat()
        self.registry = HuntRegistry(config.hunt_registry_path, ATTACKS_PER_MONSTER)
        self.registry_state = self.registry.empty_state()
        self._first_kill = 0.0
        self.clock = SessionClock()
        self.mean_hunt_seconds = 0.0
        self.error_registry = ErrorRegistry(config.error_registry_path)
        self.distance_rejections = 0
        self.stop_requested = False
        self.restart_search_requested = False
        self.interactive_recovery = False
        self.intervention_requested = False
        self.intervention_reason = ""
        self._intervention_action = ""
        self._intervention_event = threading.Event()
        self._expired_once = False
        self._capture_count = 0
        self._capture_seconds = 0.0
        self._attack_seconds = 0.0
        self._search_started = 0.0
        self._vary_target: ScreenState | None = None
        self._variations = tuple(name for name, enabled in (
            ("tap", config.randomize_actions),
            ("formation", config.vary_formation),
            ("city", config.visit_city),
            ("map", config.pan_map),
        ) if enabled)
        self._next_variation_at = random.randint(3, 10) if live and self._variations else None
        self._pending_variation: str | None = None
        self._radar_ready = 0.0
        self._transition_history: dict[ScreenState, deque[bool]] = {}

    def _after_confirmed_march(self) -> None:
        """Un único intervalo para todas las opciones, sin acumular acciones."""
        self._pending_variation = None
        if self.hunts_done != self._next_variation_at:
            return
        self._pending_variation = random.choice(self._variations)
        self._next_variation_at = self.hunts_done + random.randint(3, 10)
        if self.debug:
            LOGGER.info("Marcha %d | opción: %s | próxima selección tras la marcha %d",
                        self.hunts_done, self._pending_variation, self._next_variation_at)

    def _take_variation(self, *eligible: str) -> str | None:
        if self._pending_variation not in eligible:
            return None
        selected, self._pending_variation = self._pending_variation, None
        return selected

    @property
    def mean_attack_seconds(self) -> float:
        return self._attack_seconds / max(1, self.hunts_done)

    @property
    def mean_capture_ms(self) -> float:
        return self._capture_seconds * 1000 / max(1, self._capture_count)

    def target_matches(self, catapult_fear: bool, cavalry_fear: bool) -> bool:
        if self.config.cavalry_catapults_only:
            return catapult_fear and cavalry_fear
        return catapult_fear or not self.config.catapults_only

    def load_hunt_registry(self) -> bool:
        """Valida el CSV existente y carga el total historico."""
        state = self.registry.load()
        if state is None:
            return False
        self.registry_state = state
        self.historical_hunts = state.total_attacks
        self.historical_monsters = state.total_monsters
        self.historical_attacks_by_level = state.attacks_by_level
        self.daily_monsters_by_level = state.daily_monsters_by_level
        self.daily_date = state.daily_date
        return True

    @property
    def daily_monsters_today(self) -> int:
        if self.daily_date != datetime.now().astimezone().date().isoformat():
            return 0
        return self.daily_monsters_by_level[self.config.monster_level]

    @property
    def daily_goal_reached(self) -> bool:
        return (
            self.config.daily_monster_goal > 0
            and self.daily_monsters_today >= self.config.daily_monster_goal
        )

    def record_hunt_attack(self, monster_name: str) -> bool:
        """Agrega un ataque confirmado al registro persistente."""
        recorded = self.registry.record(
            monster_name=monster_name,
            level=self.config.monster_level,
            session_attack=self.hunts_done,
            current=self.registry_state,
            hits_per_monster=self.config.attacks_per_monster,
            spear_cost=self.config.spears_per_attack,
        )
        if recorded is None:
            self.stop_requested = True
            return False
        self.registry_state = recorded.state
        self.historical_hunts = recorded.state.total_attacks
        self.historical_monsters = recorded.state.total_monsters
        self.historical_attacks_by_level = recorded.state.attacks_by_level
        self.daily_monsters_by_level = recorded.state.daily_monsters_by_level
        self.daily_date = recorded.state.daily_date
        self.monsters_done += recorded.monster_completed
        if recorded.monster_completed:
            now = self.clock.seconds
            if self.monsters_done == 1:
                self._first_kill = now
            else:
                self.mean_hunt_seconds = (now - self._first_kill) / (self.monsters_done - 1)
        return True

    @property
    def session_spears(self) -> int:
        return self.hunts_done * self.config.spears_per_attack

    def check_assets(self) -> bool:
        if not self.vision.prepare_ocr():
            return False
        missing = self.vision.load()
        if missing:
            for item in missing:
                LOGGER.error("Recurso invalido: %s", item)
            return False
        LOGGER.info("Hunt Agent %s | %d plantillas verificadas", VERSION, len(self.vision.templates))
        return True

    def verify_screen(self, image: np.ndarray) -> None:
        height, width = image.shape[:2]
        if (width, height) != (self.config.screen_width, self.config.screen_height):
            raise RuntimeError(
                f"Resolucion inesperada: {width}x{height}; se esperaba "
                f"{self.config.screen_width}x{self.config.screen_height}"
            )

    def save_debug(
        self,
        image: np.ndarray,
        label: str,
        force: bool = False,
    ) -> Path | None:
        """Guarda una captura solo en debug o cuando documenta un error."""
        if not self.config.automatic_captures or not (self.debug or force):
            return None
        path = self.captures.save(image, label, error=force)
        if path:
            LOGGER.info("Captura guardada: %s", path.name)
        return path

    def save_error(
        self,
        image: np.ndarray,
        label: str,
        message: str | None = None,
    ) -> None:
        path = self.save_debug(image, label, force=True)
        self.error_registry.record(label, message or label, path)

    def record_runtime_error(self, label: str, message: str) -> None:
        self.error_registry.record(label, message)

    def resume_after_intervention(self, try_back: bool = False) -> None:
        """Reanuda una espera del panel; Back solo se envia por peticion humana."""
        if not self.intervention_requested:
            return
        self._intervention_action = "back" if try_back else "continue"
        self._intervention_event.set()

    def wait_for_intervention(
        self,
        image: np.ndarray,
        label: str,
        reason: str,
    ) -> bool:
        self.save_error(image, label, reason)
        if not self.interactive_recovery:
            LOGGER.error("%s; se detiene", reason)
            self.stop_requested = True
            return False
        self.clock.pause()
        self.intervention_reason = reason
        self.intervention_requested = True
        self._intervention_action = ""
        self._intervention_event.clear()
        LOGGER.error("%s; esperando intervencion desde el panel", reason)
        while not self._intervention_event.wait(0.1):
            if self.stop_requested:
                self.intervention_requested = False
                return False
        action = self._intervention_action
        self.intervention_requested = False
        self.intervention_reason = ""
        if self.stop_requested:
            return False
        self.clock.resume()
        if action == "back":
            LOGGER.info("Recuperacion manual: Android Back y nuevo intento")
            self.adb.back()
            return not self.wait(self.config.action_delay)
        LOGGER.info("Continuando despues de la intervencion manual")
        return True

    def capture(self, label: str) -> np.ndarray:
        start = time.perf_counter()
        image = self.adb.capture_action() if self.config.fast_mode else self.adb.capture()
        self._capture_seconds += time.perf_counter() - start
        self._capture_count += 1
        self.verify_screen(image)
        self.save_debug(image, label)
        return image

    def require_state(
        self,
        expected: ScreenState | tuple[ScreenState, ...],
        label: str,
        delay: float = 0.5,
        initial_image: np.ndarray | None = None,
        attempts: int | None = None,
        stop_on_failure: bool = True,
        quick: bool = False,
    ) -> tuple[np.ndarray, ScreenState] | None:
        expected_states = (expected,) if isinstance(expected, ScreenState) else expected
        total_attempts = self.config.state_retries if attempts is None else attempts
        recovery_attempt = 0
        while True:
            last_image: np.ndarray | None = None
            last_state = ScreenState.UNKNOWN
            for attempt in range(1, total_attempts + 1):
                if self.stop_requested:
                    return None
                if attempt > 1 and self.wait(delay):
                    self.stop_requested = True
                    return None
                image = (
                    initial_image
                    if attempt == 1 and initial_image is not None
                    else self.capture(f"{label}_{attempt}")
                )
                last_image = image
                last_state = (
                    self.vision.quick_state(image, expected_states[0])
                    if quick else self.vision.classify(image)
                )
                LOGGER.info(
                    "Estado %s: %s (%d/%d)",
                    label,
                    last_state.value,
                    attempt,
                    total_attempts,
                )
                if last_state in expected_states:
                    if (quick and initial_image is None and not recovery_attempt
                            and last_state is expected_states[0]):
                        history = self._transition_history.setdefault(last_state, deque(maxlen=20))
                        history.append(attempt == 1)
                    return image, last_state

            message = (
                f"No se confirmo {expected_states[0].value} despues de "
                f"{total_attempts} intentos; pantalla={last_state.value}"
            )
            if not stop_on_failure and (
                not quick or (
                    last_image is not None
                    and self.vision.quick_state(last_image, ScreenState.MAP) is ScreenState.MAP
                )
            ):
                LOGGER.warning("%s; se probara otro punto", message)
                return None
            if (
                last_image is not None
                and recovery_attempt < self.config.max_intervention_retries
                and self.wait_for_intervention(
                    last_image,
                    f"estado_{label}",
                    message,
                )
            ):
                recovery_attempt += 1
                initial_image = None
                continue
            if last_image is not None and not self.interactive_recovery:
                # wait_for_intervention ya guardo la evidencia en este caso.
                pass
            elif last_image is not None and not self.stop_requested:
                self.save_error(last_image, f"estado_{label}", message)
            LOGGER.error("%s; se detiene", message)
            self.stop_requested = True
            return None

    def tap(
        self, point: tuple[int, int], label: str, *, delay: float | None = None,
        vary: bool = False,
    ) -> bool:
        if self.stop_requested:
            return False
        if not self.live:
            LOGGER.info("DRY-RUN: se omite %s en %s", label, point)
            return False
        pause = self.config.action_delay if delay is None else delay
        # Solo las acciones de navegación marcadas explícitamente admiten variación.
        if vary and self.config.randomize_actions:
            x, y = point
            point = (
                random.randint(max(0, x - 3), min(self.config.screen_width - 1, x + 3)),
                random.randint(max(0, y - 3), min(self.config.screen_height - 1, y + 3)),
            )
            if self.debug:
                LOGGER.info("Variación | %s | toque %s", label, point)
        self.adb.tap(point)
        if self.wait(pause):
            self.stop_requested = True
            return False
        return True

    def tap_transition(
        self, point: tuple[int, int], action: str, label: str,
        expected: tuple[ScreenState, ...], *, retry_point: bool = False,
        extra_delay: float = 0.0,
    ) -> tuple[np.ndarray, ScreenState] | None:
        quick = self.config.fast_mode
        target = expected[0]
        pause = self.config.action_delay
        if quick:
            history = self._transition_history.setdefault(target, deque(maxlen=20))
            # Al abrir la ficha el juego aún muestra el mapa a los 250 ms.
            base = {
                ScreenState.SEARCH: 0.14, ScreenState.MAP: 0.20,
                ScreenState.MONSTER_INFO: 0.48, ScreenState.FORMATION: 0.16,
                ScreenState.MARCHING: 0.23,
            }[target]
            misses = history.count(False) / max(1, len(history))
            adjustment = min(0.25, misses * 0.4) - (0.04 if len(history) >= 5 else 0)
            pause = max(0.08, base + adjustment + self.config.action_delay - CONFIG.action_delay)
        vary = target is self._vary_target
        if vary:
            self._vary_target = None
        if not self.tap(point, action, delay=pause + extra_delay, vary=vary):
            return None
        attempts = 3 if retry_point else self.config.fast_state_retries
        if quick and self.adb.raw_enabled:
            # Las lecturas RAW duran menos. Conservar margen para animaciones lentas.
            attempts *= 2
        return self.require_state(
            expected, label, delay=self.config.state_poll_interval,
            attempts=attempts, stop_on_failure=not retry_point, quick=quick,
        )

    def swipe(
        self,
        start: tuple[int, int],
        end: tuple[int, int],
        duration_ms: int,
        label: str,
    ) -> bool:
        if self.stop_requested:
            return False
        if not self.live:
            LOGGER.info("DRY-RUN: se omite %s desde %s hasta %s", label, start, end)
            return False
        self.adb.swipe(start, end, duration_ms)
        if self.wait(self.config.action_delay):
            self.stop_requested = True
            return False
        return True

    def back(self, label: str) -> bool:
        if self.stop_requested:
            return False
        LOGGER.info("Android Back: %s", label)
        self.adb.back()
        return not self.wait(self.config.action_delay)

    def leave_known_screen_or_intervene(
        self,
        image: np.ndarray,
        label: str,
    ) -> bool:
        """Usa Back automaticamente solo en pantallas conocidas y seguras."""
        state = self.vision.classify(image)
        safe_back_states = {
            ScreenState.SEARCH,
            ScreenState.MONSTER_INFO,
            ScreenState.FORMATION,
            ScreenState.ITEMS_STORE,
            ScreenState.ITEMS_INVENTORY,
            ScreenState.MARCH_QUEUE,
            ScreenState.SPEAR_INVENTORY,
            ScreenState.FAVORITES,
        }
        if state in safe_back_states:
            return self.back(f"{label}: {state.value}")
        return self.wait_for_intervention(
            image,
            f"pantalla_{label}",
            f"Pantalla {state.value} bloquea {label}",
        )

    def wait(self, seconds: float) -> bool:
        """Espera interrumpible tanto por teclado como por el panel grafico."""
        end = time.perf_counter() + max(0.0, seconds)
        while time.perf_counter() < end:
            if self.stop_requested:
                return True
            time.sleep(min(0.1, max(0.0, end - time.perf_counter())))
        return self.stop_requested

    def open_search(self) -> bool:
        current = self.require_state(
            (ScreenState.MAP, ScreenState.MARCHING, ScreenState.MARCH_QUEUE),
            "mapa_inicial",
        )
        if current is None:
            return False
        if current[1] is ScreenState.MARCH_QUEUE:
            LOGGER.info("Cerrando Marching Queue antes de continuar")
            if not self.back("cerrar Marching Queue"):
                return False
            current = self.require_state(
                (ScreenState.MAP, ScreenState.MARCHING),
                "mapa_tras_cerrar_cola",
                delay=self.config.state_poll_interval,
                attempts=self.config.fast_state_retries,
            )
            if current is None:
                return False
        if current[1] is ScreenState.MARCHING:
            LOGGER.info("Ya existe una marcha activa; se espera antes de abrir la lupa")
            if not self.wait_for_hunt_queue():
                return False
            if self.require_state(ScreenState.MAP, "mapa_cola_libre") is None:
                return False
        self._search_started = time.perf_counter()
        # A lo sumo un toque distinto por búsqueda, nunca durante una confirmación.
        self._vary_target = None
        if self._take_variation("tap"):
            self._vary_target = random.choice((ScreenState.SEARCH, ScreenState.MAP, ScreenState.MONSTER_INFO))
        panel = self.tap_transition(
            self.config.search_icon_point, "abrir lupa", "panel_busqueda",
            (ScreenState.SEARCH,),
        )
        return panel is not None and self.select_radar_level(panel[0])

    def select_radar_level(self, image: np.ndarray) -> bool:
        """Comprueba el panel que ya se capturó. Sólo toca si hay que corregir."""
        target = self.config.monster_level
        target_x = RADAR_INPUT_X[target - 1]
        for recovery in range(self.config.max_intervention_retries + 1):
            tab_tapped = False
            level_taps = 0
            next_tap = 0
            for attempt in range(7):
                if self.stop_requested:
                    return False
                selection = self.vision.radar_selection(image)
                if selection == (True, target):
                    LOGGER.info("Radar confirmado: monstruo Lv%d", target)
                    return True
                if selection == (False, None) and not tab_tapped:
                    if not self.tap((125, 1505), "seleccionar Monstruo"):
                        return False
                    tab_tapped = True
                elif (selection and selection[0] and selection[1] is not None
                      and level_taps < 2 and attempt >= next_tap):
                    # Dejar que se asiente la barra antes de corregir hacia la marca.
                    offset = 0 if level_taps == 0 else (10 if selection[1] < target else -10)
                    if not self.tap((target_x + offset, 1750), f"seleccionar Lv{target}"):
                        return False
                    level_taps += 1
                    next_tap = attempt + 3
                elif self.wait(0.12):
                    return False
                image = self.capture("verificar_radar")
            if self.vision.radar_selection(image) == (True, target):
                return True
            message = f"Selecciona Monstruo Lv{target} en la lupa antes de continuar."
            if recovery == self.config.max_intervention_retries:
                self.save_error(image, "nivel_radar", message)
                break
            if not self.wait_for_intervention(image, "nivel_radar", message):
                break
            image = self.capture("radar_tras_intervencion")
        self.stop_requested = True
        return False

    def search_monster(self) -> tuple[SearchOutcome, np.ndarray] | None:
        result = self.tap_transition(
            self.config.search_button_point, "Search", "monstruo_centrado",
            (ScreenState.MAP,) if self.config.fast_mode else (ScreenState.MAP, ScreenState.MARCHING),
        )
        if result is None:
            return None
        self.searches_done += 1
        self._radar_ready = time.perf_counter()
        LOGGER.info("Busqueda completada: %d", self.searches_done)
        no_results, notice_score = self.vision.no_monsters_visible(result[0])
        if no_results:
            self.save_debug(result[0], "radar_sin_resultados")
            LOGGER.info(
                "Radar sin monstruos del nivel seleccionado | aviso=%.3f",
                notice_score,
            )
            return SearchOutcome.NO_RESULTS, result[0]
        if self.wait(self.config.monster_ready_delay):
            self.stop_requested = True
            return None
        ready_image = self.capture("resultado_busqueda_listo")
        if self.config.fast_mode:
            ready = self.require_state(
                ScreenState.MAP, "mapa_objetivo_listo", initial_image=ready_image,
                quick=True, delay=self.config.state_poll_interval,
            )
            if ready is None:
                return None
            ready_image = ready[0]
        no_results, notice_score = self.vision.no_monsters_visible(ready_image)
        if no_results:
            self.save_debug(ready_image, "radar_sin_resultados")
            LOGGER.info(
                "Radar sin monstruos del nivel seleccionado | aviso=%.3f",
                notice_score,
            )
            return SearchOutcome.NO_RESULTS, ready_image
        return SearchOutcome.MONSTER, ready_image

    def open_monster(self) -> np.ndarray | None:
        points = (
            self.config.centered_monster_point,
            *self.config.centered_monster_retry_points,
        )
        for point_attempt, point in enumerate(points, start=1):
            result = self.tap_transition(
                point, f"monstruo centrado intento {point_attempt}",
                f"informacion_monstruo_punto_{point_attempt}",
                (ScreenState.MONSTER_INFO,), retry_point=True,
            )
            if result is not None:
                return result[0]
            if self.stop_requested or not self.live:
                return None
        LOGGER.error("No se pudo abrir el monstruo con ninguno de los puntos seguros")
        self.stop_requested = True
        return None

    def replenish_war_spears(self, warning: np.ndarray) -> bool:
        """Usa el item poseido de 50K; nunca toca Buy and Use ni diamantes."""
        confirm = self.vision.find(
            warning,
            "no_spears_confirm",
            self.config.no_spears_confirm_roi,
        )
        confirm_point = confirm.center if confirm else self.config.no_spears_confirm_point
        if not self.tap(confirm_point, "Confirm: faltan war spears"):
            return False

        destination = self.require_state(
            (ScreenState.MONSTER_INFO, ScreenState.SPEAR_INVENTORY),
            "destino_tras_confirmar_sin_spears",
            delay=self.config.state_poll_interval,
            attempts=self.config.fast_state_retries,
        )
        if destination is None:
            return False
        if destination[1] is ScreenState.MONSTER_INFO:
            get_button = self.vision.find(
                destination[0],
                "get_spears_button",
                self.config.get_spears_roi,
            )
            get_point = get_button.center if get_button else self.config.get_spears_point
            if not self.tap(get_point, "Get war spears"):
                return False
            inventory = self.require_state(
                ScreenState.SPEAR_INVENTORY,
                "inventario_war_spear",
                delay=self.config.state_poll_interval,
                attempts=self.config.fast_state_retries,
            )
            if inventory is None:
                return False
        else:
            LOGGER.info("El juego abrio directamente el inventario War spear")
            inventory = destination

        if self.vision.spear_inventory_warning_visible(inventory[0]):
            if not self.tap(
                self.config.spear_inventory_warning_confirm_point,
                "Confirm del aviso pequeno sobre War spear",
            ):
                return False
            inventory = self.require_state(
                ScreenState.SPEAR_INVENTORY,
                "inventario_tras_segundo_confirm",
                delay=self.config.state_poll_interval,
                attempts=self.config.fast_state_retries,
            )
            if inventory is None:
                return False

        current = inventory[0]
        for scroll_attempt in range(self.config.max_spear_scrolls + 1):
            if self.vision.spear_50k_visible(current):
                break
            if scroll_attempt >= self.config.max_spear_scrolls:
                self.save_error(current, "no_se_encontro_fila_50k")
                LOGGER.error("No se encontro la fila final War spear x50000; se detiene")
                self.stop_requested = True
                return False
            if not self.swipe(
                self.config.spear_scroll_start,
                self.config.spear_scroll_end,
                self.config.spear_scroll_duration_ms,
                "scroll corto hasta War spear x50000",
            ):
                return False
            scrolled = self.require_state(
                ScreenState.SPEAR_INVENTORY,
                f"inventario_war_spear_scroll_{scroll_attempt + 1}",
                delay=self.config.state_poll_interval,
                attempts=self.config.fast_state_retries,
            )
            if scrolled is None:
                return False
            current = scrolled[0]

        chosen = self.vision.spear_50k_use_button(current)
        if chosen is None:
            self.save_error(current, "war_spear_50k_sin_use_azul")
            LOGGER.error(
                "La fila de 50K no tiene un Use azul. Se detiene sin tocar Buy and Use ni diamantes"
            )
            self.stop_requested = True
            return False

        LOGGER.info("War spear x50000 poseido: se usara el boton azul en %s", chosen.center)
        if not self.tap(chosen.center, "Use 1 war spear item"):
            return False

        after_use = self.require_state(
            (
                ScreenState.SPEAR_INVENTORY,
                ScreenState.MONSTER_INFO,
                ScreenState.NO_SPEARS_WARNING,
                ScreenState.MAP,
            ),
            "despues_use_war_spear",
            delay=self.config.state_poll_interval,
            attempts=self.config.fast_state_retries,
        )
        if after_use is None:
            return False
        if after_use[1] is ScreenState.MAP:
            LOGGER.warning(
                "La recuperacion regreso al mapa durante el uso de War spear; "
                "se reiniciara la busqueda"
            )
            self.restart_search_requested = True
            return False
        if after_use[1] is ScreenState.NO_SPEARS_WARNING:
            # Después de Use, el juego abre un selector de cantidad cuyo botón
            # Confirm coincide visualmente con el aviso de falta de spears.
            if not self.tap(
                self.config.spear_quantity_confirm_point,
                "Confirmar cantidad: 1 War spear x50000",
            ):
                return False
            after_use = self.require_state(
                (
                    ScreenState.SPEAR_INVENTORY,
                    ScreenState.MONSTER_INFO,
                    ScreenState.MAP,
                ),
                "despues_confirmar_cantidad_war_spear",
                delay=self.config.state_poll_interval,
                attempts=self.config.fast_state_retries,
            )
            if after_use is None:
                return False
            if after_use[1] is ScreenState.MAP:
                LOGGER.warning(
                    "El juego regreso al mapa tras confirmar War spear; "
                    "se reiniciara la busqueda"
                )
                self.restart_search_requested = True
                return False

        # Se contabiliza únicamente después de confirmar la cantidad y ver
        # que la ventana de selección desapareció.
        self.spear_items_used += 1
        if after_use[1] is ScreenState.SPEAR_INVENTORY:
            if not self.back("volver a la ficha tras usar war spear"):
                return False
            returned = self.require_state(
                (ScreenState.MONSTER_INFO, ScreenState.MAP),
                "volver_ficha_tras_use",
                delay=self.config.state_poll_interval,
                attempts=self.config.fast_state_retries,
            )
            if returned is None:
                return False
            if returned[1] is ScreenState.MAP:
                LOGGER.warning(
                    "Back regreso al mapa tras usar War spear; se reiniciara la busqueda"
                )
                self.restart_search_requested = True
                return False
        LOGGER.info("Use 1 completado; se reintentara Attack")
        return True

    def cancel_expiring_attack(self, warning: np.ndarray) -> bool:
        """Reinicia una sola búsqueda sin confirmar el ataque ni gastar un RTP."""
        if self._expired_once:
            if not self.wait_for_intervention(
                warning, "caducidad_repetida",
                "Otro objetivo caduca antes de llegar. Vuelve al mapa para continuar.",
            ):
                return False
            if self.require_state(ScreenState.MAP, "mapa_tras_intervencion") is None:
                return False
            self._expired_once = False
        else:
            cancel = self.vision.cancel_button(warning)
            if cancel is None:
                self.save_error(warning, "cancel_caducidad_no_confirmado")
                self.stop_requested = True
                return False
            if not self.tap(cancel.center, "Cancelar ataque por caducidad"):
                return False
            after = self.require_state(
                (ScreenState.MONSTER_INFO, ScreenState.MAP), "tras_cancelar_caducidad",
                attempts=self.config.fast_state_retries,
            )
            if after is None:
                return False
            if after[1] is ScreenState.MONSTER_INFO:
                if not self.back("cerrar ficha tras caducidad"):
                    return False
                if self.require_state(ScreenState.MAP, "mapa_tras_caducidad") is None:
                    return False
            self._expired_once = True
            if self.wait(5.0):
                self.stop_requested = True
                return False
        self.restart_search_requested = True
        return False

    def attack(self, monster_name: str | Future[str]) -> bool:
        formation: tuple[np.ndarray, ScreenState] | None = None
        # Añadir la pausa antes de verificar la formación, nunca después de validarla.
        extra_ms = 0
        if self._take_variation("formation"):
            extra_ms = random.randint(0, 80)
            if self.debug:
                LOGGER.info("Pausa adicional en formación: %d ms", extra_ms)
        for spear_attempt in range(1, self.config.max_spear_uses_per_attack + 2):
            result = self.tap_transition(
                self.config.single_attack_point, "Attack sencillo",
                "formacion_o_falta_spears",
                (ScreenState.FORMATION, ScreenState.NO_SPEARS_WARNING,
                 ScreenState.EXPIRING_MONSTER),
                extra_delay=extra_ms / 1000 if spear_attempt == 1 else 0.0,
            )
            if result is None:
                return False
            if result[1] is ScreenState.EXPIRING_MONSTER:
                return self.cancel_expiring_attack(result[0])
            if result[1] is ScreenState.FORMATION:
                formation = result
                break
            if spear_attempt > self.config.max_spear_uses_per_attack:
                LOGGER.error("Se alcanzo el limite seguro de items war spear por ataque")
                self.stop_requested = True
                return False
            if not self.replenish_war_spears(result[0]):
                return False

        if formation is None:
            return False
        result = self.tap_transition(
            self.config.challenge_point, "Challenge", "marcha_enviada",
            (ScreenState.MARCHING,),
        )
        if result is None:
            return False
        now = time.perf_counter()
        self._expired_once = False
        self.hunts_done += 1
        if self._search_started:
            elapsed = now - self._search_started
            self._attack_seconds += elapsed
            LOGGER.info(
                "Rendimiento %s | lupa a marcha %.2f s | radar a marcha %.2f s | captura media %.0f ms",
                "rápido" if self.config.fast_mode else "clásico",
                elapsed, now - self._radar_ready, self.mean_capture_ms,
            )
        if isinstance(monster_name, Future):
            try:
                monster_name = monster_name.result()
            except Exception:
                LOGGER.exception("No se pudo leer el nombre de la marcha confirmada")
                monster_name = "desconocido"
            LOGGER.info("Nombre de la marcha: %s", monster_name)
        if not self.record_hunt_attack(monster_name):
            return False
        self._after_confirmed_march()
        LOGGER.info(
            "Ataque enviado y confirmado: %d/%d (el limite cuenta marchas, no muertes)",
            self.hunts_done,
            self.config.max_hunts,
        )
        return True

    def require_map_visibility(
        self,
        visible: bool,
        label: str,
        attempts: int,
        confirmations: int = 1,
    ) -> np.ndarray | None:
        """Espera visualmente a entrar o salir del mapa, sin una pausa fija."""
        confirmed = 0
        for attempt in range(1, attempts + 1):
            if self.stop_requested:
                return None
            image = self.capture(f"{label}_{attempt}")
            map_visible = self.vision.map_visible(image)
            # Al entrar a la ciudad se evita aceptar el destello blanco de carga.
            ready = map_visible if visible else (not map_visible and image.std() >= 25.0)
            confirmed = confirmed + 1 if ready else 0
            LOGGER.info(
                "Vista %s: mapa=%s lista=%d/%d (%d/%d)",
                label,
                map_visible,
                confirmed,
                confirmations,
                attempt,
                attempts,
            )
            if confirmed >= confirmations:
                return image
            if self.wait(self.config.state_poll_interval):
                self.stop_requested = True
                return None
        LOGGER.error("No se confirmo la vista requerida durante %s", label)
        self.save_error(image, f"vista_{label}")
        self.stop_requested = True
        return None

    def refresh_city_view(self) -> bool:
        """Entra y sale de la ciudad para destrabar una marcha en 00:00:00."""
        LOGGER.warning("Refrescando la marcha: entrar y salir de la ciudad")
        image = self.capture("refresco_antes")
        if not self.vision.map_visible(image):
            LOGGER.info("Revisando una ventana antes del refresco")
            if not self.leave_known_screen_or_intervene(
                image,
                "refresco de ciudad",
            ):
                return False
            if self.require_map_visibility(
                True,
                "refresco_mapa",
                attempts=self.config.fast_state_retries,
            ) is None:
                return False

        return self.city_round_trip()

    def city_round_trip(self, *, visit: bool = False) -> bool:
        """Comparte la navegación con el refresco, sin alterar sus límites."""
        if not self.tap(self.config.go_home_point, "Go Home", delay=0 if visit else None):
            return False
        inside = self.require_map_visibility(
            False,
            "refresco_dentro_ciudad",
            attempts=self.config.fast_state_retries * 2,
            confirmations=2,
        )
        if inside is None:
            return False

        # Un aviso puede aparecer entre la captura de Kingdom y el toque.
        # Nunca repetir por tiempo: confirmar de nuevo la ciudad antes de salir.
        taps = 0
        city_reads = 0
        for attempt in range(self.config.fast_state_retries * 2):
            if self.stop_requested:
                return False
            if attempt:
                inside = self.capture("verificar_salida_ciudad")
            if self.vision.exterior_ready(inside):
                LOGGER.info("De vuelta en el mapa. Comprobando la marcha.")
                return True
            if taps < 2 and self.vision.kingdom_button_visible(inside):
                city_reads += 1
                if not taps or city_reads >= 2:
                    if visit and self.wait(random.randint(0, 80) / 1000):
                        return False
                    if not self.tap(self.config.go_home_point, "salir al mapa", delay=0):
                        return False
                    taps += 1
                    city_reads = 0
                    continue
            else:
                city_reads = 0
                if not taps and self.vision.city_pack_visible(inside):
                    LOGGER.info("Oferta de packs reconocida. Cerrando desde el margen exterior.")
                    if not self.tap(self.config.go_home_point, "cerrar oferta fuera del panel"):
                        return False
                    taps += 1
                    continue
            if self.wait(self.config.state_poll_interval):
                return False
        return self.wait_for_intervention(
            inside, "ciudad_sin_salida", "No se confirmó el regreso. Vuelve al mapa y pulsa Continuar.",
        ) and self.vision.exterior_ready(self.capture("mapa_tras_intervencion"))

    def pan_exterior(self) -> bool:
        """Solo se llama al confirmar Go Home y una marcha activa en el mapa."""
        end = (540 + random.choice((-80, 80)), 760)
        if not self.swipe((540, 760), end, 420, "desplazar mapa exterior"):
            return False
        return self.require_map_visibility(
            True, "mapa_tras_desplazamiento", attempts=self.config.fast_state_retries,
        ) is not None

    def wait_for_hunt_queue(self, *, own_march: bool = False) -> bool:
        """Espera el regreso de las tropas antes de iniciar otra busqueda."""
        started = time.perf_counter()
        clear_reads = 0
        active_capture_saved = False
        last_progress_log = -10.0
        non_map_since: float | None = None
        refreshes = 0
        next_refresh = self.config.queue_refresh_after
        activity = self._take_variation("city", "map") if own_march else None
        LOGGER.info(
            "Esperando que termine la marcha de caza (maximo %.0f s)",
            self.config.max_queue_wait,
        )

        while not self.stop_requested:
            image = self.adb.capture()
            self.verify_screen(image)
            active, timer_score, icon_score = self.vision.hunt_queue_status(image)
            elapsed = time.perf_counter() - started
            map_visible = self.vision.map_visible(image)

            if not map_visible:
                clear_reads = 0
                if non_map_since is None:
                    non_map_since = time.perf_counter()
                    self.save_debug(image, "cola_caza_fuera_del_mapa")
                elif time.perf_counter() - non_map_since >= 3.0:
                    LOGGER.warning(
                        "La cola quedo tapada por otra pantalla; se requiere recuperacion"
                    )
                    if not self.leave_known_screen_or_intervene(
                        image,
                        "espera de cola",
                    ):
                        return False
                    non_map_since = None
                if self.wait(self.config.queue_poll_interval):
                    self.stop_requested = True
                    return False
                continue
            non_map_since = None

            if active:
                clear_reads = 0
                if not active_capture_saved:
                    self.save_debug(image, "cola_caza_activa")
                    active_capture_saved = True
                if elapsed - last_progress_log >= 10.0:
                    LOGGER.info(
                        "Marcha ocupada: %.0f s | barra=%.3f icono=%.3f",
                        elapsed,
                        timer_score,
                        icon_score,
                    )
                    last_progress_log = elapsed
            else:
                # Da tiempo a que aparezcan los indicadores despues de tocar
                # Challenge. Asi una carga lenta no se interpreta como cola libre.
                if elapsed < self.config.queue_start_grace:
                    clear_reads = 0
                else:
                    clear_reads += 1
                    LOGGER.info(
                        "Posible cola libre %d/%d | barra=%.3f icono=%.3f",
                        clear_reads,
                        self.config.queue_clear_confirmations,
                        timer_score,
                        icon_score,
                    )
                    if clear_reads >= self.config.queue_clear_confirmations:
                        self.save_debug(image, "cola_caza_disponible")
                        LOGGER.info("Cola de caza disponible despues de %.1f s", elapsed)
                        return True

            if (
                active
                and elapsed >= next_refresh
                and refreshes < self.config.max_queue_refreshes
            ):
                refreshes += 1
                LOGGER.warning(
                    "Marcha activa durante %.0f s; refresco de ciudad %d/%d",
                    elapsed,
                    refreshes,
                    self.config.max_queue_refreshes,
                )
                if not self.refresh_city_view():
                    return False
                clear_reads = 0
                next_refresh = elapsed + self.config.queue_refresh_after
                continue

            if elapsed >= self.config.max_queue_wait:
                self.save_error(image, "cola_caza_timeout")
                LOGGER.error(
                    "La cola de caza siguio ocupada durante %.0f s; se detiene sin buscar otro monstruo",
                    elapsed,
                )
                self.stop_requested = True
                return False

            if activity and elapsed >= self.config.queue_start_grace:
                selected, activity = activity, None
                if (active and elapsed < 15 and elapsed + 10 < min(next_refresh, self.config.max_queue_wait)
                        and self.vision.exterior_ready(image)):
                    if selected == "city":
                        LOGGER.info("Visita a la ciudad durante la marcha activa")
                        completed = self.city_round_trip(visit=True)
                    else:
                        LOGGER.info("Movimiento del mapa exterior durante la marcha activa")
                        completed = self.pan_exterior()
                    if not completed:
                        return False
                    clear_reads = 0
                    continue

            if self.wait(self.config.queue_poll_interval):
                self.stop_requested = True
                return False

        return False

    def random_teleport(self, initial_image: np.ndarray | None = None) -> bool:
        # Solo se comparte la imagen de la decisión actual, antes del siguiente toque.
        if not self.config.fast_mode:
            initial_image = None
        if not self.config.teleport_from_bag:
            return self.random_teleport_from_city(initial_image)
        if self.teleports_done >= self.config.max_teleports:
            LOGGER.warning("Limite de teleports alcanzado: %d", self.config.max_teleports)
            self.stop_requested = True
            return False

        current = initial_image if initial_image is not None else self.capture("antes_teleport_items")
        if self.vision.classify(current) not in (ScreenState.MAP, ScreenState.MARCHING):
            if not self.leave_known_screen_or_intervene(
                current,
                "teleport",
            ):
                return False
            map_result = self.require_state(
                (ScreenState.MAP, ScreenState.MARCHING),
                "mapa_para_abrir_items",
                delay=self.config.state_poll_interval,
                attempts=self.config.fast_state_retries,
            )
            if map_result is None:
                return False
            current = map_result[0]

        bag = self.vision.find(
            current,
            "items_bag",
            self.config.items_bag_roi,
            threshold=0.70,
        )
        bag_point = bag.center if bag else self.config.items_bag_point
        if not self.tap(bag_point, "mochila de Items"):
            return False
        items_screen = self.require_state(
            (ScreenState.ITEMS_STORE, ScreenState.ITEMS_INVENTORY),
            "mochila_abierta",
            delay=self.config.state_poll_interval,
            attempts=self.config.fast_state_retries,
        )
        if items_screen is None:
            return False

        inventory_image = items_screen[0]
        if items_screen[1] is ScreenState.ITEMS_STORE:
            items_tab = self.vision.find(
                inventory_image,
                "items_tab_selected",
                self.config.items_tab_roi,
                threshold=0.55,
            )
            items_point = items_tab.center if items_tab else self.config.items_tab_point
            if not self.tap(items_point, "pestana Items"):
                return False
            inventory = self.require_state(
                ScreenState.ITEMS_INVENTORY,
                "pestana_items",
                delay=self.config.state_poll_interval,
                attempts=self.config.fast_state_retries,
            )
            if inventory is None:
                return False
            inventory_image = inventory[0]

        use = self.vision.random_teleport_inventory_use(inventory_image)
        if use is None:
            self.save_error(inventory_image, "random_teleport_no_visible")
            LOGGER.error(
                "Random Teleport no esta visible con un Use azul; se detiene sin hacer scroll ni comprar"
            )
            self.stop_requested = True
            return False
        LOGGER.info("Random Teleport reconocido; Use seguro en %s", use.center)
        if not self.tap(use.center, "Use Random Teleport desde Items"):
            return False

        notice = self.require_state(
            ScreenState.TELEPORT_CONFIRM,
            "aviso_confirmar_teleport",
            delay=self.config.state_poll_interval,
            attempts=self.config.fast_state_retries,
        )
        if notice is None:
            return False
        confirm = self.vision.find(
            notice[0],
            "teleport_confirm",
            self.config.teleport_confirm_roi,
            threshold=0.78,
        )
        confirm_point = confirm.center if confirm else self.config.teleport_confirm_point

        if not self.tap(confirm_point, "Confirm Random Teleport"):
            return False
        if self.require_state(
            (ScreenState.MAP, ScreenState.MARCHING),
            "mapa_tras_teleport",
            delay=self.config.state_poll_interval,
            attempts=self.config.fast_state_retries * 2,
        ) is None:
            return False
        self.teleports_done += 1
        LOGGER.info("Random Teleport confirmado: %d/%d", self.teleports_done, self.config.max_teleports)
        return True

    def random_teleport_from_city(self, initial_image: np.ndarray | None = None) -> bool:
        if self.teleports_done >= self.config.max_teleports:
            LOGGER.warning("Limite de teleports alcanzado: %d", self.config.max_teleports)
            self.stop_requested = True
            return False
        current = initial_image if initial_image is not None else self.capture("antes_teleport_ciudad")
        current_state = self.vision.classify(current)
        if current_state not in (ScreenState.MAP, ScreenState.MARCHING):
            if not self.leave_known_screen_or_intervene(current, "teleport ciudad"):
                return False
            map_result = self.require_state(
                (ScreenState.MAP, ScreenState.MARCHING),
                "mapa_para_teleport_ciudad",
                delay=self.config.state_poll_interval,
                attempts=self.config.fast_state_retries,
            )
            if map_result is None:
                return False
            current = map_result[0]

        marker = self.vision.find(
            current, "location_marker", self.config.location_marker_roi,
            threshold=0.72,
        )
        if marker is None:
            self.save_error(current, "marcador_ciudad_no_visible")
            LOGGER.error("No se reconocio el marcador para centrar My City")
            self.stop_requested = True
            return False
        if not self.tap(marker.center, "marcador para centrar My City"):
            return False

        city_label = None
        for attempt in range(self.config.fast_state_retries * 2):
            before_map = self.capture(f"ciudad_centrada_antes_teleport_{attempt + 1}")
            if self.vision.map_visible(before_map):
                city_label = self.vision.find(
                    before_map, "my_city_label", self.config.my_city_label_roi,
                    threshold=0.72,
                )
            if city_label is not None:
                break
            if self.wait(self.config.state_poll_interval):
                return False
        if city_label is None:
            self.save_error(before_map, "ciudad_no_centrada_para_teleport")
            LOGGER.error("No se confirmo My City despues de tocar el marcador")
            self.stop_requested = True
            return False
        city_point = (city_label.center[0], city_label.y - 130)
        if not self.tap(city_point, "abrir My City centrada"):
            return False

        button = None
        for attempt in range(self.config.fast_state_retries):
            popup = self.capture(f"opciones_ciudad_{attempt + 1}")
            button = self.vision.city_teleport_button(popup)
            if button is not None:
                break
            if self.wait(self.config.state_poll_interval):
                return False
        if button is None:
            self.save_error(popup, "random_teleport_ciudad_no_visible")
            LOGGER.error("No se reconocio el boton Random Teleport de la ciudad")
            self.stop_requested = True
            return False
        if not self.tap(button.center, "Random Teleport desde ciudad"):
            return False

        use = None
        for attempt in range(self.config.fast_state_retries):
            dialog = self.capture(f"random_teleport_ciudad_{attempt + 1}")
            use = self.vision.city_teleport_use(dialog)
            if use is not None:
                break
            if self.wait(self.config.state_poll_interval):
                return False
        if use is None:
            self.save_error(dialog, "use_random_teleport_ciudad_no_visible")
            LOGGER.error("No se reconocio el Use azul del Random Teleport de ciudad")
            self.stop_requested = True
            return False
        if not self.tap(use.center, "Use Random Teleport desde ciudad"):
            return False

        confirmed_notice = False
        for attempt in range(30):
            after = self.capture(f"despues_teleport_ciudad_{attempt + 1}")
            if self.vision.classify(after) is ScreenState.TELEPORT_CONFIRM:
                if confirmed_notice:
                    if self.wait(0.3):
                        return False
                    continue
                confirm = self.vision.find(
                    after, "teleport_confirm", self.config.teleport_confirm_roi,
                    threshold=0.78,
                )
                if confirm is None or not self.tap(confirm.center, "Confirm Random Teleport"):
                    return False
                confirmed_notice = True
                continue
            changed = np.mean(np.abs(
                after[350:1350, 150:930].astype(np.int16)
                - before_map[350:1350, 150:930].astype(np.int16)
            )) > 15.0
            dialog_still_open = self.vision.find(
                after, "city_teleport_title", (250, 650, 850, 950), threshold=0.65
            ) is not None
            clear_map = after[350:1350, 150:930].mean() >= (
                before_map[350:1350, 150:930].mean() * 0.7
            )
            if (
                self.vision.map_visible(after)
                and changed
                and clear_map
                and not dialog_still_open
                and not self.vision.city_teleport_button(after)
            ):
                self.teleports_done += 1
                LOGGER.info("Random Teleport de ciudad confirmado: %d/%d", self.teleports_done, self.config.max_teleports)
                return True
            if self.wait(0.3):
                return False
        self.save_error(after, "mapa_tras_teleport_ciudad_no_confirmado")
        LOGGER.error("No se confirmo el mapa despues del Random Teleport de ciudad")
        self.stop_requested = True
        return False

    def target_within_distance_limit(self, image: np.ndarray) -> bool:
        """Decide el filtro de distancia sin rechazar objetivos pegados a la ciudad.

        En objetivos muy cercanos el juego puede no mostrar una etiqueta KM
        legible. Ese caso se considera cercano; sólo una lectura numérica mayor
        que el límite provoca rechazo y Random Teleport.
        """
        if self.config.max_distance_km is None:
            return True

        distance_km, distance_text = self.vision.monster_distance_km(image)
        if distance_km is None:
            LOGGER.warning(
                "No se pudo leer la distancia del objetivo (OCR=%r); "
                "se asume que está cerca y se continúa la caza",
                distance_text,
            )
            return True

        LOGGER.info(
            "Distancia del objetivo: %d km (limite=%d km)",
            distance_km,
            self.config.max_distance_km,
        )
        if distance_km > self.config.max_distance_km:
            self.distance_rejections += 1
            return False
        return True

    def run(self, adb_verified: bool = False) -> int:
        if not adb_verified:
            self.adb.verify()

        if not self.live:
            image = self.capture("dry_run")
            LOGGER.info("DRY-RUN: estado actual=%s", self.vision.classify(image).value)
            LOGGER.info("Usa --live para habilitar taps; no se modifico el juego")
            return 0

        if not self.load_hunt_registry():
            LOGGER.error("Se detiene antes de hacer taps para no perder el historial de caza")
            return 2

        if self.daily_goal_reached:
            LOGGER.info(
                "Meta diaria ya alcanzada: nivel=%d, monstruos=%d/%d",
                self.config.monster_level,
                self.daily_monsters_today,
                self.config.daily_monster_goal,
            )
            return 0

        self.clock.resume()
        try:
            if not self.config.fast_mode:
                return self._hunt_loop()
            self.adb.start_taps()
            with ThreadPoolExecutor(max_workers=1, thread_name_prefix="nombre") as ocr:
                return self._hunt_loop(ocr)
        finally:
            self.clock.pause()
            LOGGER.info("Tiempo activo de caza: %s", clock_text(self.clock.seconds))
            if self.config.fast_mode:
                self.adb.close()

    def _hunt_loop(self, ocr: ThreadPoolExecutor | None = None) -> int:
        LOGGER.info("Modo de sesión: %s", "Rápido" if self.config.fast_mode else "Clásico")
        LOGGER.info("Lanzas por marcha: %d | Tope de teleports: %d",
                    self.config.spears_per_attack, self.config.max_teleports)
        LOGGER.info(
            "Configuracion de caza: nivel=%d, marchas_por_monstruo=%d, modo=%s, "
            "distancia_maxima=%s, meta_diaria=%s, teleport=%s",
            self.config.monster_level,
            self.config.attacks_per_monster,
            ("caballeria_y_catapultas" if self.config.cavalry_catapults_only
             else "solo_catapultas" if self.config.catapults_only
             else "todos_los_monstruos"),
            (
                f"{self.config.max_distance_km} km"
                if self.config.max_distance_km is not None
                else "sin_filtro"
            ),
            self.config.daily_monster_goal or "sin_meta",
            "bolsa" if self.config.teleport_from_bag else "ciudad",
        )
        while (
            self.hunts_done < self.config.max_hunts
            and self.searches_done < self.config.max_searches
            and not self.daily_goal_reached
            and not self.stop_requested
        ):
            if not self.open_search():
                break
            search_result = self.search_monster()
            if search_result is None:
                break
            if search_result[0] is SearchOutcome.NO_RESULTS:
                LOGGER.info("Sin resultados en el radar; se intentara Random Teleport")
                if not self.random_teleport(search_result[1]):
                    break
                continue
            if not self.target_within_distance_limit(search_result[1]):
                LOGGER.info(
                    "Objetivo demasiado lejano; se intentara Random Teleport"
                )
                if not self.random_teleport(search_result[1]):
                    break
                continue
            info = self.open_monster()
            if info is None:
                break

            is_good, fear_score, restraint_score = self.vision.catapult_fear(info)
            cavalry_good, cavalry_score = self.vision.cavalry_fear(info)
            should_attack = self.target_matches(is_good, cavalry_good)
            if ocr is None:
                monster_name = self.vision.monster_name(info)
            else:
                monster_name = "pendiente" if should_attack else "omitido"
            LOGGER.info(
                "Monstruo=%s | catapulta fear=%.3f restraint=%.3f | "
                "caballeria fear=%.3f | modo=%s | decision=%s",
                monster_name,
                fear_score,
                restraint_score,
                cavalry_score,
                ("caballeria_y_catapultas" if self.config.cavalry_catapults_only
                 else "solo_catapultas" if self.config.catapults_only else "todos"),
                "ATACAR" if should_attack else "TELEPORT",
            )
            if should_attack:
                name = ocr.submit(self.vision.monster_name, info) if ocr else monster_name
                if not self.attack(name):
                    if self.restart_search_requested and not self.stop_requested:
                        self.restart_search_requested = False
                        LOGGER.info("Reiniciando el ciclo de caza desde el mapa")
                        continue
                    break
                if (
                    self.hunts_done < self.config.max_hunts
                    and not self.daily_goal_reached
                    and not self.wait_for_hunt_queue(own_march=True)
                ):
                    break
            elif not self.random_teleport(info):
                break

        LOGGER.info("Lanzas estimadas de sesión: %d | Promedio por baja: %s",
                    self.session_spears, f"{self.mean_hunt_seconds:.1f} s" if self.mean_hunt_seconds else "—")
        LOGGER.info(
            "Resumen: ataques_enviados=%d, monstruos_sesion=%d, "
            "ataques_historicos=%d, monstruos_historicos=%d, teleports=%d, "
            "rechazos_distancia=%d, busquedas=%d, items_spear_usados=%d, "
            "meta_diaria=%d/%s",
            self.hunts_done,
            self.monsters_done,
            self.historical_hunts,
            self.historical_monsters,
            self.teleports_done,
            self.distance_rejections,
            self.searches_done,
            self.spear_items_used,
            self.daily_monsters_today,
            self.config.daily_monster_goal or "sin_meta",
        )
        if self.stop_requested:
            return 1
        if self.hunts_done >= self.config.max_hunts:
            return 0
        if self.daily_goal_reached:
            LOGGER.info(
                "Meta diaria alcanzada: nivel=%d, monstruos=%d/%d",
                self.config.monster_level,
                self.daily_monsters_today,
                self.config.daily_monster_goal,
            )
            return 0
        if self.searches_done >= self.config.max_searches:
            LOGGER.warning("Se alcanzo el limite de busquedas sin completar la caza")
            return 1
        return 1



def configure_logging() -> None:
    HUNT_LOG_DIR.mkdir(exist_ok=True)
    handlers: list[logging.Handler] = [
        RotatingFileHandler(
            HUNT_LOG_DIR / "hunt_agent.log", maxBytes=5 * 1024 * 1024,
            backupCount=2, encoding="utf-8",
        )
    ]
    if sys.stdout is not None:
        handlers.insert(0, logging.StreamHandler(sys.stdout))
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=handlers,
    )


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Agente seguro para cazar monstruos")
    parser.add_argument("--version", action="version", version=f"Hunt Agent {VERSION}")
    parser.add_argument("--adb-port", type=int, help="puerto ADB de la instancia local")
    parser.add_argument("--no-captures", action="store_true",
                        help="desactivar capturas automáticas, incluso con --debug")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="capturar y reconocer sin hacer taps")
    mode.add_argument("--live", action="store_true", help="habilitar acciones reales en BlueStacks")
    mode.add_argument(
        "--benchmark-captures", type=int, metavar="N",
        help="comparar N capturas PNG y RAW sin enviar toques",
    )
    parser.add_argument("--fast", action="store_true", help="usar captura RAW y ataques rápidos")
    parser.add_argument("--randomize-actions", action="store_true",
                        help="variar ocasionalmente un toque de búsqueda hasta 3 px por eje")
    parser.add_argument("--vary-formation", action="store_true",
                        help="añadir ocasionalmente hasta 80 ms al abrir la formación")
    parser.add_argument("--visit-city", action="store_true",
                        help="visitar ocasionalmente la ciudad durante las marchas propias")
    parser.add_argument("--pan-map", action="store_true",
                        help="desplazar ocasionalmente el mapa exterior durante las marchas propias")
    parser.add_argument("--analyze", type=Path, help="analizar una captura sin usar ADB")
    parser.add_argument("--check-assets", action="store_true", help="validar referencias y salir")
    parser.add_argument("--max-hunts", type=int, default=CONFIG.max_hunts)
    parser.add_argument("--max-teleports", type=int, help="límite de RTP, 0 los desactiva")
    parser.add_argument("--hits-per-monster", type=int, help="golpes por monstruo para la meta")
    parser.add_argument("--spear-cost", type=int, help="lanzas por marcha, 0 omite la estimación")
    parser.add_argument(
        "--teleport-from-bag", action="store_true",
        help="usar Random Teleport desde Items en vez del boton de la ciudad",
    )
    parser.add_argument("--max-searches", type=int, default=CONFIG.max_searches)
    parser.add_argument(
        "--daily-goal",
        type=int,
        default=CONFIG.daily_monster_goal,
        help="meta diaria de monstruos del nivel elegido; 0 la desactiva",
    )
    parser.add_argument(
        "--monster-level",
        type=int,
        choices=tuple(ATTACKS_PER_MONSTER),
        help="nivel del radar entre 1 y 6",
    )
    parser.add_argument(
        "--max-distance-km",
        type=int,
        help="distancia maxima; 0 desactiva el filtro",
    )
    monster_mode = parser.add_mutually_exclusive_group()
    monster_mode.add_argument(
        "--catapults-only",
        dest="catapults_only",
        action="store_true",
        help="atacar solo monstruos aptos para catapultas",
    )
    monster_mode.add_argument(
        "--cavalry-catapults-only",
        action="store_true",
        help="atacar solo monstruos con caballeria y catapultas en fear",
    )
    monster_mode.add_argument(
        "--all-monsters",
        dest="catapults_only",
        action="store_false",
        help="atacar ambos tipos y teleportar solo cuando el radar este vacio",
    )
    parser.set_defaults(catapults_only=None)
    parser.add_argument("--catapult-threshold", type=float, default=CONFIG.catapult_threshold)
    parser.add_argument(
        "--action-delay",
        type=float,
        default=CONFIG.action_delay,
        help="pausa corta despues de cada toque",
    )
    parser.add_argument(
        "--monster-ready-delay",
        type=float,
        default=CONFIG.monster_ready_delay,
        help="margen adicional antes de tocar el monstruo encontrado",
    )
    parser.add_argument(
        "--queue-poll",
        type=float,
        default=CONFIG.queue_poll_interval,
        help="segundos entre comprobaciones de la cola de caza",
    )
    parser.add_argument(
        "--queue-refresh-after",
        type=float,
        default=CONFIG.queue_refresh_after,
        help="segundos de marcha activa antes de refrescar entrando a la ciudad",
    )
    parser.add_argument(
        "--max-queue-wait",
        type=float,
        default=CONFIG.max_queue_wait,
        help="espera maxima en segundos para que regresen las tropas",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="conservar las últimas 20 capturas de depuración además de 10 errores",
    )
    return parser




def analyze_file(agent: HuntAgent, path: Path) -> int:
    image = cv2.imread(str(path.resolve()), cv2.IMREAD_COLOR)
    if image is None:
        LOGGER.error("No se pudo leer: %s", path)
        return 2
    agent.verify_screen(image)
    state = agent.vision.classify(image)
    LOGGER.info("%s => %s", path.name, state.value)
    no_results, notice_score = agent.vision.no_monsters_visible(image)
    if no_results:
        LOGGER.info("Radar sin resultados | aviso=%.3f", notice_score)
    else:
        distance_km, distance_text = agent.vision.monster_distance_km(image)
        if distance_km is not None:
            LOGGER.info("Distancia del objetivo=%d km | OCR=%r", distance_km, distance_text)
    if state is ScreenState.MONSTER_INFO:
        good, fear_score, restraint_score = agent.vision.catapult_fear(image)
        cavalry_good, cavalry_score = agent.vision.cavalry_fear(image)
        LOGGER.info(
            "Monstruo=%s | catapulta fear=%.3f restraint=%.3f | "
            "caballeria fear=%.3f | decision=%s",
            agent.vision.monster_name(image),
            fear_score,
            restraint_score,
            cavalry_score,
            "ATACAR" if agent.target_matches(good, cavalry_good) else "TELEPORT",
        )
    return 0


def main() -> int:
    args = create_parser().parse_args()
    configure_logging()
    if args.adb_port is not None and not 1 <= args.adb_port <= 65535:
        LOGGER.error("Puerto ADB inválido")
        return 2
    if args.benchmark_captures is not None:
        if args.benchmark_captures < 1 or args.analyze or args.check_assets:
            LOGGER.error("Usa --benchmark-captures con un número positivo como única operación")
            return 2
        try:
            cfg = replace(CONFIG, device=f"127.0.0.1:{args.adb_port}") if args.adb_port else CONFIG
            AdbController(cfg).benchmark_captures(args.benchmark_captures)
        except (RuntimeError, OSError) as exc:
            LOGGER.error("No se completó la medición: %s", exc)
            return 2
        return 0
    if not (0.0 <= args.catapult_threshold <= 1.0):
        LOGGER.error("catapult-threshold debe estar entre 0 y 1")
        return 2
    if min(
        args.max_hunts,
        args.max_teleports or 0,
        args.spear_cost or 0,
        args.max_searches,
        args.daily_goal,
    ) < 0:
        LOGGER.error("Los limites no pueden ser negativos")
        return 2
    if args.hits_per_monster is not None and args.hits_per_monster < 1:
        LOGGER.error("Los golpes por monstruo deben ser positivos")
        return 2
    if args.max_distance_km is not None and args.max_distance_km < 0:
        LOGGER.error("max-distance-km no puede ser negativo")
        return 2
    if args.action_delay < 0 or args.monster_ready_delay < 0:
        LOGGER.error("action-delay y monster-ready-delay no pueden ser negativos")
        return 2
    if min(args.queue_poll, args.queue_refresh_after, args.max_queue_wait) <= 0:
        LOGGER.error(
            "queue-poll, queue-refresh-after y max-queue-wait deben ser mayores que cero"
        )
        return 2

    interactive_live = args.live and not args.check_assets and args.analyze is None
    if interactive_live:
        CaptureStore(CONFIG.captures_dir).clean()
    needs_dialog = args.monster_level is None or (
        args.catapults_only is None and not args.cavalry_catapults_only
    )
    if interactive_live and needs_dialog:
        from hunt_gui import run_control_panel

        return run_control_panel(args, HuntAgent)
    elif interactive_live:
        settings = LiveSettings(
            monster_level=args.monster_level,
            catapults_only=args.catapults_only,
            max_distance_km=args.max_distance_km or None,
            cavalry_catapults_only=args.cavalry_catapults_only,
            teleport_from_bag=args.teleport_from_bag,
            fast_mode=args.fast,
            randomize_actions=args.randomize_actions,
            vary_formation=args.vary_formation,
            visit_city=args.visit_city,
            pan_map=args.pan_map,
            hits_per_monster=args.hits_per_monster,
            spear_cost=args.spear_cost,
        )
    else:
        settings = LiveSettings(
            monster_level=args.monster_level or CONFIG.monster_level,
            catapults_only=(
                CONFIG.catapults_only
                if args.catapults_only is None
                else args.catapults_only
            ),
            max_distance_km=args.max_distance_km or None,
            cavalry_catapults_only=args.cavalry_catapults_only,
            teleport_from_bag=args.teleport_from_bag,
            fast_mode=args.fast,
            randomize_actions=args.randomize_actions,
            vary_formation=args.vary_formation,
            visit_city=args.visit_city,
            pan_map=args.pan_map,
            hits_per_monster=args.hits_per_monster,
            spear_cost=args.spear_cost,
        )

    config = build_config(args, settings)
    agent = HuntAgent(config, live=args.live, debug=args.debug)
    if not agent.check_assets():
        return 2
    if args.check_assets:
        return 0
    if args.analyze is not None:
        return analyze_file(agent, args.analyze)
    try:
        return agent.run()
    except (RuntimeError, OSError) as exc:
        LOGGER.error("No se pudo ejecutar la sesión: %s", exc)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
