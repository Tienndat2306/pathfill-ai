"""Headless smoke tests for Pygame UI screens (Menu, PlayScreen, RaceScreen)."""

from __future__ import annotations

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from pathfill.ui.app import MenuScreen
from pathfill.ui.play_screen import PlayScreen
from pathfill.ui.race_screen import RaceScreen


def test_ui_screens_render_and_step_without_error() -> None:
    pygame.init()
    try:
        surface = pygame.Surface((1280, 800))

        menu = MenuScreen(level="easy")
        menu.draw(surface)

        play = PlayScreen(level="easy", seed=42)
        play.draw(surface)
        play._request_hint()
        play.update()
        play.draw(surface)

        race = RaceScreen(level="easy", seed=42, rounds=1, timeout=2.0)
        race.draw(surface)
        race._toggle_start()
        for _ in range(15):
            race.update()
            race.draw(surface)
    finally:
        pygame.quit()
