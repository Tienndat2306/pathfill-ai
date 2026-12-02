"""Genetic Algorithm (GA) solver over valid Hamiltonian paths with Posa/subpath mutation."""

from __future__ import annotations

import random
import time
from collections.abc import Iterator

from pathfill.core.board import Board
from pathfill.generator.hamilton import backbite_step, find_initial_hamiltonian_path
from pathfill.solvers.base import Budget, GuardMode, StepEvent
from pathfill.solvers.sa import _guided_hamiltonian_restart, _reroute_subpath, _sa_energy


class GeneticAlgorithmSolver:
    """Population-based Genetic Algorithm maintaining strictly valid Hamiltonian paths."""

    name: str = "GA"
    guard_mode: GuardMode = "hamilton"

    def __init__(
        self,
        pop_size: int = 24,
        elite_count: int = 4,
        tournament_k: int = 3,
        stagnation_limit: int = 45,
        seed: int | None = 0,
    ) -> None:
        self.pop_size = max(6, pop_size)
        self.elite_count = max(1, min(elite_count, self.pop_size // 2))
        self.tournament_k = max(2, min(tournament_k, self.pop_size))
        self.stagnation_limit = max(10, stagnation_limit)
        self.seed = seed

    def _mutate(self, path: list[int], adj: tuple[tuple[int, ...], ...], rng: random.Random) -> list[int]:
        child = list(path)
        n_ops = rng.choice((1, 1, 2, 3))
        for _ in range(n_ops):
            r = rng.random()
            if r < 0.08:
                child.reverse()
            elif r < 0.30:
                _reroute_subpath(child, adj, rng)
            else:
                backbite_step(child, adj, rng)
        return child

    def _guided_crossover_or_mutate(
        self,
        parent_a: list[int],
        parent_b: list[int],
        adj: tuple[tuple[int, ...], ...],
        rng: random.Random,
    ) -> list[int]:
        """Try to bias local subpath rerouting toward edges present in parent_b, else mutate."""
        b_edges: set[frozenset[int]] = {
            frozenset((parent_b[i], parent_b[i + 1])) for i in range(len(parent_b) - 1)
        }
        best_child: list[int] | None = None
        best_overlap = -1
        for _ in range(3):
            cand = self._mutate(parent_a, adj, rng)
            overlap = sum(
                1 for i in range(len(cand) - 1) if frozenset((cand[i], cand[i + 1])) in b_edges
            )
            if overlap > best_overlap:
                best_overlap = overlap
                best_child = cand
        return best_child if best_child is not None else self._mutate(parent_a, adj, rng)

    def solve(self, board: Board, budget: Budget) -> Iterator[StepEvent]:
        start_time = time.perf_counter()
        rng = random.Random(self.seed if self.seed is not None else board.seed)
        adj = board.adj

        base = find_initial_hamiltonian_path(board, rng, max_nodes=15_000)
        if base is None:
            base, _ = _guided_hamiltonian_restart(board, rng, max_nodes=25_000)
        if base is None:
            yield StepEvent(
                kind="failed",
                path=[],
                nodes=1,
                info={"reason": "no initial hamiltonian path", "memory": 1},
            )
            return

        # Build initial diverse population of valid Hamiltonian paths
        population: list[tuple[float, list[int]]] = []
        nodes = 0
        for i in range(self.pop_size):
            if i == 0:
                indiv = list(base)
            elif i == 1:
                indiv = list(reversed(base))
            else:
                indiv = list(base)
                for _ in range(rng.randint(2, 10)):
                    backbite_step(indiv, adj, rng)
            e = _sa_energy(board, indiv)
            rev = list(reversed(indiv))
            re = _sa_energy(board, rev)
            if re < e:
                indiv, e = rev, re
            population.append((e, indiv))
            nodes += 1

        population.sort(key=lambda item: item[0])
        best_e, best_path = population[0][0], list(population[0][1])
        generation = 0
        stagnation = 0
        restarts = 0

        if best_e == 0.0:
            yield StepEvent(
                kind="solved",
                path=list(best_path),
                nodes=nodes,
                info={"generation": 0, "best_E": 0.0, "restarts": 0, "memory": len(population)},
            )
            return

        yield StepEvent(
            kind="iteration",
            path=list(best_path),
            nodes=nodes,
            info={"generation": 0, "best_E": best_e, "restarts": 0, "memory": len(population)},
        )

        while nodes < budget.max_nodes:
            if (time.perf_counter() - start_time) >= budget.max_seconds:
                yield StepEvent(
                    kind="failed",
                    path=list(best_path),
                    nodes=nodes,
                    info={
                        "reason": "time limit",
                        "generation": generation,
                        "best_E": best_e,
                        "restarts": restarts,
                        "memory": len(population),
                    },
                )
                return

            generation += 1
            next_pop: list[tuple[float, list[int]]] = [
                (e, list(p)) for e, p in population[: self.elite_count]
            ]

            while len(next_pop) < self.pop_size and nodes < budget.max_nodes:
                # Tournament selection
                t1 = min(rng.sample(population, self.tournament_k), key=lambda x: x[0])[1]
                if rng.random() < 0.35:
                    t2 = min(rng.sample(population, self.tournament_k), key=lambda x: x[0])[1]
                    child = self._guided_crossover_or_mutate(t1, t2, adj, rng)
                else:
                    child = self._mutate(t1, adj, rng)
                ce = _sa_energy(board, child)
                nodes += 1
                next_pop.append((ce, child))
                if ce == 0.0:
                    yield StepEvent(
                        kind="solved",
                        path=list(child),
                        nodes=nodes,
                        info={
                            "generation": generation,
                            "best_E": 0.0,
                            "restarts": restarts,
                            "memory": len(population),
                        },
                    )
                    return

            next_pop.sort(key=lambda item: item[0])
            population = next_pop

            if population[0][0] < best_e:
                best_e = population[0][0]
                best_path = list(population[0][1])
                stagnation = 0
            else:
                stagnation += 1

            if stagnation >= self.stagnation_limit:
                restarts += 1
                stagnation = 0
                if restarts >= 2:
                    remaining_budget = max(500, budget.max_nodes - nodes)
                    guided_path, used_nodes = _guided_hamiltonian_restart(
                        board, rng, max_nodes=min(remaining_budget, 35_000)
                    )
                    nodes += used_nodes
                    if guided_path is not None:
                        ge = _sa_energy(board, guided_path)
                        if ge < best_e:
                            best_e = ge
                            best_path = list(guided_path)
                        if best_e == 0.0:
                            yield StepEvent(
                                kind="solved",
                                path=list(best_path),
                                nodes=nodes,
                                info={
                                    "generation": generation,
                                    "best_E": 0.0,
                                    "restarts": restarts,
                                    "memory": len(population),
                                },
                            )
                            return
                        population[-1] = (ge, guided_path)
                else:
                    # Replace weaker half with freshly perturbed individuals
                    half = self.pop_size // 2
                    for idx in range(half, self.pop_size):
                        mut = list(best_path)
                        for _ in range(rng.randint(4, 12)):
                            backbite_step(mut, adj, rng)
                        me = _sa_energy(board, mut)
                        nodes += 1
                        population[idx] = (me, mut)
                population.sort(key=lambda item: item[0])

            yield StepEvent(
                kind="iteration",
                path=list(best_path),
                nodes=nodes,
                info={
                    "generation": generation,
                    "best_E": best_e,
                    "restarts": restarts,
                    "memory": len(population),
                },
            )

        yield StepEvent(
            kind="failed",
            path=list(best_path),
            nodes=nodes,
            info={
                "reason": "node limit",
                "generation": generation,
                "best_E": best_e,
                "restarts": restarts,
                "memory": len(population),
            },
        )
