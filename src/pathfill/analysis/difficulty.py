"""Puzzle difficulty analysis via instrumented DFS (nodes, trap depth, forced-move ratio)."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass

from pathfill.core.board import Board
from pathfill.solvers.pruning import _board_parity_masks, feasible, ordered_moves


@dataclass(frozen=True)
class DifficultyMetrics:
    """Quantitative difficulty indicators for a PathFill board."""

    dfs_nodes: int
    backtracks: int
    trap_depth: int
    forced_moves: int
    guess_moves: int
    forced_ratio: float
    score: float
    estimated_label: str
    solved_within_budget: bool


def analyze_difficulty(
    board: Board,
    max_nodes: int = 50_000,
    max_seconds: float = 2.0,
) -> DifficultyMetrics:
    """Measure puzzle difficulty by running an instrumented DFS with pruning."""
    start_time = time.perf_counter()
    even_mask, odd_mask = _board_parity_masks(board)

    start = board.start
    start_mask = 1 << start
    free_mask = board.free_mask

    nodes = 1
    backtracks = 0
    trap_depth = 0
    forced_moves = 0
    guess_moves = 0
    solved = False

    if not feasible(board, start, start_mask, even_mask, odd_mask):
        return DifficultyMetrics(
            dfs_nodes=1,
            backtracks=0,
            trap_depth=0,
            forced_moves=0,
            guess_moves=0,
            forced_ratio=1.0,
            score=0.0,
            estimated_label="unsolvable",
            solved_within_budget=False,
        )

    first_moves = ordered_moves(board, start, start_mask)
    if len(first_moves) == 1:
        forced_moves += 1
    elif len(first_moves) > 1:
        guess_moves += 1

    # Stack frame: (pos, mask, idx, moves, branch_depth)
    stack: list[tuple[int, int, int, list[int], int]] = [(start, start_mask, 0, first_moves, 0)]
    cur_branch_depth = 0

    while stack:
        if nodes >= max_nodes or ((nodes & 127) == 0 and (time.perf_counter() - start_time) >= max_seconds):
            break

        pos, mask, idx, moves, branch_depth = stack[-1]
        if idx >= len(moves):
            stack.pop()
            if stack:
                backtracks += 1
                if cur_branch_depth > trap_depth:
                    trap_depth = cur_branch_depth
                cur_branch_depth = stack[-1][4]
            continue

        nxt = moves[idx]
        stack[-1] = (pos, mask, idx + 1, moves, branch_depth)
        new_mask = mask | (1 << nxt)
        nodes += 1

        if new_mask == free_mask:
            solved = True
            break

        if not feasible(board, nxt, new_mask, even_mask, odd_mask):
            backtracks += 1
            continue

        nxt_moves = ordered_moves(board, nxt, new_mask)
        if len(nxt_moves) == 1:
            forced_moves += 1
        elif len(nxt_moves) > 1:
            guess_moves += 1

        next_branch_depth = branch_depth + (1 if len(moves) > 1 else 0)
        cur_branch_depth = max(cur_branch_depth, next_branch_depth)
        stack.append((nxt, new_mask, 0, nxt_moves, next_branch_depth))

    total_decisions = forced_moves + guess_moves
    forced_ratio = forced_moves / total_decisions if total_decisions > 0 else 1.0

    # Composite difficulty score combining board size, search effort, trap depth, and branching
    size_factor = board.free_cells / 25.0
    search_factor = math.log10(max(1, nodes)) * 12.0
    branch_factor = (1.0 - forced_ratio) * 25.0
    trap_factor = min(20.0, trap_depth * 2.5)
    score = round(size_factor * 10.0 + search_factor + branch_factor + trap_factor, 2)

    if score < 32.0:
        label = "easy"
    elif score < 50.0:
        label = "medium"
    elif score < 72.0:
        label = "hard"
    elif score < 95.0:
        label = "expert"
    else:
        label = "insane"

    return DifficultyMetrics(
        dfs_nodes=nodes,
        backtracks=backtracks,
        trap_depth=trap_depth,
        forced_moves=forced_moves,
        guess_moves=guess_moves,
        forced_ratio=round(forced_ratio, 3),
        score=score,
        estimated_label=label,
        solved_within_budget=solved,
    )
