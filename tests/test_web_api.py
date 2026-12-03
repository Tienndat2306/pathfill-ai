"""Integration tests for PathFill AI FastAPI backend and WebSocket endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient

from pathfill.web.server import app

client = TestClient(app)


def test_health_and_presets() -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}

    r = client.get("/api/presets")
    assert r.status_code == 200
    names = [p["name"] for p in r.json()["presets"]]
    assert names == ["easy", "medium", "hard", "expert", "insane"]

    r = client.get("/api/solvers")
    assert r.status_code == 200
    assert len(r.json()["all"]) == 10
    assert len(r.json()["core"]) == 5


def test_generate_hint_solve_and_validate() -> None:
    gen = client.post("/api/board/generate", json={"level": "easy", "seed": 42})
    assert gen.status_code == 200
    board = gen.json()
    assert board["h"] == 5 and board["w"] == 5
    assert board["seed"] == 42
    assert "metrics" in board

    # Hint from start cell
    hint = client.post("/api/play/hint", json={"board": board, "path": [board["start"]]})
    assert hint.status_code == 200
    assert hint.json()["cell"] is not None

    # Solve with DFS
    solved = client.post("/api/play/solve", json={"board": board, "timeout": 5.0})
    assert solved.status_code == 200
    data = solved.json()
    assert data["solved"] is True
    assert len(data["path"]) == board["free_cells"]

    # Validate solved path
    val = client.post("/api/play/validate", json={"board": board, "path": data["path"]})
    assert val.status_code == 200
    assert val.json()["valid"] is True
    assert val.json()["checkpoints_reached"] == board["num_checkpoints"]


def test_ws_play_solve_streams_to_solution() -> None:
    board = client.post("/api/board/generate", json={"level": "easy", "seed": 42}).json()
    with client.websocket_connect("/ws/play-solve") as ws:
        ws.send_json({"board": board, "steps_per_tick": 10, "timeout": 5.0})
        solved_seen = False
        for _ in range(100):
            msg = ws.receive_json()
            assert msg["type"] == "solve_step"
            if msg["kind"] == "solved":
                solved_seen = True
                assert len(msg["path"]) == board["free_cells"]
                break
        assert solved_seen


def test_ws_race_runs_and_scores() -> None:
    with client.websocket_connect("/ws/race") as ws:
        init_snap = ws.receive_json()
        assert init_snap["type"] == "race_state"
        assert len(init_snap["racers"]) == 10

        ws.send_json({"action": "set_algos", "algos": ["DFS", "IDA*", "Beam", "Tabu", "GA", "CP-SAT"]})
        subset_snap = ws.receive_json()
        assert len(subset_snap["racers"]) == 6

        ws.send_json(
            {
                "action": "init",
                "level": "easy",
                "seed": 42,
                "rounds": 1,
                "speed": 100,
                "timeout": 3.0,
                "algos": ["DFS", "BFS", "A*", "IDA*", "Beam", "SA", "Tabu", "ACO", "GA", "CP-SAT"],
            }
        )
        snap = ws.receive_json()
        assert snap["level"] == "easy"
        assert snap["board"]["seed"] == 42
        assert len(snap["racers"]) == 10

        ws.send_json({"action": "start"})
        finished = False
        for _ in range(150):
            snap = ws.receive_json()
            if snap["round_finished"]:
                finished = True
                assert len(snap["round_rankings"]) == 10
                assert any(r["solved"] for r in snap["round_rankings"])
                break
        assert finished


def test_race_session_timeout_uses_cpu_not_wall_clock() -> None:
    import time

    from pathfill.web.race_session import RaceSession

    # Use a 1.0s CPU timeout, sleep 1.15s wall-clock while paused/animating,
    # and verify solvers still solve instead of failing with wall-clock time limit.
    session = RaceSession(level="easy", seed=42, rounds=1, timeout=1.0, speed=5)
    session.start()
    session.step()
    session.pause()
    time.sleep(1.15)
    session.set_speed(100)
    session.start()

    for _ in range(500):
        if session.round_finished:
            break
        session.step(max_wall_seconds=0.05)

    assert session.round_finished
    dfs_racer = next(r for r in session.racers if r.algo == "DFS")
    assert dfs_racer.status == "SOLVED"


def test_custom_editor_verify_decode_and_debug_trace() -> None:
    # Known 3x3 board with unique solution
    custom_payload = {
        "h": 3,
        "w": 3,
        "blocked": [4],
        "walls": [[0, 3]],
        "checkpoints": {"0": 1, "5": 2, "3": 3},
    }
    vr = client.post("/api/board/verify", json={"board": custom_payload})
    assert vr.status_code == 200
    vdata = vr.json()
    assert vdata["valid_board"] is True
    assert vdata["solvable"] is True
    assert vdata["unique_solution"] is True
    assert vdata["share_code"]

    # Round-trip decode
    dr = client.post("/api/board/decode", json={"code": vdata["share_code"]})
    assert dr.status_code == 200
    assert dr.json()["unique_solution"] is True

    # Step-by-step pruning debugger trace
    tr = client.post("/api/debug/trace", json={"board": vdata["board"], "max_steps": 150})
    assert tr.status_code == 200
    tdata = tr.json()
    assert tdata["solved"] is True
    assert len(tdata["frames"]) >= 2


def test_daily_challenge_and_submit_validation() -> None:
    d = client.get("/api/daily?date=2026-05-01")
    assert d.status_code == 200
    data = d.json()
    assert data["date"] == "2026-05-01"
    assert data["seed"] == 20260501
    board = data["board"]

    # Solve with DFS and submit valid solution
    sol = client.post("/api/play/solve", json={"board": board, "timeout": 5.0}).json()
    assert sol["solved"] is True

    sub = client.post(
        "/api/daily/submit",
        json={
            "date": "2026-05-01",
            "player_name": "TestRunner",
            "path": sol["path"],
            "elapsed_ms": 12345,
            "moves": len(sol["path"]),
        },
    )
    assert sub.status_code == 200
    assert sub.json()["accepted"] is True
    assert any(e["player"] == "TestRunner" for e in sub.json()["leaderboard"])

    lb = client.get("/api/daily/leaderboard?date=2026-05-01")
    assert lb.status_code == 200
    lb_data = lb.json()
    assert lb_data["date"] == "2026-05-01"
    assert any(e["player"] == "TestRunner" for e in lb_data["leaderboard"])

    empty_lb = client.get("/api/daily/leaderboard?date=2020-01-01")
    assert empty_lb.status_code == 200
    assert empty_lb.json() == {"date": "2020-01-01", "leaderboard": []}


