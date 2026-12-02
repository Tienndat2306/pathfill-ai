import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  FastForward,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
  ShieldCheck,
  Trophy,
} from "lucide-react";
import { buildWsUrl } from "../api";
import type { BoardData, LevelName, PresetInfo, RaceSnapshot, RacerState } from "../types";
import { ALGO_GRADIENTS, DEFAULT_PLAY_GRADIENT, ZipBoard } from "./ZipBoard";

interface RaceViewProps {
  presets: PresetInfo[];
  initialLevel?: LevelName;
  customBoard?: BoardData | null;
}

const SPEED_OPTIONS = [1, 5, 25, 100];
const ROUND_OPTIONS = [1, 3, 5];
const CORE_ALGOS = ["DFS", "BFS", "A*", "SA", "ACO"];
const ENERGY_ALGOS = new Set(["SA", "Tabu", "GA"]);

interface EnergyPoint {
  cur: number;
  best: number;
}

const EnergySparkline: React.FC<{ points: EnergyPoint[]; color: string }> = ({ points, color }) => {
  if (points.length < 2) return null;
  const w = 220;
  const h = 42;
  const maxE = Math.max(1, ...points.map((p) => Math.max(p.cur, p.best)));
  const toX = (i: number) => (i / Math.max(1, points.length - 1)) * (w - 4) + 2;
  const toY = (val: number) => h - 3 - (Math.max(0, val) / maxE) * (h - 6);
  const curPts = points.map((p, i) => `${toX(i).toFixed(1)},${toY(p.cur).toFixed(1)}`).join(" ");
  const bestPts = points.map((p, i) => `${toX(i).toFixed(1)},${toY(p.best).toFixed(1)}`).join(" ");
  const last = points[points.length - 1];

  return (
    <div className="mt-2 pt-2 border-t border-border/60">
      <div className="flex items-center justify-between text-[10px] font-mono text-muted-foreground mb-1">
        <span>Energy Curve (E → 0)</span>
        <span className="tabular-nums">
          cur {last.cur.toFixed(1)} · best <strong className="text-foreground">{last.best.toFixed(1)}</strong>
        </span>
      </div>
      <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-[42px] rounded bg-secondary/40">
        <line x1="0" y1={h - 3} x2={w} y2={h - 3} stroke="currentColor" strokeOpacity="0.15" strokeDasharray="3 3" />
        <polyline fill="none" stroke={color} strokeOpacity="0.35" strokeWidth="1.25" points={curPts} />
        <polyline fill="none" stroke={color} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" points={bestPts} />
      </svg>
    </div>
  );
};

function formatExtra(racer: RacerState): string {
  const ex = racer.extra || {};
  if (racer.algo === "SA" && ex.T !== undefined) {
    return `T=${Number(ex.T).toFixed(2)}  E=${Number(ex.best_E ?? 0).toFixed(1)}`;
  }
  if (racer.algo === "Tabu" && ex.best_E !== undefined) {
    return `E=${Number(ex.best_E).toFixed(1)}  Tabu=${ex.tabu_size ?? 0}`;
  }
  if ((racer.algo === "ACO" || racer.algo === "GA") && ex.generation !== undefined) {
    return `Gen=${ex.generation}${ex.best_E !== undefined ? `  E=${Number(ex.best_E).toFixed(1)}` : ""}`;
  }
  if (racer.algo === "A*" && ex.open_size !== undefined) {
    return `Open=${ex.open_size}  Cls=${ex.closed_size ?? 0}`;
  }
  if (racer.algo === "IDA*" && ex.bound !== undefined) {
    return `Bnd=${Number(ex.bound).toFixed(1)}  It=${ex.iterations ?? 0}`;
  }
  if (racer.algo === "Beam" && ex.beam_width !== undefined) {
    return `Beam=${ex.beam_width}  D=${ex.depth ?? 0}`;
  }
  if (racer.algo === "CP-SAT" && ex.status !== undefined) {
    return `${ex.status}  Br=${ex.branches ?? 0}`;
  }
  if (racer.algo === "BFS" && ex.queue_size !== undefined) {
    return `Queue=${ex.queue_size}`;
  }
  return racer.reason ? racer.reason : "Ready";
}

