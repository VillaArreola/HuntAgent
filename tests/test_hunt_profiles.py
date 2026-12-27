from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from hunt_profiles import HuntProfileStore


class HuntProfileTests(unittest.TestCase):
    def test_optional_controls_are_independent_and_boolean(self):
        values = dict(monster_level=5, target_mode="all", distance="20 km",
                      max_hunts="10", max_teleports="Auto", max_searches="30", daily_goal="0")
        with tempfile.TemporaryDirectory() as directory:
            store = HuntProfileStore(Path(directory) / "perfiles.json")
            self.assertTrue(store.save("anterior", values))
            for clicks, visits in ((False, True), (True, False), (True, True)):
                updated = dict(values, randomize_actions=clicks, visit_city=visits,
                               vary_formation=not clicks, pan_map=not visits)
                self.assertTrue(store.save("nuevo", updated))
                self.assertEqual(store.load()["nuevo"], dict(updated, teleport_from_bag=False))
            self.assertFalse(store.save("inválido", dict(values, visit_city="false")))
            self.assertFalse(store.save("inválido", dict(values, pan_map=1)))
            self.assertFalse(store.save("inválido", dict(values, vary_formation="sí")))
            self.assertFalse(store.load()["anterior"].get("randomize_actions", False))

    def test_save_load_and_delete_profile(self) -> None:
        values = {
            "monster_level": 3,
            "target_mode": "all",
            "distance": "20 km",
            "max_hunts": "500",
            "max_teleports": "20",
            "max_searches": "1000",
            "daily_goal": "250",
        }
        with tempfile.TemporaryDirectory() as directory:
            store = HuntProfileStore(Path(directory) / "perfiles.json")
            self.assertTrue(store.save("Cuenta principal", values))
            self.assertEqual(
                store.load()["Cuenta principal"],
                {**values, "teleport_from_bag": False},
            )
            self.assertTrue(
                store.save("Cuenta principal", {**values, "teleport_from_bag": True})
            )
            self.assertTrue(store.load()["Cuenta principal"]["teleport_from_bag"])
            self.assertTrue(store.delete("Cuenta principal"))
            self.assertEqual(store.load(), {})


if __name__ == "__main__":
    unittest.main()
