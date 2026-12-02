"""AI Solvers package and factory for all 10 solvers (5 core + 5 extended)."""

from __future__ import annotations

from collections.abc import Sequence

from pathfill.solvers.aco import ACOSolver
from pathfill.solvers.astar import AStarSolver
from pathfill.solvers.base import Budget, GuardMode, Solver, SolverResult, StepEvent
from pathfill.solvers.beam import BeamSearchSolver
from pathfill.solvers.bfs import BFSSolver
from pathfill.solvers.cpsat import CPSATSolver
from pathfill.solvers.dfs import DFSSolver, count_solutions
from pathfill.solvers.ga import GeneticAlgorithmSolver
from pathfill.solvers.idastar import IDAStarSolver
from pathfill.solvers.runner import run_solver
from pathfill.solvers.sa import SimulatedAnnealingSolver
from pathfill.solvers.tabu import TabuSearchSolver

CORE_SOLVER_NAMES: tuple[str, ...] = ("DFS", "BFS", "A*", "SA", "ACO")
ALL_SOLVER_NAMES: tuple[str, ...] = (
    "DFS",
    "BFS",
    "A*",
    "IDA*",
    "Beam",
    "SA",
    "Tabu",
    "ACO",
    "GA",
    "CP-SAT",
)


def create_solver_by_name(name: str, seed: int = 0) -> Solver:
    """Instantiate a single solver by its canonical name."""
    key = name.strip()
    if key == "DFS":
        return DFSSolver(use_pruning=True)
    if key == "BFS":
        return BFSSolver(use_pruning=True)
    if key == "A*":
        return AStarSolver(use_pruning=True)
    if key == "IDA*":
        return IDAStarSolver(use_pruning=True)
    if key == "Beam":
        return BeamSearchSolver(use_pruning=True)
    if key == "SA":
        return SimulatedAnnealingSolver(seed=seed)
    if key == "Tabu":
        return TabuSearchSolver(seed=seed)
    if key == "ACO":
        return ACOSolver(seed=seed)
    if key == "GA":
        return GeneticAlgorithmSolver(seed=seed)
    if key == "CP-SAT":
        return CPSATSolver()
    raise ValueError(f"Unknown solver name: {name!r}")


def create_solvers(names: Sequence[str] | None = None, seed: int = 0) -> list[Solver]:
    """Instantiate selected solvers in canonical order (defaults to all 10 solvers)."""
    if names is None:
        chosen = list(ALL_SOLVER_NAMES)
    else:
        valid = set(ALL_SOLVER_NAMES)
        chosen = [n for n in ALL_SOLVER_NAMES if n in names and n in valid]
        if not chosen:
            chosen = list(ALL_SOLVER_NAMES)
    return [create_solver_by_name(n, seed=seed) for n in chosen]


def create_all_solvers(seed: int = 0) -> list[Solver]:
    """Instantiate all 10 solvers for AI Race and benchmarking."""
    return create_solvers(ALL_SOLVER_NAMES, seed=seed)


__all__ = [
    "ALL_SOLVER_NAMES",
    "CORE_SOLVER_NAMES",
    "Budget",
    "GuardMode",
    "Solver",
    "SolverResult",
    "StepEvent",
    "DFSSolver",
    "BFSSolver",
    "AStarSolver",
    "IDAStarSolver",
    "BeamSearchSolver",
    "SimulatedAnnealingSolver",
    "TabuSearchSolver",
    "ACOSolver",
    "GeneticAlgorithmSolver",
    "CPSATSolver",
    "count_solutions",
    "run_solver",
    "create_solver_by_name",
    "create_solvers",
    "create_all_solvers",
]
