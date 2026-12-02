"""Command-line interface for PathFill AI (`python -m pathfill ...`)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from pathfill.analysis.difficulty import analyze_difficulty
from pathfill.analysis.scoring import ScoreBreakdown, aggregate_scores, score_race
from pathfill.core.board import Board
from pathfill.generator.level_gen import generate_level
from pathfill.generator.presets import PRESETS
from pathfill.solvers import Budget, create_all_solvers, run_solver


def format_board_ascii(board: Board) -> str:
    """Render an ASCII representation of `board` (obstacles, checkpoints, and walls)."""
    lines: list[str] = []
    for r in range(board.h):
        row_cells: list[str] = []
        for c in range(board.w):
            cell = r * board.w + c
            if cell in board.blocked:
                tok = " ## "
            elif cell in board.checkpoints:
                tok = f"{board.checkpoints[cell]:^4d}"
            else:
                tok = " .  "
            row_cells.append(tok)
            if c + 1 < board.w:
                right = r * board.w + (c + 1)
                sep = "|" if frozenset((cell, right)) in board.walls else " "
                row_cells.append(sep)
        lines.append("".join(row_cells))
        if r + 1 < board.h:
            wall_row: list[str] = []
            for c in range(board.w):
                a = r * board.w + c
                b = (r + 1) * board.w + c
                wall_row.append("----" if frozenset((a, b)) in board.walls else "    ")
                if c + 1 < board.w:
                    wall_row.append(" ")
            lines.append("".join(wall_row))
    return "\n".join(lines)


def _run_headless_race(
    level: str,
    seed: int | None,
    rounds: int,
    timeout: float,
) -> int:
    budget = Budget(max_seconds=timeout, max_nodes=300_000, max_memory_states=120_000)
    all_rounds: list[list[ScoreBreakdown]] = []
    base_seed = seed if seed is not None else 42

    for rnd_idx in range(rounds):
        cur_seed = base_seed + rnd_idx
        board, _ = generate_level(level, seed=cur_seed)
        solvers = create_all_solvers(seed=cur_seed)
        results = [run_solver(s, board, budget) for s in solvers]
        ranked = score_race(board, results)
        all_rounds.append(ranked)

        print(
            f"\n=== Round {rnd_idx + 1}/{rounds} | level={level} ({board.h}x{board.w}) | seed={cur_seed} | unique={board.unique_solution} ==="
        )
        print(f"{'Rank':<5} {'Algo':<6} {'Solved':<7} {'Score':>7} {'CPU(s)':>9} {'Nodes':>9} {'Mem':>8} {'Viol':>5}  Reason")
        print("-" * 78)
        for rank, b in enumerate(ranked, start=1):
            print(
                f"#{rank:<4} {b.algo:<6} {str(b.solved):<7} {b.total:7.2f} {b.cpu_seconds:9.4f} "
                f"{b.nodes:9d} {b.memory_states:8d} {b.violations:5d}  {b.reason}"
            )

    if rounds > 1:
        summary = aggregate_scores(all_rounds)
        print(f"\n=== Best of {rounds} Overall Standings ===")
        print(f"{'Rank':<5} {'Algo':<6} {'Solved':<8} {'TotalScore':>11} {'TotalCPU(s)':>12} {'Viol':>5}")
        print("-" * 55)
        for rank, row in enumerate(summary, start=1):
            print(
                f"#{rank:<4} {row['algo']:<6} {row['solved']}/{row['rounds']:<6} "
                f"{float(row['total_score']):11.2f} {float(row['total_time']):12.4f} {int(row['violations']):5d}"
            )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pathfill",
        description="PathFill AI: Hamiltonian grid path puzzle with 5 AI solvers and AI Race mode.",
    )
    sub = parser.add_subparsers(dest="command")

    # web
    p_web = sub.add_parser("web", help="Launch modern Web UI (FastAPI backend + React frontend)")
    p_web.add_argument("--host", type=str, default="127.0.0.1")
    p_web.add_argument("--port", type=int, default=8000)
    p_web.add_argument("--no-browser", action="store_true", help="Do not automatically open browser")

    # play
    p_play = sub.add_parser("play", help="Launch interactive human play mode (Pygame UI)")
    p_play.add_argument("--level", choices=list(PRESETS.keys()), default="easy")
    p_play.add_argument("--seed", type=int, default=None)

    # race
    p_race = sub.add_parser("race", help="Run 5-AI Race mode (Pygame UI or --headless)")
    p_race.add_argument("--level", choices=list(PRESETS.keys()), default="medium")
    p_race.add_argument("--seed", type=int, default=None)
    p_race.add_argument("--rounds", type=int, default=1)
    p_race.add_argument("--timeout", type=float, default=10.0)
    p_race.add_argument("--headless", action="store_true", help="Run without Pygame UI and print standings")

    # bench
    p_bench = sub.add_parser("bench", help="Run headless benchmark and generate CSV + charts")
    p_bench.add_argument("--sizes", type=int, nargs="+", default=[5, 7, 9, 11])
    p_bench.add_argument("--per-size", type=int, default=20)
    p_bench.add_argument("--timeout", type=float, default=5.0)
    p_bench.add_argument("--stochastic-runs", type=int, default=3)
    p_bench.add_argument("--output-dir", type=str, default="benchmarks/results")

    # inspect
    p_inspect = sub.add_parser("inspect", help="Generate a board, print ASCII preview and difficulty metrics")
    p_inspect.add_argument("--level", choices=list(PRESETS.keys()), default="medium")
    p_inspect.add_argument("--seed", type=int, default=42)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command is None:
        try:
            from pathfill.web.server import launch_web_server

            return launch_web_server()
        except ImportError:
            try:
                from pathfill.ui.app import launch_app

                return launch_app(initial_mode="menu")
            except ImportError:
                parser.print_help()
                return 0

    if args.command == "web":
        from pathfill.web.server import launch_web_server

        return launch_web_server(
            host=args.host,
            port=args.port,
            open_browser=not args.no_browser,
        )

    if args.command == "inspect":
        board, _ = generate_level(args.level, seed=args.seed)
        metrics = analyze_difficulty(board)
        print(f"Board {board.h}x{board.w} | level={args.level} | seed={board.seed} | unique={board.unique_solution}")
        print(format_board_ascii(board))
        print(
            f"\nDifficulty: score={metrics.score} (est={metrics.estimated_label}) | "
            f"dfs_nodes={metrics.dfs_nodes} | backtracks={metrics.backtracks} | "
            f"trap_depth={metrics.trap_depth} | forced_ratio={metrics.forced_ratio:.2%}"
        )
        return 0

    if args.command == "race":
        if args.headless:
            return _run_headless_race(args.level, args.seed, args.rounds, args.timeout)
        try:
            from pathfill.ui.app import launch_app

            return launch_app(
                initial_mode="race",
                level=args.level,
                seed=args.seed,
                rounds=args.rounds,
                timeout=args.timeout,
            )
        except ImportError:
            print("Pygame UI not installed yet; falling back to --headless mode.", file=sys.stderr)
            return _run_headless_race(args.level, args.seed, args.rounds, args.timeout)

    if args.command == "play":
        try:
            from pathfill.ui.app import launch_app

            return launch_app(initial_mode="play", level=args.level, seed=args.seed)
        except ImportError:
            print("Pygame UI module is not available yet. Run Stage 6 to enable UI.", file=sys.stderr)
            return 1

    if args.command == "bench":
        # Support running whether benchmarks/ is in CWD or repo root
        repo_root = Path(__file__).resolve().parents[2]
        if str(repo_root) not in sys.path:
            sys.path.insert(0, str(repo_root))
        from benchmarks.run_benchmark import run_benchmark

        run_benchmark(
            sizes=args.sizes,
            per_size=args.per_size,
            timeout=args.timeout,
            stochastic_runs=args.stochastic_runs,
            output_dir=args.output_dir,
        )
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
