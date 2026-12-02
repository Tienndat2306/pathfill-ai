"""Interactive Human Play Mode screen (mouse drag, keyboard, Undo, Clear, Hint, AI Solve)."""

from __future__ import annotations

import random
import time
from collections.abc import Iterator

import pygame

from pathfill.analysis.difficulty import DifficultyMetrics, analyze_difficulty
from pathfill.core.board import Board
from pathfill.core.guard import guarded
from pathfill.core.rules import count_ordered_checkpoints, legal_moves, validate_path
from pathfill.generator.level_gen import generate_level
from pathfill.generator.presets import PRESETS
from pathfill.solvers import Budget, DFSSolver, StepEvent
from pathfill.solvers.pruning import feasible, ordered_moves
from pathfill.ui.widgets import (
    ACCENT_AMBER,
    ACCENT_BLUE,
    ACCENT_GREEN,
    ACCENT_RED,
    BG_COLOR,
    PANEL_BG,
    PANEL_BORDER,
    TEXT_MUTED,
    TEXT_PRIMARY,
    BoardGeometry,
    Button,
    draw_board,
)


def _find_hint(board: Board, path: list[int]) -> tuple[int | None, str]:
    """Compute next legal move via DFS from current prefix and return a teaching tip."""
    if not path:
        return board.start, "Start at checkpoint 1."

    mask = 0
    for c in path:
        mask |= 1 << c
    pos = path[-1]

    if mask == board.free_mask:
        ok, _ = validate_path(board, path)
        return (None, "Puzzle already solved!") if ok else (None, "Path is invalid; try Undo.")

    # Check if there's an immediate forced move
    ord_moves = ordered_moves(board, pos, mask)
    if not ord_moves:
        return None, "Dead end reached! Undo a few steps to backtrack."

    # Run short DFS from current state to find a guaranteed-solvable next move
    stack: list[tuple[int, int, int, list[int]]] = [(pos, mask, 0, ord_moves)]
    first_choice: int | None = None
    nodes = 0
    free_mask = board.free_mask

    while stack and nodes < 20_000:
        cur, cur_mask, idx, moves = stack[-1]
        if idx >= len(moves):
            stack.pop()
            continue
        nxt = moves[idx]
        stack[-1] = (cur, cur_mask, idx + 1, moves)
        if len(stack) == 1:
            first_choice = nxt
        new_mask = cur_mask | (1 << nxt)
        nodes += 1
        if new_mask == free_mask:
            r, c = board.coords(first_choice if first_choice is not None else nxt)
            if len(ord_moves) == 1:
                return first_choice, f"Hint ({r+1},{c+1}): Forced move — only valid exit without creating a dead end."
            return first_choice, f"Hint ({r+1},{c+1}): Keeps the remaining grid connected and on track."
        if not feasible(board, nxt, new_mask):
            continue
        nxt_moves = ordered_moves(board, nxt, new_mask)
        if nxt_moves:
            stack.append((nxt, new_mask, 0, nxt_moves))

    return None, "Current branch has no valid completion — press Undo (Z) to backtrack."


