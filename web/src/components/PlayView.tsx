import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Check,
  Clock,
  Lightbulb,
  RefreshCw,
  RotateCcw,
  Sparkles,
  Trash2,
  Undo2,
} from "lucide-react";
import { buildWsUrl, generateBoard, requestHint, validatePathApi } from "../api";
import {
  countLegalNextMoves,
  countOrderedCheckpoints,
  evaluateStep,
  formatTime,
  makeWallSet,
} from "../gameLogic";
import type { BoardData, LevelName, PresetInfo } from "../types";
import { DEFAULT_PLAY_GRADIENT, SOLVED_GRADIENT, ZipBoard } from "./ZipBoard";

interface PlayViewProps {
  presets: PresetInfo[];
  initialLevel?: LevelName;
  customBoard?: BoardData | null;
}

export const PlayView: React.FC<PlayViewProps> = ({
  presets,
  initialLevel = "easy",
  customBoard = null,
}) => {
  const [level, setLevel] = useState<LevelName>(initialLevel);
  const [board, setBoard] = useState<BoardData | null>(null);
  const [path, setPath] = useState<number[]>([]);
  const [loading, setLoading] = useState(false);
  const [solved, setSolved] = useState(false);
  const [hintCell, setHintCell] = useState<number | null>(null);
  const [statusMsg, setStatusMsg] = useState(
    "Drag from checkpoint 1 or use Arrow keys / WASD. Timer starts on your first move."
  );
  const [statusTone, setStatusTone] = useState<"neutral" | "success" | "warn">("neutral");
  const [elapsed, setElapsed] = useState(0);
  const [timerStarted, setTimerStarted] = useState(false);
  const [aiSolving, setAiSolving] = useState(false);
  const [solvedCount, setSolvedCount] = useState(0);
  const [viewportWidth, setViewportWidth] = useState(
    typeof window !== "undefined" ? window.innerWidth : 1200
  );

  const wsRef = useRef<WebSocket | null>(null);
  const accumulatedMsRef = useRef<number>(0);
  const segmentStartRef = useRef<number | null>(null);

  const getElapsedSeconds = useCallback(() => {
    const runningMs =
      segmentStartRef.current !== null ? performance.now() - segmentStartRef.current : 0;
    return (accumulatedMsRef.current + runningMs) / 1000;
  }, []);

  const pauseTimer = useCallback(() => {
    if (segmentStartRef.current !== null) {
      accumulatedMsRef.current += performance.now() - segmentStartRef.current;
      segmentStartRef.current = null;
      setElapsed(accumulatedMsRef.current / 1000);
    }
  }, []);

  const startTimerIfNeeded = useCallback(() => {
    if (!timerStarted) {
      setTimerStarted(true);
    }
    if (segmentStartRef.current === null) {
      segmentStartRef.current = performance.now();
    }
  }, [timerStarted]);

  const resetTimer = useCallback(() => {
    accumulatedMsRef.current = 0;
    segmentStartRef.current = null;
    setElapsed(0);
    setTimerStarted(false);
  }, []);

  const stopAiSolve = useCallback(() => {
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
    setAiSolving(false);
  }, []);

  const loadBoard = useCallback(
    async (targetLevel: LevelName, seed?: number) => {
      stopAiSolve();
      setLoading(true);
      setSolved(false);
      setHintCell(null);
      resetTimer();
      try {
        const data = await generateBoard(targetLevel, seed);
        setLevel(targetLevel);
        setBoard(data);
        setPath([data.start]);
        setStatusTone("neutral");
        setStatusMsg(
          `Level ${targetLevel.charAt(0).toUpperCase() + targetLevel.slice(1)} (seed #${data.seed}) ready. Make your first move from 1 to start the timer.`
        );
      } catch (err) {
        setStatusTone("warn");
        setStatusMsg(`Could not load puzzle: ${(err as Error).message}`);
      } finally {
        setLoading(false);
      }
    },
    [stopAiSolve, resetTimer]
  );

  useEffect(() => {
    if (customBoard) {
      stopAiSolve();
      resetTimer();
      setBoard(customBoard);
      setPath([customBoard.start]);
      setSolved(false);
      setHintCell(null);
      setStatusMsg("Loaded custom/shared puzzle! Drag from checkpoint 1 to begin.");
      setStatusTone("neutral");
    } else {
      loadBoard(initialLevel);
    }
    return () => stopAiSolve();
  }, [initialLevel, customBoard, loadBoard, stopAiSolve, resetTimer]);

  // Responsive cell sizing
  useEffect(() => {
    const onResize = () => setViewportWidth(window.innerWidth);
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  // Auto-pause timer when user switches browser tab
  useEffect(() => {
    const onVisibility = () => {
      if (!timerStarted || solved || aiSolving) return;
      if (document.visibilityState === "hidden") {
        pauseTimer();
      } else if (segmentStartRef.current === null) {
        segmentStartRef.current = performance.now();
      }
    };
    document.addEventListener("visibilitychange", onVisibility);
    return () => document.removeEventListener("visibilitychange", onVisibility);
  }, [timerStarted, solved, aiSolving, pauseTimer]);

  // Timer tick — only runs after the first valid move
  useEffect(() => {
    if (!board || !timerStarted || solved || loading || aiSolving) return;
    const id = window.setInterval(() => {
      setElapsed(getElapsedSeconds());
    }, 100);
    return () => window.clearInterval(id);
  }, [board, timerStarted, solved, loading, aiSolving, getElapsedSeconds]);

  const blockedSet = useMemo(() => new Set(board?.blocked ?? []), [board]);
  const wallSet = useMemo(() => makeWallSet(board?.walls ?? []), [board]);

  const tryStep = useCallback(
    async (target: number) => {
      if (!board || solved || aiSolving) return;
      if (path.length === 0) {
        if (target === board.start) setPath([target]);
        return;
      }
      if (target === path[path.length - 1]) return;

      // Backtrack 1 step
      if (path.length >= 2 && target === path[path.length - 2]) {
        setPath((prev) => prev.slice(0, -1));
        setHintCell(null);
        setStatusTone("neutral");
        setStatusMsg("Stepped back 1 cell.");
        return;
      }

      // Trim back to an earlier cell in path
      const idx = path.indexOf(target);
      if (idx !== -1) {
        setPath((prev) => prev.slice(0, idx + 1));
        setHintCell(null);
        setStatusTone("neutral");
        setStatusMsg(`Trimmed path back to step ${idx + 1}.`);
        return;
      }

      const evalRes = evaluateStep(board, path, target, blockedSet, wallSet);
      if (!evalRes.allowed) {
        if (evalRes.message) {
          setStatusTone("warn");
          setStatusMsg(evalRes.message);
        }
        return;
      }

      // First valid move starts the timer
      startTimerIfNeeded();

      const nextPath = [...path, target];
      setPath(nextPath);
      setHintCell(null);

      if (nextPath.length === board.free_cells) {
        const res = await validatePathApi(board, nextPath);
        if (res.valid) {
          pauseTimer();
          const finalSec = getElapsedSeconds();
          setElapsed(finalSec);
          setSolved(true);
          setSolvedCount((c) => c + 1);
          setStatusTone("success");
          setStatusMsg(`Solved in ${formatTime(finalSec)}! Press New Board for another challenge.`);
        } else {
          setStatusTone("warn");
          setStatusMsg(`Not quite: ${res.reason}`);
        }
        return;
      }

      // Contextual progress / dead-end feedback
      const nextLegalCount = countLegalNextMoves(board, nextPath, blockedSet, wallSet);
      if (nextLegalCount === 0) {
        setStatusTone("warn");
        setStatusMsg(
          "Dead end! No legal moves left from here — press Undo (Z) or tap an earlier cell to backtrack."
        );
        return;
      }

      const targetCp = board.checkpoints[String(target)];
      const remaining = board.free_cells - nextPath.length;
      if (targetCp !== undefined) {
        setStatusTone("success");
        setStatusMsg(
          `Checkpoint ${targetCp}/${board.num_checkpoints} reached! ${remaining} cells left to fill.`
        );
      } else if (remaining <= 3) {
        setStatusTone("neutral");
        setStatusMsg(
          `Almost there — only ${remaining} ${remaining === 1 ? "cell" : "cells"} left before checkpoint ${board.num_checkpoints}!`
        );
      } else {
        setStatusTone("neutral");
        setStatusMsg(`Coverage: ${nextPath.length}/${board.free_cells} cells filled.`);
      }
    },
    [
      board,
      solved,
      aiSolving,
      path,
      blockedSet,
      wallSet,
      startTimerIfNeeded,
      pauseTimer,
      getElapsedSeconds,
    ]
  );

  const handleUndo = useCallback(() => {
    stopAiSolve();
    if (!board) return;
    setPath((prev) => (prev.length > 1 ? prev.slice(0, -1) : prev));
    setSolved(false);
    setHintCell(null);
    setStatusTone("neutral");
    setStatusMsg("Undid last step.");
  }, [board, stopAiSolve]);

  const handleClear = useCallback(() => {
    stopAiSolve();
    if (!board) return;
    setPath([board.start]);
    setSolved(false);
    setHintCell(null);
    resetTimer();
    setStatusTone("neutral");
    setStatusMsg("Path cleared. Start again from checkpoint 1 — timer reset.");
  }, [board, stopAiSolve, resetTimer]);

  const handleHint = useCallback(async () => {
    stopAiSolve();
    if (!board || solved) return;
    try {
      const res = await requestHint(board, path);
      setHintCell(res.cell);
      setStatusTone(res.cell !== null ? "neutral" : "warn");
      setStatusMsg(res.message);
    } catch (err) {
      setStatusTone("warn");
      setStatusMsg(`Hint failed: ${(err as Error).message}`);
    }
  }, [board, path, solved, stopAiSolve]);

  const handleAiSolve = useCallback(() => {
    if (!board) return;
    stopAiSolve();
    pauseTimer();
    setSolved(false);
    setHintCell(null);
    setAiSolving(true);
    setStatusTone("neutral");
    setStatusMsg("AI (DFS + Pruning) is solving...");

    const ws = new WebSocket(buildWsUrl("/ws/play-solve"));
    wsRef.current = ws;

    ws.onopen = () => {
      ws.send(JSON.stringify({ board, steps_per_tick: 3, timeout: 10.0 }));
    };
    ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.type === "solve_step") {
        if (Array.isArray(msg.path) && msg.path.length > 0) {
          setPath(msg.path);
        }
        if (msg.kind === "solved") {
          setSolved(true);
          setAiSolving(false);
          setStatusTone("success");
          setStatusMsg(`AI solved in ${msg.nodes.toLocaleString()} nodes!`);
          ws.close();
        } else if (msg.kind === "failed") {
          setAiSolving(false);
          setStatusTone("warn");
          setStatusMsg(`AI failed: ${msg.reason || "timeout"}`);
          ws.close();
        }
      }
    };
    ws.onerror = () => {
      setAiSolving(false);
      setStatusTone("warn");
      setStatusMsg("WebSocket connection error during AI Solve.");
    };
    ws.onclose = () => {
      if (wsRef.current === ws) wsRef.current = null;
    };
  }, [board, stopAiSolve, pauseTimer]);

  // Keyboard shortcuts
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;
      const key = e.key.toLowerCase();
      if (key === "z" || key === "backspace") {
        e.preventDefault();
        handleUndo();
      } else if (key === "c") {
        handleClear();
      } else if (key === "h") {
        handleHint();
      } else if (key === "n") {
        loadBoard(level);
      } else if (board && path.length > 0 && !solved && !aiSolving) {
        const cur = path[path.length - 1];
        const r = Math.floor(cur / board.w);
        const c = cur % board.w;
        let nr = r;
        let nc = c;
        if (e.key === "ArrowUp" || key === "w") nr -= 1;
        else if (e.key === "ArrowDown" || key === "s") nr += 1;
        else if (e.key === "ArrowLeft" || key === "a") nc -= 1;
        else if (e.key === "ArrowRight" || key === "d") nc += 1;
        else return;

        e.preventDefault();
        if (nr >= 0 && nr < board.h && nc >= 0 && nc < board.w) {
          tryStep(nr * board.w + nc);
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [board, path, solved, aiSolving, level, handleUndo, handleClear, handleHint, loadBoard, tryStep]);

  const cellSize = useMemo(() => {
    if (!board) return 56;
    const maxBoardPx = Math.min(500, viewportWidth - 48);
    return Math.max(28, Math.min(64, Math.floor(maxBoardPx / Math.max(board.w, board.h))));
  }, [board, viewportWidth]);

  const cpsReached = board ? countOrderedCheckpoints(board, path) : 0;

  return (
    <section className="flex-1 flex flex-col items-center px-4 pt-5 pb-10 animate-slide-up">
      <div className="w-full max-w-xl flex flex-col items-center">
        {/* Top info bar (inspired by sample's status strip) */}
        <div className="flex items-center justify-between w-full mb-3 px-1">
          <div className="flex items-center gap-2">
            <span className="bg-accent/15 text-accent dark:text-amber-400 px-3 py-1 rounded-full text-xs sm:text-sm font-semibold capitalize">
              {level} Puzzle
            </span>
            {board?.seed !== null && board?.seed !== undefined && (
              <span className="text-xs text-muted-foreground font-mono">#{board.seed}</span>
            )}
          </div>

          <div
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg transition-colors ${
              timerStarted && !solved
                ? "bg-cream-100 dark:bg-secondary text-warm-800 dark:text-warm-50"
                : "bg-cream-100/60 dark:bg-secondary/60 text-warm-500 dark:text-warm-400"
            }`}
            title={timerStarted ? "Elapsed time" : "Timer starts on your first move"}
          >
            <Clock className={`w-4 h-4 ${timerStarted && !solved ? "text-primary" : "opacity-70"}`} />
            <span className="font-semibold text-sm tabular-nums">{formatTime(elapsed)}</span>
            {!timerStarted && !solved && (
              <span className="text-[10px] font-semibold uppercase tracking-wide opacity-75">
                Ready
              </span>
            )}
          </div>

          <div className="flex items-center gap-3 text-xs sm:text-sm font-medium text-warm-600 dark:text-warm-300">
            <span>
              <span className="text-warm-400">Solved:</span>{" "}
              <strong className="text-foreground tabular-nums">{solvedCount}</strong>
            </span>
          </div>
        </div>

        {/* Difficulty selector strip */}
        <div className="w-full mb-4">
          <div className="grid grid-cols-5 gap-1.5">
            {presets.map((p) => {
              const active = p.name === level;
              return (
                <button
                  key={p.name}
                  type="button"
                  onClick={() => loadBoard(p.name)}
                  className={`flex flex-col items-center justify-center h-12 rounded-lg border px-1 transition-all duration-150 ${
                    active
                      ? "bg-primary/10 text-foreground border-2 border-primary shadow-sm"
                      : "bg-card/80 text-muted-foreground border-border hover:border-primary/40 hover:text-foreground"
                  }`}
                >
                  <span className="text-xs font-semibold">{p.label}</span>
                  <span className="text-[11px] tabular-nums opacity-75">
                    {p.h}×{p.w}
                  </span>
                </button>
              );
            })}
          </div>
        </div>

        {/* Interactive Board */}
        <div className="relative my-1 flex items-center justify-center min-h-[280px]">
          {loading || !board ? (
            <div className="flex flex-col items-center gap-2 text-muted-foreground py-16">
              <RefreshCw className="w-6 h-6 animate-spin text-primary" />
              <span className="text-sm font-medium">Generating puzzle...</span>
            </div>
          ) : (
            <ZipBoard
              board={board}
              path={path}
              cellSize={cellSize}
              interactive={!aiSolving}
              solved={solved}
              hintCell={hintCell}
              gradient={solved ? SOLVED_GRADIENT : DEFAULT_PLAY_GRADIENT}
              showHeadPulse={!solved}
              onCellInteract={tryStep}
            />
          )}
        </div>

        {/* Progress pill bar */}
        {board && (
          <div className="w-full mt-4 flex items-center justify-between gap-3 px-3 py-2 rounded-lg bg-card border border-border text-xs sm:text-sm">
            <div className="flex items-center gap-4">
              <span className="text-muted-foreground">
                Cells:{" "}
                <strong className="text-foreground tabular-nums">
                  {path.length}/{board.free_cells}
                </strong>
              </span>
              <span className="text-muted-foreground">
                Checkpoints:{" "}
                <strong className="text-foreground tabular-nums">
                  {cpsReached}/{board.num_checkpoints}
                </strong>
              </span>
            </div>
            <div className="flex items-center gap-2">
              {board.metrics && (
                <span className="text-xs text-muted-foreground tabular-nums">
                  Diff{" "}
                  <strong className="text-foreground">{board.metrics.score.toFixed(1)}</strong>
                </span>
              )}
              {board.unique_solution && (
                <span className="inline-flex items-center gap-0.5 rounded-full bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 px-2 py-0.5 text-[11px] font-semibold">
                  <Check className="w-3 h-3" /> Unique
                </span>
              )}
            </div>
          </div>
        )}

        {/* Action toolbar */}
        <div className="w-full mt-3 grid grid-cols-5 gap-2">
          <button
            type="button"
            onClick={handleUndo}
            disabled={!board || path.length <= 1}
            className="inline-flex items-center justify-center gap-1.5 h-10 rounded-lg border border-border bg-card text-foreground text-xs sm:text-sm font-medium hover:bg-secondary disabled:opacity-40 transition-colors"
            title="Undo (Z)"
          >
            <Undo2 className="w-4 h-4" />
            <span className="hidden sm:inline">Undo</span>
          </button>

          <button
            type="button"
            onClick={handleClear}
            disabled={!board || path.length <= 1}
            className="inline-flex items-center justify-center gap-1.5 h-10 rounded-lg border border-border bg-card text-foreground text-xs sm:text-sm font-medium hover:bg-secondary disabled:opacity-40 transition-colors"
            title="Clear (C)"
          >
            <Trash2 className="w-4 h-4" />
            <span className="hidden sm:inline">Clear</span>
          </button>

          <button
            type="button"
            onClick={handleHint}
            disabled={!board || solved || aiSolving}
            className="inline-flex items-center justify-center gap-1.5 h-10 rounded-lg border border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300 text-xs sm:text-sm font-semibold hover:bg-amber-500/20 disabled:opacity-40 transition-colors"
            title="Hint (H)"
          >
            <Lightbulb className="w-4 h-4" />
            <span className="hidden sm:inline">Hint</span>
          </button>

          <button
            type="button"
            onClick={aiSolving ? stopAiSolve : handleAiSolve}
            disabled={!board || solved}
            className="inline-flex items-center justify-center gap-1.5 h-10 rounded-lg border border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300 text-xs sm:text-sm font-semibold hover:bg-emerald-500/20 disabled:opacity-40 transition-colors"
            title="AI Auto-Solve"
          >
            <Sparkles className="w-4 h-4" />
            <span className="hidden sm:inline">{aiSolving ? "Stop" : "AI Solve"}</span>
          </button>

          <button
            type="button"
            onClick={() => loadBoard(level)}
            className="inline-flex items-center justify-center gap-1.5 h-10 rounded-lg bg-primary text-primary-foreground text-xs sm:text-sm font-semibold hover:opacity-90 active:scale-[0.98] transition-all shadow-sm"
            title="New Board (N)"
          >
            <RotateCcw className="w-4 h-4" />
            <span className="hidden sm:inline">New</span>
          </button>
        </div>

        {/* Status / Teaching Tip Banner */}
        <div
          className={`w-full mt-3 px-4 py-2.5 rounded-lg border text-xs sm:text-sm font-medium transition-colors ${
            statusTone === "success"
              ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-700 dark:text-emerald-300"
              : statusTone === "warn"
              ? "bg-coral-500/10 border-coral-500/30 text-coral-700 dark:text-coral-200"
              : "bg-cream-100/80 dark:bg-secondary/70 border-border text-warm-700 dark:text-warm-200"
          }`}
        >
          {statusMsg}
        </div>
      </div>
    </section>
  );
};
