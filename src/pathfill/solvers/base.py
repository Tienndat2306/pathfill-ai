"""Solver protocol, StepEvent, Budget, and Metrics definitions."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

from pathfill.core.board import Board

EventKind = Literal["place", "backtrack", "iteration", "solved", "failed"]
GuardMode = Literal["prefix", "hamilton"]


@dataclass
class Budget:
    """Resource limits for a solver run."""

    max_seconds: float = 10.0
    max_nodes: int = 500_000
    max_memory_states: int = 200_000


@dataclass
class StepEvent:
    """Single step emitted by a solver generator for UI animation and monitoring."""

    kind: EventKind
    path: list[int]
    nodes: int
    info: dict[str, Any] = field(default_factory=dict)


@dataclass
class SolverResult:
    """Summary metrics for a completed solver run."""

    algo: str
    solved: bool
    path: list[int]
    cpu_seconds: float
    nodes: int
    backtracks: int = 0
    memory_states: int = 0
    best_coverage: int = 0
    best_checkpoints: int = 0
    violations: int = 0
    reason: str = ""
    extra: dict[str, Any] = field(default_factory=dict)


class Solver(Protocol):
    """Protocol implemented by all AI solvers."""

    name: str
    guard_mode: GuardMode

    def solve(self, board: Board, budget: Budget) -> Iterator[StepEvent]:
        ...
