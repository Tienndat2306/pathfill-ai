"""Shared pruning & move-ordering heuristics (flood-fill, dead-end, parity, Warnsdorff)."""

from __future__ import annotations

from functools import lru_cache

from pathfill.core.board import Board
from pathfill.core.rules import legal_moves, next_expected_checkpoint


def _board_parity_masks(board: Board) -> tuple[int, int]:
    """Compute (even_mask, odd_mask) over free cells of `board`."""
    even_mask = 0
    odd_mask = 0
    for cell in range(board.total_cells):
        if cell in board.blocked:
            continue
        r, c = divmod(cell, board.w)
        if (r + c) & 1:
            odd_mask |= 1 << cell
        else:
            even_mask |= 1 << cell
    return even_mask, odd_mask


def unvisited_degree(board: Board, cell: int, mask: int) -> int:
    """Count unvisited neighbors of `cell`."""
    deg = 0
    for nb in board.adj[cell]:
        if not (mask & (1 << nb)):
            deg += 1
    return deg


def check_parity(board: Board, pos: int, mask: int, even_mask: int | None = None, odd_mask: int | None = None) -> bool:
    """Bipartite checkerboard parity check for remaining path from `pos` to `board.goal`."""
    unvisited = board.free_mask & ~mask
    rem = unvisited.bit_count()
    if rem == 0:
        return pos == board.goal

    rp, cp = divmod(pos, board.w)
    pos_color = (rp + cp) & 1

    rg, cg = divmod(board.goal, board.w)
    goal_color = (rg + cg) & 1
    if ((pos_color + rem) & 1) != goal_color:
        return False

    if even_mask is None or odd_mask is None:
        even_mask, odd_mask = _board_parity_masks(board)

    rem_even = (unvisited & even_mask).bit_count()
    rem_odd = (unvisited & odd_mask).bit_count()

    if pos_color == 0:
        # Next cell is odd: need ceil(rem/2) odd and floor(rem/2) even
        return rem_odd == (rem + 1) // 2 and rem_even == rem // 2
    else:
        # Next cell is even: need ceil(rem/2) even and floor(rem/2) odd
        return rem_even == (rem + 1) // 2 and rem_odd == rem // 2


def check_checkpoint_distance(board: Board, pos: int, mask: int) -> bool:
    """Check that remaining step count is enough to visit remaining checkpoints in order."""
    unvisited = board.free_mask & ~mask
    rem = unvisited.bit_count()
    next_cp = next_expected_checkpoint(board, mask)
    k_total = board.num_checkpoints
    if next_cp > k_total:
        return rem == 0

    cur = pos
    min_dist = 0
    cp_cells = board.checkpoint_cells
    for k in range(next_cp, k_total + 1):
        nxt = cp_cells[k - 1]
        min_dist += board.manhattan(cur, nxt)
        if min_dist > rem:
            return False
        cur = nxt
    return True


def is_connected(board: Board, pos: int, mask: int) -> bool:
    """Flood-fill check: all unvisited free cells must be reachable from `pos`."""
    unvisited = board.free_mask & ~mask
    if unvisited == 0:
        return True

    adj = board.adj
    visited_ff = 0
    stack: list[int] = []
    for nb in adj[pos]:
        bit = 1 << nb
        if unvisited & bit:
            visited_ff |= bit
            stack.append(nb)

    if not stack:
        return False

    while stack:
        cur = stack.pop()
        for nb in adj[cur]:
            bit = 1 << nb
            if (unvisited & bit) and not (visited_ff & bit):
                visited_ff |= bit
                stack.append(nb)

    return visited_ff == unvisited


def check_dead_ends(board: Board, pos: int, mask: int) -> bool:
    """Verify no unvisited cell is an impossible dead end.

    - Non-goal unvisited cell must have >= 1 unvisited neighbor, and at least 2
      total connections (unvisited neighbors + adjacency to `pos`).
    - At most 1 non-goal unvisited cell may have only 1 unvisited neighbor while
      being adjacent to `pos` (that cell is then a forced next move).
    - Goal cell must have >= 1 unvisited neighbor if rem > 1, or be adjacent to
      `pos` if rem == 1.
    """
    unvisited = board.free_mask & ~mask
    rem = unvisited.bit_count()
    if rem == 0:
        return pos == board.goal

    goal = board.goal
    adj = board.adj
    pos_nbrs = set(adj[pos])
    forced_count = 0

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
        if cell == goal:
            if rem == 1:
                if not adj_pos:
                    return False
            else:
                if u_deg == 0:
                    return False
        else:
            if u_deg == 0:
                return False
            if u_deg == 1:
                if not adj_pos:
                    return False
                forced_count += 1
                if forced_count > 1:
                    return False

    return True


def feasible(
    board: Board,
    pos: int,
    mask: int,
    even_mask: int | None = None,
    odd_mask: int | None = None,
) -> bool:
    """Combined fast pruning check (parity -> checkpoint dist -> dead-end -> flood-fill)."""
    if not check_parity(board, pos, mask, even_mask, odd_mask):
        return False
    if not check_checkpoint_distance(board, pos, mask):
        return False
    if not check_dead_ends(board, pos, mask):
        return False
    if not is_connected(board, pos, mask):
        return False
    return True


