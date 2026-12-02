"""Unit tests for Board, rules (6 hard constraints), and ConstraintGuard."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from pathfill.core.board import Board
from pathfill.core.guard import ConstraintGuard, ConstraintViolationError, guarded
from pathfill.core.rules import (
    assert_hamilton_path_legal,
    assert_prefix_legal,
    count_ordered_checkpoints,
    legal_moves,
    next_expected_checkpoint,
    validate_path,
)
from pathfill.solvers.base import Budget, GuardMode, StepEvent


def _make_3x3_board() -> Board:
    """3x3 board with one blocked cell (4 = center) and one wall between 0 and 3.

    Grid layout (cell ids):
      0  1  2
      3 [X] 5
      6  7  8
    Wall between 0 and 3 -> forces 0 -> 1 -> 2 -> 5 -> 8 -> 7 -> 6 -> 3.
    Checkpoints: 1 at 0, 2 at 5, 3 at 3.
    """
    return Board(
        h=3,
        w=3,
        blocked=frozenset({4}),
        walls=frozenset({frozenset({0, 3})}),
        checkpoints={0: 1, 5: 2, 3: 3},
        seed=1,
    )


def test_board_properties_and_adjacency() -> None:
    board = _make_3x3_board()
    assert board.total_cells == 9
    assert board.free_cells == 8
    assert board.start == 0
    assert board.goal == 3
    assert board.num_checkpoints == 3
    assert board.checkpoint_cells == (0, 5, 3)
    # Cell 0 cannot reach 3 (wall) and cell 1 cannot reach 4 (blocked)
    assert set(board.adj[0]) == {1}
    assert set(board.adj[1]) == {0, 2}
    assert board.adj[4] == ()


def test_board_validation_errors() -> None:
    with pytest.raises(ValueError):
        Board(h=0, w=3, checkpoints={0: 1, 1: 2})
    with pytest.raises(ValueError):
        Board(h=2, w=2, blocked=frozenset({0}), checkpoints={0: 1, 3: 2})
    with pytest.raises(ValueError):
        # Non-adjacent wall
        Board(h=2, w=2, walls=frozenset({frozenset({0, 3})}), checkpoints={0: 1, 3: 2})
    with pytest.raises(ValueError):
        # Missing checkpoint 2
        Board(h=2, w=2, checkpoints={0: 1, 3: 3})


def test_validate_path_valid_solution() -> None:
    board = _make_3x3_board()
    valid_path = [0, 1, 2, 5, 8, 7, 6, 3]
    ok, msg = validate_path(board, valid_path)
    assert ok, msg
    assert count_ordered_checkpoints(board, valid_path) == 3


def test_validate_path_catches_all_6_rule_violations() -> None:
    board = _make_3x3_board()

    # 1. Non-adjacent jump
    ok, _ = validate_path(board, [0, 2, 1, 5, 8, 7, 6, 3])
    assert not ok

    # 2. Entering blocked cell (4)
    ok, _ = validate_path(board, [0, 1, 4, 5, 8, 7, 6, 3])
    assert not ok

    # 3. Crossing a wall (0 -> 3)
    board_no_block = Board(
        h=2,
        w=2,
        walls=frozenset({frozenset({0, 2})}),
        checkpoints={0: 1, 2: 2},
    )
    ok, _ = validate_path(board_no_block, [0, 2, 3, 1])
    assert not ok

    # 4a. Incomplete coverage (missing cell)
    ok, _ = validate_path(board, [0, 1, 2, 5, 8, 7, 3])
    assert not ok

    # 4b. Revisited cell
    ok, _ = validate_path(board, [0, 1, 2, 5, 2, 7, 6, 3])
    assert not ok

    # 5. Wrong start or wrong goal
    ok, _ = validate_path(board, [1, 0, 2, 5, 8, 7, 6, 3])
    assert not ok
    ok, _ = validate_path(board, [0, 1, 2, 5, 8, 7, 3, 6])
    assert not ok

    # 6. Out-of-order checkpoints
    board_cp = Board(h=2, w=2, checkpoints={0: 1, 2: 2, 1: 3})
    # Path 0 -> 1 -> 3 -> 2 visits cp 3 before cp 2
    ok, _ = validate_path(board_cp, [0, 1, 3, 2])
    assert not ok


def test_legal_moves_blocks_illegal_checkpoint_and_early_goal() -> None:
    # 2x2 grid: 0=cp1, 1=cp3(goal), 2=free, 3=cp2
    board = Board(h=2, w=2, checkpoints={0: 1, 3: 2, 1: 3})
    mask = 1 << 0
    assert next_expected_checkpoint(board, mask) == 2
    # From 0, neighbors are 1 (cp3) and 2 (free). Only 2 is legal!
    assert legal_moves(board, 0, mask) == [2]

    # After 0 -> 2 -> 3, mask has {0, 2, 3}, next_cp is 3 (goal at 1), and 1 completes free_mask
    mask = (1 << 0) | (1 << 2) | (1 << 3)
    assert next_expected_checkpoint(board, mask) == 3
    assert legal_moves(board, 3, mask) == [1]


def test_assert_prefix_and_hamilton_legal() -> None:
    board = _make_3x3_board()
    assert_prefix_legal(board, [0, 1, 2, 5])
    with pytest.raises(ValueError):
        assert_prefix_legal(board, [0, 3])  # wall
    with pytest.raises(ValueError):
        assert_prefix_legal(board, [0, 1, 2, 5, 8, 7, 6, 3, 0])  # revisit

    # Valid Hamiltonian path even if it starts at 1 and ends at 0 (ignores checkpoints)
    assert_hamilton_path_legal(board, [3, 6, 7, 8, 5, 2, 1, 0])
    with pytest.raises(ValueError):
        assert_hamilton_path_legal(board, [0, 1, 2, 5])  # not full length


class _BrokenSolver:
    """Deliberately buggy solver that tries to walk through a wall."""

    name = "BrokenSolver"
    guard_mode: GuardMode = "prefix"

    def solve(self, board: Board, budget: Budget) -> Iterator[StepEvent]:
        yield StepEvent(kind="place", path=[0], nodes=1)
        # Illegal move: 0 -> 3 crosses wall!
        yield StepEvent(kind="place", path=[0, 3], nodes=2)
        yield StepEvent(kind="solved", path=[0, 3], nodes=3)


class _FakeSolvedSolver:
    """Solver that emits an invalid final solution."""

    name = "FakeSolved"
    guard_mode: GuardMode = "prefix"

    def solve(self, board: Board, budget: Budget) -> Iterator[StepEvent]:
        yield StepEvent(kind="solved", path=[0, 1, 2], nodes=1)


def test_guard_catches_broken_solver_non_strict() -> None:
    board = _make_3x3_board()
    events_iter, report = guarded(_BrokenSolver(), board, Budget(), strict=False)
    events = list(events_iter)
    assert report.disqualified
    assert report.violations == 1
    assert events[-1].kind == "failed"
    assert events[-1].info["disqualified"] is True


def test_guard_raises_in_strict_mode() -> None:
    board = _make_3x3_board()
    guard = ConstraintGuard(strict=True)
    with pytest.raises(ConstraintViolationError):
        list(guard.run(_BrokenSolver(), board, Budget()))


def test_guard_catches_invalid_final_solution() -> None:
    board = _make_3x3_board()
    events_iter, report = guarded(_FakeSolvedSolver(), board, Budget(), strict=False)
    events = list(events_iter)
    assert report.disqualified
    assert report.violations == 1
    assert events[-1].kind == "failed"
