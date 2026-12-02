"""Layer-2 ConstraintGuard wrapping every AI solver to catch any hard-rule violation."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from pathfill.core.board import Board
from pathfill.core.rules import (
    assert_hamilton_path_legal,
    assert_prefix_legal,
    validate_path,
)

if TYPE_CHECKING:
    from pathfill.solvers.base import Budget, GuardMode, Solver, StepEvent


class ConstraintViolationError(RuntimeError):
    """Raised in strict mode when a solver violates a hard constraint."""


@dataclass
class GuardReport:
    """Tracks constraint violations recorded during a guarded solver run."""

    violations: int = 0
    reasons: list[str] = field(default_factory=list)

    @property
    def disqualified(self) -> bool:
        return self.violations > 0


class ConstraintGuard:
    """Wraps a Solver and verifies every emitted StepEvent against hard rules."""

    def __init__(self, strict: bool = False) -> None:
        self.strict = strict
        self.report = GuardReport()

    def _record_violation(self, reason: str) -> None:
        self.report.violations += 1
        self.report.reasons.append(reason)
        if self.strict:
            raise ConstraintViolationError(reason)

    def run(
        self,
        solver: Solver,
        board: Board,
        budget: Budget,
        mode: GuardMode | None = None,
    ) -> Iterator[StepEvent]:
        from pathfill.solvers.base import StepEvent

        guard_mode: GuardMode = mode or getattr(solver, "guard_mode", "prefix")
        for ev in solver.solve(board, budget):
            if ev.kind == "solved":
                ok, reason = validate_path(board, ev.path)
                if not ok:
                    msg = f"Invalid final solution: {reason}"
                    self._record_violation(msg)
                    yield StepEvent(
                        kind="failed",
                        path=list(ev.path),
                        nodes=ev.nodes,
                        info={
                            **ev.info,
                            "reason": msg,
                            "disqualified": True,
                            "violations": self.report.violations,
                        },
                    )
                    return
                yield ev
                return

            if ev.kind != "failed" and ev.path:
                try:
                    if guard_mode == "hamilton":
                        assert_hamilton_path_legal(board, ev.path)
                    else:
                        assert_prefix_legal(board, ev.path)
                except ValueError as exc:
                    msg = f"Hard constraint violation ({guard_mode}): {exc}"
                    self._record_violation(msg)
                    yield StepEvent(
                        kind="failed",
                        path=list(ev.path),
                        nodes=ev.nodes,
                        info={
                            **ev.info,
                            "reason": msg,
                            "disqualified": True,
                            "violations": self.report.violations,
                        },
                    )
                    return

            yield ev


def guarded(
    solver: Solver,
    board: Board,
    budget: Budget,
    strict: bool = False,
    mode: GuardMode | None = None,
) -> tuple[Iterator[StepEvent], GuardReport]:
    """Convenience helper returning a guarded event iterator and its live GuardReport."""
    guard = ConstraintGuard(strict=strict)
    return guard.run(solver, board, budget, mode=mode), guard.report
