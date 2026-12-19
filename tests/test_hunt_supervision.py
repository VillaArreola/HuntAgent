from __future__ import annotations

import tempfile
import threading
import time
import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np

from hunt_agent import HuntAgent
from hunt_config import CONFIG
from hunt_models import Match, ScreenState


class HuntSupervisionTests(unittest.TestCase):
    def test_owned_50k_spear_confirms_quantity_before_counting_item(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config = replace(
                CONFIG,
                error_registry_path=Path(directory) / "errores.csv",
                captures_dir=Path(directory) / "capturas",
            )
            agent = HuntAgent(config, live=True, debug=False)
            image = np.zeros(
                (config.screen_height, config.screen_width, 3),
                dtype=np.uint8,
            )

            class SpearVision:
                @staticmethod
                def find(*args, **kwargs):
                    return None

                @staticmethod
                def spear_inventory_warning_visible(current: np.ndarray) -> bool:
                    return False

                @staticmethod
                def spear_50k_visible(current: np.ndarray) -> bool:
                    return True

                @staticmethod
                def spear_50k_use_button(current: np.ndarray) -> Match:
                    return Match("spear_use_button", 1.0, 850, 1700, 80, 50)

            agent.vision = SpearVision()  # type: ignore[assignment]
            states = iter(
                (
                    (image, ScreenState.SPEAR_INVENTORY),
                    (image, ScreenState.NO_SPEARS_WARNING),
                    (image, ScreenState.SPEAR_INVENTORY),
                    (image, ScreenState.MONSTER_INFO),
                )
            )
            tapped_labels: list[str] = []
            agent.require_state = lambda *args, **kwargs: next(states)  # type: ignore[method-assign]
            agent.tap = lambda point, label: not tapped_labels.append(label)  # type: ignore[method-assign]
            agent.back = lambda label: True  # type: ignore[method-assign]

            self.assertTrue(agent.replenish_war_spears(image))
            self.assertIn("Confirmar cantidad: 1 War spear x50000", tapped_labels)
            self.assertEqual(agent.spear_items_used, 1)

    def test_map_during_spear_recovery_requests_a_fresh_search(self) -> None:
        config = replace(CONFIG)
        agent = HuntAgent(config, live=True, debug=False)
        image = np.zeros(
            (config.screen_height, config.screen_width, 3),
            dtype=np.uint8,
        )

        class SpearVision:
            @staticmethod
            def find(*args, **kwargs):
                return None

            @staticmethod
            def spear_inventory_warning_visible(current: np.ndarray) -> bool:
                return False

            @staticmethod
            def spear_50k_visible(current: np.ndarray) -> bool:
                return True

            @staticmethod
            def spear_50k_use_button(current: np.ndarray) -> Match:
                return Match("spear_use_button", 1.0, 850, 1700, 80, 50)

        agent.vision = SpearVision()  # type: ignore[assignment]
        states = iter(
            (
                (image, ScreenState.SPEAR_INVENTORY),
                (image, ScreenState.MAP),
            )
        )
        agent.require_state = lambda *args, **kwargs: next(states)  # type: ignore[method-assign]
        agent.tap = lambda point, label: True  # type: ignore[method-assign]

        self.assertFalse(agent.replenish_war_spears(image))
        self.assertTrue(agent.restart_search_requested)
        self.assertFalse(agent.stop_requested)
        self.assertEqual(agent.spear_items_used, 0)

    def test_unknown_distance_is_treated_as_nearby(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config = replace(
                CONFIG,
                error_registry_path=Path(directory) / "errores.csv",
                captures_dir=Path(directory) / "capturas",
                max_distance_km=10,
            )
            agent = HuntAgent(config, live=False, debug=False)

            class UnreadableDistanceVision:
                @staticmethod
                def monster_distance_km(image: np.ndarray) -> tuple[None, str]:
                    return None, "'' | 'SS'"

            agent.vision = UnreadableDistanceVision()  # type: ignore[assignment]
            image = np.zeros(
                (config.screen_height, config.screen_width, 3),
                dtype=np.uint8,
            )

            self.assertTrue(agent.target_within_distance_limit(image))
            self.assertFalse(agent.stop_requested)
            self.assertEqual(agent.distance_rejections, 0)

    def test_readable_distance_over_limit_is_still_rejected(self) -> None:
        config = replace(CONFIG, max_distance_km=10)
        agent = HuntAgent(config, live=False, debug=False)

        class FarDistanceVision:
            @staticmethod
            def monster_distance_km(image: np.ndarray) -> tuple[int, str]:
                return 18, "KM 18"

        agent.vision = FarDistanceVision()  # type: ignore[assignment]
        image = np.zeros(
            (config.screen_height, config.screen_width, 3),
            dtype=np.uint8,
        )

        self.assertFalse(agent.target_within_distance_limit(image))
        self.assertEqual(agent.distance_rejections, 1)

    def test_daily_goal_is_counted_by_selected_level(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config = replace(
                CONFIG,
                hunt_registry_path=Path(directory) / "caza.csv",
                error_registry_path=Path(directory) / "errores.csv",
                captures_dir=Path(directory) / "capturas",
                monster_level=4,
                daily_monster_goal=1,
            )
            agent = HuntAgent(config, live=False, debug=False)
            self.assertTrue(agent.load_hunt_registry())
            agent.hunts_done = 1
            self.assertTrue(agent.record_hunt_attack("Cerberus"))
            self.assertFalse(agent.daily_goal_reached)
            agent.hunts_done = 2
            self.assertTrue(agent.record_hunt_attack("Cerberus"))
            self.assertTrue(agent.daily_goal_reached)
            self.assertEqual(agent.daily_monsters_today, 1)

    def test_unknown_screen_waits_for_manual_continue(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config = replace(
                CONFIG,
                error_registry_path=Path(directory) / "errores.csv",
                captures_dir=Path(directory) / "capturas",
            )
            agent = HuntAgent(config, live=True, debug=False)
            agent.interactive_recovery = True
            image = np.zeros(
                (config.screen_height, config.screen_width, 3),
                dtype=np.uint8,
            )
            result: list[bool] = []
            worker = threading.Thread(
                target=lambda: result.append(
                    agent.wait_for_intervention(
                        image,
                        "pantalla_desconocida",
                        "Se necesita revision manual",
                    )
                )
            )
            worker.start()
            deadline = time.time() + 2
            while not agent.intervention_requested and time.time() < deadline:
                time.sleep(0.01)
            self.assertTrue(agent.intervention_requested)
            agent.resume_after_intervention()
            worker.join(timeout=2)

            self.assertFalse(worker.is_alive())
            self.assertEqual(result, [True])
            self.assertEqual(len(agent.error_registry.load_recent()), 1)

    def test_reached_daily_goal_stops_before_any_game_action(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config = replace(
                CONFIG,
                hunt_registry_path=Path(directory) / "caza.csv",
                error_registry_path=Path(directory) / "errores.csv",
                captures_dir=Path(directory) / "capturas",
                monster_level=3,
                daily_monster_goal=1,
            )
            recorder = HuntAgent(config, live=False, debug=False)
            self.assertTrue(recorder.load_hunt_registry())
            recorder.hunts_done = 1
            self.assertTrue(recorder.record_hunt_attack("Calisto"))

            agent = HuntAgent(config, live=True, debug=False)

            class ForbiddenAdb:
                def __getattr__(self, name: str) -> object:
                    raise AssertionError(f"ADB no debio usarse: {name}")

            agent.adb = ForbiddenAdb()  # type: ignore[assignment]
            self.assertEqual(agent.run(adb_verified=True), 0)
            self.assertEqual(agent.hunts_done, 0)


if __name__ == "__main__":
    unittest.main()
