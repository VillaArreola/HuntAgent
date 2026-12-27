"""Pruebas del panel sin conexiones, toques ni datos del usuario."""

import json
import logging
import queue
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from hunt_agent import HuntAgent, create_parser
from hunt_config import CONFIG
from hunt_gui import GuiLogHandler, run_control_panel
from hunt_i18n import english_detail
from hunt_preferences import captures_enabled, panel_language, set_captures_enabled, update_preferences


class PanelTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.config = replace(CONFIG, preferences_path=root / "preferencias.json",
                              profiles_path=root / "perfiles.json", captures_dir=root / "capturas",
                              hunt_registry_path=root / "registro.csv", error_registry_path=root / "errores.csv")

    def test_language_preserves_capture_policy(self):
        path = self.config.preferences_path
        self.assertEqual(panel_language(path), "es")
        update_preferences(path, language="en")
        self.assertTrue(captures_enabled(path))
        set_captures_enabled(path, False)
        self.assertEqual(panel_language(path), "en")
        update_preferences(path, language="es")
        self.assertFalse(captures_enabled(path))
        path.write_text('{"automatic_captures": false, "language": "xx"}')
        self.assertEqual(panel_language(path), "es")

    def test_activity_preserves_original_message(self):
        messages = queue.Queue()
        record = logging.LogRecord("test", logging.INFO, "", 0, "Modo de sesión: %s", ("Rápido",), None)
        GuiLogHandler(messages).emit(record)
        self.assertEqual(messages.get_nowait(), {"en": "Session mode: Fast", "es": "Modo de sesión: Rápido"})
        self.assertEqual(record.getMessage(), "Modo de sesión: Rápido")
        self.assertIn("Lv5", english_detail("Selecciona Monstruo Lv5 en la lupa antes de continuar."))

    def test_distance_includes_selected_limit(self):
        for limit in (15, 18):
            agent = HuntAgent(replace(self.config, max_distance_km=limit), live=False, debug=False)
            with patch.object(agent.vision, "monster_distance_km", side_effect=[(limit, ""), (limit + 1, "")]):
                self.assertTrue(agent.target_within_distance_limit(None))
                self.assertFalse(agent.target_within_distance_limit(None))

    def test_switch_and_profile_round_trip(self):
        import tkinter as tk
        from tkinter import ttk

        try:
            root = tk.Tk()
        except tk.TclError as exc:
            self.skipTest(str(exc))
        root.withdraw()
        self.addCleanup(root.destroy)
        failures = []
        root.report_callback_exception = lambda _kind, exc, _tb: failures.append(exc)

        def descendants(widget):
            for child in widget.winfo_children():
                yield child
                yield from descendants(child)

        def exercise():
            root.update_idletasks()
            widgets = list(descendants(root))
            combos = [w for w in widgets if isinstance(w, ttk.Combobox)]
            language = next(w for w in combos if "English" in w["values"])
            distance = next(w for w in combos if "15 km" in w["values"])
            tabs = next(w for w in widgets if isinstance(w, ttk.Notebook))

            def select(combo, name):
                combo.set(name)
                combo.event_generate("<<ComboboxSelected>>")
                root.update_idletasks()
                if failures:
                    raise failures[0]

            def button(name):
                return next(w for w in widgets if isinstance(w, ttk.Button) and w["text"] == name)

            self.assertEqual(distance["values"], ("Sin filtro", "10 km", "15 km", "18 km", "20 km"))
            select(language, "English")
            self.assertEqual(distance.get(), "No filter")
            self.assertEqual(tabs.tab(1, "text"), "Limits and tools")
            clear = button("Clear records")
            restart = button("Restart")
            self.assertIs(clear.master, restart.master)
            row = restart.master.pack_slaves()
            self.assertIs(row[row.index(restart) + 1], clear)
            history = self.config.hunt_registry_path
            history.write_text("test data")
            with patch("tkinter.messagebox.askyesno", side_effect=[False, True]) as confirm:
                clear.invoke()
                self.assertEqual(confirm.call_args.kwargs["default"], "no")
                self.assertEqual(history.read_text(), "test data")
                clear.invoke()
                self.assertFalse(history.exists())
            button("View errors").invoke()
            self.assertTrue(any(w.title() == "Error history" for w in root.winfo_children()
                                if isinstance(w, tk.Toplevel)))
            for label in ("No filter", "15 km", "18 km"):
                select(distance, label)
                with patch("tkinter.simpledialog.askstring", return_value=label):
                    button("Save").invoke()
                select(distance, "10 km")
                select(language, "Español")
                button("Cargar").invoke()
                stored = "Sin filtro" if label == "No filter" else label
                self.assertEqual(distance.get(), stored)
                self.assertEqual(json.loads(self.config.profiles_path.read_text())[label]["distance"], stored)
                select(language, "English")
                self.assertEqual(distance.get(), label)
            self.assertEqual(panel_language(self.config.preferences_path), "en")
            # El hilo nunca arranca. Verificar la configuración de la sesión sin usar ADB.
            with patch("hunt_gui.threading.Thread") as worker:
                worker.return_value.is_alive.return_value = True
                button("Start hunt").invoke()
                agent, = worker.call_args.kwargs["args"]
                self.assertEqual(agent.config.max_distance_km, 18)
                select(language, "Español")
                self.assertTrue(button("Reiniciar").instate(["disabled"]))
                self.assertTrue(button("Borrar registros").instate(["disabled"]))
                select(distance, "15 km")
                self.assertTrue(button("Reiniciar").instate(["!disabled"]))
                select(distance, "18 km")
                self.assertTrue(button("Reiniciar").instate(["disabled"]))
            self.assertFalse(failures)

        with patch("tkinter.Tk", return_value=root), patch.object(root, "mainloop", exercise), \
                patch("hunt_gui.CONFIG", self.config), patch("hunt_settings.CONFIG", self.config), \
                patch("hunt_gui.LOGGER", logging.Logger("isolated")):
            self.assertEqual(run_control_panel(create_parser().parse_args([]), HuntAgent), 0)
