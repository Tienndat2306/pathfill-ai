import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Bug,
  ChevronLeft,
  ChevronRight,
  FastForward,
  Pause,
  Play,
  RefreshCw,
  RotateCcw,
} from "lucide-react";
import { fetchDebugTrace, generateBoard } from "../api";
import type { BoardData, DebugTraceResponse, LevelName, PresetInfo } from "../types";
import { ALGO_GRADIENTS, ZipBoard } from "./ZipBoard";

interface DebuggerViewProps {
  presets: PresetInfo[];
  initialBoard?: BoardData | null;
}

const REASON_LABELS: Record<string, { label: string; badge: string; tone: "danger" | "warning" | "info" }> = {
  dead_end: {
    label: "Dead-End Pruning",
    badge: "bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/30",
    tone: "danger",
  },
  connectivity: {
    label: "Disconnected Region (Flood-Fill)",
    badge: "bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30",
    tone: "warning",
  },
  parity: {
    label: "Checkerboard Parity",
    badge: "bg-violet-500/15 text-violet-700 dark:text-violet-300 border-violet-500/30",
    tone: "warning",
  },
  checkpoint_bound: {
    label: "Checkpoint Manhattan Bound",
    badge: "bg-sky-500/15 text-sky-700 dark:text-sky-300 border-sky-500/30",
    tone: "info",
  },
  backtrack: {
    label: "Backtrack",
    badge: "bg-secondary text-muted-foreground border-border",
    tone: "warning",
  },
  solved: {
    label: "Solved!",
    badge: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30",
    tone: "info",
  },
};