def diagnose_infeasibility(
    board: Board,
    pos: int,
    mask: int,
    even_mask: int | None = None,
    odd_mask: int | None = None,
) -> tuple[bool, str, str, list[int]]:
    """Explain why `(pos, mask)` is pruned, returning `(ok, reason_code, detail, highlight_cells)`."""
    unvisited = board.free_mask & ~mask
    rem = unvisited.bit_count()
    if rem == 0:
        if pos == board.goal:
            return True, "ok", "All cells covered at goal.", []
        return False, "dead_end", "All cells visited without ending at goal.", [pos, board.goal]

    # 1. Dead-end check (most intuitive visually on grid)
    goal = board.goal
    adj = board.adj
    pos_nbrs = set(adj[pos])
    dead_cells: list[int] = []
    forced_cells: list[int] = []
    bits = unvisited
    while bits:
        lsb = bits & -bits
        cell = lsb.bit_length() - 1
        bits ^= lsb
        u_deg = sum(1 for nb in adj[cell] if unvisited & (1 << nb))
        adj_pos = cell in pos_nbrs
        if cell == goal:
            if (rem == 1 and not adj_pos) or (rem > 1 and u_deg == 0):
                dead_cells.append(cell)
        else:
            if u_deg == 0 or (u_deg == 1 and not adj_pos):
                dead_cells.append(cell)
            elif u_deg == 1 and adj_pos:
                forced_cells.append(cell)

    if dead_cells:
        coords = ", ".join(f"({c // board.w + 1},{c % board.w + 1})" for c in dead_cells[:3])
        return (
            False,
            "dead_end",
            f"Dead-end created at {coords} — an unvisited cell has no valid entry/exit pair.",
            dead_cells,
        )
    if len(forced_cells) > 1:
        coords = ", ".join(f"({c // board.w + 1},{c % board.w + 1})" for c in forced_cells[:3])
        return (
            False,
            "dead_end",
            f"Multiple forced dead-ends ({coords}) — cannot enter more than one forced cell simultaneously.",
            forced_cells,
        )

    # 2. Connectivity (flood-fill) check
    visited_ff = 0
    stack: list[int] = []
    for nb in adj[pos]:
        bit = 1 << nb
        if unvisited & bit:
            visited_ff |= bit
            stack.append(nb)
    while stack:
        cur = stack.pop()
        for nb in adj[cur]:
            bit = 1 << nb
            if (unvisited & bit) and not (visited_ff & bit):
                visited_ff |= bit
                stack.append(nb)
    unreachable_mask = unvisited & ~visited_ff
    if unreachable_mask:
        unreachable: list[int] = []
        ub = unreachable_mask
        while ub:
            lsb = ub & -ub
            unreachable.append(lsb.bit_length() - 1)
            ub ^= lsb
        return (
            False,
            "connectivity",
            f"Disconnected component — {len(unreachable)} unvisited cell(s) became isolated from the path head.",
            unreachable,
        )

    # 3. Checkerboard parity check
    if not check_parity(board, pos, mask, even_mask, odd_mask):
        return (
            False,
            "parity",
            "Checkerboard parity mismatch — remaining black/white cell counts cannot connect head to goal.",
            [pos, board.goal],
        )

    # 4. Checkpoint Manhattan bound check
    if not check_checkpoint_distance(board, pos, mask):
        next_cp = next_expected_checkpoint(board, mask)
        target = board.checkpoint_cells[next_cp - 1] if next_cp <= board.num_checkpoints else board.goal
        return (
            False,
            "checkpoint_bound",
            f"Checkpoint bound exceeded — remaining steps ({rem}) are fewer than Manhattan distance to checkpoint {next_cp}.",
            [pos, target],
        )

    return True, "ok", "State is feasible.", []


def ordered_moves(board: Board, pos: int, mask: int) -> list[int]:
    """Return legal moves pruned by forced-move detection and sorted by Warnsdorff.

    If a non-goal neighbor has only 1 unvisited exit (so `pos` is its only other
    connection), entering it immediately is forced. If >= 2 such neighbors exist,
    the state is unsolvable and an empty list is returned.
    """
    moves = legal_moves(board, pos, mask)
    if len(moves) <= 1:
        return moves

    unvisited = board.free_mask & ~mask
    goal = board.goal
    adj = board.adj

    # Detect forced moves
    forced: list[int] = []
    degs: dict[int, int] = {}
    for m in moves:
        u_deg = 0
        for nb in adj[m]:
            if unvisited & (1 << nb):
                u_deg += 1
        degs[m] = u_deg
        if m != goal and u_deg == 1:
            forced.append(m)

    if len(forced) > 1:
        return []
    if len(forced) == 1:
        return forced

    # Warnsdorff ordering + tie-break toward next checkpoint
    next_cp = next_expected_checkpoint(board, mask)
    target = (
        board.checkpoint_cells[next_cp - 1]
        if next_cp <= board.num_checkpoints
        else goal
    )
    moves.sort(key=lambda m: (degs[m], board.manhattan(m, target)))
    return moves


def count_dead_ends_estimate(board: Board, pos: int, mask: int) -> int:
    """Count unvisited non-goal cells with <= 1 unvisited neighbor (for A* heuristic)."""
    unvisited = board.free_mask & ~mask
    adj = board.adj
    goal = board.goal
    dead = 0
    bits = unvisited
    while bits:
        lsb = bits & -bits
        cell = lsb.bit_length() - 1
        bits ^= lsb
        if cell == goal:
            continue
        u_deg = 0
        for nb in adj[cell]:
            if unvisited & (1 << nb):
                u_deg += 1
        if u_deg <= 1:
            dead += 1
    return dead
