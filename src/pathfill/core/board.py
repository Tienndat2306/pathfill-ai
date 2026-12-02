"""Board data model for PathFill AI."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Board:
    """Immutable puzzle board definition.

    Cells are indexed in row-major order: cell = r * w + c.
    """

    h: int
    w: int
    blocked: frozenset[int] = field(default_factory=frozenset)
    walls: frozenset[frozenset[int]] = field(default_factory=frozenset)
    checkpoints: dict[int, int] = field(default_factory=dict)
    seed: int | None = None
    unique_solution: bool | None = None
    difficulty_label: str | None = None

    # Precomputed internal caches (excluded from init/repr/compare)
    _adj: tuple[tuple[int, ...], ...] = field(init=False, repr=False, compare=False)
    _free_mask: int = field(init=False, repr=False, compare=False)
    _checkpoint_cells: tuple[int, ...] = field(init=False, repr=False, compare=False)
    _start: int = field(init=False, repr=False, compare=False)
    _goal: int = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self.h <= 0 or self.w <= 0:
            raise ValueError(f"Board dimensions must be positive, got {self.h}x{self.w}")

        total = self.h * self.w
        for cell in self.blocked:
            if not (0 <= cell < total):
                raise ValueError(f"Blocked cell {cell} out of range [0, {total})")

        for wall in self.walls:
            if len(wall) != 2:
                raise ValueError(f"Each wall must separate exactly 2 cells, got {wall}")
            a, b = tuple(wall)
            if not (0 <= a < total and 0 <= b < total):
                raise ValueError(f"Wall cells ({a}, {b}) out of range")
            ra, ca = divmod(a, self.w)
            rb, cb = divmod(b, self.w)
            if abs(ra - rb) + abs(ca - cb) != 1:
                raise ValueError(f"Wall cells ({a}, {b}) are not orthogonally adjacent")

        if len(self.checkpoints) < 2:
            raise ValueError("Board must have at least 2 checkpoints (start=1 and goal=K)")

        k_count = len(self.checkpoints)
        cp_by_num: dict[int, int] = {}
        for cell, num in self.checkpoints.items():
            if not (0 <= cell < total):
                raise ValueError(f"Checkpoint cell {cell} out of range")
            if cell in self.blocked:
                raise ValueError(f"Checkpoint cell {cell} cannot be blocked")
            if not (1 <= num <= k_count):
                raise ValueError(f"Checkpoint numbers must be 1..{k_count}, got {num}")
            if num in cp_by_num:
                raise ValueError(f"Duplicate checkpoint number {num}")
            cp_by_num[num] = cell

        cp_cells = tuple(cp_by_num[i] for i in range(1, k_count + 1))

        # Precompute free bitmask
        free_mask = 0
        for c in range(total):
            if c not in self.blocked:
                free_mask |= 1 << c

        # Precompute adjacency list excluding blocked cells and walls
        adj_list: list[tuple[int, ...]] = []
        for c in range(total):
            if c in self.blocked:
                adj_list.append(())
                continue
            r, col = divmod(c, self.w)
            nbrs: list[int] = []
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nr, nc = r + dr, col + dc
                if 0 <= nr < self.h and 0 <= nc < self.w:
                    nb = nr * self.w + nc
                    if nb not in self.blocked and frozenset((c, nb)) not in self.walls:
                        nbrs.append(nb)
            adj_list.append(tuple(nbrs))

        object.__setattr__(self, "_adj", tuple(adj_list))
        object.__setattr__(self, "_free_mask", free_mask)
        object.__setattr__(self, "_checkpoint_cells", cp_cells)
        object.__setattr__(self, "_start", cp_cells[0])
        object.__setattr__(self, "_goal", cp_cells[-1])

    @property
    def total_cells(self) -> int:
        return self.h * self.w

    @property
    def free_cells(self) -> int:
        return self.h * self.w - len(self.blocked)

    @property
    def free_mask(self) -> int:
        return self._free_mask

    @property
    def num_checkpoints(self) -> int:
        return len(self._checkpoint_cells)

    @property
    def checkpoint_cells(self) -> tuple[int, ...]:
        """Tuple where index (k - 1) is the cell id of checkpoint k."""
        return self._checkpoint_cells

    @property
    def start(self) -> int:
        """Cell id of checkpoint 1."""
        return self._start

    @property
    def goal(self) -> int:
        """Cell id of checkpoint K."""
        return self._goal

    @property
    def adj(self) -> tuple[tuple[int, ...], ...]:
        """Precomputed valid neighbors per cell (excluding obstacles and walls)."""
        return self._adj

    def cell_id(self, r: int, c: int) -> int:
        return r * self.w + c

    def coords(self, cell: int) -> tuple[int, int]:
        return divmod(cell, self.w)

    def manhattan(self, a: int, b: int) -> int:
        ra, ca = divmod(a, self.w)
        rb, cb = divmod(b, self.w)
        return abs(ra - rb) + abs(ca - cb)
