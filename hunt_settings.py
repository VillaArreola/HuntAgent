"""Construccion de configuraciones de ejecucion desde la CLI o el panel."""

from __future__ import annotations

import argparse
from dataclasses import replace

from hunt_config import ATTACKS_PER_MONSTER, CONFIG, HuntConfig
from hunt_models import LiveSettings
from hunt_captures import captures_enabled

DAILY_GOAL_RUN_LIMIT = 1_000_000


def effective_run_limits(daily_goal: int, max_hunts: int, max_searches: int) -> tuple[int, int]:
    if daily_goal > 0:
        return DAILY_GOAL_RUN_LIMIT, DAILY_GOAL_RUN_LIMIT
    return max_hunts, max_searches


def auto_teleports(goal: int, hits: int) -> int:
    return goal * hits if goal else CONFIG.max_teleports


def build_config(
    args: argparse.Namespace,
    settings: LiveSettings,
    max_hunts: int | None = None,
    max_teleports: int | None = None,
    daily_goal: int | None = None,
    max_searches: int | None = None,
) -> HuntConfig:
    goal = args.daily_goal if daily_goal is None else daily_goal
    hunts, searches = effective_run_limits(goal, args.max_hunts, args.max_searches)
    teleports = args.max_teleports if max_teleports is None else max_teleports
    if teleports is None:
        teleports = auto_teleports(goal, settings.hits_per_monster or ATTACKS_PER_MONSTER[settings.monster_level])
    return replace(
        CONFIG,
        device=f"127.0.0.1:{args.adb_port}" if getattr(args, "adb_port", None) else CONFIG.device,
        monster_level=settings.monster_level,
        catapults_only=settings.catapults_only,
        cavalry_catapults_only=settings.cavalry_catapults_only,
        teleport_from_bag=settings.teleport_from_bag,
        fast_mode=settings.fast_mode,
        randomize_actions=settings.randomize_actions,
        vary_formation=settings.vary_formation,
        visit_city=settings.visit_city,
        pan_map=settings.pan_map,
        automatic_captures=not getattr(args, "no_captures", False) and captures_enabled(CONFIG.preferences_path),
        hits_per_monster=settings.hits_per_monster,
        spear_cost=settings.spear_cost,
        max_distance_km=settings.max_distance_km,
        max_hunts=hunts if max_hunts is None else max_hunts,
        max_teleports=teleports,
        daily_monster_goal=goal,
        max_searches=searches if max_searches is None else max_searches,
        catapult_threshold=args.catapult_threshold,
        action_delay=args.action_delay,
        monster_ready_delay=args.monster_ready_delay,
        queue_poll_interval=args.queue_poll,
        queue_refresh_after=args.queue_refresh_after,
        max_queue_wait=args.max_queue_wait,
    )
