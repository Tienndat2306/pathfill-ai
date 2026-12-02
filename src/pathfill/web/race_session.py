"""Headless 5-Solver AI Race session manager for WebSocket streaming."""

from __future__ import annotations

import random
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

from pathfill.analysis.scoring import ScoreBreakdown, aggregate_scores, score_race
from pathfill.core.board import Board
from pathfill.core.guard import GuardReport, guarded
from pathfill.core.rules import count_ordered_checkpoints
from pathfill.generator.level_gen import generate_level
from pathfill.generator.presets import PRESETS
from pathfill.solvers import (
    ALL_SOLVER_NAMES,
    Budget,
    SolverResult,
    StepEvent,
    create_solvers,
)
from pathfill.web.serializers import serialize_board, serialize_breakdown

SPEED_OPTIONS = [1, 5, 25, 100]
ROUND_OPTIONS = [1, 3, 5]


@dataclass
class RacerState:
    """Mutable runtime state of one AI solver in a race round."""

    algo: str
    gen: Iterator[StepEvent]
    report: GuardReport
    status: str = "IDLE"
    path: list[int] = field(default_factory=list)
    cpu_seconds: float = 0.0
    nodes: int = 0
    backtracks: int = 0
    memory_states: int = 1
    best_coverage: int = 0
    best_checkpoints: int = 0
    reason: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    def to_result(self, board: Board) -> SolverResult:
        solved = self.status == "SOLVED" and not self.report.disqualified
        return SolverResult(
            algo=self.algo,
            solved=solved,
            path=list(self.path),
            cpu_seconds=self.cpu_seconds,
            nodes=self.nodes,
            backtracks=self.backtracks,
            memory_states=max(1, self.memory_states),
            best_coverage=board.free_cells if solved else self.best_coverage,
            best_checkpoints=board.num_checkpoints if solved else self.best_checkpoints,
            violations=self.report.violations,
            reason=self.reason or self.status.lower(),
            extra=dict(self.extra),
        )

    def to_dict(self, board: Board) -> dict[str, Any]:
        cov = board.free_cells if self.status == "SOLVED" else self.best_coverage
        cps = board.num_checkpoints if self.status == "SOLVED" else self.best_checkpoints
        safe_extra: dict[str, Any] = {}
        for k, v in self.extra.items():
            if isinstance(v, (int, float, str, bool)) or v is None:
                safe_extra[k] = round(v, 3) if isinstance(v, float) else v
            elif k == "pheromones" and isinstance(v, list):
                safe_extra[k] = v
        return {
            "algo": self.algo,
            "status": self.status,
            "path": list(self.path),
            "cpu_ms": round(self.cpu_seconds * 1000.0, 2),
            "nodes": self.nodes,
            "backtracks": self.backtracks,
            "memory_states": self.memory_states,
            "best_coverage": cov,
            "best_checkpoints": cps,
            "violations": self.report.violations,
            "reason": self.reason,
            "extra": safe_extra,
        }


