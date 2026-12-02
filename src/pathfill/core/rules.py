"""Single source of truth for PathFill puzzle rules and independent validation."""

from __future__ import annotations

from collections.abc import Sequence

from pathfill.core.board import Board


def next_expected_checkpoint(board: Board, mask: int) -> int:
    """Return the smallest checkpoint number (1..K) not yet in `mask`.

    Returns K + 1 if all checkpoints are already visited.
    """
    for idx, cell in enumerate(board.checkpoint_cells, start=1):
        if not (mask & (1 << cell)):
            return idx
    return board.num_checkpoints + 1


def legal_moves(board: Board, pos: int, mask: int) -> list[int]:
    """Return all legal next cells from `pos` given visited bitmask `mask`.

    Enforces by construction:
    - Orthogonal adjacency without crossing walls or entering blocked cells (via board.adj)
    - No revisiting already visited cells
    - Checkpoints must be entered in strictly ascending order 1..K
    - Goal cell K can only be entered as the final cell filling all free cells
    """
    next_cp = next_expected_checkpoint(board, mask)
    goal = board.goal
    free_mask = board.free_mask
    checkpoints = board.checkpoints

    moves: list[int] = []
    for nxt in board.adj[pos]:
        bit = 1 << nxt
        if mask & bit:
            continue
        cp = checkpoints.get(nxt)
        if cp is not None:
            if cp != next_cp:
                continue
            if nxt == goal and (mask | bit) != free_mask:
                continue
        moves.append(nxt)
    return moves


def count_ordered_checkpoints(board: Board, path: Sequence[int]) -> int:
    """Count how many checkpoints 1..m have been visited in valid ascending prefix order."""
    expected = 1
    k_total = board.num_checkpoints
    checkpoints = board.checkpoints
    for cell in path:
        cp = checkpoints.get(cell)
        if cp is not None:
            if cp == expected:
                expected += 1
                if expected > k_total:
                    break
            else:
                break
    return expected - 1


def assert_prefix_legal(board: Board, path: Sequence[int]) -> None:
    """Assert that `path` is a legal prefix of a solution.

    Raises ValueError if any hard constraint is violated.
    """
    if not path:
        return

    total = board.total_cells
    if path[0] != board.start:
        raise ValueError(f"Path must start at cell {board.start} (checkpoint 1), got {path[0]}")

    seen: set[int] = set()
    expected_cp = 1

    for idx, cell in enumerate(path):
        if not (0 <= cell < total):
            raise ValueError(f"Cell {cell} at step {idx} is out of bounds")
        if cell in board.blocked:
            raise ValueError(f"Cell {cell} at step {idx} is blocked")
        if cell in seen:
            raise ValueError(f"Cell {cell} revisited at step {idx}")
        seen.add(cell)

        if idx > 0:
            prev = path[idx - 1]
            rp, cp_col = divmod(prev, board.w)
            rc, cc_col = divmod(cell, board.w)
            if abs(rp - rc) + abs(cp_col - cc_col) != 1:
                raise ValueError(f"Non-adjacent move from {prev} to {cell} at step {idx}")
            if frozenset((prev, cell)) in board.walls:
                raise ValueError(f"Move from {prev} to {cell} crosses a wall at step {idx}")

        cp_num = board.checkpoints.get(cell)
        if cp_num is not None:
            if cp_num != expected_cp:
                raise ValueError(
                    f"Checkpoint out of order at step {idx}: got {cp_num}, expected {expected_cp}"
                )
            if cell == board.goal and len(path) != board.free_cells:
                raise ValueError(
                    f"Entered goal {board.goal} early at step {idx} ({len(path)}/{board.free_cells})"
                )
            expected_cp += 1


def assert_hamilton_path_legal(board: Board, path: Sequence[int]) -> None:
    """Assert that `path` is a valid Hamiltonian path on the free-cell graph.

    Used by metaheuristics (SA/GA) that always maintain a valid Hamiltonian path
    over free cells while optimizing checkpoint order as soft energy.
    Raises ValueError if any structural hard constraint is violated.
    """
    if len(path) != board.free_cells:
        raise ValueError(
            f"Hamiltonian path length must be {board.free_cells}, got {len(path)}"
        )

    total = board.total_cells
    seen: set[int] = set()
    for idx, cell in enumerate(path):
        if not (0 <= cell < total):
            raise ValueError(f"Cell {cell} at step {idx} is out of bounds")
        if cell in board.blocked:
            raise ValueError(f"Cell {cell} at step {idx} is blocked")
        if cell in seen:
            raise ValueError(f"Cell {cell} revisited at step {idx}")
        seen.add(cell)

        if idx > 0:
            prev = path[idx - 1]
            rp, cp_col = divmod(prev, board.w)
            rc, cc_col = divmod(cell, board.w)
            if abs(rp - rc) + abs(cp_col - cc_col) != 1:
                raise ValueError(f"Non-adjacent move from {prev} to {cell} at step {idx}")
            if frozenset((prev, cell)) in board.walls:
                raise ValueError(f"Move from {prev} to {cell} crosses a wall at step {idx}")


def validate_path(board: Board, path: Sequence[int]) -> tuple[bool, str]:
    """Independent validator checking all 6 hard rules of PathFill.

    Intentionally does NOT use `legal_moves` or `board.adj` so bugs in solver
    move generation cannot mask validation errors.
    """
    if not path:
        return False, "Path is empty"

    total = board.h * board.w
    expected_len = total - len(board.blocked)
    if len(path) != expected_len:
        return False, f"Path covers {len(path)} cells, expected {expected_len}"

    # Rule 5: start at 1, end at K
    if path[0] != board.start:
        return False, f"Path starts at {path[0]}, expected start cell {board.start}"
    if path[-1] != board.goal:
        return False, f"Path ends at {path[-1]}, expected goal cell {board.goal}"

    seen: set[int] = set()
    cp_positions: dict[int, int] = {}

    for idx, cell in enumerate(path):
        if not (0 <= cell < total):
            return False, f"Cell {cell} at step {idx} out of bounds"
        # Rule 2: no blocked cells
        if cell in board.blocked:
            return False, f"Cell {cell} at step {idx} is an obstacle"
        # Rule 4: each free cell visited exactly once
        if cell in seen:
            return False, f"Cell {cell} visited more than once (step {idx})"
        seen.add(cell)

        if idx > 0:
            prev = path[idx - 1]
            r1, c1 = divmod(prev, board.w)
            r2, c2 = divmod(cell, board.w)
            # Rule 1: orthogonal adjacency
            if abs(r1 - r2) + abs(c1 - c2) != 1:
                return False, f"Step {idx}: cells {prev} and {cell} are not adjacent"
            # Rule 3: no wall crossing
            if frozenset((prev, cell)) in board.walls:
                return False, f"Step {idx}: move {prev}->{cell} crosses a wall"

        if cell in board.checkpoints:
            cp_positions[board.checkpoints[cell]] = idx

    # Rule 6: all checkpoints 1..K visited in strictly ascending order
    k_total = len(board.checkpoints)
    if len(cp_positions) != k_total:
        return False, f"Visited {len(cp_positions)}/{k_total} checkpoints"

    for k in range(1, k_total):
        if cp_positions[k] >= cp_positions[k + 1]:
            return (
                False,
                f"Checkpoint {k} (step {cp_positions[k]}) appears after checkpoint {k + 1} (step {cp_positions[k + 1]})",
            )

    return True, "OK"
