"""Unit tests for level generator, presets, pruning, and DFS solver."""

from __future__ import annotations

import pytest

from pathfill.core.guard import guarded
from pathfill.core.rules import validate_path
from pathfill.generator.level_gen import generate_level
from pathfill.generator.presets import PRESETS
from pathfill.solvers.base import Budget
from pathfill.solvers.dfs import DFSSolver, count_solutions


def test_same_seed_reproducibility() -> None:
    b1, s1 = generate_level("medium", seed=12345)
    b2, s2 = generate_level("medium", seed=12345)
    assert b1 == b2
    assert s1 == s2


@pytest.mark.parametrize("difficulty", ["easy", "medium", "hard", "expert", "insane"])
def test_all_presets_generate_valid_solvable_boards(difficulty: str) -> None:
    preset = PRESETS[difficulty]
    for seed in range(10, 15):
        board, sol = generate_level(difficulty, seed=seed)
        assert board.h == preset.h
        assert board.w == preset.w
        ok, msg = validate_path(board, sol)
        assert ok, f"{difficulty} seed={seed}: {msg}"
        if preset.require_unique:
            assert board.unique_solution is True
            n_sol, completed = count_solutions(board, limit=2)
            assert completed and n_sol == 1


def test_dfs_solves_easy_and_medium_with_zero_violations() -> None:
    solver = DFSSolver(use_pruning=True)
    for diff in ("easy", "medium"):
        for seed in range(1, 11):
            board, _ = generate_level(diff, seed=seed)
            events_iter, report = guarded(solver, board, Budget(max_seconds=5.0), strict=True)
            events = list(events_iter)
            assert report.violations == 0
            assert events[-1].kind == "solved"
            ok, msg = validate_path(board, events[-1].path)
            assert ok, msg
