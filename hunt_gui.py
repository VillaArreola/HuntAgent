"""Panel persistente para controlar el agente de caza."""

from __future__ import annotations

import argparse
import logging
import os
import queue
import threading
from collections import deque
from copy import copy
from dataclasses import replace
from pathlib import Path
from collections.abc import Callable
from datetime import datetime
from typing import Protocol

import cv2

from hunt_adb import AdbController
from hunt_config import ATTACKS_PER_MONSTER, CONFIG, SPEARS_PER_ATTACK, VERSION, HuntConfig
from hunt_captures import CaptureStore, captures_enabled, set_captures_enabled
from hunt_errors import ErrorRegistry
from hunt_i18n import ACTIVITY, ENGLISH, LANGUAGES, english_detail
from hunt_models import LiveSettings
from hunt_preferences import panel_language, update_preferences
from hunt_profiles import HuntProfileStore
from hunt_registry import RegistryState
from hunt_stats import SessionClock, clock_text, spear_budget
from hunt_settings import DAILY_GOAL_RUN_LIMIT, auto_teleports, build_config, effective_run_limits

LOGGER = logging.getLogger("hunt_agent")


def elapsed_text(seconds: float) -> str:
    minutes, secs = divmod(round(seconds), 60)
    hours, mins = divmod(minutes, 60)
    return f"{hours} h {mins:02d} min" if hours else f"{mins:02d}:{secs:02d}"


class AgentProtocol(Protocol):
    clock: SessionClock
    config: HuntConfig
    adb: AdbController
    stop_requested: bool
    hunts_done: int
    monsters_done: int
    historical_hunts: int
    historical_monsters: int
    teleports_done: int
    searches_done: int
    mean_attack_seconds: float
    mean_hunt_seconds: float
    session_spears: int
    registry_state: RegistryState
    mean_capture_ms: float
    daily_monsters_today: int
    intervention_requested: bool
    intervention_reason: str
    interactive_recovery: bool

    def load_hunt_registry(self) -> bool: ...
    def check_assets(self) -> bool: ...
    def run(self, adb_verified: bool = False) -> int: ...
    def resume_after_intervention(self, try_back: bool = False) -> None: ...
    def record_runtime_error(self, label: str, message: str) -> None: ...


AgentFactory = Callable[..., AgentProtocol]


class GuiLogHandler(logging.Handler):
    def __init__(self, messages: queue.Queue[dict[str, str]]):
        super().__init__()
        self.messages = messages

    def emit(self, record: logging.LogRecord) -> None:
        try:
            # Conservar el registro original para el archivo y evitar llamadas a Tk desde el agente.
            translated = copy(record)
            translated.msg = ACTIVITY.get(record.msg, record.msg)
            if isinstance(record.args, tuple) and record.msg in ACTIVITY:
                # No traducir nombres de monstruos ni los textos leídos por OCR.
                raw_first = record.msg.startswith(("Nombre de la marcha:", "Monstruo=", "Registro actualizado:",
                                                   "No se pudo leer la distancia"))
                translated.args = tuple(
                    (ACTIVITY.get(arg) or english_detail(arg))
                    if isinstance(arg, str) and (index or not raw_first) else arg
                    for index, arg in enumerate(record.args)
                )
            self.messages.put_nowait({"es": self.format(record), "en": self.format(translated)})
        except Exception:
            self.handleError(record)


