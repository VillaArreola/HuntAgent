"""Presupuesto, OCR y selección de instancia sin tocar el emulador."""

import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock, patch

import pytesseract

from hunt_adb import AdbController, bluestacks_ports
from hunt_config import CONFIG
from hunt_stats import SpearBudget, clock_text, spear_budget
from hunt_vision import Vision


class BudgetTests(unittest.TestCase):
    def test_goal_and_compatible_partials(self):
        self.assertEqual(spear_budget(100, 3, 5194, 40, None, 1, 0), SpearBudget(1558200, 934920))
        self.assertEqual(spear_budget(100, 3, 5194, 40, (3, 2), 1, 0).remaining, 924532)
        self.assertEqual(spear_budget(100, 3, 5194, 40, (2, 1), 1, 0).remaining, 934920)
        self.assertEqual(spear_budget(100, 3, 5194, 101, (3, 1), 1, 0).remaining, 0)

    def test_exact_stack_display(self):
        for cost, count in ((0, "0"), (1, "0.00002"), (49_999, "0.99998"),
                            (1_300_000, "26"), (1_300_001, "26.00002"), (1_390_000, "27.8"),
                            (1_558_200, "31.164"), (934_920, "18.6984")):
            with self.subTest(spears=cost):
                self.assertEqual(f"{SpearBudget.stacks(cost):,}", count)

    def test_marches_and_missing_cost(self):
        self.assertEqual(spear_budget(0, 3, 5000, 8, (3, 2), 10, 4), SpearBudget(50000, 30000))
        self.assertIsNone(spear_budget(100, 3, 0, 0, None, 10, 0))
        self.assertIsNone(spear_budget(0, 3, 10, 0, None, 0, 0))
        self.assertEqual(clock_text(11565.9), "03:12:45")
        self.assertEqual(clock_text(90000), "25:00:00")


class DeviceTests(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.conf = Path(root) / "bluestacks.conf"
        self.conf.write_text('bst.instance.Pie64.adb_port="5555"\n'
                             'bst.instance.Pie64_1.adb_port="5585"\n'
                             'bst.instance.Pie64_1.status.adb_port="5565"\n'
                             'bst.instance.Pie64_2.adb_port="5575"\n'
                             'bst.instance.bad.adb_port="65536"\n'
                             'bst.instance.bad.adb_port="192.168.1.1:5555"\n'
                             'bst.instance.bad.adb_port="0"\n')
        self.adb = AdbController(replace(CONFIG, adb_path=Path(__file__), bluestacks_conf=self.conf))
        self.online = set()
        self.adb.connect = Mock()
        self.adb.run = Mock(side_effect=lambda *a, **kw: Mock(
            stdout=b"device\n" if self.adb.device in self.online else b"offline\n"))

    def test_preferred_does_not_read_config(self):
        self.online.add(CONFIG.device)
        with patch("hunt_adb.bluestacks_ports") as ports:
            self.adb.verify()
            ports.assert_not_called()
        self.adb.connect.assert_not_called()

    def test_effective_port_and_pinned_session(self):
        self.assertEqual(bluestacks_ports(self.conf), [5555, 5565, 5575])
        self.online.add("127.0.0.1:5565")
        self.adb.verify()
        self.assertEqual(self.adb._command("shell")[2], "127.0.0.1:5565")
        self.online = {CONFIG.device}
        with self.assertRaises(RuntimeError):
            self.adb.verify()
        self.assertEqual(self.adb.device, "127.0.0.1:5565")

    def test_multiple_alternatives_require_selection(self):
        self.online = {"127.0.0.1:5565", "127.0.0.1:5575"}
        with self.assertRaisesRegex(RuntimeError, "adb-port"):
            self.adb.verify()
        with self.assertRaisesRegex(RuntimeError, "cancelada"):
            self.adb.verify(lambda ports: None)
        self.adb.verify(lambda ports: ports[0])
        self.assertEqual(self.adb.device, "127.0.0.1:5565")

    def test_no_instance(self):
        self.conf.unlink()
        with self.assertRaisesRegex(RuntimeError, "BlueStacks"):
            self.adb.verify()


class PortableOcrTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.config = replace(CONFIG, portable_ocr=root / "local OCR/tesseract.exe",
                              tesseract_path=root / "installed/tesseract.exe")
        for path in (self.config.portable_ocr, self.config.tesseract_path):
            (path.parent / "tessdata").mkdir(parents=True)
            path.touch()
            (path.parent / "tessdata/eng.traineddata").touch()
        self.enterContext(patch.dict(os.environ, TESSDATA_PREFIX="incorrect"))
        self.enterContext(patch.object(pytesseract.pytesseract, "tesseract_cmd", "test"))

    def test_prefers_portable(self):
        with patch("hunt_vision.pytesseract.image_to_string", return_value="12345\n"):
            self.assertTrue(Vision(self.config).prepare_ocr())
        self.assertEqual(pytesseract.pytesseract.tesseract_cmd, str(self.config.portable_ocr))
        self.assertEqual(os.environ["TESSDATA_PREFIX"], str(self.config.portable_ocr.parent / "tessdata"))

    def test_broken_runtime_falls_back_and_missing_model_blocks(self):
        with patch("hunt_vision.pytesseract.image_to_string", side_effect=[RuntimeError(), "12345"]):
            self.assertTrue(Vision(self.config).prepare_ocr())
        self.assertEqual(pytesseract.pytesseract.tesseract_cmd, str(self.config.tesseract_path))
        self.config.portable_ocr.unlink()
        (self.config.tesseract_path.parent / "tessdata/eng.traineddata").unlink()
        self.assertFalse(Vision(self.config).prepare_ocr())
