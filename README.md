# PathFill AI

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI + React](https://img.shields.io/badge/Web%20UI-FastAPI%20%2B%20React-009688)](https://fastapi.tiangolo.com/)
[![Pygame-CE](https://img.shields.io/badge/Desktop%20UI-pygame--ce-2ea44f)](https://pyga.me/)
[![OR-Tools CP-SAT](https://img.shields.io/badge/Solver-OR--Tools%20CP--SAT-4285F4)](https://developers.google.com/optimization)
[![Tests](https://img.shields.io/badge/tests-pytest-brightgreen)](#testing)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**PathFill AI** is an interactive constrained Hamiltonian grid-path puzzle game and a **10-algorithm AI benchmarking arena** (covering **6 search & optimization paradigms**) built in Python with both a modern **FastAPI + React Web UI** and a **Pygame Desktop UI**.

> **Disclaimer:** PathFill AI is inspired by grid path-fill logic puzzles. All puzzles are **100% procedurally generated** with deterministic seeds; this project contains no third-party puzzle data and is **not affiliated with LinkedIn**.

---

## Screenshots

### Interactive Play Mode (Web UI)
*Play interactively with drag/keyboard controls, structural teaching hints, live difficulty scoring, and animated AI auto-solve.*

![PathFill AI Play Mode](assets/play_mode.png)

### 10-Solver AI Race Arena (Web UI)
*Watch up to 10 AI algorithms across 6 paradigms compete side-by-side in lockstep with live metrics, toggleable solver selection (`All 10` / `Core 5` / custom), **ACO pheromone edge heatmap**, **live SA/Tabu/GA energy convergence curves**, speed controls (`1x`–`100x`), and normalized `0–100` scoring.*

![PathFill AI 10-Solver Race Mode](assets/race_mode.png)

### Algorithm Explainability, Custom Editor & Gamification

| Step-by-Step Pruning Debugger | Custom Level Editor & Shareable Links |
|---|---|
| ![Pruning Debugger](assets/debugger_mode.png) | ![Custom Level Editor](assets/editor_mode.png) |

| Daily Challenge & Leaderboard | Human vs AI Live Duel |
|---|---|
| ![Daily Challenge](assets/daily_mode.png) | ![Human vs AI](assets/vs_ai_mode.png) |

---

## Table of Contents

- [Overview & Puzzle Rules](#overview--puzzle-rules)
- [Key Features](#key-features)
- [Architecture & Three-Layer Constraint Guard](#architecture--three-layer-constraint-guard)
- [10 AI Algorithms Across 6 Paradigms](#10-ai-algorithms-across-6-paradigms)
- [AI Race Scoring Formula](#ai-race-scoring-formula)
- [Benchmark Results](#benchmark-results)
- [Installation](#installation)
- [Quick Start & CLI Usage](#quick-start--cli-usage)
- [Controls & Shortcuts](#controls--shortcuts)
- [Testing](#testing)
- [Project Structure](#project-structure)
- [Roadmap](#roadmap)
- [License](#license)

---

## Overview & Puzzle Rules

Given an $H \times W$ grid with obstacles, inter-cell walls, and numbered checkpoints $1 \dots K$, find a path satisfying **six hard constraints**:

1. **Orthogonal adjacency:** Each step moves to a horizontally or vertically adjacent cell.
2. **No obstacles:** Blocked cells cannot be entered.
3. **No wall crossing:** Steps cannot cross a wall between two adjacent cells.
4. **Full single-visit coverage:** Every non-blocked cell is visited **exactly once** (Hamiltonian path).
5. **Fixed endpoints:** The path starts at checkpoint `1` and ends at checkpoint `K`.
6. **Ordered checkpoints:** Checkpoints must be visited in strictly ascending order $1, 2, \dots, K$.

---

## Key Features

- **Procedural Level Generator (`Easy` $\to$ `Insane` + `Custom`):** Solution-first generation (snake/Warnsdorff DFS + Pósa/backbite rotations) with deterministic `seed` reproducibility, checkerboard parity checks, and uniqueness verification for Easy/Medium boards.
- **Zero-Violation Hard-Constraint Architecture:** A three-layer defense (`legal_moves` $\to$ `ConstraintGuard` $\to$ independent `validate_path`) guarantees that AI solvers never violate hard rules.
- **10 AI Solvers Across 6 Paradigms on a Unified Generator Protocol:** `DFS`, `BFS`, `A*`, `IDA*`, `Beam`, `SA`, `Tabu`, `ACO`, `GA`, and `CP-SAT` emit `StepEvent` streams for lockstep animation without multithreading contention.
- **Modern Web UI (FastAPI + WebSockets + React/Vite):** Default launch mode featuring 6 interactive tabs:
  - **Play Mode:** Drag & click / keyboard play, Undo, Clear, structural teaching Hint, animated AI Solve, Light/Dark theme.
  - **10-Solver AI Race:** Lockstep comparison with interactive solver selector (`All 10` / `Core 5` / custom), live **ACO Pheromone Heatmap**, and **live Energy Convergence Curves** for `SA`, `Tabu`, and `GA`.
  - **Human vs AI (`Vs AI`):** Race side-by-side on the exact same board against any of the 10 AI solvers with configurable AI pace (`Relaxed` / `Balanced` / `Fast`).
  - **Daily Challenge (`Daily`):** Deterministic daily puzzle (`seed = YYYYMMDD`) with local win-streak tracking and server-validated daily leaderboard.
  - **Custom Level Editor (`Editor`):** Draw custom `4×4`–`10×10` grids with checkpoints, obstacles, and walls; verify solvability & unique solution (`count_solutions`); generate shareable `/?puzzle=...` URLs/codes; or launch straight into Play / 10-AI Race.
  - **Step-by-Step Pruning Debugger (`Debugger`):** Inspect every DFS step, backtrack, and pruning decision directly on the grid (highlighting dead-ends, disconnected components, checkerboard parity mismatches, and checkpoint bounds).
- **Desktop Pygame UI, Headless CLI & Docker Ready:** Full offline Pygame Play/Race screens, terminal headless racing, automated CSV + Matplotlib benchmarking, and multi-stage `Dockerfile` for one-command deployment.

---

## Architecture & Three-Layer Constraint Guard

`core/` has **zero dependency on any UI**, allowing all 10 solvers to run identically across the Web server, Pygame desktop app, CLI, benchmark runner, and test suite.

```mermaid
flowchart LR
    GEN[Generator\nhamilton / level_gen] --> BOARD[core.Board\nBitmask + Adjacency]
    BOARD --> SOLVERS[10 AI Solvers\n6 Paradigms]
    RULES[core.rules\nSingle Source of Truth] --> SOLVERS
    SOLVERS -->|StepEvent stream| GUARD[core.ConstraintGuard\nLayer 2 Runtime Check]
    GUARD -->|Final path| VAL[rules.validate_path\nLayer 3 Independent Check]
    GUARD --> WEB[Web UI\nFastAPI + WebSocket + React]
    GUARD --> UI[Desktop UI\nPygame Play & Race]
    GUARD --> BENCH[Analysis & Benchmark\nScoring + CSV + Charts]
```

### Three-Layer Hard-Constraint Protection

| Layer | Component | Responsibility |
|---|---|---|
| **Layer 1 (By Construction)** | `rules.legal_moves(board, pos, mask)` | Single source of truth for prefix move generation. Filters obstacles, walls, visited cells, out-of-order checkpoints, and premature goal entry. |
| **Layer 2 (Runtime Guard)** | `core.ConstraintGuard` | Wraps every solver generator and validates every emitted `StepEvent` (`prefix` mode for `DFS`/`BFS`/`A*`/`IDA*`/`Beam`/`ACO`; `hamilton` mode for `SA`/`Tabu`/`GA`/`CP-SAT`). Any violation immediately disqualifies the solver (`score = 0`). |
| **Layer 3 (Independent Final Check)** | `rules.validate_path(board, path)` | Independently checks all 6 hard rules directly from grid coordinates without calling `legal_moves` or `board.adj`. |

---

## 10 AI Algorithms Across 6 Paradigms

All prefix-based solvers share `solvers/pruning.py` (bitmask flood-fill connectivity, dead-end & forced-move detection, checkerboard parity, checkpoint Manhattan bounds, and Warnsdorff move ordering).

| Paradigm | Algorithm | Mode | Determinism | Key Mechanism |
|---|---|---|---|---|
| **1. Uninformed Search** | **DFS** | Prefix | Deterministic | Explicit stack, forced-move propagation, Warnsdorff ordering, $O(N)$ memory |
| | **BFS** | Prefix | Deterministic | Level-order FIFO queue + `(pos, mask)` visited map with strict memory cap |
| **2. Informed / Heuristic Search** | **A\*** | Prefix | Deterministic | Priority queue on $f = g + h$ ($h = \text{rem} + w_1 \cdot \text{dead\_ends} + w_2 \cdot d_{\text{Manhattan}}$)* |
| | **IDA\*** | Prefix | Deterministic | Iterative deepening on $f$-threshold — pairs A\* heuristic with $O(N)$ stack memory |
| | **Beam** | Prefix | Deterministic | Level-by-level search retaining top `beam_width=64` heuristic states per depth |
| **3. Single-Solution Local Search** | **SA** | Hamiltonian | Stochastic | Pósa/backbite rotations + subpath rerouting; escapes local minima via cooling schedule $T$ |
| | **Tabu** | Hamiltonian | Stochastic | Pósa/backbite neighborhood search with FIFO tabu list, aspiration criterion & restarts |
| **4. Swarm Intelligence** | **ACO** | Prefix | Stochastic | MAX-MIN Ant System building legal prefixes with pheromone $\tau^\alpha$ & heuristic $\eta^\beta$ |
| **5. Evolutionary Computation** | **GA** | Hamiltonian | Stochastic | Population of valid Hamiltonian paths with elitism, tournament selection & Pósa mutation |
| **6. Constraint Programming / SAT** | **CP-SAT** | Hamiltonian | Deterministic | Google OR-Tools `AddCircuit` + checkpoint position ordering (`num_search_workers=1`) |

*\*Note on A\* / IDA\*: Because every valid Hamiltonian path has identical length ($\text{free\_cells} - 1$), $g + \text{rem}$ is constant and the dead-end/checkpoint terms are non-admissible. In this domain, they operate as weighted heuristic-guided searches with Warnsdorff tie-breaking.*

---

## AI Race Scoring Formula

Each board awards up to **100 points** per solver, normalized against the best valid solver on that board (`analysis/scoring.py`):

| Component | Max Points | Formula |
|---|---:|---|
| **Correctness** | 50 | `50` if a valid solution is found, else `0` |
| **Speed** | 20 | `20 * (t_min / t)` (pure per-solver CPU time, solved only) |
| **Search Efficiency** | 15 | `15 * (nodes_min / nodes)` (solved only) |
| **Memory** | 5 | `5 * (mem_min / mem)` (solved only) |
| **Reliability** | 10 | `10` if `violations == 0`; **any hard violation forces total score = `0`** |

If a solver **does not finish** within budget (with `0` violations), it receives a capped progress score:

$$\text{Score}_{\text{progress}} = \min\!\left(30,\; 30 \times \frac{\text{best\_coverage}}{\text{free\_cells}} \times \frac{\text{best\_checkpoints}}{K}\right)$$

---

## Benchmark Results

Results across **40 procedural boards** (`5×5`, `7×7`, `9×9`, `11×11` — 10 deterministic seeds per size, `timeout = 3.0s`, stochastic solvers averaged over 2 runs):

| Rank | Algorithm | Solve Rate | Median CPU (ms) | Median Nodes | Median Mem States | Hard Violations | Total Race Score |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | **CP-SAT** | 100.0% | 34.45 | 1.0 | 207.0 | **0** | **3,249.6** |
| 2 | **DFS** | 100.0% | 13.73 | 76.5 | 61.0 | **0** | **3,027.0** |
| 3 | **SA** | 100.0% | 41.79 | 1,654.5 | 2.0 | **0** | **2,900.1** |
| 4 | **Beam** | 100.0% | 23.00 | 91.5 | 5.0 | **0** | **2,851.4** |
| 5 | **BFS** | 100.0% | 18.46 | 87.0 | 87.0 | **0** | **2,815.0** |
| 6 | **ACO** | 92.5% | 13.99 | 86.0 | 149.0 | **0** | **2,789.0** |
| 7 | **Tabu** | 100.0% | 63.34 | 2,064.5 | 10.5 | **0** | **2,782.6** |
| 8 | **A\*** | 100.0% | 25.13 | 82.5 | 82.5 | **0** | **2,771.9** |
| 9 | **GA** | 100.0% | 94.59 | 962.5 | 24.0 | **0** | **2,616.0** |
| 10 | **IDA\*** | 97.5% | 49.40 | 232.0 | 61.0 | **0** | **2,574.9** |

| Solve Rate by Grid Size | Median CPU Time (Log Scale) |
|---|---|
| ![Solve Rate](assets/solve_rate_by_size.png) | ![Median Time](assets/median_time_by_size.png) |

| Expanded Nodes & Memory States | Cumulative AI Race Score |
|---|---|
| ![Nodes and Memory](assets/nodes_and_memory_by_size.png) | ![Total Race Score](assets/total_race_score.png) |

Reproduce or customize the benchmark at any time with:

```bash
python -m pathfill bench --sizes 5 7 9 11 --per-size 20 --timeout 5.0
```

Outputs are written to `benchmarks/results/` (`benchmark.csv` and the 4 PNG charts).

---

## Installation

Requires **Python 3.11+** (and **Node.js 18+** only if you want to modify/rebuild the React frontend).

```bash
# 1. Create and activate a virtual environment
python -m venv .venv

# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate

# 2. Install Python dependencies and package in editable mode
python -m pip install -r requirements.txt
python -m pip install -e . --no-deps --no-build-isolation

# 3. (Optional) Build the React Web UI if web/dist is not present
cd web && npm install && npm run build && cd ..
```

---

## Quick Start & CLI Usage

```bash
# Launch the modern Web UI (default — opens http://127.0.0.1:8000)
python -m pathfill
python -m pathfill web --port 8000 --no-browser

# Desktop Pygame Play mode (human + hints + AI auto-solve)
python -m pathfill play --level easy
python -m pathfill play --level medium --seed 42

# Desktop Pygame AI Race mode
python -m pathfill race --level hard --seed 42
python -m pathfill race --level expert --rounds 5

# Headless 10-solver AI Race in terminal (exact CPU metrics)
python -m pathfill race --level medium --seed 42 --rounds 3 --headless

# Inspect a generated board & its difficulty metrics
python -m pathfill inspect --level medium --seed 42

# Run headless benchmark and generate CSV + PNG charts
python -m pathfill bench --sizes 5 7 9 11 --per-size 10 --timeout 3.0
```

**Frontend hot-reload development:**
```bash
# Terminal 1: FastAPI backend on :8000
python -m pathfill web --no-browser

# Terminal 2: Vite dev server on :5173 (proxies /api and /ws to :8000)
cd web && npm run dev
```

**Run or Deploy with Docker:**
```bash
# Build the multi-stage image (Node frontend + Python FastAPI runtime)
docker build -t pathfill-ai .

# Run locally on http://127.0.0.1:8000
docker run --rm -p 8000:8000 pathfill-ai
```
*(The container respects the `PORT` environment variable automatically for one-click cloud deployments on Render, Railway, or Hugging Face Spaces.)*

---

## Controls & Shortcuts

### Play Mode (Web & Pygame)
- **Left-click & drag** (or **Arrow keys / WASD**): Extend or backtrack the path.
- **`Z` / `Backspace`**: Undo last move.
- **`C`**: Clear path back to checkpoint `1`.
- **`H`**: Show a Hint with a short structural explanation.
- **`S`**: Watch the AI solve the current board.
- **`N`**: Generate a new board at the current difficulty.
- **`Esc`** *(Pygame)*: Return to Main Menu.

### AI Race Mode (Web & Pygame)
- **Solver Selector Bar** *(Web)*: Toggle individual solvers or switch between `All 10` and `Core 5`.
- **`Space`** *(Pygame)* / **Start Race** *(Web)*: Start / Pause / Advance to next round.
- **`G`** / **Generate**: Generate a new random board.
- **`R`** / **Reset**: Reset current round with the same seed.
- **Toolbar buttons**: Switch difficulty (`Easy`–`Insane`), animation speed (`1x`, `5x`, `25x`, `100x`), and `Best of 1 / 3 / 5`.

---

## Testing

Run the full test suite (rules, guard, generator, all 10 solvers, zero-violation invariant, scoring, difficulty, CLI, benchmark, headless Pygame UI smoke tests, and FastAPI/WebSocket integration tests):

```bash
python -m pytest -v
```

---

## Project Structure

```text
pathfill-ai/
├── Dockerfile                # Multi-stage Node + Python production container
├── .dockerignore
├── LICENSE
├── README.md
├── pyproject.toml
├── requirements.txt
├── assets/                   # UI screenshots & benchmark charts for documentation
├── src/pathfill/
│   ├── __main__.py
│   ├── cli.py                # CLI entry point (`python -m pathfill ...`)
│   ├── core/
│   │   ├── board.py          # Immutable Board, bitmask & adjacency cache
│   │   ├── rules.py          # Single source of truth + independent validator
│   │   └── guard.py          # Layer-2 ConstraintGuard
│   ├── generator/
│   │   ├── presets.py        # Easy -> Insane + Custom difficulty configs
│   │   ├── hamilton.py       # Snake, Warnsdorff DFS & Posa/backbite rotations
│   │   └── level_gen.py      # Solution-first level generator + uniqueness check
│   ├── solvers/
│   │   ├── base.py           # Solver protocol, StepEvent, Budget, SolverResult
│   │   ├── pruning.py        # Flood-fill, dead-end, parity, forced moves, Warnsdorff
│   │   ├── dfs.py            # DFS + pruning + solution counter
│   │   ├── bfs.py            # BFS + pruning + memory cap
│   │   ├── astar.py          # Weighted Best-First / A*
│   │   ├── idastar.py        # Iterative Deepening A* (O(N) memory)
│   │   ├── beam.py           # Bounded-width Beam Search
│   │   ├── sa.py             # Simulated Annealing (Posa rotations)
│   │   ├── tabu.py           # Tabu Search (Posa rotations + FIFO tabu list)
│   │   ├── aco.py            # Ant Colony Optimization (MAX-MIN)
│   │   ├── ga.py             # Genetic Algorithm (valid Hamiltonian population)
│   │   ├── cpsat.py          # OR-Tools CP-SAT (AddCircuit + checkpoint order)
│   │   └── runner.py         # Guarded headless runner with pure CPU timing
│   ├── analysis/
│   │   ├── scoring.py        # 0-100 AI Race scoring & Best-of-N aggregation
│   │   └── difficulty.py     # Instrumented DFS difficulty analyzer
│   ├── web/
│   │   ├── server.py         # FastAPI REST + WebSocket backend & SPA hosting
│   │   ├── features.py       # Custom editor verify/decode, pruning debugger & daily challenge
│   │   ├── race_session.py   # Multi-solver lockstep WebSocket race manager
│   │   └── serializers.py    # Board, hint, and score JSON serializers
│   └── ui/
│       ├── widgets.py        # Theme, Button widget & shared Board renderer
│       ├── play_screen.py    # Interactive Human Play screen (Pygame)
│       ├── race_screen.py    # Dynamic multi-panel AI Race screen (Pygame)
│       └── app.py            # Main Menu & Pygame window loop
├── web/                      # React 19 + TypeScript + Tailwind + Vite frontend
├── benchmarks/
│   ├── run_benchmark.py      # Headless 10-solver benchmark & chart generator
│   └── results/
└── tests/
    ├── test_rules_and_guard.py
    ├── test_generator_and_dfs.py
    ├── test_solvers_and_invariant.py
    ├── test_scoring_and_difficulty.py
    ├── test_ui_smoke.py
    └── test_web_api.py
```

---

## Roadmap

- Exportable CSV/JSON race telemetry and interactive multi-board benchmark runner directly inside the Web UI.
- Cloud database backend (e.g., PostgreSQL / Supabase) for global Daily Challenge leaderboards.
- Experimental Monte Carlo Tree Search (`MCTS`) and Reinforcement Learning / GNN solvers.

---

## License

This project is licensed under the **MIT License** — see [LICENSE](LICENSE) for details.
