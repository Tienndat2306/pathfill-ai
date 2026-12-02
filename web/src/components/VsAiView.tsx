import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Cpu, Play, RefreshCw, RotateCcw, Swords, Trophy, Undo2, User } from "lucide-react";
import { buildWsUrl } from "../api";
import { countOrderedCheckpoints, evaluateStep, formatTime, makeWallSet } from "../gameLogic";
import type { BoardData, LevelName, PresetInfo, RaceSnapshot } from "../types";
import { ALGO_GRADIENTS, DEFAULT_PLAY_GRADIENT, SOLVED_GRADIENT, ZipBoard } from "./ZipBoard";

interface VsAiViewProps {
  presets: PresetInfo[];
}

const OPPONENTS = ["DFS", "BFS", "A*", "IDA*", "Beam", "SA", "Tabu", "ACO", "GA", "CP-SAT"];
const PACE_OPTIONS: { label: string; tickMs: number }[] = [
  { label: "Relaxed AI", tickMs: 320 },
  { label: "Balanced AI", tickMs: 160 },
  { label: "Fast AI", tickMs: 60 },
];

export const VsAiView: React.FC<VsAiViewProps> = ({ presets }) => {
  const [level, setLevel] = useState<LevelName>("easy");
  const [opponent, setOpponent] = useState("SA");
  const [paceIdx, setPaceIdx] = useState(1);

  const [board, setBoard] = useState<BoardData | null>(null);
  const [race, setRace] = useState<RaceSnapshot | null>(null);
  const [connected, setConnected] = useState(false);

  const [humanPath, setHumanPath] = useState<number[]>([]);
  const [humanSolved, setHumanSolved] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [matchActive, setMatchActive] = useState(false);
  const [winner, setWinner] = useState<"human" | "ai" | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);

  const wsRef = useRef<WebSocket | null>(null);

  const initMatch = useCallback(
    (lvl: LevelName, opp: string, pIdx: number) => {
      const ws = wsRef.current;
      if (!ws || ws.readyState !== WebSocket.OPEN) return;
      setMatchActive(false);
      setHumanSolved(false);
      setWinner(null);
      setElapsed(0);
      setFeedback(null);
      ws.send(
        JSON.stringify({
          action: "init",
          level: lvl,
          rounds: 1,
          speed: 1,
          timeout: 20.0,
          algos: [opp],
          tick_ms: PACE_OPTIONS[pIdx].tickMs,
        })
      );
    },
    []
  );

  useEffect(() => {
    const ws = new WebSocket(buildWsUrl("/ws/race"));
    wsRef.current = ws;

    ws.onopen = () => {
      setConnected(true);
      ws.send(
        JSON.stringify({
          action: "init",
          level: "easy",
          rounds: 1,
          speed: 1,
          timeout: 20.0,
          algos: ["SA"],
          tick_ms: PACE_OPTIONS[1].tickMs,
        })
      );
    };

    ws.onmessage = (ev) => {
      const data = JSON.parse(ev.data) as RaceSnapshot;
      if (data.type === "race_state") {
        setRace(data);
        if (data.board) {
          setBoard(data.board);
          setHumanPath([data.board.start]);
          setHumanSolved(false);
          setWinner(null);
          setMatchActive(false);
          setElapsed(0);
        }
        const ai = data.racers[0];
        if (ai && ai.status === "SOLVED") {
          setWinner((prev) => prev ?? "ai");
        }
      }
    };

    ws.onclose = () => setConnected(false);
    ws.onerror = () => setConnected(false);

    return () => {
      ws.close();
      wsRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (!matchActive || winner !== null) return;
    const t = window.setInterval(() => setElapsed((e) => e + 0.1), 100);
    return () => window.clearInterval(t);
  }, [matchActive, winner]);

  const startMatch = () => {
    const ws = wsRef.current;
    if (!ws || ws.readyState !== WebSocket.OPEN || !board) return;
    setMatchActive(true);
    setElapsed(0);
    setWinner(null);
    setHumanSolved(false);
    setHumanPath([board.start]);
    ws.send(JSON.stringify({ action: "start" }));
  };

  const blockedSet = useMemo(() => new Set(board?.blocked ?? []), [board]);
  const wallSet = useMemo(() => makeWallSet(board?.walls ?? []), [board]);

  const handleHumanInteract = useCallback(
    (cell: number) => {
      if (!board || humanSolved) return;
      if (!matchActive && connected) {
        // Auto-start race on first player move!
        setMatchActive(true);
        wsRef.current?.send(JSON.stringify({ action: "start" }));
      }
      setFeedback(null);
      setHumanPath((prev) => {
        if (prev.length === 0) return [board.start];
        const idx = prev.indexOf(cell);
        if (idx !== -1 && idx < prev.length - 1) return prev.slice(0, idx + 1);
        const ev = evaluateStep(board, prev, cell, blockedSet, wallSet);
        if (!ev.allowed) {
          if (ev.message) setFeedback(ev.message);
          return prev;
        }
        const next = [...prev, cell];
        if (next.length === board.free_cells && cell === board.goal) {
          setHumanSolved(true);
          setWinner((w) => {
            if (w === null) {
              wsRef.current?.send(JSON.stringify({ action: "pause" }));
              return "human";
            }
            return w;
          });
        }
        return next;
      });
    },
    [board, humanSolved, matchActive, connected, blockedSet, wallSet]
  );

  const aiRacer = race?.racers[0] ?? null;
  const aiGrad = ALGO_GRADIENTS[opponent] ?? DEFAULT_PLAY_GRADIENT;
  const cellSize = useMemo(() => {
    if (!board) return 48;
    return Math.max(30, Math.min(54, Math.floor(360 / Math.max(board.h, board.w))));
  }, [board]);

  return (
    <section className="flex-1 w-full max-w-6xl mx-auto px-4 sm:px-6 pt-5 pb-12 animate-slide-up">
      {/* Header & Controls */}
      <div className="flex flex-wrap items-center justify-between gap-3 mb-5 p-3.5 rounded-2xl bg-card border border-border shadow-sm">
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 font-bold text-sm mr-1">
            <Swords className="w-4 h-4 text-primary" />
            Human vs AI
          </span>
          {presets.slice(0, 3).map((p) => (
            <button
              key={p.name}
              type="button"
              onClick={() => {
                setLevel(p.name);
                initMatch(p.name, opponent, paceIdx);
              }}
              className={`px-2.5 py-1 rounded-lg text-xs font-semibold ${
                level === p.name
                  ? "bg-primary text-primary-foreground"
                  : "bg-secondary text-muted-foreground hover:text-foreground"
              }`}
            >
              {p.label} {p.h}×{p.w}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={opponent}
            onChange={(e) => {
              const nextOpp = e.target.value;
              setOpponent(nextOpp);
              initMatch(level, nextOpp, paceIdx);
            }}
            className="px-2.5 py-1.5 rounded-lg border border-border bg-background text-xs font-semibold"
          >
            {OPPONENTS.map((a) => (
              <option key={a} value={a}>
                Opponent: {a}
              </option>
            ))}
          </select>

          <select
            value={paceIdx}
            onChange={(e) => {
              const nextIdx = Number(e.target.value);
              setPaceIdx(nextIdx);
              initMatch(level, opponent, nextIdx);
            }}
            className="px-2.5 py-1.5 rounded-lg border border-border bg-background text-xs font-semibold"
          >
            {PACE_OPTIONS.map((p, idx) => (
              <option key={p.label} value={idx}>
                {p.label}
              </option>
            ))}
          </select>

          <button
            type="button"
            disabled={!connected || matchActive}
            onClick={startMatch}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700 disabled:opacity-50"
          >
            <Play className="w-3.5 h-3.5" />
            Start Duel
          </button>

          <button
            type="button"
            disabled={!connected}
            onClick={() => initMatch(level, opponent, paceIdx)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border bg-card text-xs font-semibold hover:bg-secondary"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            New Board
          </button>
        </div>
      </div>

      {/* Winner Banner */}
      {winner && (
        <div
          className={`mb-5 p-4 rounded-xl border flex items-center justify-between gap-3 ${
            winner === "human"
              ? "bg-emerald-500/15 border-emerald-500/40 text-emerald-800 dark:text-emerald-200"
              : "bg-amber-500/15 border-amber-500/40 text-amber-800 dark:text-amber-200"
          }`}
        >
          <div className="flex items-center gap-2 font-bold text-sm">
            <Trophy className="w-5 h-5" />
            {winner === "human"
              ? `Victory! You beat ${opponent} in ${formatTime(elapsed)}!`
              : `${opponent} finished first in ${formatTime(elapsed)} — try a rematch!`}
          </div>
          <button
            type="button"
            onClick={() => initMatch(level, opponent, paceIdx)}
            className="px-3.5 py-1.5 rounded-lg bg-background/90 border border-border text-foreground text-xs font-semibold hover:bg-secondary"
          >
            Rematch
          </button>
        </div>
      )}

      {/* Side-by-side Boards */}
      {!board || !aiRacer ? (
        <div className="flex items-center justify-center py-24 text-sm text-muted-foreground">
          Connecting to Human vs AI arena...
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Human Panel */}
          <div className="flex flex-col items-center p-5 rounded-2xl bg-card border border-border shadow-sm">
            <div className="w-full flex items-center justify-between mb-3">
              <div className="flex items-center gap-2 font-bold text-base">
                <User className="w-4 h-4 text-primary" />
                You
              </div>
              <div className="text-xs font-mono text-muted-foreground">
                {formatTime(elapsed)} · {humanPath.length}/{board.free_cells} cells · CP{" "}
                {countOrderedCheckpoints(board, humanPath)}/{board.num_checkpoints}
              </div>
            </div>

            <ZipBoard
              board={board}
              path={humanPath}
              cellSize={cellSize}
              interactive={!humanSolved}
              solved={humanSolved}
              gradient={humanSolved ? SOLVED_GRADIENT : DEFAULT_PLAY_GRADIENT}
              onCellInteract={handleHumanInteract}
            />

            <div className="mt-4 flex items-center gap-2">
              <button
                type="button"
                disabled={humanSolved || humanPath.length <= 1}
                onClick={() => setHumanPath((p) => (p.length > 1 ? p.slice(0, -1) : p))}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-border text-xs font-semibold hover:bg-secondary disabled:opacity-40"
              >
                <Undo2 className="w-3.5 h-3.5" />
                Undo
              </button>
              <button
                type="button"
                disabled={humanSolved}
                onClick={() => setHumanPath([board.start])}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-border text-xs font-semibold hover:bg-secondary disabled:opacity-40"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                Clear
              </button>
            </div>
            {feedback && <p className="mt-2 text-xs text-amber-600">{feedback}</p>}
          </div>

          {/* AI Panel */}
          <div className="flex flex-col items-center p-5 rounded-2xl bg-card border border-border shadow-sm">
            <div className="w-full flex items-center justify-between mb-3">
              <div className="flex items-center gap-2 font-bold text-base">
                <Cpu className="w-4 h-4" style={{ color: aiGrad.from }} />
                AI Opponent: {aiRacer.algo}
              </div>
              <div className="text-xs font-mono text-muted-foreground">
                {aiRacer.status} · {aiRacer.best_coverage}/{board.free_cells} cells · {aiRacer.nodes} nodes
              </div>
            </div>

            <ZipBoard
              board={board}
              path={aiRacer.path}
              cellSize={cellSize}
              interactive={false}
              solved={aiRacer.status === "SOLVED"}
              gradient={aiGrad}
              showHeadPulse={aiRacer.status === "RUNNING"}
              pheromones={
                aiRacer.algo === "ACO" && Array.isArray(aiRacer.extra?.pheromones)
                  ? (aiRacer.extra.pheromones as [number, number, number][])
                  : undefined
              }
            />

            <p className="mt-4 text-xs text-muted-foreground text-center">
              Start dragging on your board (or click <strong>Start Duel</strong>) to begin racing {aiRacer.algo}!
            </p>
          </div>
        </div>
      )}
    </section>
  );
};
