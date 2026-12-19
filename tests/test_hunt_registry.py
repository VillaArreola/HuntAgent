from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

from hunt_config import ATTACKS_PER_MONSTER
from hunt_registry import HUNT_REGISTRY_FIELDS, HuntRegistry


class HuntRegistryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.path = Path(self.temporary_directory.name) / "registro.csv"
        self.registry = HuntRegistry(self.path, ATTACKS_PER_MONSTER)

    def test_records_and_restores_progress_by_level(self) -> None:
        state = self.registry.load()
        self.assertIsNotNone(state)
        assert state is not None

        first = self.registry.record("Cerberus", 4, 1, state)
        self.assertIsNotNone(first)
        assert first is not None
        self.assertEqual(first.monster_completed, 0)

        second = self.registry.record("Cerberus", 4, 2, first.state)
        self.assertIsNotNone(second)
        assert second is not None
        self.assertEqual(second.monster_completed, 1)

        third = self.registry.record("Chiron", 3, 3, second.state)
        self.assertIsNotNone(third)
        assert third is not None
        self.assertEqual(third.monster_completed, 1)

        restored = self.registry.load()
        self.assertIsNotNone(restored)
        assert restored is not None
        self.assertEqual(restored.total_attacks, 3)
        self.assertEqual(restored.total_monsters, 2)
        self.assertEqual(restored.attacks_by_level[4], 2)
        self.assertEqual(restored.attacks_by_level[3], 1)
        self.assertEqual(restored.daily_monsters_by_level[4], 1)
        self.assertEqual(restored.daily_monsters_by_level[3], 1)

        with self.path.open("r", newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            self.assertEqual(tuple(reader.fieldnames or ()), HUNT_REGISTRY_FIELDS)

    def test_rejects_corrupt_history(self) -> None:
        self.path.write_text("encabezado,invalido\n1,2\n", encoding="utf-8")
        self.assertIsNone(self.registry.load())


if __name__ == "__main__":
    unittest.main()
