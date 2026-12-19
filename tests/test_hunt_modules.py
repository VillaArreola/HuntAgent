from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from argparse import Namespace
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytesseract.pytesseract as tesseract_runtime
import numpy as np

from hunt_adb import AdbController
from hunt_agent import HuntAgent
from hunt_config import CONFIG
from hunt_models import LiveSettings, Match, ScreenState
from hunt_gui import DAILY_GOAL_RUN_LIMIT, effective_run_limits
from hunt_process import WINDOWS_NO_WINDOW, hidden_subprocess_kwargs
from hunt_settings import build_config
from hunt_vision import Vision
from frames import scenes


class HuntModuleTests(unittest.TestCase):
    def test_map_can_be_confirmed_by_go_home_when_search_icon_changes(self) -> None:
        vision = Vision(CONFIG)
        image = np.zeros((CONFIG.screen_height, CONFIG.screen_width, 3), dtype=np.uint8)

        def find_anchor(current, name, roi=None, threshold=None):
            if name == "go_home_label":
                return Match(name, 0.77, 20, 1840, 100, 40)
            return None

        with patch.object(vision, "find", side_effect=find_anchor):
            self.assertTrue(vision.map_visible(image))

    def test_city_interior_bag_does_not_count_as_map(self) -> None:
        vision = Vision(CONFIG)
        image = np.zeros((CONFIG.screen_height, CONFIG.screen_width, 3), dtype=np.uint8)

        def find_anchor(current, name, roi=None, threshold=None):
            if name == "items_bag":
                return Match(name, 0.96, 785, 1545, 125, 130)
            return None

        with patch.object(vision, "find", side_effect=find_anchor):
            self.assertFalse(vision.map_visible(image))

    def test_match_center(self) -> None:
        match = Match("objetivo", 0.9, 10, 20, 8, 6)
        self.assertEqual(match.center, (14, 23))

    def test_build_config_applies_panel_values(self) -> None:
        args = Namespace(
            max_hunts=10,
            max_teleports=3,
            max_searches=30,
            catapult_threshold=0.72,
            action_delay=0.25,
            monster_ready_delay=0.75,
            queue_poll=0.5,
            queue_refresh_after=120.0,
            max_queue_wait=900.0,
            daily_goal=0,
        )
        config = build_config(
            args,
            LiveSettings(4, False, 20),
            max_hunts=250,
            max_teleports=12,
            daily_goal=250,
        )
        self.assertEqual(config.monster_level, 4)
        self.assertFalse(config.catapults_only)
        self.assertEqual(config.max_distance_km, 20)
        self.assertEqual(config.max_hunts, 250)
        self.assertEqual(config.max_teleports, 12)
        self.assertEqual(config.daily_monster_goal, 250)
        cavalry_config = build_config(
            args,
            LiveSettings(3, False, None, cavalry_catapults_only=True),
        )
        self.assertTrue(cavalry_config.cavalry_catapults_only)
        self.assertFalse(cavalry_config.catapults_only)
        self.assertFalse(cavalry_config.teleport_from_bag)

    def test_city_teleport_controls_require_popup_and_use(self) -> None:
        import cv2

        vision = Vision(CONFIG)
        self.assertEqual(vision.load(), [])
        popup = np.zeros((80, 300, 3), np.uint8)
        for name, x in (("city_teleport_button", 0), ("city_enter_button", 160)):
            icon = vision.templates[name]
            h, w = icon.shape[:2]
            popup[:h, x:x+w] = icon
        doubled = cv2.resize(popup, None, fx=2, fy=2)
        frame = np.zeros((CONFIG.screen_height, CONFIG.screen_width, 3), dtype=np.uint8)
        frame[500:500 + doubled.shape[0], 150:150 + doubled.shape[1]] = doubled
        self.assertIsNotNone(vision.city_teleport_button(frame))
        self.assertIsNone(vision.city_teleport_button(scenes(vision)["base"]))
        self.assertIsNotNone(
            vision.city_teleport_use(scenes(vision)["city_teleport_dialog"])
        )

    def test_city_centering_uses_location_marker_and_my_city_label(self) -> None:
        vision = Vision(CONFIG)
        self.assertEqual(vision.load(), [])
        image = scenes(vision)["base"]
        marker = vision.find(image, "location_marker", CONFIG.location_marker_roi)
        city = vision.find(image, "my_city_label", CONFIG.my_city_label_roi)
        self.assertIsNotNone(marker)
        self.assertIsNotNone(city)

    def test_bag_rtp_rejects_other_item_even_with_blue_use(self) -> None:
        vision = Vision(CONFIG)
        self.assertEqual(vision.load(), [])
        inventory = scenes(vision)["items_inventory"]
        with patch("hunt_vision.pytesseract.image_to_string",
                   side_effect=["Random Teleport", "Own 2"]):
            self.assertIsNotNone(vision.random_teleport_inventory_use(inventory))
        other_item = inventory.copy()
        other_item[1590:1700, 50:720] = inventory[380:490, 50:720]
        self.assertIsNone(vision.random_teleport_inventory_use(other_item))

    def test_city_teleport_stops_before_button_when_popup_is_unknown(self) -> None:
        agent = HuntAgent(CONFIG, live=True, debug=False)
        image = np.zeros((CONFIG.screen_height, CONFIG.screen_width, 3), dtype=np.uint8)

        def find_anchor(current, name, roi=None, threshold=None):
            if name == "location_marker":
                return Match(name, 0.97, 310, 1425, 95, 100)
            if name == "my_city_label":
                return Match(name, 0.84, 480, 1030, 130, 43)
            return None

        with (
            patch.object(agent, "capture", return_value=image),
            patch.object(agent.vision, "map_visible", return_value=True),
            patch.object(agent.vision, "classify", return_value=ScreenState.MAP),
            patch.object(agent.vision, "find", side_effect=find_anchor),
            patch.object(agent, "refresh_city_view") as refresh,
            patch.object(agent.vision, "city_teleport_button", return_value=None),
            patch.object(agent, "tap", return_value=True) as tap,
            patch.object(agent, "wait", return_value=False),
            patch.object(agent, "save_error"),
        ):
            self.assertFalse(agent.random_teleport_from_city())
        self.assertEqual(
            [call.args for call in tap.call_args_list],
            [
                ((357, 1475), "marcador para centrar My City"),
                ((545, 900), "abrir My City centrada"),
            ],
        )
        refresh.assert_not_called()
        self.assertTrue(agent.stop_requested)

    def test_city_teleport_closes_confirmed_monster_info_before_marker(self) -> None:
        agent = HuntAgent(CONFIG, live=True, debug=False)
        info = np.zeros((CONFIG.screen_height, CONFIG.screen_width, 3), dtype=np.uint8)
        events: list[str] = []

        def find_anchor(current, name, roi=None, threshold=None):
            if name == "location_marker":
                events.append("marker")
                return None
            return None

        with (
            patch.object(agent, "capture", return_value=info),
            patch.object(agent.vision, "classify", return_value=ScreenState.MONSTER_INFO),
            patch.object(agent, "back", side_effect=lambda label: events.append("back") or True),
            patch.object(agent, "require_state", return_value=(info, ScreenState.MAP)),
            patch.object(agent.vision, "find", side_effect=find_anchor),
            patch.object(agent, "save_error"),
        ):
            self.assertFalse(agent.random_teleport_from_city())
        self.assertEqual(events, ["back", "marker"])

    def test_cavalry_catapult_filter_requires_both_fear_icons(self) -> None:
        agent = HuntAgent(
            replace(CONFIG, catapults_only=False, cavalry_catapults_only=True),
            live=False,
            debug=False,
        )
        self.assertTrue(agent.target_matches(True, True))
        self.assertFalse(agent.target_matches(True, False))
        self.assertFalse(agent.target_matches(False, True))

    def test_cavalry_reference_detects_the_reference_monster(self) -> None:
        vision = Vision(CONFIG)
        self.assertEqual(vision.load(), [])
        good = scenes(vision)["cerberus_info"]
        bad = scenes(vision)["monster_info"]
        self.assertTrue(vision.catapult_fear(good)[0])
        self.assertTrue(vision.cavalry_fear(good)[0])
        self.assertFalse(vision.cavalry_fear(bad)[0])
        infantry_with_catapult = bad.copy()
        infantry_with_catapult[627:694, 620:685] = good[627:694, 620:685]
        self.assertTrue(vision.catapult_fear(infantry_with_catapult)[0])
        self.assertFalse(vision.cavalry_fear(infantry_with_catapult)[0])

    def test_daily_goal_disables_manual_hunt_and_search_limits(self) -> None:
        self.assertEqual(
            effective_run_limits(250, 600, 30),
            (DAILY_GOAL_RUN_LIMIT, DAILY_GOAL_RUN_LIMIT),
        )
        self.assertEqual(effective_run_limits(0, 600, 30), (600, 30))

    @unittest.skipUnless(sys.platform == "win32", "especifico de Windows")
    def test_auxiliary_processes_are_hidden(self) -> None:
        expected = subprocess.CREATE_NO_WINDOW
        self.assertEqual(WINDOWS_NO_WINDOW, expected)
        self.assertEqual(hidden_subprocess_kwargs()["creationflags"], expected)
        self.assertEqual(tesseract_runtime.subprocess_args()["creationflags"], expected)

    @unittest.skipUnless(sys.platform == "win32", "especifico de Windows")
    def test_adb_commands_use_no_window_flag(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            adb_path = Path(directory) / "HD-Adb.exe"
            adb_path.touch()
            controller = AdbController(replace(CONFIG, adb_path=adb_path))
            completed = subprocess.CompletedProcess(
                [str(adb_path)],
                0,
                stdout=b"device\n",
                stderr=b"",
            )
            with patch("hunt_adb.subprocess.run", return_value=completed) as run:
                controller.run("get-state")
                controller.connect()

            self.assertEqual(run.call_count, 2)
            for call in run.call_args_list:
                self.assertEqual(
                    call.kwargs["creationflags"],
                    subprocess.CREATE_NO_WINDOW,
                )


if __name__ == "__main__":
    unittest.main()
