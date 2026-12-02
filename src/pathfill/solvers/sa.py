"""Simulated Annealing (SA) solver using Posa rotations, local sub-path rerouting, and guided restarts."""

from __future__ import annotations

import math
import random
import time
from collections.abc import Iterator

from pathfill.core.board import Board
from pathfill.generator.hamilton import backbite_step, find_initial_hamiltonian_path
from pathfill.solvers.base import Budget, GuardMode, StepEvent
from pathfill.solvers.pruning import _board_parity_masks, feasible, ordered_moves


def _sa_energy(board: Board, path: list[int], weight_end: float = 10.0, weight_inv: float = 4.0) -> float:
    """Compute soft-constraint energy E >= 0. E == 0 iff all 6 hard rules are satisfied."""
    n = len(path)
    pos_of = {cell: idx for idx, cell in enumerate(path)}
    cp_cells = board.checkpoint_cells
    cp_pos = [pos_of[c] for c in cp_cells]

    energy = 0.0
    if path[0] != board.start:
        energy += weight_end + (cp_pos[0] / max(1, n))
    if path[-1] != board.goal:
        energy += weight_end + ((n - 1 - cp_pos[-1]) / max(1, n))

    # Count out-of-order checkpoint pairs (inversions)
    k_total = len(cp_pos)
    inversions = 0
    for i in range(k_total):
        pi = cp_pos[i]
        for j in range(i + 1, k_total):
            if pi >= cp_pos[j]:
                inversions += 1
    energy += weight_inv * inversions
    return energy


def _reroute_subpath(
    path: list[int],
    adj: tuple[tuple[int, ...], ...],
    rng: random.Random,
    min_len: int = 6,
    max_len: int = 11,
) -> bool:
    """Replace a random short contiguous sub-path with an alternative Hamiltonian sub-path."""
    n = len(path)
    if n < min_len:
        return False

    seg_len = rng.randint(min_len, min(max_len, n))
    i = rng.randint(0, n - seg_len)
    j = i + seg_len - 1
    start_node = path[i]
    end_node = path[j]
    orig_seg = path[i : j + 1]
    allowed = set(orig_seg)

    # Short randomized DFS for an alternative path from start_node to end_node visiting all `allowed`
    stack: list[tuple[int, list[int], int]] = []
    first_nbrs = [nb for nb in adj[start_node] if nb in allowed and nb != end_node]
    rng.shuffle(first_nbrs)
    stack.append((start_node, first_nbrs, 0))
    cur = [start_node]
    visited = {start_node}
    steps = 0

    while stack and steps < 120:
        node, nbrs, idx = stack[-1]
        if idx >= len(nbrs):
            stack.pop()
            if len(cur) > 1:
                visited.remove(cur.pop())
            continue
        nxt = nbrs[idx]
        stack[-1] = (node, nbrs, idx + 1)
        if nxt in visited:
            continue
        cur.append(nxt)
        visited.add(nxt)
        steps += 1

        if len(cur) == seg_len - 1:
            if end_node in adj[nxt]:
                cand_seg = cur + [end_node]
                if cand_seg != orig_seg:
                    path[i : j + 1] = cand_seg
                    return True
            visited.remove(cur.pop())
            continue

        nxt_nbrs = [nb for nb in adj[nxt] if nb in allowed and nb not in visited and nb != end_node]
        if nxt_nbrs:
            rng.shuffle(nxt_nbrs)
            stack.append((nxt, nxt_nbrs, 0))
        else:
            visited.remove(cur.pop())

    return False


def _guided_hamiltonian_restart(
    board: Board,
    rng: random.Random,
    max_nodes: int = 25_000,
) -> tuple[list[int] | None, int]:
    """Generate a low-energy checkpoint-guided Hamiltonian restart candidate for SA."""
    even_mask, odd_mask = _board_parity_masks(board)
    start = board.start
    start_mask = 1 << start
    free_mask = board.free_mask

    if not feasible(board, start, start_mask, even_mask, odd_mask):
        return None, 1

    first_moves = ordered_moves(board, start, start_mask)
    if len(first_moves) > 1 and rng.random() < 0.35:
        first_moves[0], first_moves[1] = first_moves[1], first_moves[0]

    stack: list[tuple[int, int, int, list[int]]] = [(start, start_mask, 0, first_moves)]
    path: list[int] = [start]
    nodes = 1

    while stack and nodes < max_nodes:
        pos, mask, idx, moves = stack[-1]
        if idx >= len(moves):
            stack.pop()
            if len(path) > 1:
                path.pop()
            continue

        nxt = moves[idx]
        stack[-1] = (pos, mask, idx + 1, moves)
        new_mask = mask | (1 << nxt)
        path.append(nxt)
        nodes += 1

        if new_mask == free_mask:
            return list(path), nodes

        if not feasible(board, nxt, new_mask, even_mask, odd_mask):
            path.pop()
            continue

        nxt_moves = ordered_moves(board, nxt, new_mask)
        if not nxt_moves:
            path.pop()
            continue
        stack.append((nxt, new_mask, 0, nxt_moves))

    return None, nodes


