"""Pruebas sin ADB para el radar, metas y estadísticas de caza."""

import csv
import tempfile
import unittest

from frames import scenes
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, call, patch

from hunt_agent import HuntAgent, create_parser
from hunt_config import ATTACKS_PER_MONSTER, CONFIG, RADAR_LEVEL_X
from hunt_models import LiveSettings
from hunt_profiles import HuntProfileStore
from hunt_registry import HuntRegistry, LEGACY_FIELDS
from hunt_settings import DAILY_GOAL_RUN_LIMIT, build_config
from hunt_vision import Vision


class RadarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.vision = Vision(CONFIG)
        assert not cls.vision.load()
        cls.images = scenes(cls.vision)
        cls.search = cls.images["search"]

    def bot(self, level):
        bot = HuntAgent(replace(CONFIG, monster_level=level), live=True, debug=False)
        bot.adb = Mock()
        bot.wait = Mock(return_value=False)
        bot.vision = self.vision
        bot.save_error = Mock()
        return bot

    def radar(self, x):
        image = self.search.copy()
        image[1715:1786, 284:432] = 0
        image[1715:1786, x - 74:x + 74] = self.vision.templates["level_handle"]
        return image

    def test_all_positions_and_no_guess(self):
        for level, x in enumerate(RADAR_LEVEL_X, 1):
            self.assertEqual(self.vision.radar_selection(self.radar(x)), (True, level))
        self.assertEqual(self.vision.radar_selection(self.radar(399)), (True, None))
        self.assertIsNone(self.vision.radar_selection(self.images["formation"]))

    def test_correct_selection_no_extra_input_or_capture(self):
        bot = self.bot(3)
        self.assertTrue(bot.select_radar_level(self.search))
        self.assertEqual(bot.adb.mock_calls, [])

    def test_wrong_category_and_level_then_validate(self):
        bot = self.bot(5)
        other = self.radar(165)
        other[1440:1570, 49:56] = 0
        bot.adb.capture.side_effect = [self.radar(165), self.radar(551)]
        self.assertTrue(bot.select_radar_level(other))
        self.assertEqual(bot.adb.tap.call_args_list, [call((125, 1505)), call((566, 1750))])
        bot.adb.swipe.assert_not_called()

    def test_late_response_does_not_repeat_tap(self):
        bot = self.bot(3)
        start = self.radar(551)
        bot.adb.capture.side_effect = [start, start, self.search]
        self.assertTrue(bot.select_radar_level(start))
        bot.adb.tap.assert_called_once_with((373, 1750))
        bot.adb.swipe.assert_not_called()

    def test_adjusted_input_preserves_visual_centers(self):
        for target, end in enumerate((165, 271, 373, 469, 566, 657), 1):
            bot = self.bot(target)
            bot.config = replace(bot.config, randomize_actions=True)
            initial = self.radar(261 if target != 2 else 551)
            bot.adb.capture.return_value = self.radar(RADAR_LEVEL_X[target - 1])
            self.assertTrue(bot.select_radar_level(initial))
            bot.adb.tap.assert_called_once_with((end, 1750))
            bot.adb.swipe.assert_not_called()

    def test_corrective_tap_depends_on_observed_level(self):
        for start, end in ((261, 383), (551, 363)):
            bot = self.bot(3)
            initial = self.radar(start)
            bot.adb.capture.side_effect = [initial] * 3 + [self.search]
            self.assertTrue(bot.select_radar_level(initial))
            self.assertEqual(bot.adb.tap.call_args_list, [call((373, 1750)), call((end, 1750))])
            bot.adb.swipe.assert_not_called()

    def test_unreadable_level_never_gets_a_blind_tap(self):
        bot = self.bot(3)
        bot.adb.capture.return_value = self.radar(399)
        self.assertFalse(bot.select_radar_level(self.radar(399)))
        bot.adb.tap.assert_not_called()
        bot.adb.swipe.assert_not_called()

    def test_cannot_confirm_level_blocks_search(self):
        bot = self.bot(5)
        bot.adb.capture.side_effect = [self.images["base"]] + [self.search] * 8
        self.assertFalse(bot.open_search())
        self.assertTrue(bot.stop_requested)
        self.assertNotIn(call(CONFIG.search_button_point), bot.adb.tap.call_args_list)
        self.assertEqual(bot.adb.tap.call_count, 3)  # lupa y dos toques en la barra
        bot.adb.swipe.assert_not_called()
        self.assertEqual(bot.searches_done, 0)
        bot.save_error.assert_called_once()


class GoalTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "history.csv"

    def bot(self, level, hits, cost):
        bot = HuntAgent(replace(CONFIG, hunt_registry_path=self.path, monster_level=level,
                                hits_per_monster=hits, spear_cost=cost,
                                daily_monster_goal=2), live=False, debug=False)
        self.assertTrue(bot.load_hunt_registry())
        return bot

    def hit(self, bot):
        bot.hunts_done += 1
        self.assertTrue(bot.record_hunt_attack("Calisto"))

    def test_average_counts_travel_and_spears_count_every_march(self):
        bot = self.bot(5, 2, 5194)
        with patch("hunt_stats.monotonic", side_effect=[0, 100, 215]):
            bot.clock.resume()
            self.hit(bot)
            self.assertEqual(bot.session_spears, 5194)
            self.assertFalse(bot.daily_goal_reached)
            self.hit(bot)
            self.assertEqual(bot.mean_hunt_seconds, 0)
            self.hit(bot)
            self.hit(bot)
        self.assertEqual(bot.mean_hunt_seconds, 115)
        self.assertEqual(bot.session_spears, 20776)
        self.assertTrue(bot.daily_goal_reached)
        another = self.bot(5, 3, 5000)
        self.assertTrue(another.daily_goal_reached)
        self.assertEqual(another.session_spears, 0)
        self.assertEqual(another.registry_state.total_spears, 20776)

    def test_cost_changes_preserve_partial_and_new_hit_setting_starts_fresh(self):
        self.hit(self.bot(5, 2, 5194))
        self.hit(self.bot(5, 2, 5000))
        self.hit(self.bot(5, 2, 5000))
        bot = self.bot(5, 3, 4900)
        self.hit(bot)
        self.hit(bot)
        self.assertEqual(bot.daily_monsters_today, 1)
        self.hit(bot)
        restored = self.bot(5, 3, 4900)
        self.assertEqual(restored.daily_monsters_today, 2)
        self.assertEqual(restored.registry_state.daily_spears, 5194 + 10000 + 14700)

    @patch("hunt_stats.monotonic")
    def test_three_hours_excluding_intervention_and_freeze(self, now):
        bot = self.bot(5, 1, 5000)
        bot.live = bot.interactive_recovery = True
        bot.adb = Mock()
        bot.save_error = Mock()
        bot.wait = Mock(return_value=False)

        def intervention(_timeout):
            now.return_value += 1200
            self.assertEqual(bot.clock.seconds, 3600)
            bot.resume_after_intervention(try_back=True)
            return True

        def session():
            now.return_value += 60
            self.hit(bot)
            now.return_value += 3540
            bot._intervention_event.wait = intervention
            self.assertTrue(bot.wait_for_intervention(None, "test", "pausa"))
            now.return_value += 7200
            self.hit(bot)
            return 0

        now.return_value = 100
        bot._hunt_loop = session
        self.assertEqual(bot.run(adb_verified=True), 0)
        now.return_value += 500
        self.assertEqual(bot.mean_hunt_seconds, 10740)
        self.assertEqual(bot.clock.seconds, 10800)
        bot.adb.back.assert_called_once()

    def test_legacy_history_validated_before_upgrade(self):
        with self.path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(LEGACY_FIELDS)
            writer.writerow(["2020-01-02T12:00:00", "A", 5, 1, 1, 0, 0])
            writer.writerow(["2020-01-02T12:02:00", "A", 5, 2, 2, 0, 0])
        original = self.path.read_bytes()
        bot = self.bot(5, 3, 5194)
        self.assertEqual(self.path.read_bytes(), original)
        self.hit(bot)
        state = HuntRegistry(self.path, ATTACKS_PER_MONSTER).load()
        self.assertEqual(state.total_attacks, 3)
        self.assertEqual(state.total_spears, 5194)
        self.assertEqual(state.total_monsters, 1)
        self.assertEqual(state.daily_monsters_by_level[5], 1)

    def test_goal_and_explicit_teleport_cap(self):
        settings = LiveSettings(5, False, 20, hits_per_monster=2)
        args = create_parser().parse_args(["--daily-goal", "200"])
        cfg = build_config(args, settings)
        self.assertEqual(cfg.max_hunts, DAILY_GOAL_RUN_LIMIT)
        self.assertEqual(cfg.max_searches, DAILY_GOAL_RUN_LIMIT)
        self.assertEqual(cfg.max_teleports, 400)
        self.assertEqual(cfg.spears_per_attack, 5194)
        args.max_teleports = 0
        self.assertEqual(build_config(args, settings).max_teleports, 0)
        args = create_parser().parse_args(["--daily-goal", "600"])
        cfg = build_config(args, LiveSettings(3, True, None))
        self.assertEqual(cfg.max_teleports, 600)
        self.assertEqual(cfg.spears_per_attack, 2190)

    def test_profile_roundtrip(self):
        store = HuntProfileStore(self.path.with_suffix(".json"))
        profile = dict(monster_level=5, target_mode="all", daily_goal="200", distance="20 km",
                       max_hunts="10", max_searches="30", max_teleports="Auto",
                       teleport_from_bag=False, hits_per_monster="2", spear_cost="5194")
        self.assertTrue(store.save("Test", profile))
        self.assertEqual(store.load()["Test"], profile)
