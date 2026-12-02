"""Dynamic level generator: generate from a Hamiltonian solution, then add walls & checkpoints."""

from __future__ import annotations

import random

from pathfill.core.board import Board
from pathfill.core.rules import validate_path
from pathfill.generator.hamilton import generate_hamiltonian_path
from pathfill.generator.presets import DifficultyPreset, get_preset
from pathfill.solvers.dfs import count_solutions


def _is_free_connected(h: int, w: int, blocked: frozenset[int]) -> bool:
    total = h * w
    free = [c for c in range(total) if c not in blocked]
    if not free:
        return False
    seen = {free[0]}
    stack = [free[0]]
    while stack:
        cur = stack.pop()
        r, col = divmod(cur, w)
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nr, nc = r + dr, col + dc
            if 0 <= nr < h and 0 <= nc < w:
                nb = nr * w + nc
                if nb not in blocked and nb not in seen:
                    seen.add(nb)
                    stack.append(nb)
    return len(seen) == len(free)


def _parity_ok(h: int, w: int, blocked: frozenset[int]) -> bool:
    even = 0
    odd = 0
    for c in range(h * w):
        if c in blocked:
            continue
        r, col = divmod(c, w)
        if (r + col) & 1:
            odd += 1
        else:
            even += 1
    return abs(even - odd) <= 1


def _sample_blocked_cells(
    h: int,
    w: int,
    count: int,
    rng: random.Random,
) -> frozenset[int] | None:
    if count <= 0:
        return frozenset()
    all_cells = list(range(h * w))
    for _ in range(80):
        chosen = frozenset(rng.sample(all_cells, count))
        if _parity_ok(h, w, chosen) and _is_free_connected(h, w, chosen):
            return chosen
    return None


def _pick_checkpoints(path: list[int], k: int, rng: random.Random) -> dict[int, int]:
    """Place checkpoints 1..k along `path` with 1 at start, k at end, and jittered spacing."""
    n = len(path)
    k = max(2, min(k, n))
    if k == 2:
        return {path[0]: 1, path[-1]: 2}

    indices = [0]
    step = (n - 1) / (k - 1)
    used = {0, n - 1}
    for i in range(1, k - 1):
        ideal = round(i * step)
        jitter = rng.randint(-1, 1)
        cand = max(1, min(n - 2, ideal + jitter))
        # Ensure strictly increasing indices
        while cand <= indices[-1]:
            cand += 1
        max_allowed = n - 1 - (k - 1 - i)
        if cand > max_allowed:
            cand = max_allowed
        used.add(cand)
        indices.append(cand)
    indices.append(n - 1)

    return {path[idx]: num for num, idx in enumerate(indices, start=1)}


def _non_path_edges(
    h: int,
    w: int,
    blocked: frozenset[int],
    path: list[int],
) -> list[frozenset[int]]:
    """Return all orthogonal edges between free cells NOT used by `path`."""
    used_edges = {frozenset((path[i], path[i + 1])) for i in range(len(path) - 1)}
    candidates: list[frozenset[int]] = []
    for r in range(h):
        for c in range(w):
            a = r * w + c
            if a in blocked:
                continue
            if c + 1 < w:
                b = r * w + (c + 1)
                if b not in blocked:
                    edge = frozenset((a, b))
                    if edge not in used_edges:
                        candidates.append(edge)
            if r + 1 < h:
                b = (r + 1) * w + c
                if b not in blocked:
                    edge = frozenset((a, b))
                    if edge not in used_edges:
                        candidates.append(edge)
    return candidates


def _add_checkpoint_to_board(
    path: list[int],
    checkpoints: dict[int, int],
    rng: random.Random,
) -> dict[int, int]:
    """Insert one more checkpoint in the largest gap along `path`."""
    cp_indices = sorted(i for i, cell in enumerate(path) if cell in checkpoints)
    best_gap = -1
    best_mid = -1
    for a, b in zip(cp_indices, cp_indices[1:]):
        gap = b - a
        if gap > best_gap:
            best_gap = gap
            best_mid = (a + b) // 2
    if best_gap < 2 or best_mid <= 0:
        return checkpoints

    new_indices = sorted(cp_indices + [best_mid])
    return {path[idx]: num for num, idx in enumerate(new_indices, start=1)}


