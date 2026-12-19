from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from hunt_errors import ErrorRegistry


class ErrorRegistryTests(unittest.TestCase):
    def test_records_and_reads_recent_errors(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "errores.csv"
            capture = Path(directory) / "captura.png"
            registry = ErrorRegistry(path)
            self.assertTrue(
                registry.record("pantalla_desconocida", "Revisar pantalla", capture)
            )
            records = registry.load_recent()

        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].category, "pantalla_desconocida")
        self.assertEqual(records[0].message, "Revisar pantalla")
        self.assertEqual(records[0].capture_path, str(capture))

    def test_empty_registry_has_no_errors(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            registry = ErrorRegistry(Path(directory) / "errores.csv")
            self.assertEqual(registry.load_recent(), [])


if __name__ == "__main__":
    unittest.main()
