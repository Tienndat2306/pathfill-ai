"""5-Panel Parallel AI Race Screen with real-time metrics, speed control, and leaderboard."""

from __future__ import annotations

import random
import time
from collections.abc import Iterator
from dataclasses import dataclass, field

import pygame

from pathfill.analysis.scoring import ScoreBreakdown, aggregate_scores, score_race
from pathfill.core.board import Board
from pathfill.core.guard import GuardReport, guarded
from pathfill.core.rules import count_ordered_checkpoints
from pathfill.generator.level_gen import generate_level
from pathfill.generator.presets import PRESETS
from pathfill.solvers import Budget, SolverResult, StepEvent, create_all_solvers
from pathfill.ui.widgets import (
    ACCENT_AMBER,
    ACCENT_BLUE,
    ACCENT_GREEN,
    ACCENT_RED,
    ALGO_COLORS,
    BG_COLOR,
    PANEL_BG,
    PANEL_BORDER,
    TEXT_MUTED,
    TEXT_PRIMARY,
    Button,
    draw_board,
)


@dataclass
class _RacerState:
    algo: str
    gen: Iterator[StepEvent]
    report: GuardReport
    status: str = "IDLE"
    path: list[int] = field(default_factory=list)
    cpu_seconds: float = 0.0
    nodes: int = 0
    backtracks: int = 0
    memory_states: int = 1
    best_coverage: int = 0
    best_checkpoints: int = 0
    reason: str = ""
    extra: dict = field(default_factory=dict)

    def to_result(self, board: Board) -> SolverResult:
        solved = self.status == "SOLVED" and not self.report.disqualified
        return SolverResult(
            algo=self.algo,
            solved=solved,
            path=list(self.path),
            cpu_seconds=self.cpu_seconds,
            nodes=self.nodes,
            backtracks=self.backtracks,
            memory_states=max(1, self.memory_states),
            best_coverage=board.free_cells if solved else self.best_coverage,
            best_checkpoints=board.num_checkpoints if solved else self.best_checkpoints,
            violations=self.report.violations,
            reason=self.reason or self.status.lower(),
            extra=dict(self.extra),
        )


SPEED_OPTIONS = [1, 5, 25, 100]
ROUND_OPTIONS = [1, 3, 5]


