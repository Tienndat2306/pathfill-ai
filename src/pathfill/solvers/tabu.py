"""Tabu Search solver over valid Hamiltonian paths using Posa rotations & subpath rerouting."""

from __future__ import annotations

import random
import time
from collections import deque
from collections.abc import Iterator

from pathfill.core.board import Board
from pathfill.generator.hamilton import backbite_step, find_initial_hamiltonian_path
from pathfill.solvers.base import Budget, GuardMode, StepEvent
from pathfill.solvers.sa import _guided_hamiltonian_restart, _reroute_subpath, _sa_energy


class TabuSearchSolver:
    """Tabu Search over valid Hamiltonian paths with aspiration criterion and guided restarts."""

    name: str = "Tabu"
    guard_mode: GuardMode = "hamilton"

    def __init__(
        self,
        tabu_tenure: int = 28,
        neighborhood_size: int = 16,
        restart_patience: int = 250,
        seed: int | None = 0,
        emit_every: int = 10,
    ) -> None:
        self.tabu_tenure = max(4, tabu_tenure)
        self.neighborhood_size = max(4, neighborhood_size)
        self.restart_patience = max(20, restart_patience)
        self.seed = seed
        self.emit_every = max(1, emit_every)

    @staticmethod
    def _signature(path: list[int]) -> tuple[int, int, int]:
        """Compact tabu signature capturing endpoints and middle orientation."""
        mid = path[len(path) // 2]
        return (path[0], path[-1], mid)

    def solve(self, board: Board, budget: Budget) -> Iterator[StepEvent]:
        start_time = time.perf_counter()
        rng = random.Random(self.seed if self.seed is not None else board.seed)

        cur_path = find_initial_hamiltonian_path(board, rng, max_nodes=15_000)
        if cur_path is None:
            cur_path, _ = _guided_hamiltonian_restart(board, rng, max_nodes=25_000)
        if cur_path is None:
            yield StepEvent(
                kind="failed",
                path=[],
                nodes=1,
                info={"reason": "no initial hamiltonian path", "memory": 1},
            )
            return

        cur_e = _sa_energy(board, cur_path)
        rev_path = list(reversed(cur_path))
        rev_e = _sa_energy(board, rev_path)
        if rev_e < cur_e:
            cur_path, cur_e = rev_path, rev_e

        best_path = list(cur_path)
        best_e = cur_e
        tabu_queue: deque[tuple[int, int, int]] = deque(maxlen=self.tabu_tenure)
        tabu_set: set[tuple[int, int, int]] = set()
        restarts = 0
        no_improve = 0
        iters = 1
        nodes = 1

        def push_tabu(sig: tuple[int, int, int]) -> None:
            if len(tabu_queue) == tabu_queue.maxlen:
                oldest = tabu_queue.popleft()
                tabu_set.discard(oldest)
            tabu_queue.append(sig)
            tabu_set.add(sig)

        push_tabu(self._signature(cur_path))

        if best_e == 0.0:
            yield StepEvent(
                kind="solved",
                path=list(best_path),
                nodes=nodes,
                info={"E": 0.0, "best_E": 0.0, "tabu_size": len(tabu_set), "restarts": 0, "memory": 2},
            )
            return

        yield StepEvent(
            kind="iteration",
            path=list(best_path),
            nodes=nodes,
            info={"E": cur_e, "best_E": best_e, "tabu_size": len(tabu_set), "restarts": restarts, "memory": len(tabu_set) + 2},
        )

        adj = board.adj
        while nodes < budget.max_nodes:
            if (iters & 15) == 0 and (time.perf_counter() - start_time) >= budget.max_seconds:
                yield StepEvent(
                    kind="failed",
                    path=list(best_path),
                    nodes=nodes,
                    info={
                        "reason": "time limit",
                        "E": cur_e,
                        "best_E": best_e,
                        "tabu_size": len(tabu_set),
                        "restarts": restarts,
                        "memory": len(tabu_set) + 2,
                    },
                )
                return

            best_cand: list[int] | None = None
            best_cand_e = float("inf")
            best_cand_sig: tuple[int, int, int] | None = None

            for k in range(self.neighborhood_size):
                if nodes >= budget.max_nodes:
                    break
                cand = list(cur_path)
                if k == 0 and rng.random() < 0.25:
                    cand.reverse()
                    moved = True
                elif k % 4 == 0:
                    moved = _reroute_subpath(cand, adj, rng)
                else:
                    moved = backbite_step(cand, adj, rng)

                nodes += 1
                if not moved:
                    continue

                cand_e = _sa_energy(board, cand)
                sig = self._signature(cand)
                is_tabu = sig in tabu_set

                # Aspiration criterion: allow tabu move if it strictly improves global best
                if is_tabu and cand_e >= best_e:
                    continue

                if cand_e < best_cand_e:
                    best_cand = cand
                    best_cand_e = cand_e
                    best_cand_sig = sig
                    if best_cand_e == 0.0:
                        break

            iters += 1
            if best_cand is not None and best_cand_sig is not None:
                cur_path = best_cand
                cur_e = best_cand_e
                push_tabu(best_cand_sig)
                if cur_e < best_e:
                    best_e = cur_e
                    best_path = list(cur_path)
                    no_improve = 0
                else:
                    no_improve += 1
            else:
                no_improve += 1

            if best_e == 0.0:
                yield StepEvent(
                    kind="solved",
                    path=list(best_path),
                    nodes=nodes,
                    info={
                        "E": 0.0,
                        "best_E": 0.0,
                        "tabu_size": len(tabu_set),
                        "restarts": restarts,
                        "memory": len(tabu_set) + 2,
                    },
                )
                return

            if no_improve >= self.restart_patience:
                restarts += 1
                no_improve = 0
                tabu_queue.clear()
                tabu_set.clear()

                if restarts >= 2:
                    remaining_budget = max(500, budget.max_nodes - nodes)
                    guided_path, used_nodes = _guided_hamiltonian_restart(
                        board, rng, max_nodes=min(remaining_budget, 35_000)
                    )
                    nodes += used_nodes
                    if guided_path is not None:
                        cur_path = guided_path
                        cur_e = _sa_energy(board, cur_path)
                        if cur_e < best_e:
                            best_e = cur_e
                            best_path = list(cur_path)
                        if best_e == 0.0:
                            yield StepEvent(
                                kind="solved",
                                path=list(best_path),
                                nodes=nodes,
                                info={
                                    "E": 0.0,
                                    "best_E": 0.0,
                                    "tabu_size": len(tabu_set),
                                    "restarts": restarts,
                                    "memory": len(tabu_set) + 2,
                                },
                            )
                            return
                else:
                    fresh = find_initial_hamiltonian_path(board, rng, max_nodes=12_000)
                    if fresh is not None:
                        fe = _sa_energy(board, fresh)
                        rev_fresh = list(reversed(fresh))
                        rfe = _sa_energy(board, rev_fresh)
                        if rfe < fe:
                            fresh, fe = rev_fresh, rfe
                        cur_path, cur_e = fresh, fe
                        if cur_e < best_e:
                            best_e = cur_e
                            best_path = list(cur_path)
                    else:
                        cur_path = list(best_path)
                        for _ in range(5):
                            backbite_step(cur_path, adj, rng)
                        cur_e = _sa_energy(board, cur_path)
                push_tabu(self._signature(cur_path))

            if iters % self.emit_every == 0:
                yield StepEvent(
                    kind="iteration",
                    path=list(best_path),
                    nodes=nodes,
                    info={
                        "E": cur_e,
                        "best_E": best_e,
                        "tabu_size": len(tabu_set),
                        "restarts": restarts,
                        "memory": len(tabu_set) + 2,
                    },
                )

        yield StepEvent(
            kind="failed",
            path=list(best_path),
            nodes=nodes,
            info={
                "reason": "node limit",
                "E": cur_e,
                "best_E": best_e,
                "tabu_size": len(tabu_set),
                "restarts": restarts,
                "memory": len(tabu_set) + 2,
            },
        )
