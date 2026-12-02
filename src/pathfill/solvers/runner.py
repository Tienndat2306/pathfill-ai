"""Headless guarded solver runner measuring pure CPU time per solver."""

from __future__ import annotations

import time

from pathfill.core.board import Board
from pathfill.core.guard import guarded
from pathfill.core.rules import count_ordered_checkpoints
from pathfill.solvers.base import Budget, Solver, SolverResult


def run_solver(
    solver: Solver,
    board: Board,
    budget: Budget,
    strict: bool = False,
) -> SolverResult:
    """Run `solver` through `ConstraintGuard` and return a `SolverResult`.

    Measures CPU time strictly around `next(gen)` so UI/wrapper overhead does
    not pollute solver timing.
    """
    gen, report = guarded(solver, board, budget, strict=strict)

    cpu_seconds = 0.0
    solved = False
    final_path: list[int] = []
    best_coverage = 0
    best_checkpoints = 0
    nodes = 0
    backtracks = 0
    memory_states = 0
    reason = ""
    extra: dict = {}

    while True:
        t0 = time.perf_counter()
        try:
            ev = next(gen)
        except StopIteration:
            cpu_seconds += time.perf_counter() - t0
            break
        cpu_seconds += time.perf_counter() - t0

        nodes = ev.nodes
        if "backtracks" in ev.info:
            backtracks = max(backtracks, int(ev.info["backtracks"]))
        if "restarts" in ev.info:
            backtracks = max(backtracks, int(ev.info["restarts"]))
        if "memory" in ev.info:
            memory_states = max(memory_states, int(ev.info["memory"]))

        if ev.path:
            cov = len(ev.path)
            cps = count_ordered_checkpoints(board, ev.path)
            if cov > best_coverage:
                best_coverage = cov
            if cps > best_checkpoints:
                best_checkpoints = cps

        if ev.kind == "solved":
            solved = True
            final_path = list(ev.path)
            best_coverage = len(final_path)
            best_checkpoints = board.num_checkpoints
            extra = dict(ev.info)
            break
        if ev.kind == "failed":
            solved = False
            final_path = list(ev.path)
            reason = str(ev.info.get("reason", "failed"))
            extra = dict(ev.info)
            break

    return SolverResult(
        algo=solver.name,
        solved=solved and not report.disqualified,
        path=final_path,
        cpu_seconds=cpu_seconds,
        nodes=nodes,
        backtracks=backtracks,
        memory_states=max(1, memory_states),
        best_coverage=best_coverage,
        best_checkpoints=best_checkpoints,
        violations=report.violations,
        reason=reason,
        extra=extra,
    )