class RaceScreen:
    """5-panel AI Race screen running DFS, BFS, A*, SA, ACO in lockstep."""

    def __init__(
        self,
        level: str = "medium",
        seed: int | None = None,
        rounds: int = 1,
        timeout: float = 10.0,
    ) -> None:
        self.level = level if level in PRESETS else "medium"
        self.base_seed = seed if seed is not None else random.SystemRandom().randint(1, 999_999)
        self.total_rounds = rounds if rounds in ROUND_OPTIONS else 1
        self.current_round = 1
        self.timeout = timeout
        self.speed_idx = 1  # 5 events/frame default

        self.running = False
        self.round_finished = False
        self.board: Board
        self.racers: list[_RacerState] = []
        self.round_rankings: list[ScoreBreakdown] = []
        self.all_rounds_history: list[list[ScoreBreakdown]] = []

        self.level_buttons: list[tuple[str, Button]] = []
        self.ctrl_buttons: dict[str, Button] = {}

        self._setup_round(self.base_seed, reset_history=True)

    def _setup_round(self, seed: int, reset_history: bool = False) -> None:
        if reset_history:
            self.all_rounds_history = []
            self.current_round = 1
            self.base_seed = seed

        self.board, _ = generate_level(self.level, seed=seed)
        # Enforce timeout by accumulated solver CPU time in `update()`, not wall-clock animation/pause time.
        budget = Budget(max_seconds=float("inf"), max_nodes=300_000, max_memory_states=120_000)
        self.racers = []
        for solver in create_all_solvers(seed=seed):
            gen, report = guarded(solver, self.board, budget, strict=False)
            self.racers.append(_RacerState(algo=solver.name, gen=gen, report=report))

        self.running = False
        self.round_finished = False
        self.round_rankings = []

    def _layout(self, width: int, height: int) -> list[pygame.Rect]:
        y = 12
        x = 16
        self.level_buttons = []
        for name in PRESETS:
            btn = Button(pygame.Rect(x, y, 74, 32), name.title(), active=(name == self.level))
            self.level_buttons.append((name, btn))
            x += 80

        x += 10
        start_label = "Pause" if self.running else ("Next Round" if (self.round_finished and self.current_round < self.total_rounds) else "Start Race")
        self.ctrl_buttons = {
            "start": Button(pygame.Rect(x, y, 108, 32), start_label, active=self.running, accent=ACCENT_GREEN),
            "gen": Button(pygame.Rect(x + 116, y, 92, 32), "Generate", accent=ACCENT_BLUE),
            "reset": Button(pygame.Rect(x + 216, y, 72, 32), "Reset", accent=ACCENT_BLUE),
            "speed": Button(pygame.Rect(x + 296, y, 92, 32), f"Speed {SPEED_OPTIONS[self.speed_idx]}x", accent=ACCENT_AMBER),
            "rounds": Button(pygame.Rect(x + 396, y, 96, 32), f"Best of {self.total_rounds}", accent=ACCENT_AMBER),
            "menu": Button(pygame.Rect(width - 116, y, 100, 32), "Menu", accent=ACCENT_RED),
        }

        # Dynamic grid of panels (N solvers + 1 leaderboard panel)
        margin = 14
        top = 56
        grid_w = width - 2 * margin
        grid_h = height - top - margin
        total_panels = len(self.racers) + 1
        cols = 3 if total_panels <= 6 else 4
        rows = (total_panels + cols - 1) // cols
        gap = 10
        pw = (grid_w - (cols - 1) * gap) // cols
        ph = (grid_h - (rows - 1) * gap) // rows

        rects: list[pygame.Rect] = []
        for r in range(rows):
            for c in range(cols):
                rects.append(pygame.Rect(margin + c * (pw + gap), top + r * (ph + gap), pw, ph))
        return rects

    def handle_event(self, event: pygame.event.Event) -> str | None:
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                return "menu"
            if event.key == pygame.K_SPACE:
                self._toggle_start()
            elif event.key == pygame.K_g:
                self._setup_round(random.SystemRandom().randint(1, 999_999), reset_history=True)
            elif event.key == pygame.K_r:
                self._setup_round(self.board.seed or 42, reset_history=False)

        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            for name, btn in self.level_buttons:
                if btn.clicked(pos):
                    self.level = name
                    self._setup_round(random.SystemRandom().randint(1, 999_999), reset_history=True)
                    return None
            if self.ctrl_buttons["menu"].clicked(pos):
                return "menu"
            if self.ctrl_buttons["start"].clicked(pos):
                self._toggle_start()
            elif self.ctrl_buttons["gen"].clicked(pos):
                self._setup_round(random.SystemRandom().randint(1, 999_999), reset_history=True)
            elif self.ctrl_buttons["reset"].clicked(pos):
                self._setup_round(self.board.seed or 42, reset_history=False)
            elif self.ctrl_buttons["speed"].clicked(pos):
                self.speed_idx = (self.speed_idx + 1) % len(SPEED_OPTIONS)
            elif self.ctrl_buttons["rounds"].clicked(pos):
                idx = (ROUND_OPTIONS.index(self.total_rounds) + 1) % len(ROUND_OPTIONS)
                self.total_rounds = ROUND_OPTIONS[idx]
                self._setup_round(self.base_seed, reset_history=True)

        return None

    def _toggle_start(self) -> None:
        if self.round_finished:
            if self.current_round < self.total_rounds:
                self.current_round += 1
                self._setup_round(self.base_seed + self.current_round - 1, reset_history=False)
                self.running = True
                for r in self.racers:
                    r.status = "RUNNING"
            else:
                self._setup_round(self.base_seed, reset_history=True)
                self.running = True
                for r in self.racers:
                    r.status = "RUNNING"
            return

        self.running = not self.running
        if self.running:
            for r in self.racers:
                if r.status == "IDLE":
                    r.status = "RUNNING"

    def update(self) -> None:
        if not self.running or self.round_finished:
            return

        steps_per_frame = SPEED_OPTIONS[self.speed_idx]
        any_active = False

        for r in self.racers:
            if r.status not in ("IDLE", "RUNNING"):
                continue
            r.status = "RUNNING"
            any_active = True

            for _ in range(steps_per_frame):
                if r.cpu_seconds >= self.timeout:
                    r.status = "FAILED"
                    r.reason = "time limit"
                    break
                t0 = time.perf_counter()
                try:
                    ev = next(r.gen)
                except StopIteration:
                    r.cpu_seconds += time.perf_counter() - t0
                    if r.status == "RUNNING":
                        r.status = "FAILED"
                        r.reason = "exhausted"
                    break
                r.cpu_seconds += time.perf_counter() - t0

                r.nodes = ev.nodes
                if ev.path:
                    r.path = list(ev.path)
                    cov = len(ev.path)
                    cps = count_ordered_checkpoints(self.board, ev.path)
                    if cov > r.best_coverage:
                        r.best_coverage = cov
                    if cps > r.best_checkpoints:
                        r.best_checkpoints = cps
                if "backtracks" in ev.info:
                    r.backtracks = max(r.backtracks, int(ev.info["backtracks"]))
                if "restarts" in ev.info:
                    r.backtracks = max(r.backtracks, int(ev.info["restarts"]))
                if "memory" in ev.info:
                    r.memory_states = max(r.memory_states, int(ev.info["memory"]))
                r.extra = dict(ev.info)

                if ev.kind == "solved":
                    r.status = "SOLVED"
                    r.reason = "solved"
                    break
                if ev.kind == "failed":
                    r.status = "FAILED"
                    r.reason = str(ev.info.get("reason", "failed"))
                    break
                if r.cpu_seconds >= self.timeout:
                    r.status = "FAILED"
                    r.reason = "time limit"
                    break

        if not any_active or all(r.status in ("SOLVED", "FAILED") for r in self.racers):
            self.running = False
            self.round_finished = True
            results = [r.to_result(self.board) for r in self.racers]
            self.round_rankings = score_race(self.board, results)
            self.all_rounds_history.append(self.round_rankings)

    def draw(self, surface: pygame.Surface) -> None:
        width, height = surface.get_size()
        surface.fill(BG_COLOR)
        panel_rects = self._layout(width, height)

        font_btn = pygame.font.SysFont("segoeui", 13, bold=True)
        font_hdr = pygame.font.SysFont("segoeui", 16, bold=True)
        font_stat = pygame.font.SysFont("consolas", 12)
        mouse_pos = pygame.mouse.get_pos()

        for _, btn in self.level_buttons:
            btn.draw(surface, font_btn, mouse_pos)
        for btn in self.ctrl_buttons.values():
            btn.draw(surface, font_btn, mouse_pos)

        # Draw 5 solver panels
        for idx, racer in enumerate(self.racers):
            rect = panel_rects[idx]
            color = ALGO_COLORS.get(racer.algo, ACCENT_BLUE)
            pygame.draw.rect(surface, PANEL_BG, rect, border_radius=10)
            border_c = ACCENT_GREEN if racer.status == "SOLVED" else (ACCENT_RED if racer.status == "FAILED" else PANEL_BORDER)
            pygame.draw.rect(surface, border_c, rect, width=2 if racer.status in ("SOLVED", "FAILED") else 1, border_radius=10)

            # Header
            hdr_surf = font_hdr.render(racer.algo, True, color)
            surface.blit(hdr_surf, (rect.left + 10, rect.top + 6))

            st_color = ACCENT_GREEN if racer.status == "SOLVED" else (ACCENT_RED if racer.status == "FAILED" else ACCENT_AMBER if racer.status == "RUNNING" else TEXT_MUTED)
            st_surf = font_btn.render(racer.status, True, st_color)
            surface.blit(st_surf, (rect.right - st_surf.get_width() - 10, rect.top + 8))

            # Board area inside panel
            stats_h = 74
            b_area = pygame.Rect(rect.left + 8, rect.top + 30, rect.width - 16, max(40, rect.height - 34 - stats_h))
            draw_board(surface, self.board, racer.path, b_area, path_color=color, show_head=(racer.status == "RUNNING"))

            # Metrics footer
            sy = b_area.bottom + 4
            sx = rect.left + 10
            cov = self.board.free_cells if racer.status == "SOLVED" else racer.best_coverage
            cps = self.board.num_checkpoints if racer.status == "SOLVED" else racer.best_checkpoints

            extra_txt = ""
            if racer.algo == "SA" and "T" in racer.extra:
                extra_txt = f"T={racer.extra['T']:.2f} E={racer.extra.get('best_E', 0):.1f}"
            elif racer.algo == "Tabu" and "best_E" in racer.extra:
                extra_txt = f"E={racer.extra['best_E']:.1f} Tabu={racer.extra.get('tabu_size', 0)}"
            elif racer.algo in ("ACO", "GA") and "generation" in racer.extra:
                extra_txt = f"Gen={racer.extra['generation']}"
            elif racer.algo == "A*" and "open_size" in racer.extra:
                extra_txt = f"Open={racer.extra['open_size']} Cls={racer.extra.get('closed_size', 0)}"
            elif racer.algo == "IDA*" and "bound" in racer.extra:
                extra_txt = f"Bnd={racer.extra['bound']:.1f} It={racer.extra.get('iterations', 0)}"
            elif racer.algo == "Beam" and "beam_width" in racer.extra:
                extra_txt = f"W={racer.extra['beam_width']} D={racer.extra.get('depth', 0)}"
            elif racer.algo == "CP-SAT" and "status" in racer.extra:
                extra_txt = f"CP={racer.extra['status']} Br={racer.extra.get('branches', 0)}"
            elif racer.algo == "BFS" and "queue_size" in racer.extra:
                extra_txt = f"Q={racer.extra['queue_size']}"
            elif racer.reason:
                extra_txt = racer.reason[:24]

            lines = [
                f"CPU: {racer.cpu_seconds * 1000:6.1f}ms | Nodes: {racer.nodes}",
                f"Mem: {racer.memory_states:<6d} | BT/Rst: {racer.backtracks}",
                f"Cov: {cov}/{self.board.free_cells} | CP: {cps}/{self.board.num_checkpoints} | Viol: {racer.report.violations}",
                extra_txt,
            ]
            for li, line in enumerate(lines):
                c_txt = ACCENT_RED if (li == 2 and racer.report.violations > 0) else TEXT_MUTED
                surface.blit(font_stat.render(line, True, c_txt), (sx, sy + li * 16))

        # Last panel: Live Standings & Leaderboard
        lb_rect = panel_rects[len(self.racers)]
        pygame.draw.rect(surface, PANEL_BG, lb_rect, border_radius=10)
        pygame.draw.rect(surface, PANEL_BORDER, lb_rect, width=1, border_radius=10)

        lx = lb_rect.left + 12
        ly = lb_rect.top + 8
        title = f"Leaderboard  (Round {self.current_round}/{self.total_rounds})"
        surface.blit(font_hdr.render(title, True, ACCENT_AMBER), (lx, ly))
        ly += 24
        meta = f"Level: {self.level.title()} ({self.board.h}x{self.board.w}) | Seed: {self.board.seed}"
        surface.blit(font_stat.render(meta, True, TEXT_MUTED), (lx, ly))
        ly += 22

        if self.round_rankings:
            surface.blit(font_stat.render("Rk Algo  Score   CPU(ms)  Viol", True, TEXT_PRIMARY), (lx, ly))
            ly += 18
            for rank, b in enumerate(self.round_rankings, start=1):
                c = ACCENT_GREEN if rank == 1 else (ACCENT_RED if b.violations > 0 else TEXT_PRIMARY)
                row = f"#{rank} {b.algo:<5s} {b.total:6.2f}  {b.cpu_seconds*1000:7.1f}  {b.violations}"
                surface.blit(font_stat.render(row, True, c), (lx, ly))
                ly += 18

            if len(self.all_rounds_history) > 1:
                ly += 8
                surface.blit(font_btn.render(f"Cumulative ({len(self.all_rounds_history)} rounds):", True, ACCENT_AMBER), (lx, ly))
                ly += 20
                agg = aggregate_scores(self.all_rounds_history)
                for rank, item in enumerate(agg[:5], start=1):
                    row = f"#{rank} {str(item['algo']):<5s} {float(item['total_score']):7.2f} pts ({item['solved']}/{item['rounds']})"
                    surface.blit(font_stat.render(row, True, TEXT_PRIMARY), (lx, ly))
                    ly += 17
        else:
            msg = "Press Start Race (Space) to begin." if not self.running else "Race in progress..."
            surface.blit(font_stat.render(msg, True, TEXT_MUTED), (lx, ly + 10))
            surface.blit(font_stat.render("Hard constraint guard active (0 viol).", True, ACCENT_GREEN), (lx, ly + 32))
