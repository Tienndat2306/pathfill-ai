"""Beam Search solver keeping top-B heuristic states per depth with bounded memory."""

from __future__ import annotations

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
    unvisited_degree,
)


class BeamSearchSolver:
    """Level-by-level Beam Search retaining at most `beam_width` best states per depth."""

    name: str = "Beam"
    guard_mode: GuardMode = "prefix"

    def __init__(
        self,
        beam_width: int = 64,
        w_dead: float = 2.0,
        w_cp: float = 1.5,
        use_pruning: bool = True,
    ) -> None:
        self.beam_width = max(1, beam_width)
        self.w_dead = w_dead
        self.w_cp = w_cp
        self.use_pruning = use_pruning

    def _score_state(self, board: Board, pos: int, mask: int) -> tuple[float, int]:
        rem = board.free_cells - mask.bit_count()
        dead = count_dead_ends_estimate(board, pos, mask)
        next_cp = next_expected_checkpoint(board, mask)
        target = (
            board.checkpoint_cells[next_cp - 1]
            if next_cp <= board.num_checkpoints
            else board.goal
        )
        dist_cp = board.manhattan(pos, target)
        h = rem + self.w_dead * dead + self.w_cp * dist_cp
        return (h, unvisited_degree(board, pos, mask))

    def solve(self, board: Board, budget: Budget) -> Iterator[StepEvent]:
        start_time = time.perf_counter()
        even_mask, odd_mask = _board_parity_masks(board)

        start = board.start
        start_mask = 1 << start
        free_mask = board.free_mask
        eff_beam = max(1, min(self.beam_width, budget.max_memory_states))
        nodes = 1
        peak_mem = 1
        best_path: list[int] = [start]

        yield StepEvent(
            kind="place",
            path=[start],
            nodes=nodes,
            info={"beam_width": eff_beam, "depth": 1, "memory": 1},
        )

        if start_mask == free_mask:
            if start == board.goal:
                yield StepEvent(
                    kind="solved",
                    path=[start],
                    nodes=nodes,
                    info={"beam_width": eff_beam, "depth": 1, "memory": 1},
                )
            else:
                yield StepEvent(
                    kind="failed",
                    path=[start],
                    nodes=nodes,
                    info={"reason": "unsolvable", "beam_width": eff_beam, "memory": 1},
                )
            return

        if self.use_pruning and not feasible(board, start, start_mask, even_mask, odd_mask):
            yield StepEvent(
                kind="failed",
                path=[start],
                nodes=nodes,
                info={"reason": "infeasible start", "beam_width": eff_beam, "memory": 1},
            )
            return

        # Each beam entry: (pos, mask, path)
        beam: list[tuple[int, int, list[int]]] = [(start, start_mask, [start])]
        depth = 1

        while beam:
            if (time.perf_counter() - start_time) >= budget.max_seconds:
                yield StepEvent(
                    kind="failed",
                    path=list(best_path),
                    nodes=nodes,
                    info={"reason": "time limit", "beam_width": eff_beam, "depth": depth, "memory": peak_mem},
                )
                return

            candidates: list[tuple[float, int, int, int, list[int]]] = []
            seen: set[tuple[int, int]] = set()

            for pos, mask, path in beam:
                if nodes >= budget.max_nodes:
                    yield StepEvent(
                        kind="failed",
                        path=list(best_path),
                        nodes=nodes,
                        info={"reason": "node limit", "beam_width": eff_beam, "depth": depth, "memory": peak_mem},
                    )
                    return

                if (nodes & 63) == 0 and (time.perf_counter() - start_time) >= budget.max_seconds:
                    yield StepEvent(
                        kind="failed",
                        path=list(best_path),
                        nodes=nodes,
                        info={"reason": "time limit", "beam_width": eff_beam, "depth": depth, "memory": peak_mem},
                    )
                    return

                for nxt in ordered_moves(board, pos, mask):
                    new_mask = mask | (1 << nxt)
                    key = (nxt, new_mask)
                    if key in seen:
                        continue

                    nodes += 1
                    new_path = path + [nxt]

                    if new_mask == free_mask:
                        yield StepEvent(
                            kind="solved",
                            path=new_path,
                            nodes=nodes,
                            info={
                                "beam_width": eff_beam,
                                "depth": depth + 1,
                                "memory": max(peak_mem, len(beam)),
                            },
                        )
                        return

                    if self.use_pruning and not feasible(board, nxt, new_mask, even_mask, odd_mask):
                        continue

                    seen.add(key)
                    h_val, w_deg = self._score_state(board, nxt, new_mask)
                    candidates.append((h_val, w_deg, nxt, new_mask, new_path))

            if not candidates:
                yield StepEvent(
                    kind="failed",
                    path=list(best_path),
                    nodes=nodes,
                    info={"reason": "beam exhausted", "beam_width": eff_beam, "depth": depth, "memory": peak_mem},
                )
                return

            candidates.sort(key=lambda item: (item[0], item[1]))
            selected = candidates[:eff_beam]
            beam = [(nxt, nmask, npath) for _, _, nxt, nmask, npath in selected]
            depth += 1
            peak_mem = max(peak_mem, len(beam))
            best_path = list(beam[0][2])

            yield StepEvent(
                kind="place",
                path=list(best_path),
                nodes=nodes,
                info={
                    "beam_width": len(beam),
                    "depth": depth,
                    "memory": peak_mem,
                },
            )

        yield StepEvent(
            kind="failed",
            path=list(best_path),
            nodes=nodes,
            info={"reason": "beam exhausted", "beam_width": eff_beam, "depth": depth, "memory": peak_mem},
        )
