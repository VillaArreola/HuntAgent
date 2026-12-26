"""Regresiones de V3 sin tocar BlueStacks ni escribir en el historial real."""

import struct
import subprocess
import tempfile
import unittest

from frames import scenes
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, call, patch

import numpy as np

from hunt_adb import AdbController
from hunt_agent import HuntAgent, create_parser
from hunt_config import CONFIG
from hunt_models import ScreenState as State
from hunt_vision import Vision


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.adb = AdbController(replace(CONFIG, fast_mode=True, screen_width=2, screen_height=1))

    def test_raw_headers_and_channel_order(self):
        for extra in (b"", bytes(4)):
            data = struct.pack("<III", 2, 1, 1) + extra + bytes([1, 2, 3, 255, 4, 5, 6, 255])
            np.testing.assert_array_equal(self.adb.decode_raw(data), [[[3, 2, 1], [6, 5, 4]]])

    def test_bad_raw_falls_back_once(self):
        for invalid in (b"", struct.pack("<III", 2, 1, 2) + bytes(12),
                        struct.pack("<III", 1, 2, 1) + bytes(12)):
            with self.assertRaises(ValueError):
                self.adb.decode_raw(invalid)
        with patch.object(self.adb, "run", return_value=Mock(stdout=b"bad")) as raw, \
                patch.object(self.adb, "capture") as png:
            for _ in range(2):
                self.assertIs(self.adb.capture_action(), png.return_value)
            raw.assert_called_once()
            self.assertEqual(png.call_count, 2)

    def test_no_duplicate_tap_on_timeout(self):
        with patch("hunt_adb.TapShell", side_effect=OSError("sin shell")), \
                patch("hunt_adb.subprocess.run", side_effect=subprocess.TimeoutExpired("adb", 1)) as run:
            self.adb.start_taps()
            with self.assertRaises(RuntimeError):
                self.adb.tap((10, 20))
            run.assert_called_once()

    def test_ambiguous_ack_stops_without_replay(self):
        self.adb.shell = Mock()
        self.adb.shell.tap.side_effect = RuntimeError("timeout")
        with patch.object(self.adb, "run") as run, self.assertRaises(RuntimeError):
            self.adb.tap((10, 20))
        run.assert_not_called()
        self.adb.shell.tap.assert_called_once_with(10, 20)


class RapidTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vision = Vision(CONFIG)
        assert not cls.vision.load()
        cls.images = scenes(cls.vision)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.config = replace(
            CONFIG, fast_mode=True, max_hunts=1, fast_state_retries=2,
            hunt_registry_path=root / "registro.csv", error_registry_path=root / "errores.csv",
            captures_dir=root, max_distance_km=20,
        )

    def agent(self, frames, **changes):
        agent = HuntAgent(replace(self.config, **changes), live=True, debug=False)
        agent.vision = self.vision
        agent.adb = Mock(spec=AdbController)
        agent.adb.raw_enabled = True
        getter = agent.adb.capture_action if agent.config.fast_mode else agent.adb.capture
        getter.side_effect = [self.images[k] for k in frames]
        agent.wait = Mock(return_value=False)
        return agent

    def test_cli_default_and_opt_in(self):
        self.assertFalse(create_parser().parse_args([]).fast)
        self.assertTrue(create_parser().parse_args(["--fast"]).fast)
        for flags, enabled in (([], False), (["--randomize-actions", "--visit-city"], True)):
            args = create_parser().parse_args(flags)
            self.assertEqual((args.randomize_actions, args.visit_city), (enabled, enabled))

    def test_variation_changes_only_navigation_in_both_modes(self):
        for fast in (True, False):
            with self.subTest(fast=fast):
                agent = self.agent(["base", "search", "cerberus", "cerberus", "cerberus_info",
                                    "formation", "marching"], fast_mode=fast, randomize_actions=True)
                with patch("hunt_agent.random.randint", side_effect=lambda lo, hi: hi) as rng, \
                        patch.object(self.vision, "monster_distance_km", return_value=(9, "KM 9")), \
                        patch.object(self.vision, "monster_name", return_value="Cerberus"):
                    self.assertEqual(agent.run(adb_verified=True), 0)
                self.assertEqual(rng.call_count, 9)
                self.assertEqual(agent.adb.tap.call_args_list, [
                    call((75, 1233)), call((888, 1753)), call((543, 943)),
                    call(CONFIG.single_attack_point), call(CONFIG.challenge_point)])
                self.assertAlmostEqual(agent.wait.call_args_list[0].args[0],
                                       (0.14 if fast else self.config.action_delay) + 0.08)

    def test_variation_bounds_and_stop(self):
        agent = self.agent([], randomize_actions=True)
        with patch("hunt_agent.random.randint", side_effect=lambda lo, hi: lo):
            self.assertTrue(agent.tap((1, 2), "navegación", vary=True))
            agent.adb.tap.assert_called_once_with((0, 0))
            agent.wait.assert_called_once_with(self.config.action_delay)
        with patch("hunt_agent.random.randint") as rng:
            self.assertTrue(agent.tap(CONFIG.teleport_confirm_point, "Confirm"))
            agent.stop_requested = True
            self.assertFalse(agent.tap(CONFIG.search_icon_point, "lupa", vary=True))
            rng.assert_not_called()
            self.assertEqual(agent.adb.tap.call_count, 2)

    def test_reference_matrix(self):
        for target, valid in {
            State.FORMATION: {"formation"},
            State.MONSTER_INFO: {"monster_info", "cerberus_info", "no_spears"},
            State.MARCHING: {"marching"},
            State.SEARCH: {"search"},
            State.MAP: {"base", "cerberus", "monster", "no_monsters"},
        }.items():
            for key, image in self.images.items():
                with self.subTest(key=key, target=target):
                    self.assertEqual(self.vision.quick_state(image, target) is target, key in valid)
        self.assertIs(self.vision.quick_state(self.images["no_spears_warning"], State.FORMATION),
                      State.NO_SPEARS_WARNING)

    def test_same_confirmed_route_in_both_modes(self):
        for fast in (True, False):
            with self.subTest(fast=fast):
                agent = self.agent(["base", "search", "cerberus", "cerberus",
                                    "cerberus_info", "formation", "marching"], fast_mode=fast)
                with patch.object(self.vision, "monster_distance_km", return_value=(9, "KM 9")), \
                        patch.object(self.vision, "monster_name", return_value="Cerberus"):
                    self.assertEqual(agent.run(adb_verified=True), 0)
                self.assertEqual(agent.adb.tap.call_args_list, [
                    call((72, 1230)), call((885, 1750)), call((540, 940)),
                    call((307, 1455)), call((540, 1775)),
                ])
                self.assertEqual(agent.hunts_done, 1)
                self.assertGreater(agent.mean_attack_seconds, 0)
                self.assertEqual(agent.adb.close.call_count, int(fast))
                self.assertIn("Cerberus", self.config.hunt_registry_path.read_text())

    def test_refused_target_skips_ocr_and_reuses_image(self):
        agent = self.agent(["base", "search", "monster", "monster", "monster_info"],
                           max_distance_km=None)
        with patch.object(self.vision, "monster_name") as ocr, \
                patch.object(agent, "random_teleport", return_value=False) as rtp:
            agent.run(adb_verified=True)
        ocr.assert_not_called()
        self.assertIs(rtp.call_args.args[0], self.images["monster_info"])
        self.assertEqual(agent.adb.tap.call_count, 3)

    def test_delayed_formation_changes_next_delay_without_retapping(self):
        agent = self.agent(["monster_info", "formation", "marching", "formation", "marching"])
        for _ in range(2):
            self.assertTrue(agent.attack("Cerberus"))
        self.assertEqual(agent.adb.tap.call_count, 4)
        waits = [c.args[0] for c in agent.wait.call_args_list]
        self.assertGreater(waits[3], waits[0])

    def test_no_challenge_under_unknown_popup(self):
        agent = self.agent(["teleport_notice"] * 4)
        self.assertFalse(agent.attack("Cerberus"))
        agent.adb.tap.assert_called_once_with(CONFIG.single_attack_point)
        self.assertEqual(agent.hunts_done, 0)

    def test_no_march_no_record_or_second_challenge(self):
        agent = self.agent(["formation"] + ["base"] * 4)
        self.assertFalse(agent.attack("Cerberus"))
        self.assertEqual(agent.adb.tap.call_count, 2)
        self.assertFalse(self.config.hunt_registry_path.exists())

    def test_spears_recovery_precedes_challenge(self):
        agent = self.agent(["no_spears_warning", "formation", "marching"])
        with patch.object(agent, "replenish_war_spears", return_value=True) as recover:
            self.assertTrue(agent.attack("Cerberus"))
            recover.assert_called_once()
        self.assertEqual(agent.adb.tap.call_args_list, [
            call(CONFIG.single_attack_point), call(CONFIG.single_attack_point),
            call(CONFIG.challenge_point),
        ])

    def test_expiry_cancel_then_stop_on_repeat(self):
        agent = self.agent(["teleport_notice", "monster_info", "base", "teleport_notice"])
        with patch("hunt_vision.pytesseract.image_to_string", return_value=(
            "March time is greater than the monster's survival time. Proceed with attack?"
        )):
            self.assertFalse(agent.attack("Cerberus"))
            self.assertTrue(agent.restart_search_requested)
            agent.wait.assert_any_call(5.0)
            agent.restart_search_requested = False
            self.assertFalse(agent.attack("Cerberus"))
        self.assertTrue(agent.stop_requested)
        self.assertEqual(agent.hunts_done, 0)
        self.assertEqual(agent.adb.tap.call_args_list, [
            call(CONFIG.single_attack_point), call((342, 1257)), call(CONFIG.single_attack_point)
        ])

    def test_queue_keeps_png_and_two_clear_reads(self):
        agent = self.agent([], queue_start_grace=0)
        agent.adb.capture.side_effect = [self.images[k] for k in ("base", "marching", "base", "base")]
        self.assertTrue(agent.wait_for_hunt_queue())
        self.assertEqual(agent.adb.capture.call_count, 4)
        agent.adb.capture_action.assert_not_called()
        agent.adb.tap.assert_not_called()

    def test_visit_once_then_require_two_clear_frames(self):
        agent = self.agent([], visit_city=True, queue_start_grace=0)
        agent.adb.capture.side_effect = [self.images[k] for k in (
            "marching", "marching", "base", "marching", "base", "base")]
        with patch("hunt_agent.random.randrange", return_value=0) as decision, \
                patch.object(agent, "city_round_trip", return_value=True) as visit:
            self.assertTrue(agent.wait_for_hunt_queue(own_march=True))
        decision.assert_called_once_with(4)
        visit.assert_called_once_with(visit=True)
        self.assertEqual(agent.adb.capture.call_count, 6)

    def test_skip_visits_for_existing_marches_disabled_or_inactive(self):
        for enabled, own, frame in ((True, False, "marching"), (False, True, "marching"),
                                    (True, True, "base")):
            agent = self.agent([], visit_city=enabled, queue_start_grace=0)
            agent.adb.capture.side_effect = [self.images[k] for k in (frame, "base", "base")]
            with patch("hunt_agent.random.randrange", return_value=0):
                self.assertTrue(agent.wait_for_hunt_queue(own_march=own))
            agent.adb.tap.assert_not_called()
            agent.adb.swipe.assert_not_called()

    def test_city_movement_requires_kingdom_before_and_after(self):
        for before, after in ((False, False), (True, False), (True, True)):
            agent = self.agent(["formation"], automatic_captures=False)
            with patch.object(agent, "require_map_visibility", return_value=self.images["formation"]), \
                    patch("hunt_agent.random.choice", side_effect=[True, 80]), \
                    patch.object(self.vision, "kingdom_button_visible", side_effect=[before, after]):
                self.assertEqual(agent.city_round_trip(visit=True), before and after)
            self.assertEqual(agent.adb.tap.call_count, 2 if before and after else 1)
            self.assertEqual(agent.adb.swipe.call_count, int(before))
            self.assertEqual(agent.stop_requested, not (before and after))

    def test_distance_punctuation(self):
        for text in ("KM. 23", "KM: 23", "KM 23"):
            with patch("hunt_vision.pytesseract.image_to_string", return_value=text):
                self.assertEqual(self.vision.monster_distance_km(self.images["monster"]), (23, text))