def run_control_panel(args: argparse.Namespace, agent_factory: AgentFactory) -> int:
    """Panel persistente para iniciar, detener y reiniciar el agente."""
    try:
        import tkinter as tk
        from tkinter import messagebox, scrolledtext, simpledialog, ttk
    except ImportError as exc:
        LOGGER.error("Tkinter no esta disponible: %s", exc)
        return 2

    try:
        root = tk.Tk()
    except tk.TclError as exc:
        LOGGER.error("No se pudo abrir el panel de control: %s", exc)
        return 2

    language = panel_language(CONFIG.preferences_path)

    def tr(text: str, *args) -> str:
        template = ENGLISH.get(text, text) if language == "en" else text
        return template.format(*args) if args else template

    class PanelText(tk.StringVar):
        """Retiene el mensaje actual para redibujarlo sin repetir la acción."""

        def show(self, text: str, *values, detail: str | None = None) -> None:
            self.message = text, values, detail
            self.refresh()

        def refresh(self) -> None:
            text, values, detail = self.message
            if detail is not None:
                values = (english_detail(detail) if language == "en" else detail, *values)
            self.set(tr(text, *values))

    captions = {}

    def caption(text: str) -> tk.StringVar:
        if text not in captions:
            captions[text] = tk.StringVar(value=tr(text))
        return captions[text]

    root.minsize(940, 615)
    style = ttk.Style(root)
    style.theme_use("clam")
    bg, surface, field = "#101820", "#192731", "#243743"
    ink, muted, mint, gold = "#f3f7f9", "#adbfca", "#5ce0c3", "#f9c46b"
    root.configure(bg=bg)
    font = ("Segoe UI", -14)
    bold = ("Segoe UI", -14, "bold")
    root.option_add("*TCombobox*Listbox.font", font)
    style.configure(".", font=font, background=surface, foreground=ink,
                    bordercolor=field, lightcolor=field, darkcolor=field,
                    selectbackground=mint, selectforeground=bg, focuscolor=mint)
    style.configure("TFrame", background=surface)
    style.configure("TLabel", background=surface, foreground=ink)
    style.configure("TButton", padding=(10, 6), background=field, width=0,
                    borderwidth=0, font=bold)
    style.map("TButton", background=[("disabled", "#21313b"), ("active", "#395364")],
              foreground=[("disabled", "#82959f")])
    for key, color, hover in (("Start", mint, "#94f8df"), ("Stop", "#ff9687", "#ffc6bd")):
        style.configure(key+".TButton", foreground=bg, background=color)
        style.map(key+".TButton", background=[("disabled", field), ("active", hover)])
    for control in ("TSpinbox", "TCombobox", "TEntry"):
        style.configure(control, fieldbackground=field, foreground=ink, padding=5,
                        arrowcolor=ink, insertcolor=ink, background=field)
        style.map(control, fieldbackground=[("disabled", bg), ("readonly", field)],
                  foreground=[("disabled", muted), ("readonly", ink)])
    style.configure("TRadiobutton", indicatorcolor=field, padding=(1, 2))
    style.configure("TCheckbutton", indicatorcolor=field, padding=(1, 2))
    for control in ("TRadiobutton", "TCheckbutton"):
        style.map(control, background=[("active", surface)],
                  indicatorcolor=[("selected", mint), ("active", muted)])
    style.configure("TNotebook", borderwidth=0, tabmargins=0)
    style.configure("TNotebook.Tab", font=bold, padding=(14, 6))
    style.map("TNotebook.Tab", background=[("selected", field), ("!selected", surface)],
              foreground=[("selected", mint), ("!selected", muted)])
    style.configure("Horizontal.TProgressbar", background=mint, troughcolor=field,
                    borderwidth=0, lightcolor=mint, darkcolor=mint)
    style.configure("Treeview", fieldbackground=surface, rowheight=26)

    level_var = tk.IntVar(value=args.monster_level or CONFIG.monster_level)
    target_var = tk.StringVar(
        value=("cavalry_catapults" if args.cavalry_catapults_only
               else "catapults" if args.catapults_only is not False else "all")
    )
    teleport_from_bag_var = tk.BooleanVar(value=args.teleport_from_bag)
    fast_var = tk.BooleanVar(value=args.fast)
    randomize_var = tk.BooleanVar(value=args.randomize_actions)
    formation_var = tk.BooleanVar(value=args.vary_formation)
    visit_city_var = tk.BooleanVar(value=args.visit_city)
    pan_map_var = tk.BooleanVar(value=args.pan_map)
    initial_distance = args.max_distance_km or None
    max_hunts_var = tk.StringVar(value=str(args.max_hunts))
    max_teleports_var = tk.StringVar(value="Auto" if args.max_teleports is None else str(args.max_teleports))
    max_searches_var = tk.StringVar(value=str(args.max_searches))
    daily_goal_var = tk.StringVar(value=str(args.daily_goal))
    status_var = PanelText()
    status_var.show("Listo para iniciar")
    connection_var = PanelText()
    connection_var.show("Conexión ADB no comprobada")
    profile_store = HuntProfileStore(CONFIG.profiles_path)
    profiles = profile_store.load()
    profile_var = tk.StringVar(value=tr("Elegir perfil"))
    counter_vars = {
        "ataques_sesion": tk.StringVar(value="0"),
        "monstruos_sesion": tk.StringVar(value="0"),
        "ataques_historicos": tk.StringVar(value="0"),
        "monstruos_historicos": tk.StringVar(value="0"),
        "teleports": tk.StringVar(value="0"),
        "busquedas": tk.StringVar(value="0"),
        "meta_diaria": tk.StringVar(value=tr("Sin meta")),
        "tiempo_ataque": tk.StringVar(value="—"),
        "tiempo_captura": tk.StringVar(value="—"),
    }

    hits_var = tk.StringVar(value=str(args.hits_per_monster or ATTACKS_PER_MONSTER[level_var.get()]))
    cost_var = tk.StringVar(value=str(
        args.spear_cost if args.spear_cost is not None else SPEARS_PER_ATTACK.get(level_var.get(), 0)
    ))
    cap_hint = tk.StringVar()
    goal_caption = tk.StringVar()
    remaining_var = tk.StringVar()
    active_time = tk.StringVar(value="00:00:00")
    budget_title = tk.StringVar()
    budget_values = [tk.StringVar(value="—") for _ in range(4)]
    progress = tk.DoubleVar(value=0)
    for key in ("promedio", "lanzas", "lanzas_hoy", "lanzas_total"):
        counter_vars[key] = tk.StringVar(value="—")

    def label(parent, text="", *, var=None, color=ink, face=font, **kwargs):
        return tk.Label(parent, textvariable=var if var is not None else caption(text), fg=color, bg=parent["bg"],
                        font=face, anchor="w", borderwidth=0, **kwargs)

    def block(parent, color=surface, x=0, y=0):
        return tk.Frame(parent, bg=color, padx=x, pady=y)

    content = block(root, bg, 18, 12)
    content.pack(fill="both", expand=True)
    header = block(content, bg)
    header.pack(fill="x", pady=(0, 10))
    emblem = tk.Canvas(header, width=38, height=38, bg=bg, highlightthickness=0)
    emblem.pack(side="left", padx=(0, 10))
    for radius, color in ((15, mint), (8, "#497a79")):
        emblem.create_oval(19-radius, 19-radius, 19+radius, 19+radius, outline=color, width=2)
    for x, y in ((0, 1), (1, 0), (-1, 0), (0, -1)):
        emblem.create_line(19+11*x, 19+11*y, 19+19*x, 19+19*y, fill=mint, width=2)
    emblem.create_oval(16, 16, 22, 22, fill=gold, outline="")
    label(header, "Hunt Agent", face=("Segoe UI Semibold", -25)).pack(side="left")
    label(header, f"v{VERSION}", color=muted).pack(side="left", padx=10)
    language_combo = ttk.Combobox(header, state="readonly", width=8, font=font,
                                  values=list(LANGUAGES.values()))
    language_combo.set(LANGUAGES[language])
    language_combo.pack(side="right")
    label(header, "Idioma", color=muted).pack(side="right", padx=(16, 6))
    connect_button = ttk.Button(header, textvariable=caption("Conectar BlueStacks"))
    connect_button.pack(side="right")
    label(header, var=connection_var, color=muted).pack(side="right", padx=14)

    columns = block(content, bg)
    columns.pack(fill="x")
    columns.columnconfigure(0, weight=1, uniform="panel")
    columns.columnconfigure(1, weight=1, uniform="panel")
    left = block(columns, x=14, y=12)
    left.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
    right = block(columns, x=16, y=12)
    right.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

    profiles_row = block(left)
    profiles_row.pack(fill="x", pady=(0, 10))
    profile_combo = ttk.Combobox(profiles_row, textvariable=profile_var,
                                 values=sorted(profiles), state="readonly", width=12, font=font)
    profile_combo.pack(side="left", expand=True, fill="x")
    load_profile_button = ttk.Button(profiles_row, textvariable=caption("Cargar"))
    save_profile_button = ttk.Button(profiles_row, textvariable=caption("Guardar"))
    delete_profile_button = ttk.Button(profiles_row, textvariable=caption("Eliminar"))
    for button in (load_profile_button, save_profile_button, delete_profile_button):
        button.pack(side="left", padx=(5, 0))

    tabs = ttk.Notebook(left)
    tabs.pack(fill="both", expand=True)
    setup = block(tabs, y=6)
    limits = block(tabs, y=6)
    tabs.add(setup)
    tabs.add(limits)

    def number(parent, variable, minimum=0):
        return ttk.Spinbox(parent, textvariable=variable, from_=minimum, to=1_000_000,
                           width=7, font=font)

    def pair(parent, caption, widget, row, column):
        label(parent, caption, color=muted).grid(row=row, column=column, sticky="w", pady=4)
        widget.grid(row=row, column=column+1, sticky="ew", padx=(6, 10), pady=4)

    for page in (setup, limits):
        page.columnconfigure(1, weight=1)
        page.columnconfigure(3, weight=1)
    pair(setup, "Nivel", ttk.Combobox(setup, textvariable=level_var,
         values=list(ATTACKS_PER_MONSTER), state="readonly", width=5, font=font), 0, 0)
    pair(setup, "Meta diaria", number(setup, daily_goal_var), 0, 2)
    pair(setup, "Golpes / baja", number(setup, hits_var, 1), 1, 0)
    pair(setup, "Lanzas / golpe", number(setup, cost_var), 1, 2)
    distances = [None, 10, 15, 18, 20]
    distance_combo = ttk.Combobox(setup, state="readonly", width=9, font=font)

    def set_distance(km: int | None) -> None:
        if km not in distances:
            distances.append(km)  # Valor personalizado de la consola o de un perfil.
        distance_combo.configure(values=[tr("Sin filtro") if d is None else f"{d} km" for d in distances])
        distance_combo.current(distances.index(km))

    def selected_distance() -> int | None:
        return distances[distance_combo.current()]

    set_distance(initial_distance)
    pair(setup, "Distancia", distance_combo, 2, 0)
    pair(setup, "Tope RTP", ttk.Entry(setup, textvariable=max_teleports_var,
         width=7, font=font), 2, 2)
    label(setup, var=cap_hint, color=gold, face=("Segoe UI", -13)).grid(
        row=3, column=0, columnspan=4, sticky="w", pady=(0, 6))
    choices = block(setup)
    choices.grid(row=4, column=0, columnspan=4, sticky="ew")
    for title, key in (("Catapultas", "catapults"), ("Caballería + catapultas", "cavalry_catapults"),
                       ("Todos", "all")):
        ttk.Radiobutton(choices, textvariable=caption(title), value=key, variable=target_var).pack(side="left", padx=(0, 8))
    modes = block(setup)
    modes.grid(row=5, column=0, columnspan=4, sticky="ew", pady=(6, 0))
    for title, value in (("Rápido", True), ("Clásico", False)):
        ttk.Radiobutton(modes, textvariable=caption(title), variable=fast_var, value=value).pack(side="left", padx=(0, 12))
    ttk.Checkbutton(modes, textvariable=caption("RTP desde bolsa"), variable=teleport_from_bag_var).pack(side="right")
    variation = block(setup)
    variation.grid(row=6, column=0, columnspan=4, sticky="ew", pady=(5, 0))
    variation.columnconfigure(0, weight=1)
    label(variation, "Una opción al azar cada 3–10 marchas confirmadas",
          color=muted, face=("Segoe UI", -13)).grid(row=0, column=0, columnspan=2, sticky="w")
    for i, (title, option) in enumerate((
        ("Variar toques", randomize_var), ("Pausa en formación", formation_var),
        ("Visitar ciudad en marcha", visit_city_var), ("Mover mapa exterior", pan_map_var),
    )):
        ttk.Checkbutton(variation, textvariable=caption(title), variable=option).grid(row=1 + i // 2, column=i % 2, sticky="w")

    max_hunts_input = number(limits, max_hunts_var, 1)
    max_searches_input = number(limits, max_searches_var, 1)
    pair(limits, "Marchas", max_hunts_input, 0, 0)
    pair(limits, "Búsquedas", max_searches_input, 0, 2)
    label(limits, "Con meta diaria, se omiten estos dos límites. Con meta 0 se aplican ambos. "
          "El tope de teletransportes sigue activo. Usa 0 para evitar su consumo.",
          color=muted, wraplength=390, justify="left").grid(
              row=1, column=0, columnspan=4, sticky="w", pady=9)
    tools = block(limits)
    tools.grid(row=2, column=0, columnspan=4, sticky="ew")
    diagnostic_button = ttk.Button(tools, textvariable=caption("Captura"))
    errors_button = ttk.Button(tools, textvariable=caption("Ver errores"))
    diagnostic_button.pack(side="left")
    errors_button.pack(side="left", padx=6)
    captures = CaptureStore(CONFIG.captures_dir)
    auto_var = tk.BooleanVar(value=not args.no_captures and captures_enabled(CONFIG.preferences_path))
    size_var = tk.StringVar()
    def update_size() -> None:
        entries = captures.entries()
        size = sum(entry.size for entry in entries) / 2**20
        size_var.set(tr("{} automáticas · {:.1f} MB", len(entries), size))

    def change_capture_policy() -> None:
        try:
            set_captures_enabled(CONFIG.preferences_path, auto_var.get())
        except OSError:
            status_var.show("El cambio de capturas solo se aplicará en esta sesión.")

    def clean_captures() -> None:
        entries = captures.entries()
        if entries and messagebox.askyesno(
            tr("Limpiar capturas"),
            tr("¿Eliminar {} capturas automáticas? Las manuales y los registros se conservarán.", len(entries)),
            parent=root,
        ):
            removed, freed = captures.clean(clear_all=True)
            status_var.show("{} capturas eliminadas · {:.1f} MB liberados", removed, freed / 2**20)
        update_size()

    options = block(limits)
    options.grid(row=3, column=0, columnspan=4, sticky="ew", pady=(7, 0))
    auto_check = ttk.Checkbutton(options, textvariable=caption("Capturas automáticas"), variable=auto_var,
                                 command=change_capture_policy)
    auto_check.pack(side="left")
    if args.no_captures:
        auto_check.configure(state="disabled")
    pinned = tk.BooleanVar(value=False)
    ttk.Checkbutton(options, textvariable=caption("Siempre visible"),
        command=lambda: root.attributes("-topmost", pinned.get()),
        variable=pinned).pack(side="right")
    storage = block(limits)
    storage.grid(row=4, column=0, columnspan=4, sticky="ew", pady=(6, 0))
    clean_button = ttk.Button(storage, textvariable=caption("Limpiar capturas"), command=clean_captures)
    clean_button.pack(side="left")
    label(storage, var=size_var, color=muted).pack(side="left", padx=8)
    update_size()
    tabs.bind("<<NotebookTabChanged>>", lambda _event: update_size())

    goal_header = block(right)
    goal_header.pack(fill="x")
    label(goal_header, var=goal_caption, color=mint, face=bold).pack(side="left")
    label(goal_header, var=active_time, color=mint, face=("Consolas", -17, "bold")).pack(side="right")
    label(goal_header, "Tiempo activo", color=muted).pack(side="right", padx=8)
    summary = block(right)
    summary.pack(fill="x")
    label(summary, var=counter_vars["meta_diaria"], face=("Segoe UI Semibold", -29)).pack(side="left")
    label(summary, var=remaining_var, color=muted).pack(side="right")
    ttk.Progressbar(right, variable=progress, maximum=100).pack(fill="x", pady=(3, 6))
    budget_table = block(right, field, 8, 3)
    budget_table.pack(fill="x", pady=(0, 5))
    budget_table.columnconfigure(1, weight=1)
    for col, title in enumerate(("Presupuesto", "Lanzas", "Stacks de 50K")):
        label(budget_table, title, color=muted, face=("Segoe UI", -13)).grid(
            row=0, column=col, sticky="w" if col == 0 else "e", padx=(12 if col else 0, 0))
    label(budget_table, var=budget_title).grid(row=1, column=0, sticky="w")
    label(budget_table, "Pendiente").grid(row=2, column=0, sticky="w")
    for index, variable in enumerate(budget_values):
        label(budget_table, var=variable, color=gold if index >= 2 else ink,
              face=("Consolas", -15, "bold")).grid(
            row=1 + index // 2, column=1 + index % 2, sticky="e", padx=(12, 0))
    stats = block(right)
    stats.pack(fill="both", expand=True)
    for col in range(3):
        stats.columnconfigure(col, weight=1, uniform="metrics")
    metrics = (
        ("Bajas estimadas", "monstruos_sesion"), ("Marchas", "ataques_sesion"),
        ("Promedio / baja", "promedio"), ("Lanzas sesión", "lanzas"),
        ("Lanzas hoy", "lanzas_hoy"), ("Total lanzas", "lanzas_total"),
        ("Teleports", "teleports"), ("Búsquedas", "busquedas"), ("Lupa a marcha", "tiempo_ataque"),
        ("Total bajas", "monstruos_historicos"), ("Total marchas", "ataques_historicos"),
        ("Captura", "tiempo_captura"),
    )
    for index, (title, key) in enumerate(metrics):
        row, col = divmod(index, 3)
        stats.rowconfigure(row, weight=1)
        cell = block(stats)
        cell.grid(row=row, column=col, sticky="nsew", pady=2)
        label(cell, title, color=muted, face=("Segoe UI", -13)).pack(anchor="w")
        label(cell, var=counter_vars[key], color=gold if row == 1 else ink,
              face=("Consolas", -17, "bold")).pack(anchor="w")

    buttons = block(content, bg)
    buttons.pack(fill="x", pady=10)
    start_button = ttk.Button(buttons, textvariable=caption("Iniciar caza"), style="Start.TButton")
    stop_button = ttk.Button(buttons, textvariable=caption("Detener seguro"), style="Stop.TButton", state="disabled")
    restart_button = ttk.Button(buttons, textvariable=caption("Reiniciar"), state="disabled")
    clear_button = ttk.Button(buttons, textvariable=caption("Borrar registros"))
    continue_button = ttk.Button(buttons, textvariable=caption("Continuar"), state="disabled")
    recover_button = ttk.Button(buttons, textvariable=caption("Volver al mapa"), state="disabled")
    for button in (start_button, stop_button, restart_button, clear_button):
        button.pack(side="left", padx=(0, 8))
    recover_button.pack(side="right")
    continue_button.pack(side="right", padx=8)
    label(content, var=status_var, color=mint, face=bold, wraplength=885,
          justify="left").pack(anchor="w", pady=(0, 6))
    log_view = scrolledtext.ScrolledText(
        content, height=5, width=60, state="disabled", background="#0b1219", foreground="#c2d3df",
        font=("Consolas", -13), wrap="word", borderwidth=0, padx=10, pady=8, highlightthickness=0,
    )
    log_view.pack(fill="both", expand=True)

    log_messages: queue.Queue[dict[str, str]] = queue.Queue()
    activity = deque(maxlen=1200)
    gui_handler = GuiLogHandler(log_messages)
    gui_handler.setFormatter(logging.Formatter("%(asctime)s  %(message)s", datefmt="%H:%M:%S"))
    LOGGER.addHandler(gui_handler)

    preview_settings = LiveSettings(
        monster_level=level_var.get(),
        catapults_only=target_var.get() == "catapults",
        max_distance_km=selected_distance(),
        cavalry_catapults_only=target_var.get() == "cavalry_catapults",
        teleport_from_bag=teleport_from_bag_var.get(),
        fast_mode=fast_var.get(),
        randomize_actions=randomize_var.get(),
        vary_formation=formation_var.get(),
        visit_city=visit_city_var.get(),
        pan_map=pan_map_var.get(),
    )
    preview_agent = agent_factory(
        build_config(args, preview_settings),
        live=False,
        debug=args.debug,
    )
    if preview_agent.load_hunt_registry():
        counter_vars["ataques_historicos"].set(str(preview_agent.historical_hunts))
        counter_vars["monstruos_historicos"].set(
            str(preview_agent.historical_monsters)
        )

    agent: AgentProtocol | None = None
    worker: threading.Thread | None = None
    worker_result: int | None = None
    connection_worker: threading.Thread | None = None
    connection_results: queue.Queue[tuple[bool, str]] = queue.Queue()
    diagnostic_worker: threading.Thread | None = None
    diagnostic_results: queue.Queue[tuple[bool, str]] = queue.Queue()
    restart_pending = False
    stop_from_panel = False
    closing = False
    cleaned_up = False
    active_settings_signature: tuple[object, ...] | None = None
    intervention_seen = False

    def display_goal(current: AgentProtocol, level: int, goal: int, hits: int,
                     cost: int, limit: int, sent: int) -> None:
        state = current.registry_state
        today = datetime.now().astimezone().date().isoformat() == state.daily_date
        count = state.daily_monsters_by_level[level] if today else 0
        goal_caption.set(tr("META DIARIA    /    NIVEL {}", level))
        counter_vars["meta_diaria"].set(f"{count} / {goal}" if goal else tr("{} hoy", count))
        progress.set(min(100, 100 * count / goal) if goal else 0)
        remaining = max(0, goal - count)
        hint = tr("Sin meta") if not goal else tr("Meta cumplida") if not remaining else tr("Faltan {}", remaining)
        if remaining and current.config.monster_level == level and current.mean_hunt_seconds:
            hint += "  ·  " + tr("Restan ~{}", elapsed_text(remaining * current.mean_hunt_seconds))
        remaining_var.set(hint)
        budget_title.set(tr("Meta completa" if goal else "Tope de marchas"))
        budget = spear_budget(goal, hits, cost, count, state.partials.get(level), limit, sent)
        amounts = (budget.total, budget.stacks(budget.total), budget.remaining,
                   budget.stacks(budget.remaining)) if budget else (None,) * 4
        for variable, amount in zip(budget_values, amounts):
            variable.set(f"{amount:,}" if amount is not None else "—")
        counter_vars["lanzas_hoy"].set(f"{state.daily_spears:,}" if today else "0")
        counter_vars["lanzas_total"].set(f"{state.total_spears:,}")

    def refresh_limits(*_args: object) -> None:
        try:
            goal = int(daily_goal_var.get())
            hits = int(hits_var.get())
            cost = int(cost_var.get())
            limit = 0 if goal else int(max_hunts_var.get())
        except ValueError:
            if worker is None:
                for variable in budget_values:
                    variable.set("—")
            return
        auto = auto_teleports(goal, hits)
        if max_teleports_var.get().strip().lower() == "auto":
            cap_hint.set(tr("RTP automático · hasta {:,} por sesión. Escribe 0 para desactivar.", auto))
        else:
            cap_hint.set(tr("Tope manual de RTP. Escribe Auto para usar {:,} por sesión.", auto))
        if worker is None:
            display_goal(agent or preview_agent, level_var.get(), goal, hits, cost, limit, 0)

    def change_level(*_args: object) -> None:
        level = level_var.get()
        hits_var.set(str(ATTACKS_PER_MONSTER[level]))
        cost_var.set(str(SPEARS_PER_ATTACK.get(level, 0)))

    def selected_settings() -> LiveSettings:
        return LiveSettings(
            monster_level=level_var.get(),
            catapults_only=target_var.get() == "catapults",
            max_distance_km=selected_distance(),
            cavalry_catapults_only=target_var.get() == "cavalry_catapults",
            teleport_from_bag=teleport_from_bag_var.get(),
            fast_mode=fast_var.get(),
            randomize_actions=randomize_var.get(),
            vary_formation=formation_var.get(),
            visit_city=visit_city_var.get(),
            pan_map=pan_map_var.get(),
            hits_per_monster=int(hits_var.get()) if hits_var.get().isdecimal() else None,
            spear_cost=int(cost_var.get()) if cost_var.get().isdecimal() else None,
        )

    def settings_signature() -> tuple[object, ...]:
        goal_text = daily_goal_var.get().strip()
        try:
            goal_active = int(goal_text) > 0
        except ValueError:
            goal_active = False
        return (
            level_var.get(),
            target_var.get(),
            teleport_from_bag_var.get(),
            fast_var.get(),
            randomize_var.get(),
            formation_var.get(),
            visit_city_var.get(),
            pan_map_var.get(),
            hits_var.get(), cost_var.get(),
            selected_distance(),
            None if goal_active else max_hunts_var.get().strip(),
            max_teleports_var.get().strip(),
            goal_text,
            None if goal_active else max_searches_var.get().strip(),
        )

    def update_limit_input_states(*_args: object) -> None:
        try:
            goal_active = int(daily_goal_var.get().strip()) > 0
        except ValueError:
            goal_active = False
        state = "disabled" if goal_active else "normal"
        max_hunts_input.configure(state=state)
        max_searches_input.configure(state=state)

    def current_profile_values() -> dict[str, object]:
        distance = selected_distance()
        return {
            "monster_level": level_var.get(),
            "target_mode": target_var.get(),
            "teleport_from_bag": teleport_from_bag_var.get(),
            "randomize_actions": randomize_var.get(),
            "vary_formation": formation_var.get(),
            "visit_city": visit_city_var.get(),
            "pan_map": pan_map_var.get(),
            "distance": f"{distance} km" if distance else "Sin filtro",
            "max_hunts": max_hunts_var.get().strip(),
            "max_teleports": max_teleports_var.get().strip(),
            "max_searches": max_searches_var.get().strip(),
            "daily_goal": daily_goal_var.get().strip(),
            "hits_per_monster": hits_var.get().strip(),
            "spear_cost": cost_var.get().strip(),
        }

    def refresh_profiles(selected: str = "") -> None:
        nonlocal profiles
        profiles = profile_store.load()
        profile_combo.configure(values=sorted(profiles))
        profile_var.set(selected if selected in profiles else tr("Elegir perfil"))

    def load_selected_profile() -> None:
        values = profiles.get(profile_var.get())
        if values is None:
            status_var.show("Selecciona un perfil")
            return
        try:
            level = int(values["monster_level"])
            if level not in ATTACKS_PER_MONSTER:
                raise ValueError("Nivel no válido")
            level_var.set(level)
            hits_var.set(str(values.get("hits_per_monster", ATTACKS_PER_MONSTER[level])))
            cost_var.set(str(values.get("spear_cost", SPEARS_PER_ATTACK.get(level, 0))))
            target_var.set(str(values["target_mode"]))
            teleport_from_bag_var.set(bool(values["teleport_from_bag"]))
            randomize_var.set(values.get("randomize_actions", False))
            formation_var.set(values.get("vary_formation", randomize_var.get()))
            visit_city_var.set(values.get("visit_city", False))
            pan_map_var.set(values.get("pan_map", False))
            distance = str(values["distance"])
            set_distance(None if distance in ("Sin filtro", "No filter") else int(distance.split(" ")[0]))
            max_hunts_var.set(str(values["max_hunts"]))
            max_teleports_var.set(str(values["max_teleports"]))
            max_searches_var.set(str(values["max_searches"]))
            daily_goal_var.set(str(values["daily_goal"]))
        except (KeyError, TypeError, ValueError):
            status_var.show("El perfil seleccionado es inválido")
            return
        status_var.show("Perfil cargado: {}", profile_var.get())

    def save_current_profile() -> None:
        name = simpledialog.askstring(
            tr("Guardar perfil"),
            tr("Nombre del perfil:"),
            parent=root,
        )
        if name is None or not name.strip():
            return
        clean_name = name.strip()
        if clean_name in profiles and not messagebox.askyesno(
            tr("Reemplazar perfil"),
            tr("El perfil '{}' ya existe. ¿Deseas reemplazarlo?", clean_name),
            parent=root,
        ):
            return
        if profile_store.save(clean_name, current_profile_values()):
            refresh_profiles(clean_name)
            status_var.show("Perfil guardado: {}", clean_name)
        else:
            messagebox.showerror(
                tr("No se pudo guardar"),
                tr("Revisa el log de actividad."),
                parent=root,
            )

    def delete_selected_profile() -> None:
        name = profile_var.get()
        if name not in profiles:
            status_var.show("Selecciona un perfil")
            return
        if not messagebox.askyesno(
            tr("Eliminar perfil"),
            tr("¿Eliminar el perfil '{}'?", name),
            parent=root,
        ):
            return
        if profile_store.delete(name):
            refresh_profiles()
            status_var.show("Perfil eliminado: {}", name)

    def update_restart_state(*_args: object) -> None:
        running = worker is not None and worker.is_alive()
        settings_changed = (
            active_settings_signature is not None
            and settings_signature() != active_settings_signature
        )
        restart_button.configure(
            state="normal" if running and settings_changed else "disabled"
        )

    def parse_limit(value: str, label: str, minimum: int) -> int | None:
        try:
            parsed = int(value)
        except ValueError:
            status_var.show("{} debe ser un número entero", detail=label)
            return None
        if parsed < minimum:
            status_var.show("{} debe ser al menos {}", minimum, detail=label)
            return None
        return parsed

    def choose_port(ports: list[int]) -> int | None:
        answer: queue.Queue[int | None] = queue.Queue()

        def ask() -> None:
            if closing or (worker is not None and stop_from_panel):
                answer.put(None)
                return
            selected = simpledialog.askinteger(
                tr("Elegir instancia"), tr("Puerto ADB de BlueStacks ({})", ", ".join(map(str, ports))),
                parent=root, minvalue=1, maxvalue=65535)
            answer.put(selected)

        root.after(0, ask)
        return answer.get()

    def worker_task(current_agent: AgentProtocol) -> None:
        nonlocal worker_result
        result = 2
        connected = False
        try:
            current_agent.adb.verify(choose_port)
            connected = True
            connection_results.put((True, current_agent.adb.device))
            if current_agent.check_assets():
                result = current_agent.run(adb_verified=True)
        except Exception as exc:
            if not connected:
                connection_results.put((False, str(exc)))
            LOGGER.exception("Error inesperado en el agente")
            current_agent.record_runtime_error(
                "error_inesperado",
                "Error inesperado en el agente; revisa el log de actividad",
            )
        worker_result = result

    def connection_task(config: HuntConfig) -> None:
        controller = AdbController(config)
        try:
            controller.verify(choose_port)
            connection_results.put((True, controller.device))
        except Exception as exc:
            LOGGER.exception("No se pudo conectar BlueStacks")
            connection_results.put((False, str(exc)))

    def diagnostic_task(config: HuntConfig) -> None:
        try:
            controller = AdbController(config)
            controller.verify(choose_port)
            connection_results.put((True, controller.device))
            image = controller.capture()
            capture_dir = config.captures_dir / "manual"
            capture_dir.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
            path = capture_dir / f"{stamp}_diagnostico.png"
            if not cv2.imwrite(str(path), image):
                raise OSError(f"No se pudo escribir {path}")
            LOGGER.info("Captura diagnostica guardada: %s", path)
            diagnostic_results.put((True, str(path)))
        except Exception as exc:
            LOGGER.exception("No se pudo guardar la captura diagnóstica")
            ErrorRegistry(config.error_registry_path).record(
                "captura_diagnostica",
                str(exc),
            )
            diagnostic_results.put((False, str(exc)))

    def connect_bluestacks() -> None:
        nonlocal connection_worker
        if connection_worker is not None and connection_worker.is_alive():
            return
        if worker is not None and worker.is_alive():
            status_var.show("El agente ya está usando la conexión ADB")
            return
        if diagnostic_worker is not None and diagnostic_worker.is_alive():
            status_var.show("Espera a que termine la captura diagnóstica")
            return
        config = build_config(args, selected_settings())
        connection_var.show("Conectando a BlueStacks...")
        status_var.show("Comprobando ADB")
        connect_button.configure(state="disabled")
        connection_worker = threading.Thread(
            target=connection_task,
            args=(config,),
            name="bluestacks-connect-worker",
            daemon=True,
        )
        connection_worker.start()

    def capture_diagnostic() -> None:
        nonlocal diagnostic_worker
        if worker is not None and worker.is_alive():
            status_var.show("Detén el agente antes de tomar una captura manual")
            return
        if connection_worker is not None and connection_worker.is_alive():
            status_var.show("Espera a que termine la conexión ADB")
            return
        if diagnostic_worker is not None and diagnostic_worker.is_alive():
            return
        config = build_config(args, selected_settings())
        status_var.show("Guardando captura diagnóstica...")
        diagnostic_button.configure(state="disabled")
        diagnostic_worker = threading.Thread(
            target=diagnostic_task,
            args=(config,),
            name="diagnostic-capture-worker",
            daemon=True,
        )
        diagnostic_worker.start()

    def show_error_history() -> None:
        config = build_config(args, selected_settings())
        records = ErrorRegistry(config.error_registry_path).load_recent(100)
        window = tk.Toplevel(root)
        window.geometry("950x420")
        window.transient(root)
        frame = ttk.Frame(window, padding=12)
        frame.pack(fill="both", expand=True)
        columns = ("fecha", "tipo", "mensaje", "captura")
        tree = ttk.Treeview(frame, columns=columns, show="headings")
        tree.column("fecha", width=170, stretch=False)
        tree.column("tipo", width=180, stretch=False)
        tree.column("mensaje", width=330)
        tree.column("captura", width=240)
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scrollbar.set)
        tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        available = {item.path.name: item.path for item in captures.entries()}

        def render_history(_event=None) -> None:
            window.title(tr("Historial de errores"))
            for key, title in zip(columns, ("Fecha", "Tipo", "Mensaje", "Captura")):
                tree.heading(key, text=tr(title))
            tree.delete(*tree.get_children())
            for record in records:
                filename = Path(record.capture_path).name if record.capture_path else ""
                tree.insert(
                    "",
                    "end",
                    values=(
                        record.timestamp,
                        record.category,
                        english_detail(record.message) if language == "en" else record.message,
                        filename if filename in available else tr("Retirada" if filename else "Sin captura"),
                    ),
                )
            if not records:
                tree.insert("", "end", values=("", tr("Sin errores registrados"), "", ""))

        window.bind("<<LanguageChanged>>", render_history)
        render_history()

        def open_selected_capture(_event: object | None = None) -> None:
            selection = tree.selection()
            if not selection:
                return
            filename = str(tree.item(selection[0], "values")[3])
            for entry in captures.entries():
                if filename == entry.path.name:
                    os.startfile(entry.path)
                    break

        tree.bind("<Double-1>", open_selected_capture)

    def start_agent() -> None:
        nonlocal agent, worker, worker_result, stop_from_panel
        nonlocal active_settings_signature
        if worker is not None and worker.is_alive():
            return
        if connection_worker is not None and connection_worker.is_alive():
            status_var.show("Espera a que termine la conexión ADB")
            return
        if diagnostic_worker is not None and diagnostic_worker.is_alive():
            status_var.show("Espera a que termine la captura diagnóstica")
            return
        daily_goal = parse_limit(daily_goal_var.get(), "Meta diaria", 0)
        hits = parse_limit(hits_var.get(), "Golpes por monstruo", 1)
        cost = parse_limit(cost_var.get(), "Lanzas por golpe", 0)
        if daily_goal is None or hits is None or cost is None:
            return
        hits_var.set(str(hits))
        cost_var.set(str(cost))
        max_teleports = (
            auto_teleports(daily_goal, hits)
            if max_teleports_var.get().strip().lower() == "auto"
            else parse_limit(max_teleports_var.get(), "Tope RTP", 0)
        )
        if max_teleports is None:
            return
        if daily_goal > 0:
            max_hunts, max_searches = effective_run_limits(daily_goal, 1, 1)
        else:
            max_hunts = parse_limit(max_hunts_var.get(), "Marchas", 1)
            max_searches = parse_limit(max_searches_var.get(), "Búsquedas", 1)
            if max_hunts is None or max_searches is None:
                return
        config = build_config(
            args,
            selected_settings(),
            max_hunts=max_hunts,
            max_teleports=max_teleports,
            daily_goal=daily_goal,
            max_searches=max_searches,
        )
        config = replace(config, automatic_captures=auto_var.get())
        agent = agent_factory(config, live=True, debug=args.debug)
        agent.interactive_recovery = True
        active_settings_signature = settings_signature()
        worker_result = None
        stop_from_panel = False
        status_var.show("Cazando nivel {}   ·   {} golpes por baja   ·   Tope de {:,} teleports",
                        config.monster_level, hits, max_teleports)
        connection_var.show("Conectando automáticamente...")
        connect_button.configure(state="disabled")
        start_button.configure(state="disabled")
        stop_button.configure(state="normal")
        restart_button.configure(state="disabled")
        clear_button.configure(state="disabled")
        clean_button.configure(state="disabled")
        auto_check.configure(state="disabled")
        diagnostic_button.configure(state="disabled")
        worker = threading.Thread(
            target=worker_task,
            args=(agent,),
            name="hunt-agent-worker",
            daemon=True,
        )
        worker.start()

    def resolve_intervention(try_back: bool = False) -> None:
        if agent is None or not agent.intervention_requested:
            return
        continue_button.configure(state="disabled")
        recover_button.configure(state="disabled")
        status_var.show("Comprobando la pantalla otra vez...")
        agent.resume_after_intervention(try_back=try_back)

    def sound_alert(remaining: int = 3) -> None:
        if remaining <= 0 or cleaned_up:
            return
        root.bell()
        root.after(450, lambda: sound_alert(remaining - 1))

    def stop_agent() -> None:
        nonlocal stop_from_panel
        if agent is None or worker is None or not worker.is_alive():
            return
        stop_from_panel = True
        agent.stop_requested = True
        status_var.show("Deteniendo de forma segura...")
        stop_button.configure(state="disabled")
        LOGGER.info("Detencion segura solicitada desde el panel")

    def restart_agent() -> None:
        nonlocal restart_pending
        if (
            worker is None
            or not worker.is_alive()
            or active_settings_signature is None
            or settings_signature() == active_settings_signature
        ):
            return
        restart_pending = True
        restart_button.configure(state="disabled")
        stop_agent()
        status_var.show("Deteniendo para reiniciar...")

    def clear_hunt_records() -> None:
        nonlocal agent
        if worker is not None and worker.is_alive():
            status_var.show("Detén el agente antes de borrar los registros")
            return
        registry_path = build_config(args, selected_settings()).hunt_registry_path
        if not registry_path.exists():
            status_var.show("El registro ya está vacío")
            return
        confirmed = messagebox.askyesno(
            tr("Borrar registros"),
            tr("Se eliminará todo el historial de caza y el conteo volverá a cero.\n\n"
               "Los logs y las capturas no se borrarán. Esta acción no se puede deshacer.\n\n"
               "¿Deseas continuar?"),
            default=messagebox.NO,
            parent=root,
        )
        if not confirmed:
            return
        try:
            registry_path.unlink()
        except OSError as exc:
            LOGGER.exception("No se pudo borrar el registro de caza")
            messagebox.showerror(
                tr("No se pudo borrar"),
                tr("No se pudo eliminar {}:\n{}", registry_path.name, exc),
                parent=root,
            )
            return
        agent = None
        active_time.set("00:00:00")
        preview_agent.load_hunt_registry()
        for value in counter_vars.values():
            value.set("0")
        counter_vars["meta_diaria"].set(
            tr("Sin meta")
            if daily_goal_var.get().strip() in {"", "0"}
            else f"0/{daily_goal_var.get().strip()}"
        )
        refresh_limits()
        status_var.show("Registros borrados. El conteo comienza desde cero.")
        LOGGER.info("Registro de caza borrado desde el panel: %s", registry_path)

    def cleanup_and_close() -> None:
        nonlocal cleaned_up
        if cleaned_up:
            return
        cleaned_up = True
        LOGGER.removeHandler(gui_handler)
        gui_handler.close()
        root.destroy()

    def request_close() -> None:
        nonlocal closing
        closing = True
        if worker is not None and worker.is_alive():
            stop_agent()
            status_var.show("Cerrando después de detener de forma segura...")
        else:
            cleanup_and_close()

    def finish_worker() -> None:
        nonlocal worker, restart_pending, active_settings_signature
        result = worker_result
        worker = None
        connect_button.configure(state="normal")
        start_button.configure(state="normal")
        stop_button.configure(state="disabled")
        restart_button.configure(state="disabled")
        clear_button.configure(state="normal")
        clean_button.configure(state="normal")
        if not args.no_captures:
            auto_check.configure(state="normal")
        update_size()
        diagnostic_button.configure(state="normal")
        continue_button.configure(state="disabled")
        recover_button.configure(state="disabled")
        if settings_signature() != active_settings_signature:
            refresh_limits()
        active_settings_signature = None
        if stop_from_panel:
            status_var.show("Detenido de forma segura")
        elif result == 0:
            status_var.show("Meta diaria cumplida" if agent and agent.config.daily_monster_goal
                           and agent.daily_monsters_today >= agent.config.daily_monster_goal
                           else "Sesión completada")
        else:
            status_var.show("Ejecución detenida. Revisa la actividad.")
            sound_alert()
        if closing:
            cleanup_and_close()
        elif restart_pending:
            restart_pending = False
            root.after(300, start_agent)

    def render_activity() -> None:
        log_view.configure(state="normal")
        log_view.delete("1.0", "end")
        log_view.insert("end", "".join(row[language] + "\n" for row in activity))
        log_view.see("end")
        log_view.configure(state="disabled")

    def poll_panel() -> None:
        nonlocal connection_worker, diagnostic_worker, intervention_seen
        while True:
            try:
                message = log_messages.get_nowait()
            except queue.Empty:
                break
            activity.append(message)
            log_view.configure(state="normal")
            log_view.insert("end", message[language] + "\n")
            if int(log_view.index("end-1c").split(".")[0]) > 1500:
                log_view.delete("1.0", "300.0")
            log_view.see("end")
            log_view.configure(state="disabled")

        while True:
            try:
                connected, detail = connection_results.get_nowait()
            except queue.Empty:
                break
            if connected:
                connection_var.show("ADB conectado: {}", detail)
                if worker is None or not worker.is_alive():
                    status_var.show("Listo para iniciar")
            else:
                connection_var.show("ADB no conectado")
                status_var.show("Conexión fallida: {}", detail=detail)
        if connection_worker is not None and not connection_worker.is_alive():
            connection_worker = None
            if worker is None or not worker.is_alive():
                connect_button.configure(state="normal")

        while True:
            try:
                diagnostic_ok, diagnostic_detail = diagnostic_results.get_nowait()
            except queue.Empty:
                break
            if diagnostic_ok:
                status_var.show("Captura guardada: {}", diagnostic_detail)
            else:
                status_var.show("Fallo de captura: {}", detail=diagnostic_detail)
                sound_alert()
        if diagnostic_worker is not None and not diagnostic_worker.is_alive():
            diagnostic_worker = None
            if worker is None or not worker.is_alive():
                diagnostic_button.configure(state="normal")

        if agent is not None:
            active_time.set(clock_text(agent.clock.seconds))
            counter_vars["ataques_sesion"].set(str(agent.hunts_done))
            counter_vars["monstruos_sesion"].set(str(agent.monsters_done))
            counter_vars["ataques_historicos"].set(str(agent.historical_hunts))
            counter_vars["monstruos_historicos"].set(str(agent.historical_monsters))
            counter_vars["teleports"].set(str(agent.teleports_done))
            counter_vars["busquedas"].set(str(agent.searches_done))
            attack = agent.mean_attack_seconds
            capture = agent.mean_capture_ms
            counter_vars["tiempo_ataque"].set(f"{attack:.2f} s" if attack else "—")
            counter_vars["tiempo_captura"].set(f"{capture:.0f} ms" if capture else "—")
            counter_vars["promedio"].set(
                elapsed_text(agent.mean_hunt_seconds) if agent.mean_hunt_seconds else "—"
            )
            counter_vars["lanzas"].set(
                f"{agent.session_spears:,}" if agent.config.spears_per_attack else "—"
            )
            if worker is not None:
                cfg = agent.config
                display_goal(agent, cfg.monster_level, cfg.daily_monster_goal,
                             cfg.attacks_per_monster, cfg.spears_per_attack,
                             cfg.max_hunts, agent.hunts_done)
            if agent.intervention_requested:
                status_var.show("ATENCIÓN: {}", detail=agent.intervention_reason or "Revisa BlueStacks")
                continue_button.configure(state="normal")
                recover_button.configure(state="normal")
                if not intervention_seen:
                    intervention_seen = True
                    sound_alert()
            else:
                continue_button.configure(state="disabled")
                recover_button.configure(state="disabled")
                intervention_seen = False

        if worker is not None and not worker.is_alive() and worker_result is not None:
            finish_worker()
        if not cleaned_up:
            root.after(200, poll_panel)

    def refresh_language() -> None:
        root.title(f"Hunt Agent {VERSION}  •  {tr('Caza de monstruos')}")
        for text, variable in captions.items():
            variable.set(tr(text))
        tabs.tab(setup, text=tr("Caza"))
        tabs.tab(limits, text=tr("Límites y herramientas"))
        if profile_combo.current() < 0:
            profile_var.set(tr("Elegir perfil"))
        set_distance(selected_distance())
        status_var.refresh()
        connection_var.refresh()
        render_activity()
        update_size()
        refresh_limits()
        for window in root.winfo_children():
            if isinstance(window, tk.Toplevel):
                window.event_generate("<<LanguageChanged>>")

    def change_language(_event) -> None:
        nonlocal language
        language = list(LANGUAGES)[language_combo.current()]
        refresh_language()
        try:
            update_preferences(CONFIG.preferences_path, language=language)
        except OSError:
            status_var.show("El idioma solo se aplicará en esta sesión.")

    language_combo.bind("<<ComboboxSelected>>", change_language)
    connect_button.configure(command=connect_bluestacks)
    start_button.configure(command=start_agent)
    stop_button.configure(command=stop_agent)
    restart_button.configure(command=restart_agent)
    clear_button.configure(command=clear_hunt_records)
    continue_button.configure(command=resolve_intervention)
    recover_button.configure(command=lambda: resolve_intervention(try_back=True))
    diagnostic_button.configure(command=capture_diagnostic)
    errors_button.configure(command=show_error_history)
    load_profile_button.configure(command=load_selected_profile)
    save_profile_button.configure(command=save_current_profile)
    delete_profile_button.configure(command=delete_selected_profile)
    for variable in (
        level_var,
        target_var,
        teleport_from_bag_var,
        fast_var,
        randomize_var,
        formation_var,
        visit_city_var,
        pan_map_var,
        hits_var,
        cost_var,
        max_hunts_var,
        max_teleports_var,
        daily_goal_var,
        max_searches_var,
    ):
        variable.trace_add("write", update_restart_state)
    distance_combo.bind("<<ComboboxSelected>>", update_restart_state)
    daily_goal_var.trace_add("write", update_limit_input_states)
    level_var.trace_add("write", change_level)
    for variable in (hits_var, cost_var, max_hunts_var, max_teleports_var, daily_goal_var):
        variable.trace_add("write", refresh_limits)
    update_limit_input_states()
    refresh_language()
    root.protocol("WM_DELETE_WINDOW", request_close)
    root.update_idletasks()
    width = max(980, root.winfo_reqwidth())
    height = max(615, min(720, root.winfo_screenheight() - 110))
    x = max(0, (root.winfo_screenwidth() - width) // 2)
    y = max(0, (root.winfo_screenheight() - height) // 2 - 20)
    root.geometry(f"{width}x{height}+{x}+{y}")
    root.after(200, poll_panel)
    root.mainloop()
    return 0
