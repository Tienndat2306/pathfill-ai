"""Random Hamiltonian path generation and Posa/backbite rotations."""

from __future__ import annotations

import random
from collections.abc import Sequence

from pathfill.core.board import Board


def backbite_step(
    path: list[int],
    adj: Sequence[Sequence[int]],
    rng: random.Random,
    pos_index: dict[int, int] | None = None,
) -> bool:
    """Apply one random Posa rotation (backbite move) in-place on `path`.

    Preserves edge validity (every consecutive pair remains adjacent in `adj`)
    and vertex set (still a valid Hamiltonian path).
    Returns True if a rotation was performed, False if neither endpoint had a
    non-trivial neighbor.
    """
    n = len(path)
    if n < 3:
        return False

    # Choose which endpoint to try first
    try_tail_first = rng.random() < 0.5
    ends = (True, False) if try_tail_first else (False, True)

    for use_tail in ends:
        if use_tail:
            end_cell = path[-1]
            prev_cell = path[-2]
            candidates = [u for u in adj[end_cell] if u != prev_cell]
            if not candidates:
                continue
            target = rng.choice(candidates)
            idx = pos_index[target] if pos_index is not None else path.index(target)
            # Reverse path[idx + 1 :]
            path[idx + 1 :] = reversed(path[idx + 1 :])
            if pos_index is not None:
                for k in range(idx + 1, n):
                    pos_index[path[k]] = k
            return True
        else:
            end_cell = path[0]
            next_cell = path[1]
            candidates = [u for u in adj[end_cell] if u != next_cell]
            if not candidates:
                continue
            target = rng.choice(candidates)
            idx = pos_index[target] if pos_index is not None else path.index(target)
            # Reverse path[: idx]
            path[:idx] = reversed(path[:idx])
            if pos_index is not None:
                for k in range(idx):
                    pos_index[path[k]] = k
            return True

    return False


def _snake_path(h: int, w: int) -> list[int]:
    """Deterministic zigzag Hamiltonian path on an unobstructed h x w grid."""
    path: list[int] = []
    for r in range(h):
        cols = range(w) if (r % 2 == 0) else range(w - 1, -1, -1)
        for c in cols:
            path.append(r * w + c)
    return path


def _free_graph_adj(
    h: int,
    w: int,
    blocked: frozenset[int],
    walls: frozenset[frozenset[int]] = frozenset(),
) -> tuple[tuple[int, ...], ...]:
    total = h * w
    adj: list[tuple[int, ...]] = []
    for c in range(total):
        if c in blocked:
            adj.append(())
            continue
        r, col = divmod(c, w)
        nbrs: list[int] = []
        for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            nr, nc = r + dr, col + dc
            if 0 <= nr < h and 0 <= nc < w:
                nb = nr * w + nc
                if nb not in blocked and frozenset((c, nb)) not in walls:
                    nbrs.append(nb)
        adj.append(tuple(nbrs))
    return tuple(adj)


def _is_remaining_connected(pos: int, unvisited: int, adj: Sequence[Sequence[int]]) -> bool:
    if unvisited == 0:
        return True
    seen = 0
    stack: list[int] = []
    for nb in adj[pos]:
        bit = 1 << nb
        if unvisited & bit:
            seen |= bit
            stack.append(nb)
    if not stack:
        return False
    while stack:
        cur = stack.pop()
        for nb in adj[cur]:
            bit = 1 << nb
            if (unvisited & bit) and not (seen & bit):
                seen |= bit
                stack.append(nb)
    return seen == unvisited


def _has_too_many_dead_ends(pos: int, unvisited: int, adj: Sequence[Sequence[int]]) -> bool:
    """Without a fixed goal, at most 1 unvisited non-adjacent cell may have deg 1 (it will be the end)."""
    if unvisited == 0:
        return False
    rem = unvisited.bit_count()
    if rem == 1:
        # The single remaining cell must be adjacent to pos
        last_cell = unvisited.bit_length() - 1
        return pos not in adj[last_cell]

    pos_nbrs = set(adj[pos])
    end_candidates = 0
    bits = unvisited
    while bits:
        lsb = bits & -bits
        cell = lsb.bit_length() - 1
        bits ^= lsb
        u_deg = 0
        for nb in adj[cell]:
            if unvisited & (1 << nb):
                u_deg += 1
        adj_pos = cell in pos_nbrs
        if u_deg == 0:
            return True
        if u_deg == 1 and not adj_pos:
            end_candidates += 1
            if end_candidates > 1:
                return True
    return False


