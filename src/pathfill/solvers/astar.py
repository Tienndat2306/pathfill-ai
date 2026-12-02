"""A* (Weighted Best-First) solver with dead-end & checkpoint heuristic."""

from __future__ import annotations

import heapq
import time
from collections.abc import Iterator

from pathfill.core.board import Board
from pathfill.core.rules import next_expected_checkpoint
from pathfill.solvers.base import Budget, GuardMode, StepEvent
from pathfill.solvers.bfs import _reconstruct_path
from pathfill.solvers.pruning import (
    _board_parity_masks,
    count_dead_ends_estimate,
    feasible,
    ordered_moves,
    unvisited_degree,
)


class AStarSolver:
    """Weighted Best-First / A* search guided by remaining cells, dead-ends, and checkpoint distance.

    Note: Because all valid solutions have equal length (free_cells - 1), `g + remaining`
    is constant and the dead-end/checkpoint heuristic is not strictly admissible; it acts
    as a heuristic-guided best-first search with Warnsdorff tie-breaking.
    """

    name: str = "A*"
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
        start_state = (start, start_mask)

        parent: dict[tuple[int, int], tuple[int, int] | None] = {start_state: None}
        closed: set[tuple[int, int]] = set()
        nodes = 1

        yield StepEvent(
            kind="place",
            path=[start],
            nodes=nodes,
            info={"open_size": 1, "closed_size": 0, "memory": 1},
        )

        if start_mask == free_mask:
            if start == board.goal:
                yield StepEvent(
                    kind="solved",
                    path=[start],
                    nodes=nodes,
                    info={"open_size": 0, "closed_size": 1, "memory": 1},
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

        counter = 0
        h0 = self._heuristic(board, start, start_mask)
        # Heap item: (f, remaining_cells, warnsdorff_deg, counter, pos, mask)
        open_heap: list[tuple[float, int, int, int, int, int]] = [
            (h0, board.free_cells - 1, unvisited_degree(board, start, start_mask), counter, start, start_mask)
        ]

        best_state = start_state
        best_depth = 1

        while open_heap:
            if nodes >= budget.max_nodes:
                yield StepEvent(
                    kind="failed",
                    path=_reconstruct_path(best_state, parent),
                    nodes=nodes,
                    info={
                        "reason": "node limit",
                        "open_size": len(open_heap),
                        "closed_size": len(closed),
                        "memory": len(parent),
                    },
                )
                return
            if (nodes & 63) == 0 and (time.perf_counter() - start_time) >= budget.max_seconds:
                yield StepEvent(
                    kind="failed",
                    path=_reconstruct_path(best_state, parent),
                    nodes=nodes,
                    info={
                        "reason": "time limit",
                        "open_size": len(open_heap),
                        "closed_size": len(closed),
                        "memory": len(parent),
                    },
                )
                return

            _, _, _, _, pos, mask = heapq.heappop(open_heap)
            state = (pos, mask)
            if state in closed:
                continue
            closed.add(state)

            depth = mask.bit_count()
            if depth > best_depth:
                best_depth = depth
                best_state = state

            yield StepEvent(
                kind="place",
                path=_reconstruct_path(state, parent),
                nodes=nodes,
                info={
                    "open_size": len(open_heap),
                    "closed_size": len(closed),
                    "memory": len(parent),
                },
            )

            g_next = depth  # steps after taking one move
            rem_next = board.free_cells - (depth + 1)

            for nxt in ordered_moves(board, pos, mask):
                new_mask = mask | (1 << nxt)
                nxt_state = (nxt, new_mask)
                if nxt_state in parent:
                    continue

                if new_mask == free_mask:
                    parent[nxt_state] = state
                    nodes += 1
                    yield StepEvent(
                        kind="solved",
                        path=_reconstruct_path(nxt_state, parent),
                        nodes=nodes,
                        info={
                            "open_size": len(open_heap),
                            "closed_size": len(closed),
                            "memory": len(parent),
                        },
                    )
                    return

                if self.use_pruning and not feasible(board, nxt, new_mask, even_mask, odd_mask):
                    continue

                if len(parent) >= budget.max_memory_states:
                    yield StepEvent(
                        kind="failed",
                        path=_reconstruct_path(best_state, parent),
                        nodes=nodes,
                        info={
                            "reason": "memory limit",
                            "open_size": len(open_heap),
                            "closed_size": len(closed),
                            "memory": len(parent),
                        },
                    )
                    return

                parent[nxt_state] = state
                nodes += 1
                counter += 1
                f_val = g_next + self._heuristic(board, nxt, new_mask)
                w_deg = unvisited_degree(board, nxt, new_mask)
                heapq.heappush(open_heap, (f_val, rem_next, w_deg, counter, nxt, new_mask))

        yield StepEvent(
            kind="failed",
            path=_reconstruct_path(best_state, parent),
            nodes=nodes,
            info={
                "reason": "no solution",
                "open_size": 0,
                "closed_size": len(closed),
                "memory": len(parent),
            },
        )