class RaceSession:
    """Manages a multi-solver lockstep race session (1, 3, or 5 rounds) for a WebSocket client."""

    def __init__(
        self,
        level: str = "medium",
        seed: int | None = None,
        rounds: int = 1,
        timeout: float = 10.0,
        speed: int = 5,
        algos: list[str] | None = None,
    ) -> None:
        self.level = level if level in PRESETS else "medium"
        self.base_seed = seed if seed is not None else random.SystemRandom().randint(1, 999_999)
        self.total_rounds = rounds if rounds in ROUND_OPTIONS else 1
        self.current_round = 1
        self.timeout = max(1.0, min(60.0, float(timeout)))
        self.speed = speed if speed in SPEED_OPTIONS else 5
        self.selected_algos: list[str] = self._normalize_algos(algos)

        self.running = False
        self.round_finished = False
        self.board: Board
        self.racers: list[RacerState] = []
        self.round_rankings: list[ScoreBreakdown] = []
        self.all_rounds_history: list[list[ScoreBreakdown]] = []

        self.setup_round(self.base_seed, reset_history=True)

    @staticmethod
    def _normalize_algos(algos: list[str] | None) -> list[str]:
        if not algos:
            return list(ALL_SOLVER_NAMES)
        valid = [a for a in ALL_SOLVER_NAMES if a in algos]
        return valid if valid else list(ALL_SOLVER_NAMES)

    def set_algos(self, algos: list[str] | None) -> None:
        self.selected_algos = self._normalize_algos(algos)

    def setup_round(self, seed: int, reset_history: bool = False) -> None:
        if reset_history:
            self.all_rounds_history = []
            self.current_round = 1
            self.base_seed = seed

        self.board, _ = generate_level(self.level, seed=seed)
        # Enforce timeout by accumulated solver CPU time in `step()`, not wall-clock animation/pause time.
        budget = Budget(max_seconds=float("inf"), max_nodes=1_000_000, max_memory_states=200_000)
        self.racers = []
        for solver in create_solvers(self.selected_algos, seed=seed):
            gen, report = guarded(solver, self.board, budget, strict=False)
            self.racers.append(
                RacerState(
                    algo=solver.name,
                    gen=gen,
                    report=report,
                    path=[self.board.start],
                )
            )

        self.running = False
        self.round_finished = False
        self.round_rankings = []

    def setup_custom_board(self, board: Board) -> None:
        """Initialize a single-round race on a user-supplied custom or shared board."""
        self.all_rounds_history = []
        self.current_round = 1
        self.total_rounds = 1
        self.base_seed = board.seed if board.seed is not None else 42
        self.board = board

        budget = Budget(max_seconds=float("inf"), max_nodes=1_000_000, max_memory_states=200_000)
        self.racers = []
        for solver in create_solvers(self.selected_algos, seed=self.base_seed):
            gen, report = guarded(solver, self.board, budget, strict=False)
            self.racers.append(
                RacerState(
                    algo=solver.name,
                    gen=gen,
                    report=report,
                    path=[self.board.start],
                )
            )

        self.running = False
        self.round_finished = False
        self.round_rankings = []

    def start(self) -> None:
        if self.round_finished:
            if self.current_round < self.total_rounds:
                self.current_round += 1
                self.setup_round(self.base_seed + self.current_round - 1, reset_history=False)
            else:
                self.setup_round(self.base_seed, reset_history=True)
        self.running = True
        for r in self.racers:
            if r.status == "IDLE":
                r.status = "RUNNING"

    def pause(self) -> None:
        self.running = False

    def set_speed(self, speed: int) -> None:
        if speed in SPEED_OPTIONS:
            self.speed = speed

    def step(self, max_wall_seconds: float = 0.02) -> bool:
        """Advance each active solver by up to `self.speed` events within a frame time slice.

        Returns True if state changed.
        """
        if not self.running or self.round_finished:
            return False

        slice_start = time.perf_counter()
        any_active = False
        for r in self.racers:
            if r.status not in ("IDLE", "RUNNING"):
                continue
            r.status = "RUNNING"
            any_active = True

            for i in range(self.speed):
                if r.cpu_seconds >= self.timeout:
                    r.status = "FAILED"
                    r.reason = "time limit"
                    break
                if i > 0 and (time.perf_counter() - slice_start) >= max_wall_seconds:
                    break
                t0 = time.perf_counter()
                try:
                    ev = next(r.gen)
                except StopIteration:
                    r.cpu_seconds += time.perf_counter() - t0
                    if r.status == "RUNNING":
                        r.status = "FAILED"
                        r.reason = "exhausted"
                    break
                r.cpu_seconds += time.perf_counter() - t0

                r.nodes = ev.nodes
                if ev.path:
                    r.path = list(ev.path)
                    cov = len(ev.path)
                    cps = count_ordered_checkpoints(self.board, ev.path)
                    if cov > r.best_coverage:
                        r.best_coverage = cov
                    if cps > r.best_checkpoints:
                        r.best_checkpoints = cps
                if "backtracks" in ev.info:
                    r.backtracks = max(r.backtracks, int(ev.info["backtracks"]))
                if "restarts" in ev.info:
                    r.backtracks = max(r.backtracks, int(ev.info["restarts"]))
                if "memory" in ev.info:
                    r.memory_states = max(r.memory_states, int(ev.info["memory"]))
                r.extra = dict(ev.info)

                if ev.kind == "solved":
                    r.status = "SOLVED"
                    r.reason = "solved"
                    break
                if ev.kind == "failed":
                    r.status = "FAILED"
                    r.reason = str(ev.info.get("reason", "failed"))
                    break
                if r.cpu_seconds >= self.timeout:
                    r.status = "FAILED"
                    r.reason = "time limit"
                    break

        if not any_active or all(r.status in ("SOLVED", "FAILED") for r in self.racers):
            self.running = False
            self.round_finished = True
            results = [r.to_result(self.board) for r in self.racers]
            self.round_rankings = score_race(self.board, results)
            self.all_rounds_history.append(self.round_rankings)

        return True

    def snapshot(self, include_board: bool = True) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "type": "race_state",
            "level": self.level,
            "base_seed": self.base_seed,
            "current_round": self.current_round,
            "total_rounds": self.total_rounds,
            "timeout": self.timeout,
            "speed": self.speed,
            "running": self.running,
            "round_finished": self.round_finished,
            "available_algos": list(ALL_SOLVER_NAMES),
            "selected_algos": list(self.selected_algos),
            "racers": [r.to_dict(self.board) for r in self.racers],
            "round_rankings": [serialize_breakdown(b) for b in self.round_rankings],
            "cumulative": aggregate_scores(self.all_rounds_history) if self.all_rounds_history else [],
            "rounds_completed": len(self.all_rounds_history),
        }
        if include_board:
            payload["board"] = serialize_board(self.board)
        return payload