export const RaceView: React.FC<RaceViewProps> = ({
  presets,
  initialLevel = "medium",
  customBoard = null,
}) => {
  const [race, setRace] = useState<RaceSnapshot | null>(null);
  const [board, setBoard] = useState<BoardData | null>(null);
  const [connected, setConnected] = useState(false);
  const [pendingLevel, setPendingLevel] = useState<LevelName>(initialLevel);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [showHeatmap, setShowHeatmap] = useState(true);
  const [energyHistory, setEnergyHistory] = useState<Record<string, EnergyPoint[]>>({});

  const wsRef = useRef<WebSocket | null>(null);

  const sendCmd = useCallback((payload: Record<string, unknown>, busyLabel?: string) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      if (busyLabel) setBusyAction(busyLabel);
      ws.send(JSON.stringify(payload));
    }
  }, []);

  useEffect(() => {
    const ws = new WebSocket(buildWsUrl("/ws/race"));
    wsRef.current = ws;

    ws.onopen = () => {
      setConnected(true);
      if (customBoard) {
        setBusyAction("Loading custom puzzle...");
        ws.send(
          JSON.stringify({
            action: "init_custom",
            board: customBoard,
            speed: 5,
            timeout: 10.0,
          })
        );
      } else if (initialLevel !== "medium") {
        setBusyAction(`Generating ${initialLevel}...`);
        ws.send(
          JSON.stringify({
            action: "init",
            level: initialLevel,
            rounds: 1,
            timeout: 10.0,
            speed: 5,
          })
        );
      }
    };

    ws.onmessage = (ev) => {
      const data = JSON.parse(ev.data) as RaceSnapshot;
      if (data.type === "race_state") {
        setRace(data);
        setPendingLevel(data.level);
        if (data.board) {
          setBoard(data.board);
          setBusyAction(null);
          setEnergyHistory({});
        }
        setEnergyHistory((prev) => {
          let changed = false;
          const next = { ...prev };
          for (const r of data.racers) {
            if (!ENERGY_ALGOS.has(r.algo)) continue;
            const ex = r.extra || {};
            const bestRaw = ex.best_E;
            if (typeof bestRaw !== "number") continue;
            const curRaw = typeof ex.E === "number" ? ex.E : bestRaw;
            const arr = next[r.algo] ? [...next[r.algo]] : [];
            const last = arr[arr.length - 1];
            if (!last || last.cur !== curRaw || last.best !== bestRaw) {
              arr.push({ cur: curRaw, best: bestRaw });
              if (arr.length > 80) arr.shift();
              next[r.algo] = arr;
              changed = true;
            }
          }
          return changed ? next : prev;
        });
      }
    };

    ws.onclose = () => {
      setConnected(false);
      setBusyAction(null);
    };
    ws.onerror = () => {
      setConnected(false);
      setBusyAction(null);
    };

    return () => {
      ws.close();
      wsRef.current = null;
    };
  }, [initialLevel, customBoard]);

  const miniCellSize = useMemo(() => {
    if (!board) return 28;
    const maxDim = Math.max(board.h, board.w);
    return Math.max(15, Math.min(34, Math.floor(210 / maxDim)));
  }, [board]);

  const startLabel = useMemo(() => {
    if (!race) return "Start Race";
    if (race.running) return "Pause";
    if (race.round_finished && race.current_round < race.total_rounds) return "Next Round";
    if (race.round_finished) return "Replay Series";
    return "Start Race";
  }, [race]);

  const handleToggleStart = () => {
    if (!race) return;
    if (race.running) {
      sendCmd({ action: "pause" });
    } else {
      sendCmd({ action: "start" });
    }
  };

  const handleCycleSpeed = () => {
    if (!race) return;
    const idx = SPEED_OPTIONS.indexOf(race.speed);
    const next = SPEED_OPTIONS[(idx + 1) % SPEED_OPTIONS.length];
    sendCmd({ action: "set_speed", speed: next });
  };

  const handleCycleRounds = () => {
    if (!race) return;
    const idx = ROUND_OPTIONS.indexOf(race.total_rounds);
    const next = ROUND_OPTIONS[(idx + 1) % ROUND_OPTIONS.length];
    sendCmd({ action: "set_rounds", rounds: next });
  };

  return (
    <section className="flex-1 w-full max-w-7xl mx-auto px-4 sm:px-6 pt-4 pb-10 animate-slide-up">
      {/* Control Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 mb-5 p-3 rounded-xl bg-card border border-border shadow-sm">
        {/* Level selector */}
        <div className="flex items-center gap-1.5 flex-wrap">
          {presets.map((p) => {
            const active = pendingLevel === p.name;
            return (
              <button
                key={p.name}
                type="button"
                disabled={!connected || busyAction !== null}
                onClick={() => {
                  setPendingLevel(p.name);
                  sendCmd(
                    {
                      action: "init",
                      level: p.name,
                      rounds: race?.total_rounds ?? 1,
                      timeout: race?.timeout ?? 10.0,
                      speed: race?.speed ?? 5,
                    },
                    `Generating ${p.label} (${p.h}×${p.w})...`
                  );
                }}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-all disabled:opacity-60 ${
                  active
                    ? "bg-primary text-primary-foreground shadow-sm"
                    : "bg-secondary/70 text-muted-foreground hover:text-foreground hover:bg-secondary"
                }`}
              >
                {p.label} <span className="opacity-70">{p.h}×{p.w}</span>
              </button>
            );
          })}
          {busyAction && (
            <span className="inline-flex items-center gap-1.5 ml-1 px-2.5 py-1 rounded-full bg-primary/10 text-primary text-xs font-semibold">
              <RefreshCw className="w-3 h-3 animate-spin" />
              {busyAction}
            </span>
          )}
        </div>

        {/* Race Controls */}
        <div className="flex items-center gap-2 flex-wrap">
          <button
            type="button"
            disabled={!connected || busyAction !== null}
            onClick={handleToggleStart}
            className={`inline-flex items-center gap-1.5 px-4 py-1.5 rounded-lg text-xs sm:text-sm font-semibold transition-all shadow-sm active:scale-[0.98] disabled:opacity-50 ${
              race?.running
                ? "bg-amber-500 text-white hover:bg-amber-600"
                : "bg-emerald-600 text-white hover:bg-emerald-700"
            }`}
          >
            {race?.running ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4" />}
            {startLabel}
          </button>

          <button
            type="button"
            disabled={!connected || busyAction !== null}
            onClick={() => sendCmd({ action: "generate" }, "Generating new board...")}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border bg-card text-foreground text-xs sm:text-sm font-medium hover:bg-secondary disabled:opacity-50 transition-colors"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${busyAction ? "animate-spin" : ""}`} />
            Generate
          </button>

          <button
            type="button"
            disabled={!connected || busyAction !== null}
            onClick={() => sendCmd({ action: "reset" }, "Resetting board...")}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border bg-card text-foreground text-xs sm:text-sm font-medium hover:bg-secondary disabled:opacity-50 transition-colors"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            Reset
          </button>

          <button
            type="button"
            disabled={!connected}
            onClick={handleCycleSpeed}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-500/10 border border-amber-500/30 text-amber-700 dark:text-amber-300 text-xs sm:text-sm font-semibold hover:bg-amber-500/20 transition-colors tabular-nums"
          >
            <FastForward className="w-3.5 h-3.5" />
            {race?.speed ?? 5}x
          </button>

          <button
            type="button"
            disabled={!connected}
            onClick={handleCycleRounds}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-primary/10 border border-primary/30 text-primary text-xs sm:text-sm font-semibold hover:bg-primary/20 transition-colors tabular-nums"
          >
            Best of {race?.total_rounds ?? 1}
          </button>
        </div>
      </div>

      {/* Algorithm Selector Bar */}
      {race?.available_algos && race.available_algos.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2 mb-4 px-3 py-2 rounded-xl bg-card/80 border border-border">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[11px] font-semibold uppercase tracking-wide text-muted-foreground mr-1">
              Solvers ({race.selected_algos?.length ?? race.racers.length}/{race.available_algos.length}):
            </span>
            {race.available_algos.map((algo) => {
              const selected = race.selected_algos ?? race.racers.map((r) => r.algo);
              const isOn = selected.includes(algo);
              const grad = ALGO_GRADIENTS[algo] ?? DEFAULT_PLAY_GRADIENT;
              return (
                <button
                  key={algo}
                  type="button"
                  disabled={!connected || busyAction !== null}
                  onClick={() => {
                    const next = isOn
                      ? selected.filter((a) => a !== algo)
                      : [...selected, algo];
                    if (next.length === 0) return;
                    sendCmd({ action: "set_algos", algos: next }, "Updating solvers...");
                  }}
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-semibold border transition-all disabled:opacity-60 ${
                    isOn
                      ? "bg-secondary text-foreground border-border shadow-xs"
                      : "bg-transparent text-muted-foreground/60 border-transparent hover:border-border/60 hover:text-muted-foreground"
                  }`}
                >
                  <span
                    className="w-2 h-2 rounded-full"
                    style={{
                      background: isOn
                        ? `linear-gradient(135deg, ${grad.from}, ${grad.to})`
                        : "rgba(148, 163, 184, 0.4)",
                    }}
                  />
                  {algo}
                </button>
              );
            })}
          </div>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              disabled={!connected || busyAction !== null}
              onClick={() =>
                sendCmd({ action: "set_algos", algos: race.available_algos }, "Selecting all solvers...")
              }
              className="px-2 py-1 rounded-md text-[11px] font-semibold bg-primary/10 text-primary hover:bg-primary/20 transition-colors disabled:opacity-60"
            >
              All {race.available_algos.length}
            </button>
            <button
              type="button"
              disabled={!connected || busyAction !== null}
              onClick={() => sendCmd({ action: "set_algos", algos: CORE_ALGOS }, "Selecting core 5...")}
              className="px-2 py-1 rounded-md text-[11px] font-semibold bg-secondary text-muted-foreground hover:text-foreground transition-colors disabled:opacity-60"
            >
              Core 5
            </button>
          </div>
        </div>
      )}

      {/* Dynamic Grid: Selected Solver Panels + 1 Leaderboard Panel */}
      {!race || !board ? (
        <div className="flex items-center justify-center py-24 text-muted-foreground gap-2">
          <RefreshCw className="w-5 h-5 animate-spin text-primary" />
          <span className="text-sm font-medium">Connecting to AI Race arena...</span>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {race.racers.map((racer) => {
            const grad = ALGO_GRADIENTS[racer.algo] ?? DEFAULT_PLAY_GRADIENT;
            const pct = Math.min(
              100,
              Math.round((racer.best_coverage / Math.max(1, board.free_cells)) * 100)
            );
            const borderClass =
              racer.status === "SOLVED"
                ? "border-emerald-500/60 ring-1 ring-emerald-500/30"
                : racer.status === "FAILED"
                ? "border-coral-500/50"
                : "border-border";

            const badgeClass =
              racer.status === "SOLVED"
                ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300"
                : racer.status === "FAILED"
                ? "bg-coral-500/15 text-coral-700 dark:text-coral-200"
                : racer.status === "RUNNING"
                ? "bg-amber-500/15 text-amber-700 dark:text-amber-300"
                : "bg-secondary text-muted-foreground";

            return (
              <div
                key={racer.algo}
                className={`flex flex-col rounded-xl bg-card border p-3.5 shadow-sm transition-all ${borderClass}`}
              >
                {/* Header */}
                <div className="flex items-center justify-between mb-2.5">
                  <div className="flex items-center gap-2">
                    <span
                      className="w-2.5 h-2.5 rounded-full"
                      style={{ backgroundColor: grad.from }}
                    />
                    <h3 className="font-bold text-base tracking-tight">{racer.algo}</h3>
                    {racer.algo === "ACO" && (
                      <button
                        type="button"
                        onClick={() => setShowHeatmap((v) => !v)}
                        className={`px-1.5 py-0.5 rounded text-[10px] font-semibold border transition-colors ${
                          showHeatmap
                            ? "bg-pink-500/15 text-pink-600 dark:text-pink-300 border-pink-500/30"
                            : "bg-secondary text-muted-foreground border-transparent"
                        }`}
                        title="Toggle ACO pheromone edge heatmap"
                      >
                        Heatmap {showHeatmap ? "ON" : "OFF"}
                      </button>
                    )}
                  </div>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[11px] font-bold uppercase tracking-wide ${badgeClass}`}
                    title={racer.reason || racer.status}
                  >
                    {racer.status === "FAILED" && racer.reason
                      ? `FAILED · ${racer.reason}`
                      : racer.status}
                  </span>
                </div>

                {/* Mini Board */}
                <div className="flex items-center justify-center py-1">
                  <ZipBoard
                    board={board}
                    path={racer.path}
                    cellSize={miniCellSize}
                    interactive={false}
                    solved={racer.status === "SOLVED"}
                    gradient={grad}
                    showHeadPulse={racer.status === "RUNNING"}
                    pheromones={
                      racer.algo === "ACO" && showHeatmap && Array.isArray(racer.extra?.pheromones)
                        ? (racer.extra.pheromones as [number, number, number][])
                        : undefined
                    }
                  />
                </div>

                {/* Coverage bar */}
                <div className="mt-3 mb-2">
                  <div className="h-1.5 w-full rounded-full bg-secondary overflow-hidden">
                    <div
                      className="h-full rounded-full transition-all duration-150"
                      style={{
                        width: `${pct}%`,
                        background: `linear-gradient(90deg, ${grad.from}, ${grad.to})`,
                      }}
                    />
                  </div>
                </div>

                {/* Metrics grid */}
                <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-[12px] font-mono text-muted-foreground">
                  <div className="flex justify-between">
                    <span>CPU</span>
                    <strong className="text-foreground tabular-nums">
                      {racer.cpu_ms.toFixed(1)}ms
                    </strong>
                  </div>
                  <div className="flex justify-between">
                    <span>Nodes</span>
                    <strong className="text-foreground tabular-nums">
                      {racer.nodes.toLocaleString()}
                    </strong>
                  </div>
                  <div className="flex justify-between">
                    <span>Mem</span>
                    <strong className="text-foreground tabular-nums">
                      {racer.memory_states.toLocaleString()}
                    </strong>
                  </div>
                  <div className="flex justify-between">
                    <span>BT/Rst</span>
                    <strong className="text-foreground tabular-nums">
                      {racer.backtracks.toLocaleString()}
                    </strong>
                  </div>
                  <div className="flex justify-between">
                    <span>Cov</span>
                    <strong className="text-foreground tabular-nums">
                      {racer.best_coverage}/{board.free_cells}
                    </strong>
                  </div>
                  <div className="flex justify-between">
                    <span>CP / Viol</span>
                    <strong
                      className={`tabular-nums ${
                        racer.violations > 0 ? "text-coral-600" : "text-foreground"
                      }`}
                    >
                      {racer.best_checkpoints}/{board.num_checkpoints} · {racer.violations}
                    </strong>
                  </div>
                </div>

                <div className="mt-2 pt-1.5 border-t border-border/70 text-[11px] font-mono text-muted-foreground truncate">
                  {formatExtra(racer)}
                </div>

                {ENERGY_ALGOS.has(racer.algo) && (
                  <EnergySparkline points={energyHistory[racer.algo] ?? []} color={grad.from} />
                )}
              </div>
            );
          })}

          {/* 6th Panel: Live Leaderboard */}
          <div className="flex flex-col rounded-xl bg-card border border-border p-4 shadow-sm">
            <div className="flex items-center justify-between mb-1">
              <div className="flex items-center gap-2">
                <Trophy className="w-4 h-4 text-accent" />
                <h3 className="font-bold text-base">Leaderboard</h3>
              </div>
              <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-secondary text-muted-foreground tabular-nums">
                Round {race.current_round}/{race.total_rounds}
              </span>
            </div>

            <p className="text-xs text-muted-foreground font-mono mb-3">
              {race.level.toUpperCase()} ({board.h}×{board.w}) · Seed #{board.seed}
            </p>

            {race.round_rankings.length > 0 ? (
              <div className="space-y-3 flex-1">
                <div className="overflow-hidden rounded-lg border border-border">
                  <table className="w-full text-xs font-mono">
                    <thead className="bg-secondary/70 text-muted-foreground">
                      <tr>
                        <th className="py-1.5 px-2 text-left">#</th>
                        <th className="py-1.5 px-2 text-left">Algo</th>
                        <th className="py-1.5 px-2 text-right">Score</th>
                        <th className="py-1.5 px-2 text-right">CPU</th>
                        <th className="py-1.5 px-2 text-right">Viol</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border/60">
                      {race.round_rankings.map((row, idx) => (
                        <tr
                          key={row.algo}
                          className={idx === 0 ? "bg-emerald-500/10 font-semibold" : ""}
                        >
                          <td className="py-1.5 px-2">#{idx + 1}</td>
                          <td className="py-1.5 px-2">{row.algo}</td>
                          <td className="py-1.5 px-2 text-right tabular-nums">
                            {row.total.toFixed(2)}
                          </td>
                          <td className="py-1.5 px-2 text-right tabular-nums">
                            {row.cpu_ms.toFixed(1)}ms
                          </td>
                          <td
                            className={`py-1.5 px-2 text-right tabular-nums ${
                              row.violations > 0 ? "text-coral-600 font-bold" : ""
                            }`}
                          >
                            {row.violations}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {race.rounds_completed > 1 && race.cumulative.length > 0 && (
                  <div>
                    <h4 className="text-xs font-semibold text-accent mb-1.5">
                      Cumulative ({race.rounds_completed} rounds)
                    </h4>
                    <div className="space-y-1 text-xs font-mono">
                      {race.cumulative.map((item, idx) => (
                        <div
                          key={item.algo}
                          className="flex items-center justify-between px-2 py-1 rounded bg-secondary/50"
                        >
                          <span>
                            #{idx + 1} <strong>{item.algo}</strong>
                          </span>
                          <span className="tabular-nums">
                            {item.total_score.toFixed(2)} pts ({item.solved}/{item.rounds})
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <div className="flex-1 flex flex-col items-center justify-center text-center py-8 px-3">
                <p className="text-sm font-medium text-foreground mb-1">
                  {race.running ? "Race in progress..." : `Ready to race ${race.racers.length} AI solvers`}
                </p>
                <p className="text-xs text-muted-foreground mb-4">
                  DFS, BFS, A*, Simulated Annealing, and Ant Colony Optimization compete on the
                  exact same board.
                </p>
                <div className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 text-xs font-semibold">
                  <ShieldCheck className="w-3.5 h-3.5" />
                  Hard Constraint Guard Active (0 violations)
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  );
};
