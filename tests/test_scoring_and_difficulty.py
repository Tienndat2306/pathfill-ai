"""Unit tests for scoring formula, difficulty metrics, CLI headless race, and benchmark."""

from __future__ import annotations

from pathlib import Path

from pathfill.analysis.difficulty import analyze_difficulty
from pathfill.analysis.scoring import aggregate_scores, score_race
from pathfill.cli import main as cli_main
from pathfill.generator.level_gen import generate_level
from pathfill.solvers.base import SolverResult


def test_scoring_bounds_disqualification_and_progress_cap() -> None:
    board, _ = generate_level("easy", seed=5)
    results = [
        SolverResult(
            algo="DFS",
            solved=True,
            path=[],
            cpu_seconds=0.01,
            nodes=50,
            memory_states=20,
            best_coverage=board.free_cells,
            best_checkpoints=board.num_checkpoints,
            violations=0,
        ),
        SolverResult(
            algo="BFS",
            solved=True,
            path=[],
            cpu_seconds=0.05,
            nodes=250,
            memory_states=200,
            best_coverage=board.free_cells,
            best_checkpoints=board.num_checkpoints,
            violations=0,
        ),
        SolverResult(
            algo="ACO",
            solved=False,
            path=[],
            cpu_seconds=1.0,
            nodes=5000,
            memory_states=100,
            best_coverage=board.free_cells - 1,
            best_checkpoints=board.num_checkpoints - 1,
            violations=0,
            reason="time limit",
        ),
        SolverResult(
            algo="Cheater",
            solved=True,
            path=[],
            cpu_seconds=0.001,
            nodes=1,
            memory_states=1,
            best_coverage=board.free_cells,
            best_checkpoints=board.num_checkpoints,
            violations=1,
        ),
    ]

    ranked = score_race(board, results)
    by_algo = {b.algo: b for b in ranked}

    for b in ranked:
        assert 0.0 <= b.total <= 100.0

    # Best valid solver gets full 100
    assert by_algo["DFS"].total == 100.0
    # Slower valid solver gets < 100 and > 50
    assert 60.0 <= by_algo["BFS"].total < 100.0
    # Unsolved solver gets progress score <= 30
    assert 0.0 < by_algo["ACO"].total <= 30.0
    # Violator gets strictly 0 and is disqualified
    assert by_algo["Cheater"].total == 0.0
    assert by_algo["Cheater"].solved is False

    # Best-of-N aggregation
    agg = aggregate_scores([ranked, ranked])
    assert agg[0]["algo"] == "DFS"
    assert agg[0]["total_score"] == 200.0


def test_difficulty_analyzer() -> None:
    board, _ = generate_level("medium", seed=7)
    metrics = analyze_difficulty(board)
    assert metrics.solved_within_budget is True
    assert metrics.dfs_nodes >= 1
    assert 0.0 <= metrics.forced_ratio <= 1.0
    assert metrics.estimated_label in {"easy", "medium", "hard", "expert", "insane"}


def test_cli_inspect_and_headless_race() -> None:
    assert cli_main(["inspect", "--level", "easy", "--seed", "42"]) == 0
    assert cli_main(["race", "--level", "easy", "--seed", "42", "--rounds", "2", "--headless", "--timeout", "1.0"]) == 0


def test_benchmark_generates_csv_and_charts(tmp_path: Path) -> None:
    from benchmarks.run_benchmark import run_benchmark

    csv_path = run_benchmark(
        sizes=[5],
        per_size=2,
        timeout=1.0,
        stochastic_runs=1,
        output_dir=tmp_path,
        verbose=False,
    )
    assert csv_path.exists()
    assert (tmp_path / "solve_rate_by_size.png").exists()
    assert (tmp_path / "median_time_by_size.png").exists()
    assert (tmp_path / "nodes_and_memory_by_size.png").exists()
    assert (tmp_path / "total_race_score.png").exists()
