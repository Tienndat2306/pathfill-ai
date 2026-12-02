"""Shared Pygame UI theme, Button widget, and Board renderer."""

from __future__ import annotations

from dataclasses import dataclass

import pygame

from pathfill.core.board import Board

# Dark slate theme palette
BG_COLOR = (15, 23, 42)          # #0f172a
PANEL_BG = (30, 41, 59)          # #1e293b
PANEL_BORDER = (51, 65, 85)      # #334155
CELL_BG = (24, 34, 52)
CELL_GRID = (51, 65, 85)
BLOCKED_BG = (9, 13, 24)
BLOCKED_HATCH = (38, 49, 68)
WALL_COLOR = (249, 115, 22)      # #f97316
TEXT_PRIMARY = (248, 250, 252)   # #f8fafc
TEXT_MUTED = (148, 163, 184)     # #94a3b8
ACCENT_BLUE = (56, 189, 248)     # #38bdf8
ACCENT_GREEN = (52, 211, 153)    # #34d399
ACCENT_AMBER = (251, 191, 36)    # #fbbf24
ACCENT_RED = (251, 113, 133)     # #fb7185
ACCENT_VIOLET = (167, 139, 250)  # #a78bfa

ALGO_COLORS: dict[str, tuple[int, int, int]] = {
    "DFS": ACCENT_BLUE,
    "BFS": ACCENT_RED,
    "A*": ACCENT_GREEN,
    "IDA*": (6, 182, 212),      # cyan
    "Beam": (20, 184, 166),     # teal
    "SA": ACCENT_AMBER,
    "Tabu": (249, 115, 22),     # orange
    "ACO": ACCENT_VIOLET,
    "GA": (132, 204, 22),       # lime
    "CP-SAT": (99, 102, 241),   # indigo
}


@dataclass
class BoardGeometry:
    """Pixel geometry for mapping between board cells and screen coordinates."""

    origin_x: int
    origin_y: int
    cell_size: int
    h: int
    w: int

    def cell_rect(self, cell: int) -> pygame.Rect:
        r, c = divmod(cell, self.w)
        return pygame.Rect(
            self.origin_x + c * self.cell_size,
            self.origin_y + r * self.cell_size,
            self.cell_size,
            self.cell_size,
        )

    def cell_center(self, cell: int) -> tuple[int, int]:
        rect = self.cell_rect(cell)
        return rect.centerx, rect.centery

    def cell_at_pos(self, x: int, y: int) -> int | None:
        if x < self.origin_x or y < self.origin_y:
            return None
        c = (x - self.origin_x) // self.cell_size
        r = (y - self.origin_y) // self.cell_size
        if 0 <= r < self.h and 0 <= c < self.w:
            return r * self.w + c
        return None


class Button:
    """Clickable rectangular button widget."""

    def __init__(
        self,
        rect: pygame.Rect,
        label: str,
        active: bool = False,
        accent: tuple[int, int, int] = ACCENT_BLUE,
    ) -> None:
        self.rect = rect
        self.label = label
        self.active = active
        self.accent = accent

    def draw(self, surface: pygame.Surface, font: pygame.font.Font, mouse_pos: tuple[int, int]) -> None:
        hovered = self.rect.collidepoint(mouse_pos)
        if self.active:
            bg = self.accent
            fg = (15, 23, 42)
            border = self.accent
        elif hovered:
            bg = (51, 65, 85)
            fg = TEXT_PRIMARY
            border = self.accent
        else:
            bg = PANEL_BG
            fg = TEXT_PRIMARY
            border = PANEL_BORDER

        pygame.draw.rect(surface, bg, self.rect, border_radius=8)
        pygame.draw.rect(surface, border, self.rect, width=1, border_radius=8)
        text_surf = font.render(self.label, True, fg)
        text_rect = text_surf.get_rect(center=self.rect.center)
        surface.blit(text_surf, text_rect)

    def clicked(self, pos: tuple[int, int]) -> bool:
        return self.rect.collidepoint(pos)


