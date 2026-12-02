import type { BoardData } from "./types";

export function makeWallSet(walls: [number, number][]): Set<string> {
  const s = new Set<string>();
  for (const [a, b] of walls) {
    const lo = Math.min(a, b);
    const hi = Math.max(a, b);
    s.add(`${lo}-${hi}`);
  }
  return s;
}

export function hasWall(wallSet: Set<string>, a: number, b: number): boolean {
  const lo = Math.min(a, b);
  const hi = Math.max(a, b);
  return wallSet.has(`${lo}-${hi}`);
}

export function countOrderedCheckpoints(board: BoardData, path: number[]): number {
  let expected = 1;
  for (const cell of path) {
    const cp = board.checkpoints[String(cell)];
    if (cp === expected) {
      expected += 1;
    }
  }
  return expected - 1;
}

export type StepRejectReason =
  | "not_start"
  | "blocked"
  | "not_adjacent"
  | "wall"
  | "visited"
  | "wrong_checkpoint"
  | "goal_too_early";

export interface StepEvaluation {
  allowed: boolean;
  reason?: StepRejectReason;
  message?: string;
}

/**
 * Evaluate a single step from `path[path.length - 1]` to `target` with descriptive feedback.
 */
export function evaluateStep(
  board: BoardData,
  path: number[],
  target: number,
  blockedSet: Set<number>,
  wallSet: Set<string>
): StepEvaluation {
  if (path.length === 0) {
    return target === board.start
      ? { allowed: true }
      : { allowed: false, reason: "not_start", message: "Start your path from checkpoint 1." };
  }

  if (blockedSet.has(target)) {
    return {
      allowed: false,
      reason: "blocked",
      message: "That cell is a blocked obstacle — route around it.",
    };
  }

  const cur = path[path.length - 1];
  const r1 = Math.floor(cur / board.w);
  const c1 = cur % board.w;
  const r2 = Math.floor(target / board.w);
  const c2 = target % board.w;
  if (Math.abs(r1 - r2) + Math.abs(c1 - c2) !== 1) {
    return {
      allowed: false,
      reason: "not_adjacent",
      message: "Move step-by-step to an adjacent cell from the end of your path.",
    };
  }

  if (hasWall(wallSet, cur, target)) {
    return {
      allowed: false,
      reason: "wall",
      message: "Blocked by a wall — you cannot cross thick borders.",
    };
  }

  const visited = new Set(path);
  if (visited.has(target)) {
    return { allowed: false, reason: "visited" };
  }

  const reached = countOrderedCheckpoints(board, path);
  const nextRequired = reached + 1;
  const targetCp = board.checkpoints[String(target)];

  // Final checkpoint reached before covering every free cell
  if (target === board.goal && path.length + 1 < board.free_cells) {
    const remaining = board.free_cells - path.length - 1;
    const cellWord = remaining === 1 ? "cell" : "cells";
    return {
      allowed: false,
      reason: "goal_too_early",
      message: `Cannot enter final checkpoint ${board.num_checkpoints} yet — ${remaining} open ${cellWord} still unvisited!`,
    };
  }

  // Visiting a future checkpoint out of order
  if (targetCp !== undefined && targetCp !== nextRequired) {
    return {
      allowed: false,
      reason: "wrong_checkpoint",
      message: `Checkpoint ${targetCp} is locked — reach checkpoint ${nextRequired} first!`,
    };
  }

  return { allowed: true };
}

export function isLegalStep(
  board: BoardData,
  path: number[],
  target: number,
  blockedSet: Set<number>,
  wallSet: Set<string>
): boolean {
  return evaluateStep(board, path, target, blockedSet, wallSet).allowed;
}

export function countLegalNextMoves(
  board: BoardData,
  path: number[],
  blockedSet: Set<number>,
  wallSet: Set<string>
): number {
  if (path.length === 0) return 1;
  const cur = path[path.length - 1];
  const r = Math.floor(cur / board.w);
  const c = cur % board.w;
  let count = 0;
  const dirs = [
    [-1, 0],
    [1, 0],
    [0, -1],
    [0, 1],
  ];
  for (const [dr, dc] of dirs) {
    const nr = r + dr;
    const nc = c + dc;
    if (nr >= 0 && nr < board.h && nc >= 0 && nc < board.w) {
      const nb = nr * board.w + nc;
      if (isLegalStep(board, path, nb, blockedSet, wallSet)) {
        count += 1;
      }
    }
  }
  return count;
}

export function formatTime(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  const secStr = secs < 10 ? `0${secs.toFixed(1)}` : secs.toFixed(1);
  return `${mins}:${secStr}`;
}
