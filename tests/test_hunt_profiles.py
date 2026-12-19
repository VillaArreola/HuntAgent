from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from hunt_profiles import HuntProfileStore


class HuntProfileTests(unittest.TestCase):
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
