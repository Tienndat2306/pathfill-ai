"""Breadth-First Search (BFS) solver with pruning and strict memory budget."""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Iterator

from pathfill.core.board import Board
from pathfill.solvers.base import Budget, GuardMode, StepEvent
from pathfill.solvers.pruning import _board_parity_masks, feasible, ordered_moves


def _reconstruct_path(
    state: tuple[int, int],
    parent: dict[tuple[int, int], tuple[int, int] | None],
) -> list[int]:
    path: list[int] = []
    cur: tuple[int, int] | None = state
    while cur is not None:
        path.append(cur[0])
        cur = parent[cur]
    path.reverse()
    return path


class BFSSolver:
    """Level-order Breadth-First Search with pruning and memory cap."""

    name: str = "BFS"
    guard_mode: GuardMode = "prefix"

    def __init__(self, use_pruning: bool = True) -> None:
        self.use_pruning = use_pruning

    def solve(self, board: Board, budget: Budget) -> Iterator[StepEvent]:
        start_time = time.perf_counter()
        even_mask, odd_mask = _board_parity_masks(board)

        start = board.start
        start_mask = 1 << start
        free_mask = board.free_mask
        start_state = (start, start_mask)

        parent: dict[tuple[int, int], tuple[int, int] | None] = {start_state: None}
        queue: deque[tuple[int, int]] = deque([start_state])
        nodes = 1

        yield StepEvent(
            kind="place",
            path=[start],
            nodes=nodes,
            info={"queue_size": 1, "visited": 1, "memory": 1},
        )

        if start_mask == free_mask:
            if start == board.goal:
                yield StepEvent(
                    kind="solved",
                    path=[start],
                    nodes=nodes,
                    info={"queue_size": 0, "visited": 1, "memory": 1},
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

        best_state = start_state
        best_depth = 1

        while queue:
            if nodes >= budget.max_nodes:
                yield StepEvent(
                    kind="failed",
                    path=_reconstruct_path(best_state, parent),
                    nodes=nodes,
                    info={
                        "reason": "node limit",
                        "queue_size": len(queue),
                        "visited": len(parent),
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
                        "queue_size": len(queue),
                        "visited": len(parent),
                        "memory": len(parent),
                    },
                )
                return

            state = queue.popleft()
            pos, mask = state
            depth = mask.bit_count()
            if depth > best_depth:
                best_depth = depth
                best_state = state

            moves = ordered_moves(board, pos, mask)
            for nxt in moves:
                new_mask = mask | (1 << nxt)
                nxt_state = (nxt, new_mask)
                if nxt_state in parent:
                    continue

                if new_mask == free_mask:
                    parent[nxt_state] = state
                    nodes += 1
                    sol_path = _reconstruct_path(nxt_state, parent)
                    yield StepEvent(
                        kind="solved",
                        path=sol_path,
                        nodes=nodes,
                        info={
                            "queue_size": len(queue),
                            "visited": len(parent),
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
                            "queue_size": len(queue),
                            "visited": len(parent),
                            "memory": len(parent),
                        },
                    )
                    return

                parent[nxt_state] = state
                queue.append(nxt_state)
                nodes += 1

                if (nodes & 15) == 0 or depth + 1 >= best_depth:
                    yield StepEvent(
                        kind="place",
                        path=_reconstruct_path(nxt_state, parent),
                        nodes=nodes,
                        info={
                            "queue_size": len(queue),
                            "visited": len(parent),
                            "memory": len(parent),
                        },
                    )

        yield StepEvent(
            kind="failed",
            path=_reconstruct_path(best_state, parent),
            nodes=nodes,
            info={
                "reason": "no solution",
                "queue_size": 0,
                "visited": len(parent),
                "memory": len(parent),
            },
        )