export const DebuggerView: React.FC<DebuggerViewProps> = ({ presets, initialBoard = null }) => {
  const [level, setLevel] = useState<LevelName>("medium");
  const [board, setBoard] = useState<BoardData | null>(initialBoard);
  const [trace, setTrace] = useState<DebugTraceResponse | null>(null);
  const [stepIdx, setStepIdx] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadBoardAndTrace = useCallback(async (targetBoard: BoardData) => {
    setLoading(true);
    setPlaying(false);
    setErrorMsg(null);
    try {
      setBoard(targetBoard);
      const t = await fetchDebugTrace(targetBoard, 400);
      setTrace(t);
      setStepIdx(0);
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? `${err.message}. If you just updated the app, please restart "python -m pathfill".`
          : "Failed to load debug trace."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  const generateNew = useCallback(
    async (lvl: LevelName) => {
      setLoading(true);
      setPlaying(false);
      setErrorMsg(null);
      try {
        const b = await generateBoard(lvl);
        await loadBoardAndTrace(b);
      } catch (err) {
        setErrorMsg(
          err instanceof Error
            ? `${err.message}. If you just updated the app, please restart "python -m pathfill".`
            : "Failed to generate board."
        );
      } finally {
        setLoading(false);
      }
    },
    [loadBoardAndTrace]
  );

  useEffect(() => {
    if (initialBoard) {
      loadBoardAndTrace(initialBoard);
    } else {
      generateNew("medium");
    }
  }, [initialBoard, loadBoardAndTrace, generateNew]);

  useEffect(() => {
    if (!playing || !trace) return;
    const timer = window.setInterval(() => {
      setStepIdx((prev) => {
        if (prev >= trace.frames.length - 1) {
          setPlaying(false);
          return prev;
        }
        return prev + 1;
      });
    }, 320);
    return () => window.clearInterval(timer);
  }, [playing, trace]);

  const frame = trace?.frames[stepIdx] ?? null;
  const meta = frame ? REASON_LABELS[frame.reason] : undefined;

  const cellSize = useMemo(() => {
    if (!board) return 48;
    const maxDim = Math.max(board.h, board.w);
    return Math.max(30, Math.min(60, Math.floor(420 / maxDim)));
  }, [board]);

  const jumpToNextPrune = () => {
    if (!trace) return;
    const nextIdx = trace.frames.findIndex((f, i) => i > stepIdx && f.kind === "prune");
    if (nextIdx !== -1) {
      setPlaying(false);
      setStepIdx(nextIdx);
    }
  };

  return (
    <section className="flex-1 w-full max-w-6xl mx-auto px-4 sm:px-6 pt-5 pb-12 animate-slide-up">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-5">
        <div>
          <h1 className="font-display text-2xl sm:text-3xl font-bold tracking-tight flex items-center gap-2">
            <Bug className="w-6 h-6 text-primary" />
            Step-by-Step Pruning Debugger
          </h1>
          <p className="text-sm text-muted-foreground mt-1">
            Inspect exactly why DFS prunes invalid branches — dead-ends, disconnected components, checkerboard parity, and checkpoint distance bounds.
          </p>
        </div>

        <div className="flex items-center gap-1.5 flex-wrap">
          {presets.slice(0, 3).map((p) => (
            <button
              key={p.name}
              type="button"
              disabled={loading}
              onClick={() => {
                setLevel(p.name);
                generateNew(p.name);
              }}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-colors ${
                level === p.name
                  ? "bg-primary text-primary-foreground"
                  : "bg-secondary text-muted-foreground hover:text-foreground"
              }`}
            >
              {p.label} {p.h}×{p.w}
            </button>
          ))}
          <button
            type="button"
            disabled={loading}
            onClick={() => generateNew(level)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border bg-card text-xs font-semibold hover:bg-secondary"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
            New Board
          </button>
        </div>
      </div>

      {errorMsg ? (
        <div className="flex flex-col items-center justify-center py-24 px-4 text-center gap-3">
          <p className="text-sm font-medium text-coral-600 max-w-md">{errorMsg}</p>
          <button
            type="button"
            onClick={() => generateNew(level)}
            className="px-4 py-1.5 rounded-lg bg-primary text-primary-foreground text-xs font-semibold"
          >
            Retry
          </button>
        </div>
      ) : !board || !trace || !frame ? (
        <div className="flex items-center justify-center py-24 text-muted-foreground gap-2">
          <RefreshCw className="w-5 h-5 animate-spin text-primary" />
          <span className="text-sm">Recording pruning trace...</span>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          {/* Board Canvas */}
          <div className="lg:col-span-7 flex flex-col items-center p-5 rounded-2xl bg-card border border-border shadow-sm">
            <ZipBoard
              board={board}
              path={frame.path}
              cellSize={cellSize}
              interactive={false}
              solved={frame.kind === "solved"}
              gradient={ALGO_GRADIENTS.DFS}
              showHeadPulse={frame.kind === "place"}
              highlightCells={frame.kind === "prune" || frame.kind === "backtrack" ? frame.highlight_cells : undefined}
              highlightTone={meta?.tone ?? "danger"}
              candidateCell={frame.kind === "prune" ? frame.candidate_cell : null}
            />

            {/* Step Controls */}
            <div className="w-full max-w-md mt-5 space-y-3">
              <input
                type="range"
                min={0}
                max={Math.max(0, trace.frames.length - 1)}
                value={stepIdx}
                onChange={(e) => {
                  setPlaying(false);
                  setStepIdx(Number(e.target.value));
                }}
                className="w-full accent-primary cursor-pointer"
              />
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => {
                      setPlaying(false);
                      setStepIdx(0);
                    }}
                    className="p-2 rounded-lg border border-border bg-card hover:bg-secondary"
                    title="Reset to step 0"
                  >
                    <RotateCcw className="w-4 h-4" />
                  </button>
                  <button
                    type="button"
                    disabled={stepIdx <= 0}
                    onClick={() => {
                      setPlaying(false);
                      setStepIdx((s) => Math.max(0, s - 1));
                    }}
                    className="p-2 rounded-lg border border-border bg-card hover:bg-secondary disabled:opacity-40"
                    title="Previous step"
                  >
                    <ChevronLeft className="w-4 h-4" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setPlaying((p) => !p)}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-primary text-primary-foreground text-xs font-semibold"
                  >
                    {playing ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
                    {playing ? "Pause" : "Auto Step"}
                  </button>
                  <button
                    type="button"
                    disabled={stepIdx >= trace.frames.length - 1}
                    onClick={() => {
                      setPlaying(false);
                      setStepIdx((s) => Math.min(trace.frames.length - 1, s + 1));
                    }}
                    className="p-2 rounded-lg border border-border bg-card hover:bg-secondary disabled:opacity-40"
                    title="Next step"
                  >
                    <ChevronRight className="w-4 h-4" />
                  </button>
                </div>

                <button
                  type="button"
                  onClick={jumpToNextPrune}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-rose-500/10 text-rose-700 dark:text-rose-300 border border-rose-500/30 text-xs font-semibold hover:bg-rose-500/20"
                >
                  <FastForward className="w-3.5 h-3.5" />
                  Next Prune
                </button>
              </div>
            </div>
          </div>

          {/* Explanation & Pruning Stats Panel */}
          <div className="lg:col-span-5 space-y-4">
            <div className="p-5 rounded-2xl bg-card border border-border shadow-sm space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-mono text-muted-foreground">
                  Step <strong className="text-foreground">{stepIdx + 1}</strong> / {trace.frames.length}
                </span>
                <span
                  className={`px-2.5 py-0.5 rounded-full text-[11px] font-bold border ${
                    meta?.badge ?? "bg-primary/10 text-primary border-primary/30"
                  }`}
                >
                  {meta?.label ?? frame.kind.toUpperCase()}
                </span>
              </div>

              <p className="text-sm leading-relaxed font-medium text-foreground">{frame.detail}</p>

              {frame.kind === "prune" && (
                <div className="text-xs text-muted-foreground bg-secondary/60 rounded-lg p-2.5">
                  Red border = pruned candidate cell. Shaded cells = cells causing the constraint violation.
                </div>
              )}
            </div>

            <div className="p-5 rounded-2xl bg-card border border-border shadow-sm space-y-3">
              <h3 className="text-sm font-bold">Pruning Breakdown (This Trace)</h3>
              <div className="grid grid-cols-2 gap-2 text-xs">
                {[
                  ["dead_end", "Dead-End"],
                  ["connectivity", "Disconnected"],
                  ["parity", "Parity"],
                  ["checkpoint_bound", "CP Bound"],
                ].map(([key, label]) => (
                  <div
                    key={key}
                    className="flex items-center justify-between px-3 py-2 rounded-lg bg-secondary/60"
                  >
                    <span className="text-muted-foreground">{label}</span>
                    <strong className="font-mono text-foreground">
                      {trace.prune_counts[key] ?? 0}
                    </strong>
                  </div>
                ))}
              </div>
              {trace.truncated && (
                <p className="text-[11px] text-muted-foreground">
                  Trace capped at {trace.frames.length} steps for responsive inspection.
                </p>
              )}
            </div>
          </div>
        </div>
      )}
    </section>
  );
};
