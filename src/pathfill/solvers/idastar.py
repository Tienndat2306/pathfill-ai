"""IDA* (Iterative Deepening A*) solver with O(N) memory and structural heuristic."""

from __future__ import annotations

import math
import time
from collections.abc import Iterator

from pathfill.core.board import Board
from pathfill.core.rules import next_expected_checkpoint
from pathfill.solvers.base import Budget, GuardMode, StepEvent
from pathfill.solvers.pruning import (
    _board_parity_masks,
    count_dead_ends_estimate,
    feasible,
    ordered_moves,
)


class IDAStarSolver:
    """Iterative Deepening A* using O(N) stack memory and f = g + h threshold pruning."""

    name: str = "IDA*"
    guard_mode: GuardMode = "prefix"

    def __init__(
        self,
        w_dead: float = 2.0,
        w_cp: float = 1.5,
        use_pruning: bool = True,
    ) -> None:
        self.w_dead = w_dead
        self.w_cp = w_cp
        self.use_pruning = use_pruning

    def _heuristic(self, board: Board, pos: int, mask: int) -> float:
        rem = board.free_cells - mask.bit_count()
        dead = count_dead_ends_estimate(board, pos, mask)
        next_cp = next_expected_checkpoint(board, mask)
        target = (
            board.checkpoint_cells[next_cp - 1]
            if next_cp <= board.num_checkpoints
            else board.goal
        )
        dist_cp = board.manhattan(pos, target)
        return rem + self.w_dead * dead + self.w_cp * dist_cp

    def solve(self, board: Board, budget: Budget) -> Iterator[StepEvent]:
        start_time = time.perf_counter()
        even_mask, odd_mask = _board_parity_masks(board)

        start = board.start
        start_mask = 1 << start
        free_mask = board.free_mask
        nodes = 1
        backtracks = 0
        iterations = 0
        max_depth = 1
        best_path: list[int] = [start]

        yield StepEvent(
            kind="place",
            path=[start],
            nodes=nodes,
            info={"bound": 0.0, "iterations": 0, "backtracks": 0, "memory": 1},
        )

        if start_mask == free_mask:
            if start == board.goal:
                yield StepEvent(
                    kind="solved",
                    path=[start],
                    nodes=nodes,
                    info={"bound": 0.0, "iterations": 1, "backtracks": 0, "memory": 1},
                )
            else:
                yield StepEvent(
                    kind="failed",
                    path=[start],
                    nodes=nodes,
                    info={"reason": "unsolvable", "memory": 1},
                )
            return

        if self.use_pruning and not feasible(board, start, start_mask, even_mask, odd_mask):
            yield StepEvent(
                kind="failed",
                path=[start],
                nodes=nodes,
                info={"reason": "infeasible start", "memory": 1},
            )
            return

        bound = self._heuristic(board, start, start_mask)

        while True:
            iterations += 1
            next_bound = math.inf
            first_moves = ordered_moves(board, start, start_mask)
            # Explicit stack frames: (pos, mask, g, idx, moves)
            stack: list[tuple[int, int, int, int, list[int]]] = [(start, start_mask, 0, 0, first_moves)]
            path: list[int] = [start]

            while stack:
                if nodes >= budget.max_nodes:
                    yield StepEvent(
                        kind="failed",
                        path=list(best_path),
                        nodes=nodes,
                        info={
                            "reason": "node limit",
                            "bound": bound,
                            "iterations": iterations,
                            "backtracks": backtracks,
                            "memory": max_depth,
                        },
                    )
                    return

                if (nodes & 63) == 0 and (time.perf_counter() - start_time) >= budget.max_seconds:
                    yield StepEvent(
                        kind="failed",
                        path=list(best_path),
                        nodes=nodes,
                        info={
                            "reason": "time limit",
                            "bound": bound,
                            "iterations": iterations,
                            "backtracks": backtracks,
                            "memory": max_depth,
                        },
                    )
                    return

                pos, mask, g, idx, moves = stack[-1]
                if idx >= len(moves):
                    stack.pop()
                    if len(path) > 1:
                        path.pop()
                        backtracks += 1
                        yield StepEvent(
                            kind="backtrack",
                            path=list(path),
                            nodes=nodes,
                            info={
                                "bound": bound,
                                "iterations": iterations,
                                "backtracks": backtracks,
                                "memory": max_depth,
                            },
                        )
                    continue

                nxt = moves[idx]
                stack[-1] = (pos, mask, g, idx + 1, moves)
                new_mask = mask | (1 << nxt)
                new_g = g + 1
                nodes += 1

                if new_mask == free_mask:
                    sol = path + [nxt]
                    max_depth = max(max_depth, len(sol))
                    yield StepEvent(
                        kind="solved",
                        path=sol,
                        nodes=nodes,
                        info={
                            "bound": bound,
                            "iterations": iterations,
                            "backtracks": backtracks,
                            "memory": max_depth,
                        },
                    )
                    return

                if self.use_pruning and not feasible(board, nxt, new_mask, even_mask, odd_mask):
                    backtracks += 1
                    continue

                f_val = new_g + self._heuristic(board, nxt, new_mask)
                if f_val > bound + 1e-9:
                    if f_val < next_bound:
                        next_bound = f_val
                    backtracks += 1
                    continue

                path.append(nxt)
                if len(path) > max_depth:
                    max_depth = len(path)
                if len(path) > len(best_path):
                    best_path = list(path)

                yield StepEvent(
                    kind="place",
                    path=list(path),
                    nodes=nodes,
                    info={
                        "bound": bound,
                        "iterations": iterations,
                        "backtracks": backtracks,
                        "memory": max_depth,
                    },
                )

                nxt_moves = ordered_moves(board, nxt, new_mask)
                if not nxt_moves:
                    path.pop()
                    backtracks += 1
                    continue
                stack.append((nxt, new_mask, new_g, 0, nxt_moves))

            if math.isinf(next_bound):
                yield StepEvent(
                    kind="failed",
                    path=list(best_path),
                    nodes=nodes,
                    info={
                        "reason": "no solution",
                        "bound": bound,
                        "iterations": iterations,
                        "backtracks": backtracks,
                        "memory": max_depth,
                    },
                )
                return

            bound = next_bound
