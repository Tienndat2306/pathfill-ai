"""DFS Backtracking solver with pruning & Warnsdorff ordering, plus solution counter."""

from __future__ import annotations

import time
from collections.abc import Iterator

from pathfill.core.board import Board
from pathfill.solvers.base import Budget, GuardMode, StepEvent
from pathfill.solvers.pruning import _board_parity_masks, feasible, ordered_moves


class DFSSolver:
    """Depth-First Search with Warnsdorff move ordering, forced moves, and pruning."""

    name: str = "DFS"
    guard_mode: GuardMode = "prefix"

    def __init__(self, use_pruning: bool = True) -> None:
        self.use_pruning = use_pruning

    def solve(self, board: Board, budget: Budget) -> Iterator[StepEvent]:
        start_time = time.perf_counter()
        even_mask, odd_mask = _board_parity_masks(board)

        start = board.start
        start_mask = 1 << start
        free_mask = board.free_mask

        path: list[int] = [start]
        nodes = 1
        backtracks = 0
        max_depth = 1

        yield StepEvent(
            kind="place",
            path=list(path),
            nodes=nodes,
            info={"backtracks": backtracks, "memory": 1},
        )

        if start_mask == free_mask:
            if start == board.goal:
                yield StepEvent(
                    kind="solved",
                    path=list(path),
                    nodes=nodes,
                    info={"backtracks": backtracks, "memory": 1},
                )
            else:
                yield StepEvent(
                    kind="failed",
                    path=list(path),
                    nodes=nodes,
                    info={"reason": "unsolvable", "backtracks": backtracks, "memory": 1},
                )
            return

        if self.use_pruning and not feasible(board, start, start_mask, even_mask, odd_mask):
            yield StepEvent(
                kind="failed",
                path=list(path),
                nodes=nodes,
                info={"reason": "infeasible start", "backtracks": 0, "memory": 1},
            )
            return

        # Explicit stack frame: (pos, mask, iterator_index, moves_list)
        first_moves = ordered_moves(board, start, start_mask)
        stack: list[tuple[int, int, int, list[int]]] = [(start, start_mask, 0, first_moves)]

        while stack:
            if nodes >= budget.max_nodes:
                yield StepEvent(
                    kind="failed",
                    path=list(path),
                    nodes=nodes,
                    info={"reason": "node limit", "backtracks": backtracks, "memory": max_depth},
                )
                return
            if (nodes & 63) == 0 and (time.perf_counter() - start_time) >= budget.max_seconds:
                yield StepEvent(
                    kind="failed",
                    path=list(path),
                    nodes=nodes,
                    info={"reason": "time limit", "backtracks": backtracks, "memory": max_depth},
                )
                return

            pos, mask, idx, moves = stack[-1]
            if idx >= len(moves):
                stack.pop()
                if len(path) > 1:
                    path.pop()
                    backtracks += 1
                    yield StepEvent(
                        kind="backtrack",
                        path=list(path),
                        nodes=nodes,
                        info={"backtracks": backtracks, "memory": max_depth},
                    )
                continue

            nxt = moves[idx]
            stack[-1] = (pos, mask, idx + 1, moves)
            new_mask = mask | (1 << nxt)
            nodes += 1

            path.append(nxt)
            if len(path) > max_depth:
                max_depth = len(path)

            if new_mask == free_mask:
                yield StepEvent(
                    kind="solved",
                    path=list(path),
                    nodes=nodes,
                    info={"backtracks": backtracks, "memory": max_depth},
                )
                return

            if self.use_pruning and not feasible(board, nxt, new_mask, even_mask, odd_mask):
                path.pop()
                backtracks += 1
                continue

            yield StepEvent(
                kind="place",
                path=list(path),
                nodes=nodes,
                info={"backtracks": backtracks, "memory": max_depth},
            )

            nxt_moves = ordered_moves(board, nxt, new_mask)
            stack.append((nxt, new_mask, 0, nxt_moves))

        yield StepEvent(
            kind="failed",
            path=[],
            nodes=nodes,
            info={"reason": "no solution", "backtracks": backtracks, "memory": max_depth},
        )


def count_solutions(
    board: Board,
    limit: int = 2,
    max_nodes: int = 100_000,
    max_seconds: float = 2.0,
) -> tuple[int, bool]:
    """Count solutions up to `limit` using fast DFS with pruning.

    Returns (count, completed_within_budget).
    """
    start_time = time.perf_counter()
    even_mask, odd_mask = _board_parity_masks(board)
    start = board.start
    start_mask = 1 << start
    free_mask = board.free_mask

    if not feasible(board, start, start_mask, even_mask, odd_mask):
        return 0, True

    found = 0
    nodes = 1
    first_moves = ordered_moves(board, start, start_mask)
    stack: list[tuple[int, int, int, list[int]]] = [(start, start_mask, 0, first_moves)]

    while stack:
        if nodes >= max_nodes:
            return found, False
        if (nodes & 127) == 0 and (time.perf_counter() - start_time) >= max_seconds:
            return found, False

        pos, mask, idx, moves = stack[-1]
        if idx >= len(moves):
            stack.pop()
            continue

        nxt = moves[idx]
        stack[-1] = (pos, mask, idx + 1, moves)
        new_mask = mask | (1 << nxt)
        nodes += 1

        if new_mask == free_mask:
            found += 1
            if found >= limit:
                return found, True
            continue

        if not feasible(board, nxt, new_mask, even_mask, odd_mask):
            continue

        nxt_moves = ordered_moves(board, nxt, new_mask)
        if nxt_moves:
            stack.append((nxt, new_mask, 0, nxt_moves))

    return found, True
