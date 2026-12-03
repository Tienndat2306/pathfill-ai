"""FastAPI backend & WebSocket server for PathFill AI web UI."""

from __future__ import annotations

import asyncio
import random
import threading
import time
import webbrowser
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from pathfill.analysis.difficulty import analyze_difficulty
from pathfill.core.guard import guarded
from pathfill.core.rules import count_ordered_checkpoints, legal_moves, validate_path
from pathfill.generator.level_gen import generate_level
from pathfill.generator.presets import PRESETS
from pathfill.solvers import ALL_SOLVER_NAMES, CORE_SOLVER_NAMES, Budget, DFSSolver
from pathfill.web.features import (
    decode_board_code,
    generate_debug_trace,
    get_daily_challenge,
    get_daily_leaderboard,
    submit_daily_score,
    verify_custom_board,
)
from pathfill.web.race_session import RaceSession
from pathfill.web.serializers import compute_hint, deserialize_board, serialize_board

app = FastAPI(
    title="PathFill AI API",
    description="Python backend for PathFill AI (Hamiltonian Path Puzzle & 10-Solver Arena)",
    version="0.2.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class GenerateBoardRequest(BaseModel):
    level: str = "easy"
    seed: int | None = None


class BoardPathRequest(BaseModel):
    board: dict[str, Any]
    path: list[int] = Field(default_factory=list)


class SolveRequest(BaseModel):
    board: dict[str, Any]
    timeout: float = 10.0


class VerifyBoardRequest(BaseModel):
    board: dict[str, Any]


class DecodeBoardRequest(BaseModel):
    code: str


class DebugTraceRequest(BaseModel):
    board: dict[str, Any]
    max_steps: int = 350


class DailySubmitRequest(BaseModel):
    date: str | None = None
    player_name: str = "Player"
    path: list[int] = Field(default_factory=list)
    elapsed_ms: int = 1000
    moves: int = 1


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/solvers")
def get_solvers() -> dict[str, Any]:
    return {
        "all": list(ALL_SOLVER_NAMES),
        "core": list(CORE_SOLVER_NAMES),
    }


@app.get("/api/presets")
def get_presets() -> dict[str, Any]:
    return {
        "presets": [
            {
                "name": p.name,
                "label": p.name.title(),
                "h": p.h,
                "w": p.w,
                "min_blocked": p.min_blocked,
                "max_blocked": p.max_blocked,
                "wall_ratio": p.wall_ratio,
                "min_checkpoints": p.min_checkpoints,
                "max_checkpoints": p.max_checkpoints,
            }
            for p in PRESETS.values()
        ]
    }


@app.post("/api/board/generate")
def api_generate_board(req: GenerateBoardRequest) -> dict[str, Any]:
    level = req.level.strip().lower()
    if level not in PRESETS:
        raise HTTPException(status_code=400, detail=f"Unknown level '{req.level}'")
    seed = req.seed if req.seed is not None else random.SystemRandom().randint(1, 999_999)
    board, _ = generate_level(level, seed=seed)
    metrics = analyze_difficulty(board, max_nodes=15_000, max_seconds=0.5)
    return serialize_board(board, metrics=metrics)


@app.post("/api/board/verify")
def api_verify_board(req: VerifyBoardRequest) -> dict[str, Any]:
    return verify_custom_board(req.board)


@app.post("/api/board/decode")
def api_decode_board(req: DecodeBoardRequest) -> dict[str, Any]:
    try:
        board = decode_board_code(req.code)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid share code: {exc}") from exc
    return verify_custom_board(serialize_board(board))


@app.post("/api/debug/trace")
def api_debug_trace(req: DebugTraceRequest) -> dict[str, Any]:
    try:
        board = deserialize_board(req.board)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid board payload: {exc}") from exc
    clamped = max(20, min(600, int(req.max_steps)))
    return generate_debug_trace(board, max_steps=clamped)


@app.get("/api/daily")
def api_daily(date: str | None = None) -> dict[str, Any]:
    return get_daily_challenge(date)


@app.get("/api/daily/leaderboard")
def api_daily_leaderboard(date: str | None = None) -> dict[str, Any]:
    return get_daily_leaderboard(date)


@app.post("/api/daily/submit")
def api_daily_submit(req: DailySubmitRequest) -> dict[str, Any]:
    try:
        return submit_daily_score(
            date_str=req.date,
            player_name=req.player_name,
            path=req.path,
            elapsed_ms=req.elapsed_ms,
            moves=req.moves,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/play/validate")
def api_validate_path(req: BoardPathRequest) -> dict[str, Any]:
    try:
        board = deserialize_board(req.board)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid board payload: {exc}") from exc

    path = req.path
    ok, reason = validate_path(board, path)
    cps = count_ordered_checkpoints(board, path)
    mask = 0
    for c in path:
        mask |= 1 << c
    moves = legal_moves(board, path[-1], mask) if path else [board.start]
    return {
        "valid": ok,
        "reason": reason,
        "coverage": len(path),
        "free_cells": board.free_cells,
        "checkpoints_reached": cps,
        "total_checkpoints": board.num_checkpoints,
        "legal_moves": moves,
    }


@app.post("/api/play/hint")
def api_play_hint(req: BoardPathRequest) -> dict[str, Any]:
    try:
        board = deserialize_board(req.board)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid board payload: {exc}") from exc

    cell, message = compute_hint(board, req.path)
    return {"cell": cell, "message": message}


@app.post("/api/play/solve")
def api_play_solve(req: SolveRequest) -> dict[str, Any]:
    try:
        board = deserialize_board(req.board)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid board payload: {exc}") from exc

    solver = DFSSolver(use_pruning=True)
    gen, _ = guarded(solver, board, Budget(max_seconds=max(1.0, min(30.0, req.timeout))))
    last_path: list[int] = [board.start]
    solved = False
    nodes = 0
    reason = "exhausted"
    for ev in gen:
        nodes = ev.nodes
        if ev.path:
            last_path = list(ev.path)
        if ev.kind == "solved":
            solved = True
            reason = "solved"
            break
        if ev.kind == "failed":
            reason = str(ev.info.get("reason", "failed"))
            break
    return {
        "solved": solved,
        "path": last_path,
        "nodes": nodes,
        "reason": reason,
    }


@app.websocket("/ws/play-solve")
async def ws_play_solve(ws: WebSocket) -> None:
    await ws.accept()
    try:
        msg = await ws.receive_json()
        board = deserialize_board(msg["board"])
        steps_per_tick = max(1, min(50, int(msg.get("steps_per_tick", 3))))
        timeout = max(1.0, min(30.0, float(msg.get("timeout", 10.0))))

        solver = DFSSolver(use_pruning=True)
        # Measure actual CPU execution time rather than wall-clock sleep time
        gen, _ = guarded(solver, board, Budget(max_seconds=float("inf")))

        done = False
        cpu_seconds = 0.0
        while not done:
            last_ev = None
            timed_out = False
            for _ in range(steps_per_tick):
                if cpu_seconds >= timeout:
                    timed_out = True
                    done = True
                    break
                t0 = time.perf_counter()
                try:
                    ev = next(gen)
                    cpu_seconds += time.perf_counter() - t0
                    last_ev = ev
                    if ev.kind in ("solved", "failed"):
                        done = True
                        break
                except StopIteration:
                    cpu_seconds += time.perf_counter() - t0
                    done = True
                    break

            if timed_out:
                await ws.send_json(
                    {
                        "type": "solve_step",
                        "kind": "failed",
                        "path": list(last_ev.path) if last_ev is not None else [board.start],
                        "nodes": last_ev.nodes if last_ev is not None else 0,
                        "reason": "time limit",
                    }
                )
            elif last_ev is not None:
                await ws.send_json(
                    {
                        "type": "solve_step",
                        "kind": last_ev.kind,
                        "path": list(last_ev.path),
                        "nodes": last_ev.nodes,
                        "reason": str(last_ev.info.get("reason", "")),
                    }
                )
            if not done:
                await asyncio.sleep(0.025)
    except WebSocketDisconnect:
        return
    except Exception as exc:
        try:
            await ws.send_json({"type": "error", "message": str(exc)})
        except Exception:
            pass


@app.websocket("/ws/race")
async def ws_race(ws: WebSocket) -> None:
    await ws.accept()
    session = await asyncio.to_thread(RaceSession, "medium", None, 1, 10.0, 5)
    state_lock = asyncio.Lock()
    tick_interval = 0.03
    await ws.send_json(session.snapshot(include_board=True))

    async def recv_loop() -> None:
        nonlocal tick_interval
        while True:
            cmd = await ws.receive_json()
            action = cmd.get("action")

            if action == "init":
                # Pause immediately so tick_loop stops before acquiring lock
                session.pause()
                async with state_lock:
                    level = str(cmd.get("level", session.level))
                    rounds = int(cmd.get("rounds", session.total_rounds))
                    timeout = float(cmd.get("timeout", session.timeout))
                    speed = int(cmd.get("speed", session.speed))
                    seed = cmd.get("seed")
                    if "tick_ms" in cmd:
                        tick_interval = max(0.02, min(1.0, float(cmd["tick_ms"]) / 1000.0))
                    if "algos" in cmd and isinstance(cmd.get("algos"), list):
                        session.set_algos([str(a) for a in cmd["algos"]])
                    session.level = level if level in PRESETS else session.level
                    session.total_rounds = rounds if rounds in (1, 3, 5) else 1
                    session.timeout = max(1.0, min(60.0, timeout))
                    session.set_speed(speed)
                    new_seed = int(seed) if seed is not None else random.SystemRandom().randint(1, 999_999)
                    await asyncio.to_thread(session.setup_round, new_seed, True)
                    await ws.send_json(session.snapshot(include_board=True))

            elif action == "init_custom":
                session.pause()
                async with state_lock:
                    raw_board = cmd.get("board")
                    if isinstance(raw_board, dict):
                        try:
                            custom_board = deserialize_board(raw_board)
                        except Exception:
                            custom_board = None
                        if custom_board is not None:
                            if "algos" in cmd and isinstance(cmd.get("algos"), list):
                                session.set_algos([str(a) for a in cmd["algos"]])
                            if "speed" in cmd:
                                session.set_speed(int(cmd["speed"]))
                            if "timeout" in cmd:
                                session.timeout = max(1.0, min(60.0, float(cmd["timeout"])))
                            if "tick_ms" in cmd:
                                tick_interval = max(0.02, min(1.0, float(cmd["tick_ms"]) / 1000.0))
                            await asyncio.to_thread(session.setup_custom_board, custom_board)
                    await ws.send_json(session.snapshot(include_board=True))

            elif action == "set_algos":
                session.pause()
                async with state_lock:
                    raw_algos = cmd.get("algos")
                    if isinstance(raw_algos, list):
                        session.set_algos([str(a) for a in raw_algos])
                        await asyncio.to_thread(session.setup_round, session.board.seed or session.base_seed, True)
                    await ws.send_json(session.snapshot(include_board=True))

            elif action == "start":
                async with state_lock:
                    prev_round = session.current_round
                    was_finished = session.round_finished
                    await asyncio.to_thread(session.start)
                    await ws.send_json(
                        session.snapshot(include_board=(was_finished or session.current_round != prev_round))
                    )

            elif action == "pause":
                session.pause()
                async with state_lock:
                    await ws.send_json(session.snapshot(include_board=False))

            elif action == "reset":
                session.pause()
                async with state_lock:
                    await asyncio.to_thread(session.setup_round, session.board.seed or session.base_seed, False)
                    await ws.send_json(session.snapshot(include_board=True))

            elif action == "generate":
                session.pause()
                async with state_lock:
                    new_seed = random.SystemRandom().randint(1, 999_999)
                    await asyncio.to_thread(session.setup_round, new_seed, True)
                    await ws.send_json(session.snapshot(include_board=True))

            elif action == "set_speed":
                async with state_lock:
                    session.set_speed(int(cmd.get("speed", session.speed)))
                    await ws.send_json(session.snapshot(include_board=False))

            elif action == "set_rounds":
                session.pause()
                async with state_lock:
                    rounds = int(cmd.get("rounds", 1))
                    if rounds in (1, 3, 5):
                        session.total_rounds = rounds
                        await asyncio.to_thread(session.setup_round, session.base_seed, True)
                    await ws.send_json(session.snapshot(include_board=True))

    async def tick_loop() -> None:
        while True:
            if session.running and not session.round_finished:
                async with state_lock:
                    if session.running and not session.round_finished:
                        changed = await asyncio.to_thread(session.step, 0.02)
                        if changed:
                            await ws.send_json(session.snapshot(include_board=False))
                await asyncio.sleep(tick_interval)
            else:
                await asyncio.sleep(0.04)

    recv_task = asyncio.create_task(recv_loop())
    tick_task = asyncio.create_task(tick_loop())
    try:
        done, pending = await asyncio.wait(
            [recv_task, tick_task],
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in pending:
            task.cancel()
        for task in done:
            exc = task.exception()
            if exc and not isinstance(exc, WebSocketDisconnect):
                raise exc
    except WebSocketDisconnect:
        pass
    finally:
        recv_task.cancel()
        tick_task.cancel()


def _mount_frontend_if_built() -> None:
    """Serve built React SPA from `web/dist` when available."""
    repo_root = Path(__file__).resolve().parents[3]
    dist_dir = repo_root / "web" / "dist"
    if not dist_dir.is_dir():
        return

    assets_dir = dist_dir / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    index_file = dist_dir / "index.html"

    @app.get("/", include_in_schema=False)
    def serve_index() -> FileResponse:
        return FileResponse(str(index_file))

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str) -> FileResponse:
        if full_path.startswith("api/") or full_path.startswith("ws/"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = dist_dir / full_path
        if candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(index_file))


_mount_frontend_if_built()


def launch_web_server(host: str = "127.0.0.1", port: int = 8000, open_browser: bool = True) -> int:
    """Start the Uvicorn web server serving both API and React frontend."""
    import uvicorn

    _mount_frontend_if_built()
    url = f"http://{host}:{port}"
    if open_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    print(f"PathFill AI Web UI running at {url}")
    uvicorn.run(app, host=host, port=port, log_level="info")
    return 0