class PlayScreen:
    """Interactive puzzle screen for human play with hints and AI auto-solve."""

    def __init__(self, level: str = "easy", seed: int | None = None) -> None:
        self.level = level if level in PRESETS else "easy"
        self.board: Board
        self.metrics: DifficultyMetrics | None = None
        self.path: list[int] = []
        self.solved: bool = False
        self.dragging: bool = False
        self.start_time: float = time.perf_counter()
        self.elapsed: float = 0.0
        self.hint_cell: int | None = None
        self.status_msg: str = "Drag from cell 1 or use Arrow keys / WASD."
        self.ai_gen: Iterator[StepEvent] | None = None
        self.geom: BoardGeometry | None = None

        self.level_buttons: list[tuple[str, Button]] = []
        self.action_buttons: dict[str, Button] = {}
        self._load_board(self.level, seed)

    def _load_board(self, level: str, seed: int | None = None) -> None:
        self.level = level
        if seed is None:
            seed = random.SystemRandom().randint(1, 999_999)
        self.board, _ = generate_level(level, seed=seed)
        self.metrics = analyze_difficulty(self.board, max_nodes=15_000, max_seconds=0.5)
        self.path = [self.board.start]
        self.solved = False
        self.dragging = False
        self.start_time = time.perf_counter()
        self.elapsed = 0.0
        self.hint_cell = None
        self.ai_gen = None
        self.status_msg = f"Level {level.title()} (seed {self.board.seed}). Drag from 1 or use Arrow keys."

    def _current_mask(self) -> int:
        m = 0
        for c in self.path:
            m |= 1 << c
        return m

    def _try_step(self, target: int) -> None:
        if self.solved or self.ai_gen is not None:
            return
        if not self.path:
            if target == self.board.start:
                self.path = [target]
            return

        if target == self.path[-1]:
            return

        # Stepping back onto previous cell acts as Undo
        if len(self.path) >= 2 and target == self.path[-2]:
            self.path.pop()
            self.hint_cell = None
            return

        # Clicking an earlier cell in the path trims back to it
        if target in self.path:
            idx = self.path.index(target)
            self.path = self.path[: idx + 1]
            self.hint_cell = None
            return

        moves = legal_moves(self.board, self.path[-1], self._current_mask())
        if target in moves:
            self.path.append(target)
            self.hint_cell = None
            if len(self.path) == self.board.free_cells:
                ok, reason = validate_path(self.board, self.path)
                if ok:
                    self.solved = True
                    self.elapsed = time.perf_counter() - self.start_time
                    self.status_msg = f"Solved in {self.elapsed:.1f}s! Press New Board for another."
                else:
                    self.status_msg = f"Not quite: {reason}"

    def _layout(self, width: int, height: int) -> tuple[pygame.Rect, pygame.Rect]:
        top_y = 14
        x = 18
        self.level_buttons = []
        for name in PRESETS:
            btn = Button(pygame.Rect(x, top_y, 82, 34), name.title(), active=(name == self.level))
            self.level_buttons.append((name, btn))
            x += 90

        back_btn = Button(pygame.Rect(width - 130, top_y, 112, 34), "Main Menu", accent=ACCENT_AMBER)
        self.action_buttons = {
            "menu": back_btn,
        }

        side_w = 300
        board_area = pygame.Rect(20, 68, max(260, width - side_w - 50), max(260, height - 110))
        side_rect = pygame.Rect(board_area.right + 18, 68, side_w, board_area.height)

        bx = side_rect.left + 16
        bw = side_rect.width - 32
        by = side_rect.top + 210
        specs = [
            ("new", "New Board (N)", ACCENT_BLUE),
            ("undo", "Undo (Z)", ACCENT_BLUE),
            ("clear", "Clear (C)", ACCENT_BLUE),
            ("hint", "Hint (H)", ACCENT_AMBER),
            ("ai_solve", "AI Solve (S)", ACCENT_GREEN),
        ]
        for key, label, color in specs:
            self.action_buttons[key] = Button(pygame.Rect(bx, by, bw, 38), label, accent=color)
            by += 48

        return board_area, side_rect

    def handle_event(self, event: pygame.event.Event) -> str | None:
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                return "menu"
            if event.key == pygame.K_n:
                self._load_board(self.level)
            elif event.key in (pygame.K_z, pygame.K_BACKSPACE):
                self._undo()
            elif event.key == pygame.K_c:
                self._clear()
            elif event.key == pygame.K_h:
                self._request_hint()
            elif event.key == pygame.K_s:
                self._start_ai_solve()
            elif event.key in (pygame.K_UP, pygame.K_w):
                self._move_dir(-1, 0)
            elif event.key in (pygame.K_DOWN, pygame.K_s):
                self._move_dir(1, 0)
            elif event.key in (pygame.K_LEFT, pygame.K_a):
                self._move_dir(0, -1)
            elif event.key in (pygame.K_RIGHT, pygame.K_d):
                self._move_dir(0, 1)

        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            for name, btn in self.level_buttons:
                if btn.clicked(pos):
                    self._load_board(name)
                    return None
            if self.action_buttons.get("menu") and self.action_buttons["menu"].clicked(pos):
                return "menu"
            if self.action_buttons.get("new") and self.action_buttons["new"].clicked(pos):
                self._load_board(self.level)
                return None
            if self.action_buttons.get("undo") and self.action_buttons["undo"].clicked(pos):
                self._undo()
                return None
            if self.action_buttons.get("clear") and self.action_buttons["clear"].clicked(pos):
                self._clear()
                return None
            if self.action_buttons.get("hint") and self.action_buttons["hint"].clicked(pos):
                self._request_hint()
                return None
            if self.action_buttons.get("ai_solve") and self.action_buttons["ai_solve"].clicked(pos):
                self._start_ai_solve()
                return None

            if self.geom is not None:
                cell = self.geom.cell_at_pos(*pos)
                if cell is not None:
                    self.dragging = True
                    self._try_step(cell)

        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self.dragging = False

        elif event.type == pygame.MOUSEMOTION and self.dragging and self.geom is not None:
            cell = self.geom.cell_at_pos(*event.pos)
            if cell is not None:
                self._try_step(cell)

        return None

    def _undo(self) -> None:
        self.ai_gen = None
        if len(self.path) > 1:
            self.path.pop()
            self.solved = False
            self.hint_cell = None

    def _clear(self) -> None:
        self.ai_gen = None
        self.path = [self.board.start]
        self.solved = False
        self.hint_cell = None
        self.status_msg = "Path cleared."

    def _request_hint(self) -> None:
        self.ai_gen = None
        cell, msg = _find_hint(self.board, self.path)
        self.hint_cell = cell
        self.status_msg = msg

    def _start_ai_solve(self) -> None:
        self.solved = False
        self.hint_cell = None
        solver = DFSSolver(use_pruning=True)
        self.ai_gen, _ = guarded(solver, self.board, Budget(max_seconds=10.0))
        self.status_msg = "AI (DFS) is solving..."

    def _move_dir(self, dr: int, dc: int) -> None:
        if not self.path:
            return
        r, c = self.board.coords(self.path[-1])
        nr, nc = r + dr, c + dc
        if 0 <= nr < self.board.h and 0 <= nc < self.board.w:
            self._try_step(nr * self.board.w + nc)

    def update(self) -> None:
        if not self.solved:
            self.elapsed = time.perf_counter() - self.start_time

        if self.ai_gen is not None:
            for _ in range(3):
                try:
                    ev = next(self.ai_gen)
                except StopIteration:
                    self.ai_gen = None
                    break
                if ev.path:
                    self.path = list(ev.path)
                if ev.kind == "solved":
                    self.solved = True
                    self.ai_gen = None
                    self.status_msg = f"AI solved in {ev.nodes} nodes!"
                    break
                if ev.kind == "failed":
                    self.ai_gen = None
                    self.status_msg = f"AI failed: {ev.info.get('reason', 'unknown')}"
                    break

    def draw(self, surface: pygame.Surface) -> None:
        width, height = surface.get_size()
        surface.fill(BG_COLOR)
        board_area, side_rect = self._layout(width, height)

        font_btn = pygame.font.SysFont("segoeui", 15, bold=True)
        font_title = pygame.font.SysFont("segoeui", 20, bold=True)
        font_body = pygame.font.SysFont("segoeui", 15)
        mouse_pos = pygame.mouse.get_pos()

        for _, btn in self.level_buttons:
            btn.draw(surface, font_btn, mouse_pos)
        for btn in self.action_buttons.values():
            btn.draw(surface, font_btn, mouse_pos)

        # Board panel
        pygame.draw.rect(surface, PANEL_BG, board_area, border_radius=12)
        pygame.draw.rect(surface, PANEL_BORDER, board_area, width=1, border_radius=12)
        path_color = ACCENT_GREEN if self.solved else ACCENT_BLUE
        self.geom = draw_board(
            surface,
            self.board,
            self.path,
            board_area.inflate(-16, -16),
            path_color=path_color,
            hint_cell=self.hint_cell,
        )

        # Side panel
        pygame.draw.rect(surface, PANEL_BG, side_rect, border_radius=12)
        pygame.draw.rect(surface, PANEL_BORDER, side_rect, width=1, border_radius=12)

        tx = side_rect.left + 16
        ty = side_rect.top + 16
        surface.blit(font_title.render("Play Mode", True, TEXT_PRIMARY), (tx, ty))
        ty += 32

        cps = count_ordered_checkpoints(self.board, self.path)
        info_lines = [
            f"Grid: {self.board.h}x{self.board.w}  |  Seed: {self.board.seed}",
            f"Unique Solution: {self.board.unique_solution}",
            f"Time: {self.elapsed:.1f}s",
            f"Coverage: {len(self.path)} / {self.board.free_cells}",
            f"Checkpoints: {cps} / {self.board.num_checkpoints}",
        ]
        if self.metrics is not None:
            info_lines.append(f"Difficulty: {self.metrics.score:.1f} ({self.metrics.estimated_label})")

        for line in info_lines:
            surface.blit(font_body.render(line, True, TEXT_MUTED), (tx, ty))
            ty += 24

        # Status bar at bottom
        status_color = ACCENT_GREEN if self.solved else (ACCENT_RED if "Dead end" in self.status_msg else TEXT_PRIMARY)
        surface.blit(font_body.render(self.status_msg, True, status_color), (24, height - 30))
