"""Headless benchmark suite and matplotlib chart generator for PathFill AI."""

from __future__ import annotations

import csv
import math
from pathlib import Path
from statistics import median

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from pathfill.analysis.scoring import score_race
from pathfill.core.board import Board
from pathfill.generator.level_gen import generate_level
from pathfill.generator.presets import custom_preset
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
    SolverResult,
    TabuSearchSolver,
    run_solver,
)

SIZE_PRESET_MAP = {
    5: "easy",
    7: "medium",
    9: "hard",
    11: "expert",
    12: "insane",
}


def _board_for_size(size: int, seed: int) -> Board:
    if size in SIZE_PRESET_MAP:
        board, _ = generate_level(SIZE_PRESET_MAP[size], seed=seed)
        return board
    blocked = max(0, (size * size) // 16)
    checkpoints = max(3, size)
    preset = custom_preset(
        h=size,
        w=size,
        blocked=blocked,
        wall_ratio=0.28,
        checkpoints=checkpoints,
        try_unique=(size <= 7),
    )
    board, _ = generate_level(preset, seed=seed)
    return board


def _average_stochastic_runs(
    solver_factory,
    board: Board,
    budget: Budget,
    runs: int,
    base_seed: int,
) -> SolverResult:
    results = [run_solver(solver_factory(base_seed + i * 1009), board, budget) for i in range(runs)]
    solved_runs = [r for r in results if r.solved and r.violations == 0]
    violations = sum(r.violations for r in results)
    avg_time = sum(r.cpu_seconds for r in results) / len(results)
    avg_nodes = int(round(sum(r.nodes for r in results) / len(results)))
    avg_mem = int(round(sum(r.memory_states for r in results) / len(results)))
    avg_cov = int(round(sum(r.best_coverage for r in results) / len(results)))
    avg_cp = int(round(sum(r.best_checkpoints for r in results) / len(results)))

    solved_majority = len(solved_runs) >= math.ceil(len(results) / 2)
    best_path = solved_runs[0].path if solved_runs else results[0].path
    reason = "solved" if solved_majority else f"solved {len(solved_runs)}/{len(results)}"
    return SolverResult(
        algo=results[0].algo,
        solved=solved_majority and violations == 0,
        path=best_path,
        cpu_seconds=avg_time,
        nodes=avg_nodes,
        backtracks=int(round(sum(r.backtracks for r in results) / len(results))),
        memory_states=avg_mem,
        best_coverage=avg_cov,
        best_checkpoints=avg_cp,
        violations=violations,
        reason=reason,
    )


def run_benchmark(
    sizes: list[int] | None = None,
    per_size: int = 20,
    timeout: float = 5.0,
    max_nodes: int = 250_000,
    max_memory_states: int = 100_000,
    stochastic_runs: int = 3,
    output_dir: str | Path = "benchmarks/results",
    verbose: bool = True,
) -> Path:
    """Run headless benchmark across grid sizes, save CSV and matplotlib charts."""
    sizes = sizes or [5, 7, 9, 11]
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    csv_path = out_path / "benchmark.csv"

    budget = Budget(
        max_seconds=timeout,
        max_nodes=max_nodes,
        max_memory_states=max_memory_states,
    )

    rows: list[dict[str, object]] = []

    for size in sizes:
        if verbose:
            print(f"[Benchmark] Size {size}x{size} ({per_size} boards, timeout={timeout}s)...")
        for idx in range(per_size):
            seed = size * 10_000 + idx + 1
            board = _board_for_size(size, seed)

            results: list[SolverResult] = [
                run_solver(DFSSolver(use_pruning=True), board, budget),
                run_solver(BFSSolver(use_pruning=True), board, budget),
                run_solver(AStarSolver(use_pruning=True), board, budget),
                run_solver(IDAStarSolver(use_pruning=True), board, budget),
                run_solver(BeamSearchSolver(use_pruning=True), board, budget),
                _average_stochastic_runs(
                    lambda s: SimulatedAnnealingSolver(seed=s),
                    board,
                    budget,
                    runs=stochastic_runs,
                    base_seed=seed,
                ),
                _average_stochastic_runs(
                    lambda s: TabuSearchSolver(seed=s),
                    board,
                    budget,
                    runs=stochastic_runs,
                    base_seed=seed,
                ),
                _average_stochastic_runs(
                    lambda s: ACOSolver(seed=s),
                    board,
                    budget,
                    runs=stochastic_runs,
                    base_seed=seed,
                ),
                _average_stochastic_runs(
                    lambda s: GeneticAlgorithmSolver(seed=s),
                    board,
                    budget,
                    runs=stochastic_runs,
                    base_seed=seed,
                ),
                run_solver(CPSATSolver(), board, budget),
            ]

            scored = score_race(board, results)
            score_map = {b.algo: b.total for b in scored}

            for r in results:
                rows.append(
                    {
                        "algo": r.algo,
                        "size": size,
                        "seed": seed,
                        "solved": int(r.solved),
                        "time": round(r.cpu_seconds, 6),
                        "nodes": r.nodes,
                        "memory": r.memory_states,
                        "violations": r.violations,
                        "score": score_map[r.algo],
                    }
                )

    fieldnames = ["algo", "size", "seed", "solved", "time", "nodes", "memory", "violations", "score"]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    generate_charts(csv_path, out_path)
    if verbose:
        print(f"[Benchmark] Saved CSV and charts to {out_path.resolve()}")
    return csv_path


def generate_charts(csv_path: Path, out_dir: Path) -> list[Path]:
    """Generate benchmark summary plots from `csv_path`."""
    df = pd.read_csv(csv_path)
    algos = list(dict.fromkeys(df["algo"].tolist()))
    sizes = sorted(df["size"].unique().tolist())
    saved: list[Path] = []

    # 1. Solve rate by grid size
    plt.figure(figsize=(8, 5))
    for algo in algos:
        sub = df[df["algo"] == algo]
        rates = [sub[sub["size"] == sz]["solved"].mean() * 100.0 for sz in sizes]
        plt.plot(sizes, rates, marker="o", linewidth=2, label=algo)
    plt.title("Solve Rate (%) by Grid Size")
    plt.xlabel("Grid Size (N x N)")
    plt.ylabel("Solve Rate (%)")
    plt.ylim(-5, 105)
    plt.xticks(sizes)
    plt.grid(True, alpha=0.3)
    plt.legend()
    p1 = out_dir / "solve_rate_by_size.png"
    plt.tight_layout()
    plt.savefig(p1, dpi=150)
    plt.close()
    saved.append(p1)

    # 2. Median CPU time (log scale)
    plt.figure(figsize=(8, 5))
    for algo in algos:
        sub = df[df["algo"] == algo]
        med_times = [max(1e-5, median(sub[sub["size"] == sz]["time"].tolist())) for sz in sizes]
        plt.plot(sizes, med_times, marker="s", linewidth=2, label=algo)
    plt.yscale("log")
    plt.title("Median CPU Time (s, log scale) by Grid Size")
    plt.xlabel("Grid Size (N x N)")
    plt.ylabel("Median CPU Time (s)")
    plt.xticks(sizes)
    plt.grid(True, which="both", alpha=0.3)
    plt.legend()
    p2 = out_dir / "median_time_by_size.png"
    plt.tight_layout()
    plt.savefig(p2, dpi=150)
    plt.close()
    saved.append(p2)

    # 3. Median nodes & memory by grid size
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    for algo in algos:
        sub = df[df["algo"] == algo]
        med_nodes = [max(1, median(sub[sub["size"] == sz]["nodes"].tolist())) for sz in sizes]
        med_mem = [max(1, median(sub[sub["size"] == sz]["memory"].tolist())) for sz in sizes]
        axes[0].plot(sizes, med_nodes, marker="o", linewidth=2, label=algo)
        axes[1].plot(sizes, med_mem, marker="^", linewidth=2, label=algo)
    axes[0].set_yscale("log")
    axes[0].set_title("Median Nodes Expanded (log)")
    axes[0].set_xlabel("Grid Size")
    axes[0].set_ylabel("Nodes")
    axes[0].set_xticks(sizes)
    axes[0].grid(True, alpha=0.3)
    axes[0].legend()

    axes[1].set_yscale("log")
    axes[1].set_title("Median Memory States (log)")
    axes[1].set_xlabel("Grid Size")
    axes[1].set_ylabel("States")
    axes[1].set_xticks(sizes)
    axes[1].grid(True, alpha=0.3)
    axes[1].legend()

    p3 = out_dir / "nodes_and_memory_by_size.png"
    plt.tight_layout()
    plt.savefig(p3, dpi=150)
    plt.close(fig)
    saved.append(p3)

    # 4. Total AI Race score bar chart
    plt.figure(figsize=(10, 5))
    totals = [df[df["algo"] == algo]["score"].sum() for algo in algos]
    palette = [
        "#2563eb", "#dc2626", "#16a34a", "#06b6d4", "#14b8a6",
        "#d97706", "#f97316", "#7c3aed", "#84cc16", "#6366f1",
    ]
    colors = [palette[i % len(palette)] for i in range(len(algos))]
    bars = plt.bar(algos, totals, color=colors)
    plt.title("Total AI Race Score Across All Benchmark Boards")
    plt.ylabel("Total Score")
    plt.grid(True, axis="y", alpha=0.3)
    for bar, val in zip(bars, totals):
        plt.text(bar.get_x() + bar.get_width() / 2, val, f"{val:.1f}", ha="center", va="bottom")
    p4 = out_dir / "total_race_score.png"
    plt.tight_layout()
    plt.savefig(p4, dpi=150)
    plt.close()
    saved.append(p4)

    return saved


if __name__ == "__main__":
    run_benchmark()