def compute_board_geometry(board: Board, area: pygame.Rect, padding: int = 8) -> BoardGeometry:
    avail_w = max(20, area.width - 2 * padding)
    avail_h = max(20, area.height - 2 * padding)
    cell_size = max(12, min(avail_w // board.w, avail_h // board.h))
    grid_w = cell_size * board.w
    grid_h = cell_size * board.h
    origin_x = area.left + (area.width - grid_w) // 2
    origin_y = area.top + (area.height - grid_h) // 2
    return BoardGeometry(origin_x=origin_x, origin_y=origin_y, cell_size=cell_size, h=board.h, w=board.w)


def draw_board(
    surface: pygame.Surface,
    board: Board,
    path: list[int],
    area: pygame.Rect,
    path_color: tuple[int, int, int] = ACCENT_BLUE,
    hint_cell: int | None = None,
    show_head: bool = True,
) -> BoardGeometry:
    """Render a PathFill board, obstacles, walls, path ribbon, and numbered checkpoints."""
    geom = compute_board_geometry(board, area)
    cs = geom.cell_size
    visited_set = set(path)

    # Subtle tinted fill for visited cells
    tint = (
        min(255, CELL_BG[0] + path_color[0] // 5),
        min(255, CELL_BG[1] + path_color[1] // 5),
        min(255, CELL_BG[2] + path_color[2] // 5),
    )

    # 1. Draw cells
    for cell in range(board.total_cells):
        rect = geom.cell_rect(cell)
        if cell in board.blocked:
            pygame.draw.rect(surface, BLOCKED_BG, rect)
            pygame.draw.line(surface, BLOCKED_HATCH, rect.topleft, rect.bottomright, 1)
            pygame.draw.line(surface, BLOCKED_HATCH, rect.topright, rect.bottomleft, 1)
        else:
            bg = tint if cell in visited_set else CELL_BG
            pygame.draw.rect(surface, bg, rect)
            if hint_cell is not None and cell == hint_cell:
                pygame.draw.rect(surface, ACCENT_AMBER, rect.inflate(-4, -4), width=3, border_radius=4)
        pygame.draw.rect(surface, CELL_GRID, rect, width=1)

    # 2. Draw path ribbon
    if len(path) >= 2:
        pts = [geom.cell_center(c) for c in path]
        line_w = max(3, cs // 3)
        pygame.draw.lines(surface, path_color, False, pts, width=line_w)
        for pt in pts:
            pygame.draw.circle(surface, path_color, pt, line_w // 2)
    elif len(path) == 1:
        pygame.draw.circle(surface, path_color, geom.cell_center(path[0]), max(4, cs // 4))

    # Highlight current path head
    if show_head and path:
        head_pt = geom.cell_center(path[-1])
        pygame.draw.circle(surface, TEXT_PRIMARY, head_pt, max(4, cs // 5))

    # 3. Draw walls between adjacent cells
    wall_w = max(3, cs // 8)
    for wall in board.walls:
        a, b = tuple(wall)
        ra, ca = divmod(a, board.w)
        rb, cb = divmod(b, board.w)
        if ra == rb:
            # Vertical wall between (ra, min_c) and (ra, max_c)
            c_line = max(ca, cb)
            x = geom.origin_x + c_line * cs
            y1 = geom.origin_y + ra * cs
            y2 = y1 + cs
            pygame.draw.line(surface, WALL_COLOR, (x, y1), (x, y2), width=wall_w)
        else:
            # Horizontal wall between (min_r, ca) and (max_r, ca)
            r_line = max(ra, rb)
            y = geom.origin_y + r_line * cs
            x1 = geom.origin_x + ca * cs
            x2 = x1 + cs
            pygame.draw.line(surface, WALL_COLOR, (x1, y), (x2, y), width=wall_w)

    # 4. Draw outer border
    outer = pygame.Rect(geom.origin_x, geom.origin_y, board.w * cs, board.h * cs)
    pygame.draw.rect(surface, PANEL_BORDER, outer, width=2)

    # 5. Draw numbered checkpoints on top
    font_size = max(10, int(cs * 0.44))
    cp_font = pygame.font.SysFont("segoeui", font_size, bold=True)
    radius = max(7, int(cs * 0.32))
    for cell, num in board.checkpoints.items():
        cx, cy = geom.cell_center(cell)
        is_visited = cell in visited_set
        if num == 1:
            badge_bg = ACCENT_GREEN if is_visited else (22, 163, 74)
        elif num == board.num_checkpoints:
            badge_bg = ACCENT_AMBER if is_visited else (217, 119, 6)
        else:
            badge_bg = (15, 23, 42) if not is_visited else (30, 64, 175)
        pygame.draw.circle(surface, badge_bg, (cx, cy), radius)
        pygame.draw.circle(surface, TEXT_PRIMARY, (cx, cy), radius, width=2)
        lbl = cp_font.render(str(num), True, TEXT_PRIMARY)
        surface.blit(lbl, lbl.get_rect(center=(cx, cy)))

    return geom
