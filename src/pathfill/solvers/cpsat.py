"""OR-Tools CP-SAT reference solver using AddCircuit + checkpoint ordering constraints."""

from __future__ import annotations

import math
from collections.abc import Iterator

from pathfill.core.board import Board
from pathfill.solvers.base import Budget, GuardMode, StepEvent


class CPSATSolver:
    """Exact Constraint Programming solver via Google OR-Tools CP-SAT (`AddCircuit`).

    Runs single-threaded (`num_search_workers = 1`) so it stays lightweight during AI Race.
    """

    name: str = "CP-SAT"
    guard_mode: GuardMode = "hamilton"

    def __init__(self, max_solve_seconds: float = 8.0, num_workers: int = 1) -> None:
        self.max_solve_seconds = max(0.5, float(max_solve_seconds))
        self.num_workers = max(1, int(num_workers))

    def solve(self, board: Board, budget: Budget) -> Iterator[StepEvent]:
        try:
            from ortools.sat.python import cp_model
        except ImportError:
            yield StepEvent(
                kind="failed",
                path=[],
                nodes=1,
                info={"reason": "ortools not installed", "memory": 1},
            )
            return

        free_cells = [c for c in range(board.h * board.w) if c not in board.blocked]
        n = len(free_cells)
        if n == 0:
            yield StepEvent(kind="failed", path=[], nodes=1, info={"reason": "empty board", "memory": 1})
            return

        if n == 1:
            if board.start == board.goal:
                yield StepEvent(
                    kind="solved",
                    path=[board.start],
                    nodes=1,
                    info={"status": "OPTIMAL", "branches": 0, "conflicts": 0, "memory": 1},
                )
            else:
                yield StepEvent(
                    kind="failed",
                    path=[],
                    nodes=1,
                    info={"reason": "unsolvable", "memory": 1},
                )
            return

        cell_to_idx = {c: idx for idx, c in enumerate(free_cells)}
        start_idx = cell_to_idx[board.start]
        goal_idx = cell_to_idx[board.goal]

        model = cp_model.CpModel()
        arc_vars: dict[tuple[int, int], cp_model.IntVar] = {}
        arcs: list[tuple[int, int, cp_model.IntVar]] = []

        # Real directed edges along grid adjacency
        for u in free_cells:
            ui = cell_to_idx[u]
            for v in board.adj[u]:
                vi = cell_to_idx[v]
                if u == board.goal or v == board.start:
                    continue
                var = model.NewBoolVar(f"e_{ui}_{vi}")
                arc_vars[(ui, vi)] = var
                arcs.append((ui, vi, var))

        # Closing arc from goal -> start fixed to 1 turns Hamiltonian path into a single circuit
        close_var = model.NewConstant(1)
        arcs.append((goal_idx, start_idx, close_var))
        model.AddCircuit(arcs)

        # Position variables for strictly ascending checkpoint order
        pos = [model.NewIntVar(0, n - 1, f"pos_{i}") for i in range(n)]
        model.Add(pos[start_idx] == 0)
        model.Add(pos[goal_idx] == n - 1)

        for (ui, vi), var in arc_vars.items():
            model.Add(pos[vi] == pos[ui] + 1).OnlyEnforceIf(var)

        cp_cells = board.checkpoint_cells
        for k in range(len(cp_cells) - 1):
            c_a = cell_to_idx[cp_cells[k]]
            c_b = cell_to_idx[cp_cells[k + 1]]
            model.Add(pos[c_a] < pos[c_b])

        num_vars = len(arc_vars) + n
        yield StepEvent(
            kind="iteration",
            path=[],
            nodes=1,
            info={"status": "solving", "vars": num_vars, "memory": num_vars},
        )

        solver = cp_model.CpSolver()
        time_limit = (
            min(budget.max_seconds, self.max_solve_seconds)
            if math.isfinite(budget.max_seconds)
            else self.max_solve_seconds
        )
        solver.parameters.max_time_in_seconds = max(0.05, float(time_limit))
        solver.parameters.num_search_workers = self.num_workers

        status = solver.Solve(model)
        branches = int(solver.NumBranches())
        conflicts = int(solver.NumConflicts())
        nodes = max(1, branches + conflicts)

        if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            # Reconstruct path starting from start_idx
            next_map: dict[int, int] = {}
            for (ui, vi), var in arc_vars.items():
                if solver.Value(var) == 1:
                    next_map[ui] = vi

            path: list[int] = [board.start]
            cur = start_idx
            visited = {cur}
            while len(path) < n and cur in next_map:
                nxt = next_map[cur]
                if nxt in visited:
                    break
                visited.add(nxt)
                path.append(free_cells[nxt])
                cur = nxt

            yield StepEvent(
                kind="solved",
                path=path,
                nodes=nodes,
                info={
                    "status": solver.StatusName(status),
                    "branches": branches,
                    "conflicts": conflicts,
                    "memory": num_vars,
                },
            )
            return

        reason = "no solution" if status == cp_model.INFEASIBLE else "time limit"
        yield StepEvent(
            kind="failed",
            path=[],
            nodes=nodes,
            info={
                "reason": reason,
                "status": solver.StatusName(status),
                "branches": branches,
                "conflicts": conflicts,
                "memory": num_vars,
            },
        )
