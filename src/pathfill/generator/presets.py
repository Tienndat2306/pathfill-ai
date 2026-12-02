"""Difficulty presets for dynamic PathFill level generation."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DifficultyPreset:
    """Configuration parameters for generating a puzzle of a given difficulty."""

    name: str
    h: int
    w: int
    min_blocked: int
    max_blocked: int
    wall_ratio: float
    min_checkpoints: int
    max_checkpoints: int
    require_unique: bool = False
    try_unique: bool = False


PRESETS: dict[str, DifficultyPreset] = {
    "easy": DifficultyPreset(
        name="easy",
        h=5,
        w=5,
        min_blocked=0,
        max_blocked=0,
        wall_ratio=0.12,
        min_checkpoints=4,
        max_checkpoints=5,
        require_unique=True,
        try_unique=True,
    ),
    "medium": DifficultyPreset(
        name="medium",
        h=7,
        w=7,
        min_blocked=2,
        max_blocked=3,
        wall_ratio=0.25,
        min_checkpoints=6,
        max_checkpoints=8,
        require_unique=True,
        try_unique=True,
    ),
    "hard": DifficultyPreset(
        name="hard",
        h=9,
        w=9,
        min_blocked=4,
        max_blocked=6,
        wall_ratio=0.36,
        min_checkpoints=8,
        max_checkpoints=10,
        require_unique=False,
        try_unique=True,
    ),
    "expert": DifficultyPreset(
        name="expert",
        h=11,
        w=11,
        min_blocked=6,
        max_blocked=10,
        wall_ratio=0.42,
        min_checkpoints=10,
        max_checkpoints=12,
        require_unique=False,
        try_unique=False,
    ),
    "insane": DifficultyPreset(
        name="insane",
        h=12,
        w=12,
        min_blocked=8,
        max_blocked=14,
        wall_ratio=0.46,
        min_checkpoints=12,
        max_checkpoints=15,
        require_unique=False,
        try_unique=False,
    ),
}


def get_preset(name: str) -> DifficultyPreset:
    key = name.strip().lower()
    if key not in PRESETS:
        valid = ", ".join(PRESETS.keys())
        raise ValueError(f"Unknown difficulty preset '{name}'. Valid presets: {valid}")
    return PRESETS[key]


def custom_preset(
    h: int,
    w: int,
    blocked: int = 0,
    wall_ratio: float = 0.2,
    checkpoints: int = 5,
    try_unique: bool = False,
) -> DifficultyPreset:
    return DifficultyPreset(
        name=f"custom_{h}x{w}",
        h=h,
        w=w,
        min_blocked=blocked,
        max_blocked=blocked,
        wall_ratio=wall_ratio,
        min_checkpoints=checkpoints,
        max_checkpoints=checkpoints,
        require_unique=False,
        try_unique=try_unique,
    )
