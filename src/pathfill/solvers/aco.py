"""Ant Colony Optimization (ACO) solver with feasibility pruning, local backtracking, and pheromone guidance."""

from __future__ import annotations

import random
import time
from collections.abc import Iterator

from pathfill.core.board import Board
from pathfill.core.rules import count_ordered_checkpoints, next_expected_checkpoint
from pathfill.solvers.base import Budget, GuardMode, StepEvent
from pathfill.solvers.pruning import _board_parity_masks, feasible, ordered_moves, unvisited_degree


class ACOSolver:
    """Ant Colony Optimization (MAX-MIN Ant System) building strictly legal paths."""

    name: str = "ACO"
    guard_mode: GuardMode = "prefix"

    def __init__(
        self,
        n_ants: int = 24,
        alpha: float = 1.0,
        beta: float = 2.5,
        rho: float = 0.15,
        tau_init: float = 1.0,
        tau_min: float = 0.05,
        tau_max: float = 20.0,
        top_k: int = 3,
        seed: int | None = 0,
    ) -> None:
        self.n_ants = n_ants
        self.alpha = alpha
        self.beta = beta
        self.rho = rho
        self.tau_init = tau_init
        self.tau_min = tau_min
        self.tau_max = tau_max
        self.top_k = top_k
        self.seed = seed

    def _rank_moves_by_pheromone(
        self,
        board: Board,
        pos: int,
        mask: int,
        moves: list[int],
        tau: dict[tuple[int, int], float],
        rng: random.Random,
        stochastic: bool = True,
    ) -> list[int]:
        """Order candidate moves using pheromone trail + Warnsdorff/checkpoint heuristic."""
        if len(moves) <= 1:
            return moves

        cp_cells = board.checkpoint_cells
        k_total = board.num_checkpoints
        next_cp = next_expected_checkpoint(board, mask)
        target = cp_cells[next_cp - 1] if next_cp <= k_total else board.goal

        scored: list[tuple[float, int]] = []
        for m in moves:
            m_mask = mask | (1 << m)
            deg = unvisited_degree(board, m, m_mask)
            dist = board.manhattan(m, target)
            eta = (1.0 / (deg + 0.5)) + (0.6 / (dist + 1.0))
            t_val = tau.get((pos, m), self.tau_init)
            w = (t_val ** self.alpha) * (eta ** self.beta)
            if stochastic:
                w *= rng.uniform(0.65, 1.35)
            scored.append((w, m))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [m for _, m in scored]

    def _export_pheromones(self, tau: dict[tuple[int, int], float]) -> list[list[float]]:
        """Export normalized undirected edge pheromone intensities [u, v, intensity] for UI heatmap."""
        undirected: dict[tuple[int, int], float] = {}
        for (a, b), val in tau.items():
            key = (a, b) if a < b else (b, a)
            prev = undirected.get(key)
            if prev is None or val > prev:
                undirected[key] = val
        if not undirected:
            return []
        max_v = max(undirected.values())
        min_v = self.tau_min
        span = max(1e-6, max_v - min_v)
        out: list[list[float]] = []
        for (u, v), val in undirected.items():
            norm = (val - min_v) / span
            if norm >= 0.12:
                out.append([u, v, round(min(1.0, norm), 2)])
        return out

    def solve(self, board: Board, budget: Budget) -> Iterator[StepEvent]:
        start_time = time.perf_counter()
        rng = random.Random(self.seed if self.seed is not None else board.seed)
        even_mask, odd_mask = _board_parity_masks(board)

        # Initialize pheromone on directed legal edges
        tau: dict[tuple[int, int], float] = {}
        for u in range(board.total_cells):
            for v in board.adj[u]:
                tau[(u, v)] = self.tau_init

        start = board.start
        start_mask = 1 << start
        free_mask = board.free_mask
        free_cells = board.free_cells
        k_total = board.num_checkpoints
        goal = board.goal

        global_best_path: list[int] = [start]
        global_best_score: float = 0.0
        nodes = 1
        generation = 0
        stagnation = 0

        if start_mask == free_mask:
            if start == goal:
                yield StepEvent(
                    kind="solved",
                    path=[start],
                    nodes=1,
                    info={"generation": 0, "best_coverage": 1, "memory": len(tau)},
                )
            else:
                yield StepEvent(
                    kind="failed",
                    path=[start],
                    nodes=1,
                    info={"reason": "unsolvable", "memory": len(tau)},
                )
            return

        if not feasible(board, start, start_mask, even_mask, odd_mask):
            yield StepEvent(
                kind="failed",
                path=[start],
                nodes=1,
                info={"reason": "infeasible start", "memory": len(tau)},
            )
            return

        while nodes < budget.max_nodes:
            if (time.perf_counter() - start_time) >= budget.max_seconds:
                yield StepEvent(
                    kind="failed",
                    path=list(global_best_path),
                    nodes=nodes,
                    info={
                        "reason": "time limit",
                        "generation": generation,
                        "best_coverage": len(global_best_path),
                        "memory": len(tau),
                    },
                )
                return

            generation += 1
            ant_results: list[tuple[float, list[int]]] = []
            improved_this_gen = False

            # Increase local backtracking allowance gradually if ants stagnate on hard maps
            ant_backtrack_budget = 6 if stagnation < 4 else (24 if stagnation < 8 else 120)

            for ant_idx in range(self.n_ants):
                if nodes >= budget.max_nodes:
                    break
                if (time.perf_counter() - start_time) >= budget.max_seconds:
                    break

                # Last ant in a stagnating generation performs deep pheromone-guided backtracking
                local_bt_limit = (
                    max(4000, free_cells * 40)
                    if (stagnation >= 6 and ant_idx == self.n_ants - 1)
                    else (
                        max(400, free_cells * 6)
                        if (stagnation >= 3 and ant_idx == self.n_ants - 1)
                        else ant_backtrack_budget
                    )
                )
                stochastic = not (stagnation >= 6 and ant_idx == self.n_ants - 1)

                first_raw = ordered_moves(board, start, start_mask)
                first_feas = [
                    m
                    for m in first_raw
                    if (start_mask | (1 << m)) == free_mask
                    or feasible(board, m, start_mask | (1 << m), even_mask, odd_mask)
                ]
                first_ranked = self._rank_moves_by_pheromone(
                    board, start, start_mask, first_feas, tau, rng, stochastic=stochastic
                )

                stack: list[tuple[int, int, int, list[int]]] = [(start, start_mask, 0, first_ranked)]
                path: list[int] = [start]
                best_ant_path: list[int] = [start]
                local_bt = 0

                while stack and nodes < budget.max_nodes:
                    if (nodes & 63) == 0 and (time.perf_counter() - start_time) >= budget.max_seconds:
                        break
                    cur_pos, cur_mask, idx, moves = stack[-1]
                    if idx >= len(moves):
                        stack.pop()
                        if len(path) > 1:
                            path.pop()
                        local_bt += 1
                        if local_bt > local_bt_limit:
                            break
                        continue

                    nxt = moves[idx]
                    stack[-1] = (cur_pos, cur_mask, idx + 1, moves)
                    new_mask = cur_mask | (1 << nxt)
                    path.append(nxt)
                    nodes += 1

                    if len(path) > len(best_ant_path):
                        best_ant_path = list(path)

                    if new_mask == free_mask:
                        # Reinforce winning path in tau so final heatmap reflects the solution
                        for a, b in zip(path, path[1:]):
                            if (a, b) in tau:
                                tau[(a, b)] = self.tau_max
                        yield StepEvent(
                            kind="solved",
                            path=list(path),
                            nodes=nodes,
                            info={
                                "generation": generation,
                                "best_coverage": free_cells,
                                "memory": len(tau),
                                "pheromones": self._export_pheromones(tau),
                            },
                        )
                        return

                    raw_next = ordered_moves(board, nxt, new_mask)
                    feas_next = [
                        m
                        for m in raw_next
                        if (new_mask | (1 << m)) == free_mask
                        or feasible(board, m, new_mask | (1 << m), even_mask, odd_mask)
                    ]
                    if not feas_next:
                        path.pop()
                        local_bt += 1
                        if local_bt > local_bt_limit:
                            break
                        continue

                    ranked_next = self._rank_moves_by_pheromone(
                        board, nxt, new_mask, feas_next, tau, rng, stochastic=stochastic
                    )
                    stack.append((nxt, new_mask, 0, ranked_next))

                cov_ratio = len(best_ant_path) / max(1, free_cells)
                cp_ratio = count_ordered_checkpoints(board, best_ant_path) / max(1, k_total)
                score = cov_ratio * cov_ratio + 0.5 * cp_ratio
                ant_results.append((score, best_ant_path))

                if score > global_best_score or (
                    score == global_best_score and len(best_ant_path) > len(global_best_path)
                ):
                    global_best_score = score
                    global_best_path = list(best_ant_path)
                    improved_this_gen = True

            if not ant_results:
                break

            if improved_this_gen:
                stagnation = 0
            else:
                stagnation += 1

            # Evaporation
            evap = 1.0 - self.rho
            for edge in tau:
                tau[edge] = max(self.tau_min, tau[edge] * evap)

            # Deposit pheromone for top-k ants in this generation
            ant_results.sort(key=lambda item: item[0], reverse=True)
            for score, ant_path in ant_results[: self.top_k]:
                deposit = score * 2.0
                for a, b in zip(ant_path, ant_path[1:]):
                    if (a, b) in tau:
                        tau[(a, b)] = min(self.tau_max, tau[(a, b)] + deposit)

            # Elitist reinforcement on global best path
            elite_deposit = global_best_score * 1.5
            for a, b in zip(global_best_path, global_best_path[1:]):
                if (a, b) in tau:
                    tau[(a, b)] = min(self.tau_max, tau[(a, b)] + elite_deposit)

            # Pheromone smoothing on prolonged stagnation
            if stagnation >= 10:
                for edge in tau:
                    tau[edge] = 0.5 * (tau[edge] + self.tau_init)

            yield StepEvent(
                kind="iteration",
                path=list(global_best_path),
                nodes=nodes,
                info={
                    "generation": generation,
                    "best_coverage": len(global_best_path),
                    "gen_best_coverage": len(ant_results[0][1]),
                    "memory": len(tau),
                    "pheromones": self._export_pheromones(tau),
                },
            )

        yield StepEvent(
            kind="failed",
            path=list(global_best_path),
            nodes=nodes,
            info={
                "reason": "node limit" if nodes >= budget.max_nodes else "time limit",
                "generation": generation,
                "best_coverage": len(global_best_path),
                "memory": len(tau),
            },
        )