def _dfs_hamiltonian_path(
    h: int,
    w: int,
    blocked: frozenset[int],
    adj: Sequence[Sequence[int]],
    rng: random.Random,
    max_nodes: int = 4_000,
    preferred_starts: list[int] | None = None,
) -> list[int] | None:
    """Find any Hamiltonian path on the free graph using randomized Warnsdorff DFS."""
    total = h * w
    free_cells = [c for c in range(total) if c not in blocked]
    if not free_cells:
        return None
    if len(free_cells) == 1:
        return free_cells

    free_mask = 0
    even_cells: list[int] = []
    odd_cells: list[int] = []
    for c in free_cells:
        free_mask |= 1 << c
        r, col = divmod(c, w)
        if (r + col) & 1:
            odd_cells.append(c)
        else:
            even_cells.append(c)

    if abs(len(even_cells) - len(odd_cells)) > 1:
        return None

    # Valid starting cells respect parity and degree-1 endpoints
    deg1 = [c for c in free_cells if len(adj[c]) == 1]
    if len(deg1) > 2:
        return None
    if any(len(adj[c]) == 0 for c in free_cells):
        return None

    if len(even_cells) > len(odd_cells):
        valid_starts = list(even_cells)
    elif len(odd_cells) > len(even_cells):
        valid_starts = list(odd_cells)
    else:
        valid_starts = list(free_cells)

    if deg1:
        deg1_valid = [c for c in deg1 if c in valid_starts]
        if not deg1_valid:
            return None
        starts = deg1_valid
    else:
        starts = valid_starts

    if preferred_starts:
        pref = [c for c in preferred_starts if c in starts]
        rest = [c for c in starts if c not in pref]
        rng.shuffle(rest)
        starts = pref + rest
    else:
        rng.shuffle(starts)

    max_starts = min(len(starts), 4)
    per_start_limit = max(300, max_nodes // max(1, max_starts))
    nodes = 0

    for start in starts[:max_starts]:
        path = [start]
        start_mask = 1 << start

        def _next_moves(pos: int, mask: int) -> list[int]:
            unv = free_mask & ~mask
            cands = [nb for nb in adj[pos] if unv & (1 << nb)]
            if len(cands) <= 1:
                return cands
            scored: list[tuple[int, float, int]] = []
            forced: list[int] = []
            for m in cands:
                deg = sum(1 for nb in adj[m] if unv & (1 << nb))
                if deg == 1:
                    forced.append(m)
                scored.append((deg, rng.random(), m))
            # If >= 2 neighbors have only 1 exit, we can take at most one now;
            # the other becomes a degree-1 endpoint (still ok if <= 1 endpoint left,
            # so prioritize forced moves first rather than hard-pruning).
            if len(forced) == 1:
                return forced
            scored.sort()
            return [m for _, _, m in scored]

        stack: list[tuple[int, int, int, list[int]]] = [
            (start, start_mask, 0, _next_moves(start, start_mask))
        ]
        start_nodes = 0

        while stack and nodes < max_nodes and start_nodes < per_start_limit:
            pos, mask, idx, moves = stack[-1]
            if idx >= len(moves):
                stack.pop()
                if len(path) > 1:
                    path.pop()
                continue

            nxt = moves[idx]
            stack[-1] = (pos, mask, idx + 1, moves)
            new_mask = mask | (1 << nxt)
            nodes += 1
            start_nodes += 1
            path.append(nxt)

            if new_mask == free_mask:
                return path

            unv = free_mask & ~new_mask
            if _has_too_many_dead_ends(nxt, unv, adj) or not _is_remaining_connected(nxt, unv, adj):
                path.pop()
                continue

            nxt_moves = _next_moves(nxt, new_mask)
            if not nxt_moves:
                path.pop()
                continue
            stack.append((nxt, new_mask, 0, nxt_moves))

    return None


def generate_hamiltonian_path(
    h: int,
    w: int,
    blocked: frozenset[int],
    rng: random.Random,
    walls: frozenset[frozenset[int]] = frozenset(),
    backbite_multiplier: int = 15,
    max_nodes: int = 4_000,
) -> list[int] | None:
    """Generate a randomized Hamiltonian path on the free cells of an h x w grid."""
    adj = _free_graph_adj(h, w, blocked, walls)
    if not blocked and not walls:
        path = _snake_path(h, w)
    else:
        found = _dfs_hamiltonian_path(h, w, blocked, adj, rng, max_nodes=max_nodes)
        if found is None:
            return None
        path = found

    pos_index = {cell: idx for idx, cell in enumerate(path)}
    steps = max(20, backbite_multiplier * len(path))
    for _ in range(steps):
        backbite_step(path, adj, rng, pos_index)
    return path


def find_initial_hamiltonian_path(
    board: Board,
    rng: random.Random,
    max_nodes: int = 50_000,
) -> list[int] | None:
    """Find a valid Hamiltonian path on `board` (respecting obstacles & walls, ignoring checkpoints)."""
    return _dfs_hamiltonian_path(
        board.h,
        board.w,
        board.blocked,
        board.adj,
        rng,
        max_nodes=max_nodes,
        preferred_starts=[board.start, board.goal],
    )
