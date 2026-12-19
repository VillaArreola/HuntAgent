"""Pruebas de almacenamiento y distribución en directorios descartables."""

from __future__ import annotations

import logging
import os
import shutil
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import numpy as np

from hunt_agent import HuntAgent, configure_logging, create_parser
from hunt_captures import CaptureStore, captures_enabled, set_captures_enabled
from hunt_config import CONFIG
from hunt_models import LiveSettings
from hunt_settings import build_config
from hunt_vision import Vision


class DistributionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / "capturas_caza"
        self.folder.mkdir()
        self.store = CaptureStore(self.folder)
        self.frame = np.zeros((8, 9, 3), np.uint8)

    def test_legacy_cleanup_preserves_manual_and_unknown(self):
        for i in range(15):
            path = self.folder / f"20261212_1230{i:02d}_error_estado_mapa.png"
            path.write_bytes(b"test")
            os.utime(path, (1_700_000_000+i, 1_700_000_000+i))
        manual = self.folder / "manual"
        manual.mkdir()
        keep = (manual / "20261212_123000_error_propio.png", self.folder / "current_readonly.png",
                self.folder / "20260101_123000_mi_foto.png", self.folder / "20261512_123000_error_mapa.png",
                self.root / "registro_caza.csv")
        for p in keep:
            p.write_bytes(b"keep")
        self.assertEqual(self.store.clean(), (5, 20))
        self.assertEqual(len(self.store.entries()), 10)
        self.assertTrue(self.store.entries()[-1].path.name.endswith("05_error_estado_mapa.png"))
        self.assertEqual(self.store.clean(), (0, 0))
        self.assertEqual(self.store.clean(clear_all=True), (10, 40))
        self.assertTrue(all(p.read_bytes() == b"keep" for p in keep))

    def test_independent_limits_after_each_write(self):
        for i in range(24):
            self.store.save(self.frame, f"frame_{i}", error=False)
        for i in range(12):
            self.store.save(self.frame, f"failure_{i}", error=True)
        files = self.store.entries()
        self.assertEqual(sum(item.kind == "debug" for item in files), 20)
        self.assertEqual(sum(item.kind == "error" for item in files), 10)
        self.assertTrue(any(item.path.name.endswith("_failure_11.png") for item in files))
        self.assertFalse(any(item.path.name.endswith("_failure_0.png") for item in files))

    def test_previous_names_with_spaces_and_indices(self):
        for label in ("error_pantalla_espera de cola", "mapa_inicial_1",
                      "inventario_war_spear_scroll_1_2"):
            (self.folder / f"20261201_121314_{label}.png").touch()
        self.assertEqual(sorted(item.kind for item in self.store.entries()),
                         ["debug", "debug", "error"])

    def test_disabled_capture_keeps_error_message(self):
        config = replace(CONFIG, automatic_captures=False, captures_dir=self.folder,
                         error_registry_path=self.root / "registro_errores.csv")
        agent = HuntAgent(config, live=False, debug=True)
        agent.save_error(self.frame, "test", "Revisar")
        agent.save_debug(self.frame, "frame")
        self.assertEqual(list(self.folder.iterdir()), [])
        record, = agent.error_registry.load_recent()
        self.assertEqual(record.message, "Revisar")
        self.assertEqual(record.capture_path, "")

    def test_text_survives_cleaning(self):
        config = replace(CONFIG, captures_dir=self.folder,
                         error_registry_path=self.root / "registro_errores.csv")
        agent = HuntAgent(config, live=False, debug=False)
        agent.save_error(self.frame, "mapa", "Falta el mapa")
        self.assertEqual(len(self.store.entries()), 1)
        self.store.clean(clear_all=True)
        record, = agent.error_registry.load_recent()
        self.assertEqual(record.message, "Falta el mapa")
        self.assertFalse(Path(record.capture_path).exists())

    def test_settings_and_cli(self):
        path = self.root / "preferencias.json"
        self.assertTrue(captures_enabled(path))
        set_captures_enabled(path, False)
        self.assertFalse(captures_enabled(path))
        set_captures_enabled(path, True)
        self.assertTrue(captures_enabled(path))
        args = create_parser().parse_args(["--no-captures", "--debug"])
        self.assertFalse(build_config(args, LiveSettings(3, True, None)).automatic_captures)

    def test_cleanup_skips_locked_file(self):
        self.store.save(self.frame, "test", error=True)
        with patch.object(Path, "unlink", side_effect=PermissionError("ocupada")):
            self.assertEqual(self.store.clean(clear_all=True), (0, 0))
        self.assertEqual(len(self.store.entries()), 1)

    def test_three_log_files(self):
        with patch("hunt_agent.HUNT_LOG_DIR", self.root), patch("logging.basicConfig") as config:
            configure_logging()
            log = config.call_args.kwargs["handlers"][-1]
            try:
                self.assertEqual((log.maxBytes, log.backupCount), (5242880, 2))
                log.maxBytes = 20
                for i in range(5):
                    log.emit(logging.makeLogRecord({"msg": f"Evento de prueba {i}"}))
                self.assertEqual(len(list(self.root.glob("hunt_agent.log*"))), 3)
            finally:
                log.close()

    def test_missing_or_changed_template_fails(self):
        assets = self.root / "assets"
        shutil.copytree(CONFIG.assets_dir, assets)
        vision = Vision(replace(CONFIG, assets_dir=assets))
        self.assertEqual(vision.load(), [])
        self.assertEqual(len(vision.templates), 32)
        (assets / "attack_button.png").unlink()
        (assets / "challenge_button.png").write_bytes(b"otro")
        self.assertEqual(len(vision.load()), 2)
        self.assertNotIn("attack_button", vision.templates)
        self.assertNotIn("challenge_button", vision.templates)
