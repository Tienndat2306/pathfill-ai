"""Serialization helpers and pure-Python Play Mode hint engine for the web API."""

from __future__ import annotations

from typing import Any

from pathfill.analysis.difficulty import DifficultyMetrics
from pathfill.analysis.scoring import ScoreBreakdown
from pathfill.core.board import Board
from pathfill.core.rules import validate_path
from pathfill.solvers.pruning import feasible, ordered_moves


def serialize_board(board: Board, metrics: DifficultyMetrics | None = None) -> dict[str, Any]:
    """Convert an immutable `Board` (and optional `DifficultyMetrics`) to JSON-friendly dict."""
    walls = [sorted(tuple(w)) for w in board.walls]
    walls.sort()
    payload: dict[str, Any] = {
        "h": board.h,
        "w": board.w,
        "blocked": sorted(board.blocked),
        "walls": walls,
        "checkpoints": {str(cell): num for cell, num in board.checkpoints.items()},
        "checkpoint_cells": list(board.checkpoint_cells),
        "start": board.start,
        "goal": board.goal,
        "free_cells": board.free_cells,
        "num_checkpoints": board.num_checkpoints,
        "seed": board.seed,
        "unique_solution": board.unique_solution,
        "difficulty_label": board.difficulty_label,
    }
    if metrics is not None:
        payload["metrics"] = {
            "dfs_nodes": metrics.dfs_nodes,
            "backtracks": metrics.backtracks,
            "trap_depth": metrics.trap_depth,
            "forced_moves": metrics.forced_moves,
            "guess_moves": metrics.guess_moves,
            "forced_ratio": metrics.forced_ratio,
            "score": metrics.score,
            "estimated_label": metrics.estimated_label,
            "solved_within_budget": metrics.solved_within_budget,
        }
    return payload


def deserialize_board(data: dict[str, Any]) -> Board:
    """Reconstruct a `Board` from a JSON payload."""
    walls = frozenset(frozenset((int(pair[0]), int(pair[1]))) for pair in data.get("walls", []))
    blocked = frozenset(int(c) for c in data.get("blocked", []))
    checkpoints = {int(cell): int(num) for cell, num in data.get("checkpoints", {}).items()}
    return Board(
        h=int(data["h"]),
        w=int(data["w"]),
        blocked=blocked,
        walls=walls,
        checkpoints=checkpoints,
        seed=data.get("seed"),
        unique_solution=data.get("unique_solution"),
        difficulty_label=data.get("difficulty_label"),
    )


def serialize_breakdown(b: ScoreBreakdown) -> dict[str, Any]:
    """Serialize a `ScoreBreakdown` dataclass to JSON dict."""
    return {
        "algo": b.algo,
        "solved": b.solved,
        "violations": b.violations,
        "correctness": b.correctness,
        "speed": b.speed,
        "efficiency": b.efficiency,
        "memory": b.memory,
        "reliability": b.reliability,
        "progress": b.progress,
        "total": b.total,
        "cpu_seconds": b.cpu_seconds,
        "cpu_ms": round(b.cpu_seconds * 1000.0, 2),
        "nodes": b.nodes,
        "memory_states": b.memory_states,
        "reason": b.reason,
    }


def compute_hint(board: Board, path: list[int]) -> tuple[int | None, str]:
    """Compute next legal move via short pruned DFS from current prefix and return a tip."""
    if not path:
        return board.start, "Start at checkpoint 1."

    mask = 0
    for c in path:
        mask |= 1 << c
    pos = path[-1]

    if mask == board.free_mask:
        ok, _ = validate_path(board, path)
        return (None, "Puzzle already solved!") if ok else (None, "Path is invalid; try Undo.")

    ord_moves = ordered_moves(board, pos, mask)
    if not ord_moves:
        return None, "Dead end reached! Undo a few steps to backtrack."

    stack: list[tuple[int, int, int, list[int]]] = [(pos, mask, 0, ord_moves)]
    first_choice: int | None = None
    nodes = 0
    free_mask = board.free_mask

    while stack and nodes < 25_000:
        cur, cur_mask, idx, moves = stack[-1]
        if idx >= len(moves):
            stack.pop()
            continue
        nxt = moves[idx]
        stack[-1] = (cur, cur_mask, idx + 1, moves)
        if len(stack) == 1:
            first_choice = nxt
        new_mask = cur_mask | (1 << nxt)
        nodes += 1
        if new_mask == free_mask:
            target = first_choice if first_choice is not None else nxt
            r, c = board.coords(target)
            if len(ord_moves) == 1:
                return target, f"Hint ({r + 1},{c + 1}): Forced move — only valid exit without creating a dead end."
            return target, f"Hint ({r + 1},{c + 1}): Keeps the remaining grid connected and on track."
        if not feasible(board, nxt, new_mask):
            continue
        nxt_moves = ordered_moves(board, nxt, new_mask)
        if nxt_moves:
            stack.append((nxt, new_mask, 0, nxt_moves))

    return None, "Current branch has no valid completion — press Undo (Z) to backtrack."
