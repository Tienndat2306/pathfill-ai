"""Backend helpers for Custom Level Editor, Shareable Codes, Pruning Debugger, and Daily Challenge."""

from __future__ import annotations

import base64
import datetime as dt
import json
import os
import threading
from pathlib import Path
from typing import Any

import httpx

from pathfill.analysis.difficulty import analyze_difficulty
from pathfill.core.board import Board
from pathfill.core.rules import validate_path
from pathfill.generator.level_gen import generate_level
from pathfill.solvers.dfs import count_solutions
from pathfill.solvers.pruning import (
    _board_parity_masks,
    diagnose_infeasibility,
    ordered_moves,
)
from pathfill.web.serializers import deserialize_board, serialize_board

_DAILY_LOCK = threading.Lock()
_DAILY_STORE_PATH = Path(__file__).resolve().parents[3] / "benchmarks" / "results" / "daily_leaderboard.json"


def encode_board_code(board: Board) -> str:
    """Encode a board into a compact URL-safe base64 share code."""
    payload = {
        "h": board.h,
        "w": board.w,
        "b": sorted(board.blocked),
        "wa": sorted([sorted(edge) for edge in board.walls]),
        "cp": [[cell, num] for cell, num in sorted(board.checkpoints.items(), key=lambda kv: kv[1])],
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_board_code(code: str) -> Board:
    """Decode a compact URL-safe base64 share code into a validated `Board`."""
    cleaned = code.strip()
    pad = "=" * ((4 - len(cleaned) % 4) % 4)
    raw = base64.urlsafe_b64decode(cleaned + pad)
    data = json.loads(raw.decode("utf-8"))
    h = int(data["h"])
    w = int(data["w"])
    blocked = frozenset(int(c) for c in data.get("b", []))
    walls = frozenset(frozenset((int(a), int(b))) for a, b in data.get("wa", []))
    checkpoints = {int(cell): int(num) for cell, num in data.get("cp", [])}
    return Board(
        h=h,
        w=w,
        blocked=blocked,
        walls=walls,
        checkpoints=checkpoints,
        seed=None,
        difficulty_label="custom",
    )


def verify_custom_board(payload: dict[str, Any]) -> dict[str, Any]:
    """Validate a custom board definition, check solvability & uniqueness, and generate share code."""
    try:
        board = deserialize_board(payload)
    except Exception as exc:
        return {
            "valid_board": False,
            "error": str(exc),
            "solvable": False,
            "unique_solution": False,
            "solutions_found": 0,
            "board": None,
            "share_code": "",
        }

    solutions_found, _ = count_solutions(board, limit=2, max_nodes=80_000, max_seconds=1.5)
    solvable = solutions_found >= 1
    unique = solutions_found == 1

    verified_board = Board(
        h=board.h,
        w=board.w,
        blocked=board.blocked,
        walls=board.walls,
        checkpoints=board.checkpoints,
        seed=board.seed,
        unique_solution=unique if solvable else False,
        difficulty_label="custom",
    )
    metrics = analyze_difficulty(verified_board, max_nodes=15_000, max_seconds=0.5) if solvable else None
    return {
        "valid_board": True,
        "error": "",
        "solvable": solvable,
        "unique_solution": unique,
        "solutions_found": solutions_found,
        "board": serialize_board(verified_board, metrics=metrics),
        "share_code": encode_board_code(verified_board),
    }


def generate_debug_trace(board: Board, max_steps: int = 350) -> dict[str, Any]:
    """Run an instrumented DFS trace capturing every placement, pruning explanation, and backtrack."""
    even_mask, odd_mask = _board_parity_masks(board)
    start = board.start
    start_mask = 1 << start
    free_mask = board.free_mask

    frames: list[dict[str, Any]] = []
    prune_counts: dict[str, int] = {
        "dead_end": 0,
        "connectivity": 0,
        "parity": 0,
        "checkpoint_bound": 0,
    }

    frames.append(
        {
            "step": 0,
            "kind": "place",
            "path": [start],
            "candidate_cell": start,
            "reason": "start",
            "detail": f"Start at checkpoint 1 ({start // board.w + 1},{start % board.w + 1}).",
            "highlight_cells": [start],
        }
    )

    ok0, r0, d0, hl0 = diagnose_infeasibility(board, start, start_mask, even_mask, odd_mask)
    if not ok0:
        if r0 in prune_counts:
            prune_counts[r0] += 1
        frames.append(
            {
                "step": 1,
                "kind": "prune",
                "path": [start],
                "candidate_cell": start,
                "reason": r0,
                "detail": d0,
                "highlight_cells": hl0,
            }
        )
        return {"solved": False, "truncated": False, "prune_counts": prune_counts, "frames": frames}

    first_moves = ordered_moves(board, start, start_mask)
    stack: list[tuple[int, int, int, list[int]]] = [(start, start_mask, 0, first_moves)]
    path: list[int] = [start]
    solved = False
    truncated = False

    while stack:
        if len(frames) >= max_steps:
            truncated = True
            break

        pos, mask, idx, moves = stack[-1]
        if idx >= len(moves):
            stack.pop()
            if len(path) > 1:
                popped = path.pop()
                frames.append(
                    {
                        "step": len(frames),
                        "kind": "backtrack",
                        "path": list(path),
                        "candidate_cell": popped,
                        "reason": "backtrack",
                        "detail": f"No remaining moves from ({popped // board.w + 1},{popped % board.w + 1}); backtracking.",
                        "highlight_cells": [popped],
                    }
                )
            continue

        nxt = moves[idx]
        stack[-1] = (pos, mask, idx + 1, moves)
        new_mask = mask | (1 << nxt)
        cand_path = path + [nxt]

        if new_mask == free_mask:
            path.append(nxt)
            solved = True
            frames.append(
                {
                    "step": len(frames),
                    "kind": "solved",
                    "path": list(path),
                    "candidate_cell": nxt,
                    "reason": "solved",
                    "detail": f"Reached final checkpoint at ({nxt // board.w + 1},{nxt % board.w + 1}) with 100% coverage!",
                    "highlight_cells": [nxt],
                }
            )
            break

        ok, reason, detail, highlight = diagnose_infeasibility(board, nxt, new_mask, even_mask, odd_mask)
        if not ok:
            if reason in prune_counts:
                prune_counts[reason] += 1
            frames.append(
                {
                    "step": len(frames),
                    "kind": "prune",
                    "path": list(path),
                    "candidate_cell": nxt,
                    "reason": reason,
                    "detail": f"Pruned move to ({nxt // board.w + 1},{nxt % board.w + 1}): {detail}",
                    "highlight_cells": highlight,
                }
            )
            continue

        path.append(nxt)
        nxt_moves = ordered_moves(board, nxt, new_mask)
        forced_note = " (forced move)" if len(moves) == 1 else ""
        frames.append(
            {
                "step": len(frames),
                "kind": "place",
                "path": list(path),
                "candidate_cell": nxt,
                "reason": "feasible",
                "detail": f"Advanced to ({nxt // board.w + 1},{nxt % board.w + 1}){forced_note}. {len(nxt_moves)} legal next move(s).",
                "highlight_cells": [nxt],
            }
        )
        if nxt_moves:
            stack.append((nxt, new_mask, 0, nxt_moves))
        else:
            path.pop()
            frames.append(
                {
                    "step": len(frames),
                    "kind": "prune",
                    "path": list(path),
                    "candidate_cell": nxt,
                    "reason": "dead_end",
                    "detail": f"No legal moves available after ({nxt // board.w + 1},{nxt % board.w + 1}).",
                    "highlight_cells": [nxt],
                }
            )

    return {
        "solved": solved,
        "truncated": truncated,
        "prune_counts": prune_counts,
        "frames": frames,
    }


def _today_str(date_str: str | None = None) -> str:
    if date_str:
        try:
            parsed = dt.date.fromisoformat(date_str.strip())
            return parsed.isoformat()
        except ValueError:
            pass
    return dt.date.today().isoformat()


def _load_daily_store() -> dict[str, list[dict[str, Any]]]:
    if not _DAILY_STORE_PATH.is_file():
        return {}
    try:
        return json.loads(_DAILY_STORE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_daily_store(store: dict[str, list[dict[str, Any]]]) -> None:
    _DAILY_STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
    _DAILY_STORE_PATH.write_text(json.dumps(store, indent=2), encoding="utf-8")


def _supabase_config() -> tuple[str, str] | None:
    url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    key = os.environ.get("SUPABASE_KEY", "").strip()
    if url and key:
        return url, key
    return None


def _supabase_headers(key: str) -> dict[str, str]:
    headers = {
        "apikey": key,
        "Content-Type": "application/json",
    }
    # New opaque Supabase keys (`sb_secret_...`) use `apikey` only; legacy JWT keys also use Bearer.
    if not key.startswith("sb_"):
        headers["Authorization"] = f"Bearer {key}"
    return headers


def _supabase_fetch_leaderboard(day: str, limit: int = 15) -> list[dict[str, Any]] | None:
    cfg = _supabase_config()
    if cfg is None:
        return None
    url, key = cfg
    try:
        resp = httpx.get(
            f"{url}/rest/v1/daily_scores",
            headers=_supabase_headers(key),
            params={
                "select": "player,elapsed_ms,moves,submitted_at",
                "play_date": f"eq.{day}",
                "order": "elapsed_ms.asc,moves.asc",
                "limit": str(limit),
            },
            timeout=5.0,
        )
        resp.raise_for_status()
        rows = resp.json()
        return [
            {
                "player": str(r["player"]),
                "elapsed_ms": int(r["elapsed_ms"]),
                "moves": int(r["moves"]),
                "submitted_at": str(r["submitted_at"]),
            }
            for r in rows
        ]
    except Exception:
        return None


def _supabase_insert_score(day: str, entry: dict[str, Any]) -> list[dict[str, Any]] | None:
    cfg = _supabase_config()
    if cfg is None:
        return None
    url, key = cfg
    try:
        resp = httpx.post(
            f"{url}/rest/v1/daily_scores",
            headers={**_supabase_headers(key), "Prefer": "return=minimal"},
            json={
                "play_date": day,
                "player": entry["player"],
                "elapsed_ms": entry["elapsed_ms"],
                "moves": entry["moves"],
                "submitted_at": entry["submitted_at"],
            },
            timeout=5.0,
        )
        resp.raise_for_status()
        return _supabase_fetch_leaderboard(day, limit=15)
    except Exception:
        return None


def get_daily_leaderboard(date_str: str | None = None, limit: int = 15) -> dict[str, Any]:
    """Return the leaderboard entries for a given date (defaults to today)."""
    day = _today_str(date_str)
    entries = _supabase_fetch_leaderboard(day, limit=limit)
    if entries is None:
        with _DAILY_LOCK:
            store = _load_daily_store()
            entries = list(store.get(day, []))
        entries.sort(key=lambda e: (e["elapsed_ms"], e["moves"]))
        entries = entries[:limit]
    return {
        "date": day,
        "leaderboard": entries,
    }


def get_daily_challenge(date_str: str | None = None) -> dict[str, Any]:
    """Return today's deterministic daily puzzle (seed = YYYYMMDD) and its leaderboard."""
    day = _today_str(date_str)
    seed = int(day.replace("-", ""))
    board, _ = generate_level("medium", seed=seed)
    metrics = analyze_difficulty(board, max_nodes=15_000, max_seconds=0.5)
    lb = get_daily_leaderboard(day, limit=15)

    return {
        "date": day,
        "seed": seed,
        "board": serialize_board(board, metrics=metrics),
        "leaderboard": lb["leaderboard"],
    }


def submit_daily_score(
    date_str: str | None,
    player_name: str,
    path: list[int],
    elapsed_ms: int,
    moves: int,
) -> dict[str, Any]:
    """Validate a submitted daily solution and persist to Supabase (if configured) or local JSON."""
    day = _today_str(date_str)
    seed = int(day.replace("-", ""))
    board, _ = generate_level("medium", seed=seed)
    ok, reason = validate_path(board, path)
    if not ok:
        raise ValueError(f"Submitted path is invalid: {reason}")

    clean_name = (player_name.strip() or "Anonymous")[:24]
    entry = {
        "player": clean_name,
        "elapsed_ms": max(1, int(elapsed_ms)),
        "moves": max(1, int(moves)),
        "submitted_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    }

    top = _supabase_insert_score(day, entry)
    if top is None:
        with _DAILY_LOCK:
            store = _load_daily_store()
            day_list = store.get(day, [])
            day_list.append(entry)
            day_list.sort(key=lambda e: (e["elapsed_ms"], e["moves"]))
            store[day] = day_list[:50]
            _save_daily_store(store)
            top = store[day][:15]

    rank = next(
        (
            i + 1
            for i, e in enumerate(top)
            if e["player"] == entry["player"]
            and e["elapsed_ms"] == entry["elapsed_ms"]
            and e["moves"] == entry["moves"]
        ),
        None,
    )
    return {
        "accepted": True,
        "date": day,
        "rank": rank,
        "leaderboard": top,
    }