class SimulatedAnnealingSolver:
    """Simulated Annealing over valid Hamiltonian paths via Posa/backbite rotations & local rerouting."""

    name: str = "SA"
    guard_mode: GuardMode = "hamilton"

    def __init__(
        self,
        t0: float = 8.0,
        alpha: float = 0.997,
        t_min: float = 0.05,
        restart_patience: int = 1200,
        seed: int | None = 0,
        emit_every: int = 25,
    ) -> None:
        self.t0 = t0
        self.alpha = alpha
        self.t_min = t_min
        self.restart_patience = restart_patience
        self.seed = seed
        self.emit_every = max(1, emit_every)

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

        # Check orientation right away
        cur_e = _sa_energy(board, cur_path)
        rev_path = list(reversed(cur_path))
        rev_e = _sa_energy(board, rev_path)
        if rev_e < cur_e:
            cur_path, cur_e = rev_path, rev_e

        best_path = list(cur_path)
        best_e = cur_e
        temp = self.t0
        restarts = 0
        no_improve = 0
        iters = 1

        if best_e == 0.0:
            yield StepEvent(
                kind="solved",
                path=list(best_path),
                nodes=iters,
                info={"E": 0.0, "best_E": 0.0, "T": temp, "restarts": 0, "memory": 2},
            )
            return

        yield StepEvent(
            kind="iteration",
            path=list(best_path),
            nodes=iters,
            info={"E": cur_e, "best_E": best_e, "T": temp, "restarts": restarts, "memory": 2},
        )

        adj = board.adj
        while iters < budget.max_nodes:
            if (iters & 63) == 0 and (time.perf_counter() - start_time) >= budget.max_seconds:
                yield StepEvent(
                    kind="failed",
                    path=list(best_path),
                    nodes=iters,
                    info={
                        "reason": "time limit",
                        "E": cur_e,
                        "best_E": best_e,
                        "T": temp,
                        "restarts": restarts,
                        "memory": 2,
                    },
                )
                return

            cand = list(cur_path)
            r_op = rng.random()
            if r_op < 0.05:
                cand.reverse()
                moved = True
            elif r_op < 0.20:
                moved = _reroute_subpath(cand, adj, rng)
            else:
                moved = backbite_step(cand, adj, rng)

            iters += 1
            if not moved:
                no_improve += 1
                continue

            cand_e = _sa_energy(board, cand)
            delta = cand_e - cur_e

            if delta <= 0.0 or rng.random() < math.exp(-delta / max(temp, 1e-9)):
                cur_path = cand
                cur_e = cand_e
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
                    nodes=iters,
                    info={
                        "E": 0.0,
                        "best_E": 0.0,
                        "T": temp,
                        "restarts": restarts,
                        "memory": 2,
                    },
                )
                return

            temp = max(self.t_min, temp * self.alpha)

            # Reheat / multi-start if stuck in local minimum
            if no_improve >= self.restart_patience:
                restarts += 1
                temp = self.t0
                no_improve = 0

                if restarts >= 2:
                    # Guided basin-hopping restart to escape tight wall-constrained local minima
                    remaining_budget = max(500, budget.max_nodes - iters)
                    guided_path, used_nodes = _guided_hamiltonian_restart(
                        board, rng, max_nodes=min(remaining_budget, 40_000)
                    )
                    iters += used_nodes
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
                                nodes=iters,
                                info={
                                    "E": 0.0,
                                    "best_E": 0.0,
                                    "T": temp,
                                    "restarts": restarts,
                                    "memory": 2,
                                },
                            )
                            return
                else:
                    # Fresh random Hamiltonian path multi-start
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
                        cur_e = best_e
                        for _ in range(5):
                            backbite_step(cur_path, adj, rng)
                        cur_e = _sa_energy(board, cur_path)

            if iters % self.emit_every == 0:
                yield StepEvent(
                    kind="iteration",
                    path=list(best_path),
                    nodes=iters,
                    info={
                        "E": cur_e,
                        "best_E": best_e,
                        "T": temp,
                        "restarts": restarts,
                        "memory": 2,
                    },
                )

        yield StepEvent(
            kind="failed",
            path=list(best_path),
            nodes=iters,
            info={
                "reason": "node limit",
                "E": cur_e,
                "best_E": best_e,
                "T": temp,
                "restarts": restarts,
                "memory": 2,
            },
        )
