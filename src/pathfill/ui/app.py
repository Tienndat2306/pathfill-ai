"""Main Pygame application window & Menu screen for PathFill AI."""

from __future__ import annotations

import pygame

from pathfill.generator.presets import PRESETS
from pathfill.ui.play_screen import PlayScreen
from pathfill.ui.race_screen import RaceScreen
from pathfill.ui.widgets import (
    ACCENT_AMBER,
    ACCENT_BLUE,
    ACCENT_GREEN,
    BG_COLOR,
    PANEL_BG,
    PANEL_BORDER,
    TEXT_MUTED,
    TEXT_PRIMARY,
    Button,
)


class MenuScreen:
    """Landing menu to choose between Play Mode and 5-AI Race Mode."""

    def __init__(self, level: str = "medium") -> None:
        self.level = level if level in PRESETS else "medium"
        self.level_buttons: list[tuple[str, Button]] = []
        self.play_btn: Button | None = None
        self.race_btn: Button | None = None
        self.quit_btn: Button | None = None

    def _layout(self, width: int, height: int) -> pygame.Rect:
        card = pygame.Rect(0, 0, 560, 420)
        card.center = (width // 2, height // 2)

        self.level_buttons = []
        bw = 92
        gap = 10
        total_w = len(PRESETS) * bw + (len(PRESETS) - 1) * gap
        sx = card.centerx - total_w // 2
        sy = card.top + 150
        for name in PRESETS:
            self.level_buttons.append((name, Button(pygame.Rect(sx, sy, bw, 36), name.title(), active=(name == self.level))))
            sx += bw + gap

        self.play_btn = Button(pygame.Rect(card.centerx - 170, card.top + 220, 340, 48), "Play Mode (Human + Hint)", accent=ACCENT_BLUE)
        self.race_btn = Button(pygame.Rect(card.centerx - 170, card.top + 282, 340, 48), "AI Race Mode (10 Solvers)", accent=ACCENT_GREEN)
        self.quit_btn = Button(pygame.Rect(card.centerx - 90, card.top + 348, 180, 38), "Quit", accent=ACCENT_AMBER)
        return card

    def handle_event(self, event: pygame.event.Event) -> str | None:
        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                return "quit"
            if event.key == pygame.K_1:
                return "play"
            if event.key == pygame.K_2:
                return "race"
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pos = event.pos
            for name, btn in self.level_buttons:
                if btn.clicked(pos):
                    self.level = name
                    return None
            if self.play_btn and self.play_btn.clicked(pos):
                return "play"
            if self.race_btn and self.race_btn.clicked(pos):
                return "race"
            if self.quit_btn and self.quit_btn.clicked(pos):
                return "quit"
        return None

    def draw(self, surface: pygame.Surface) -> None:
        width, height = surface.get_size()
        surface.fill(BG_COLOR)
        card = self._layout(width, height)

        pygame.draw.rect(surface, PANEL_BG, card, border_radius=16)
        pygame.draw.rect(surface, PANEL_BORDER, card, width=1, border_radius=16)

        f_title = pygame.font.SysFont("segoeui", 34, bold=True)
        f_sub = pygame.font.SysFont("segoeui", 15)
        f_btn = pygame.font.SysFont("segoeui", 16, bold=True)
        mouse_pos = pygame.mouse.get_pos()

        t_surf = f_title.render("PathFill AI", True, ACCENT_BLUE)
        surface.blit(t_surf, t_surf.get_rect(centerx=card.centerx, top=card.top + 28))

        sub1 = f_sub.render("Constrained Hamiltonian Grid Puzzle & 10-Solver AI Arena", True, TEXT_PRIMARY)
        surface.blit(sub1, sub1.get_rect(centerx=card.centerx, top=card.top + 76))

        sub2 = f_sub.render("Select Difficulty:", True, TEXT_MUTED)
        surface.blit(sub2, sub2.get_rect(centerx=card.centerx, top=card.top + 118))

        for _, btn in self.level_buttons:
            btn.draw(surface, f_btn, mouse_pos)
        if self.play_btn:
            self.play_btn.draw(surface, f_btn, mouse_pos)
        if self.race_btn:
            self.race_btn.draw(surface, f_btn, mouse_pos)
        if self.quit_btn:
            self.quit_btn.draw(surface, f_btn, mouse_pos)


def launch_app(
    initial_mode: str = "menu",
    level: str = "easy",
    seed: int | None = None,
    rounds: int = 1,
    timeout: float = 10.0,
) -> int:
    """Launch the Pygame desktop application."""
    pygame.init()
    pygame.display.set_caption("PathFill AI — Hamiltonian Puzzle & 10-Solver Arena")
    screen = pygame.display.set_mode((1280, 800), pygame.RESIZABLE)
    clock = pygame.time.Clock()

    menu = MenuScreen(level=level)
    mode = initial_mode
    active_screen: MenuScreen | PlayScreen | RaceScreen
    if mode == "play":
        active_screen = PlayScreen(level=level, seed=seed)
    elif mode == "race":
        active_screen = RaceScreen(level=level, seed=seed, rounds=rounds, timeout=timeout)
    else:
        active_screen = menu

    running = True
    while running:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
                break
            nav = active_screen.handle_event(event)
            if nav == "quit":
                running = False
                break
            if nav == "menu":
                active_screen = menu
            elif nav == "play":
                active_screen = PlayScreen(level=menu.level)
            elif nav == "race":
                active_screen = RaceScreen(level=menu.level, rounds=rounds, timeout=timeout)

        if hasattr(active_screen, "update"):
            active_screen.update()

        active_screen.draw(screen)
        pygame.display.flip()
        clock.tick(60)

    pygame.quit()
    return 0
