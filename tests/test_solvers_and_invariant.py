"""Unit tests for all 5 AI solvers and the zero-violation hard-constraint invariant."""

from __future__ import annotations

import pytest

from pathfill.core.board import Board
from pathfill.core.rules import validate_path
from pathfill.generator.level_gen import generate_level
from pathfill.solvers import (
    ACOSolver,
    AStarSolver,
    BeamSearchSolver,
    BFSSolver,
    Budget,
    CPSATSolver,
    DFSSolver,
    GeneticAlgorithmSolver,
    IDAStarSolver,
    SimulatedAnnealingSolver,
    TabuSearchSolver,
    create_all_solvers,
    run_solver,
)


def _known_small_board() -> tuple[Board, list[int]]:
    """3x3 board with center blocked and wall (0,3) -> unique solution."""
    board = Board(
        h=3,
        w=3,
        blocked=frozenset({4}),
        walls=frozenset({frozenset({0, 3})}),
        checkpoints={0: 1, 5: 2, 3: 3},
        seed=7,
    )
    expected = [0, 1, 2, 5, 8, 7, 6, 3]
    return board, expected


@pytest.mark.parametrize(
    "solver_cls",
    [DFSSolver, BFSSolver, AStarSolver, IDAStarSolver, BeamSearchSolver, CPSATSolver],
)
def test_exact_and_heuristic_solvers_find_known_solution(solver_cls) -> None:
    board, expected = _known_small_board()
    res = run_solver(solver_cls(), board, Budget(max_seconds=3.0), strict=True)
    assert res.solved
    assert res.violations == 0
    assert res.path == expected


def test_metaheuristic_solvers_solve_small_boards_validly() -> None:
    board, _ = _known_small_board()
    for solver in (
        SimulatedAnnealingSolver(seed=42),
        TabuSearchSolver(seed=42),
        ACOSolver(seed=42),
        GeneticAlgorithmSolver(seed=42),
    ):
        res = run_solver(solver, board, Budget(max_seconds=3.0), strict=True)
        assert res.violations == 0
        assert res.solved
        ok, msg = validate_path(board, res.path)
        assert ok, msg


def test_bfs_respects_memory_limit() -> None:
    board, _ = generate_level("hard", seed=99)
    res = run_solver(
        BFSSolver(use_pruning=True),
        board,
        Budget(max_seconds=2.0, max_memory_states=15),
        strict=True,
    )
    assert res.violations == 0
    if not res.solved:
        assert res.reason in {"memory limit", "time limit", "node limit"}


def test_invariant_zero_violations_across_all_5_solvers() -> None:
    """Invariant test: ALL 5 solvers must have 0 hard-constraint violations on every StepEvent."""
    boards = [generate_level("easy", seed=s)[0] for s in range(1, 21)]
    boards += [generate_level("medium", seed=s)[0] for s in range(1, 11)]

    budget = Budget(max_seconds=0.6, max_nodes=15_000, max_memory_states=10_000)

    for board in boards:
        for solver in create_all_solvers(seed=board.seed or 0):
            res = run_solver(solver, board, budget, strict=True)
            assert res.violations == 0, f"{solver.name} violated hard constraints on seed={board.seed}"
            if res.solved:
                ok, msg = validate_path(board, res.path)
                assert ok, f"{solver.name} returned invalid path: {msg}"
