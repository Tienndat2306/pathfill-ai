"""Core domain models, rules, and constraint guard."""

from pathfill.core.board import Board
from pathfill.core.guard import ConstraintGuard, ConstraintViolationError, GuardReport, guarded
from pathfill.core.rules import (
    assert_hamilton_path_legal,
    assert_prefix_legal,
    count_ordered_checkpoints,
    legal_moves,
    next_expected_checkpoint,
    validate_path,
)

__all__ = [
    "Board",
    "ConstraintGuard",
    "ConstraintViolationError",
    "GuardReport",
    "guarded",
    "legal_moves",
    "next_expected_checkpoint",
    "count_ordered_checkpoints",
    "assert_prefix_legal",
    "assert_hamilton_path_legal",
    "validate_path",
]