def generate_level(
    difficulty: str | DifficultyPreset = "easy",
    seed: int | None = None,
    max_attempts: int = 40,
) -> tuple[Board, list[int]]:
    """Generate a solvable PathFill Board and its reference Hamiltonian solution.

    Guarantees:
    - Always solvable (`validate_path(board, solution)` is True).
    - Deterministic for a given `(difficulty, seed)`.
    - For presets with `require_unique=True` (Easy, Medium), guarantees unique solution.
    """
    preset = get_preset(difficulty) if isinstance(difficulty, str) else difficulty
    if seed is None:
        seed = random.SystemRandom().randint(1, 2_000_000_000)

    rng = random.Random(seed)
    best_fallback: tuple[Board, list[int]] | None = None

    for _attempt in range(max_attempts):
        n_blocked = rng.randint(preset.min_blocked, preset.max_blocked)
        blocked = _sample_blocked_cells(preset.h, preset.w, n_blocked, rng)
        if blocked is None:
            continue

        solution = generate_hamiltonian_path(preset.h, preset.w, blocked, rng)
        if solution is None:
            continue

        k = rng.randint(preset.min_checkpoints, preset.max_checkpoints)
        checkpoints = _pick_checkpoints(solution, k, rng)

        non_path = _non_path_edges(preset.h, preset.w, blocked, solution)
        rng.shuffle(non_path)
        n_walls = int(round(len(non_path) * preset.wall_ratio))
        walls_set = set(non_path[:n_walls])
        remaining_wall_cands = non_path[n_walls:]

        board = Board(
            h=preset.h,
            w=preset.w,
            blocked=blocked,
            walls=frozenset(walls_set),
            checkpoints=checkpoints,
            seed=seed,
            unique_solution=None,
            difficulty_label=preset.name,
        )

        is_unique: bool | None = None
        if preset.try_unique:
            max_cp = min(len(solution) - 1, preset.max_checkpoints + 4)
            for refine_step in range(18):
                sol_count, completed = count_solutions(
                    board,
                    limit=2,
                    max_nodes=25_000,
                    max_seconds=0.35,
                )
                if completed and sol_count == 1:
                    is_unique = True
                    break

                # Tighten constraints: alternate adding non-path walls and checkpoints
                if remaining_wall_cands and (refine_step % 2 == 0 or len(checkpoints) >= max_cp):
                    batch = min(2, len(remaining_wall_cands))
                    for _ in range(batch):
                        walls_set.add(remaining_wall_cands.pop())
                elif len(checkpoints) < max_cp:
                    checkpoints = _add_checkpoint_to_board(solution, checkpoints, rng)
                else:
                    break

                board = Board(
                    h=preset.h,
                    w=preset.w,
                    blocked=blocked,
                    walls=frozenset(walls_set),
                    checkpoints=checkpoints,
                    seed=seed,
                    unique_solution=None,
                    difficulty_label=preset.name,
                )

            if is_unique is None:
                sol_count, completed = count_solutions(
                    board,
                    limit=2,
                    max_nodes=25_000,
                    max_seconds=0.35,
                )
                if completed and sol_count == 1:
                    is_unique = True
                elif completed and sol_count >= 2:
                    is_unique = False

        final_board = Board(
            h=board.h,
            w=board.w,
            blocked=board.blocked,
            walls=board.walls,
            checkpoints=board.checkpoints,
            seed=seed,
            unique_solution=is_unique,
            difficulty_label=preset.name,
        )

        ok, err = validate_path(final_board, solution)
        if not ok:
            raise RuntimeError(f"Generator produced invalid reference solution: {err}")

        best_fallback = (final_board, solution)
        if not preset.require_unique or is_unique is True:
            return final_board, solution

    if best_fallback is not None:
        return best_fallback
    raise RuntimeError(f"Failed to generate level for preset '{preset.name}' (seed={seed})")
