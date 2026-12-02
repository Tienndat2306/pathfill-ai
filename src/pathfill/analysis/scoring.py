"""AI Race scoring formula (0-100 points per board, 0 if any hard-constraint violation)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from pathfill.core.board import Board
from pathfill.solvers.base import SolverResult


@dataclass(frozen=True)
class ScoreBreakdown:
    """Detailed score components for one solver on one board."""

    algo: str
    solved: bool
    violations: int
    correctness: float
    speed: float
    efficiency: float
    memory: float
    reliability: float
    progress: float
    total: float
    cpu_seconds: float
    nodes: int
    memory_states: int
    reason: str = ""


def score_race(board: Board, results: Sequence[SolverResult]) -> list[ScoreBreakdown]:
    """Score a set of solver results on the same `board` and return them ranked best-first.

    Formula (max 100 pts):
    - If `violations > 0`: total = 0 (disqualified).
    - If `solved`:
        correctness = 50
        speed       = 20 * (t_min / t)
        efficiency  = 15 * (nodes_min / nodes)
        memory      = 5  * (mem_min / mem)
        reliability = 10
    - If `not solved`:
        progress    = min(30, 30 * (best_coverage / free_cells) * (best_checkpoints / K))
    """
    valid_solved = [r for r in results if r.solved and r.violations == 0]

    t_min = min((max(r.cpu_seconds, 1e-6) for r in valid_solved), default=1.0)
    nodes_min = min((max(r.nodes, 1) for r in valid_solved), default=1)
    mem_min = min((max(r.memory_states, 1) for r in valid_solved), default=1)

    free_cells = max(1, board.free_cells)
    k_total = max(1, board.num_checkpoints)

    breakdowns: list[ScoreBreakdown] = []
    for r in results:
        if r.violations > 0:
            breakdowns.append(
                ScoreBreakdown(
                    algo=r.algo,
                    solved=False,
                    violations=r.violations,
                    correctness=0.0,
                    speed=0.0,
                    efficiency=0.0,
                    memory=0.0,
                    reliability=0.0,
                    progress=0.0,
                    total=0.0,
                    cpu_seconds=r.cpu_seconds,
                    nodes=r.nodes,
                    memory_states=r.memory_states,
                    reason=r.reason or "disqualified (hard constraint violation)",
                )
            )
            continue

        if r.solved:
            correctness = 50.0
            speed = 20.0 * (t_min / max(r.cpu_seconds, 1e-6))
            efficiency = 15.0 * (nodes_min / max(r.nodes, 1))
            memory = 5.0 * (mem_min / max(r.memory_states, 1))
            reliability = 10.0
            total = min(100.0, correctness + speed + efficiency + memory + reliability)
            breakdowns.append(
                ScoreBreakdown(
                    algo=r.algo,
                    solved=True,
                    violations=0,
                    correctness=round(correctness, 2),
                    speed=round(speed, 2),
                    efficiency=round(efficiency, 2),
                    memory=round(memory, 2),
                    reliability=round(reliability, 2),
                    progress=0.0,
                    total=round(total, 2),
                    cpu_seconds=r.cpu_seconds,
                    nodes=r.nodes,
                    memory_states=r.memory_states,
                    reason="solved",
                )
            )
        else:
            cov_ratio = min(1.0, r.best_coverage / free_cells)
            cp_ratio = min(1.0, r.best_checkpoints / k_total)
            progress = min(30.0, 30.0 * cov_ratio * cp_ratio)
            breakdowns.append(
                ScoreBreakdown(
                    algo=r.algo,
                    solved=False,
                    violations=0,
                    correctness=0.0,
                    speed=0.0,
                    efficiency=0.0,
                    memory=0.0,
                    reliability=0.0,
                    progress=round(progress, 2),
                    total=round(progress, 2),
                    cpu_seconds=r.cpu_seconds,
                    nodes=r.nodes,
                    memory_states=r.memory_states,
                    reason=r.reason or "failed",
                )
            )

    breakdowns.sort(key=lambda b: (-b.total, b.cpu_seconds, b.nodes))
    return breakdowns


def aggregate_scores(rounds: Sequence[Sequence[ScoreBreakdown]]) -> list[dict[str, float | int | str]]:
    """Aggregate scores across Best-of-N rounds and rank by total score (tie-break: lower time)."""
    totals: dict[str, dict[str, float | int | str]] = {}
    for rnd in rounds:
        for b in rnd:
            entry = totals.setdefault(
                b.algo,
                {
                    "algo": b.algo,
                    "rounds": 0,
                    "solved": 0,
                    "total_score": 0.0,
                    "total_time": 0.0,
                    "total_nodes": 0,
                    "violations": 0,
                },
            )
            entry["rounds"] = int(entry["rounds"]) + 1
            entry["solved"] = int(entry["solved"]) + (1 if b.solved else 0)
            entry["total_score"] = round(float(entry["total_score"]) + b.total, 2)
            entry["total_time"] = float(entry["total_time"]) + b.cpu_seconds
            entry["total_nodes"] = int(entry["total_nodes"]) + b.nodes
            entry["violations"] = int(entry["violations"]) + b.violations

    ranked = list(totals.values())
    ranked.sort(key=lambda e: (-float(e["total_score"]), float(e["total_time"])))
    return ranked
