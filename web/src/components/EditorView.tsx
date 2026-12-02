import React, { useMemo, useState } from "react";
import {
  CheckCircle2,
  Copy,
  Cpu,
  Eraser,
  Gamepad2,
  Link2,
  Play,
  ShieldAlert,
  Square,
  Trash2,
  Upload,
} from "lucide-react";
import { decodeBoardCode, verifyCustomBoard } from "../api";
import type { BoardData, VerifyBoardResponse } from "../types";

interface EditorViewProps {
  onPlayBoard: (board: BoardData) => void;
  onRaceBoard: (board: BoardData) => void;
}

type ToolMode = "checkpoint" | "block" | "wall" | "erase";

const GRID_SIZES = [4, 5, 6, 7, 8, 9, 10];

function edgeKey(a: number, b: number): string {
  return a < b ? `${a}-${b}` : `${b}-${a}`;
}

export const EditorView: React.FC<EditorViewProps> = ({ onPlayBoard, onRaceBoard }) => {
  const [size, setSize] = useState(5);
  const [tool, setTool] = useState<ToolMode>("checkpoint");
  const [blocked, setBlocked] = useState<Set<number>>(() => new Set());
  const [walls, setWalls] = useState<Set<string>>(() => new Set());
  // Ordered list of checkpoint cells: index 0 -> checkpoint 1, index 1 -> checkpoint 2, ...
  const [cpOrder, setCpOrder] = useState<number[]>([0, 24]);
  const [wallFirstCell, setWallFirstCell] = useState<number | null>(null);

  const [verifying, setVerifying] = useState(false);
  const [result, setResult] = useState<VerifyBoardResponse | null>(null);
  const [copiedMsg, setCopiedMsg] = useState<string | null>(null);
  const [importCode, setImportCode] = useState("");
  const [importError, setImportError] = useState<string | null>(null);

  const cellSize = useMemo(() => Math.max(40, Math.min(64, Math.floor(420 / size))), [size]);

  const cpMap = useMemo(() => {
    const m = new Map<number, number>();
    cpOrder.forEach((cell, idx) => m.set(cell, idx + 1));
    return m;
  }, [cpOrder]);

  const handleResize = (newSize: number) => {
    setSize(newSize);
    setBlocked(new Set());
    setWalls(new Set());
    setCpOrder([0, newSize * newSize - 1]);
    setWallFirstCell(null);
    setResult(null);
  };

  const handleClear = () => {
    setBlocked(new Set());
    setWalls(new Set());
    setCpOrder([0, size * size - 1]);
    setWallFirstCell(null);
    setResult(null);
  };

  const handleCellClick = (cell: number) => {
    setResult(null);
    if (tool === "checkpoint") {
      if (blocked.has(cell)) {
        const nb = new Set(blocked);
        nb.delete(cell);
        setBlocked(nb);
      }
      setCpOrder((prev) => {
        if (prev.includes(cell)) {
          return prev.filter((c) => c !== cell);
        }
        return [...prev, cell];
      });
      return;
    }

    if (tool === "block") {
      if (cpOrder.includes(cell)) {
        setCpOrder((prev) => prev.filter((c) => c !== cell));
      }
      setBlocked((prev) => {
        const next = new Set(prev);
        if (next.has(cell)) next.delete(cell);
        else next.add(cell);
        return next;
      });
      return;
    }

    if (tool === "erase") {
      setBlocked((prev) => {
        const next = new Set(prev);
        next.delete(cell);
        return next;
      });
      setCpOrder((prev) => prev.filter((c) => c !== cell));
      setWalls((prev) => {
        const next = new Set(prev);
        for (const k of Array.from(next)) {
          const [a, b] = k.split("-").map(Number);
          if (a === cell || b === cell) next.delete(k);
        }
        return next;
      });
      return;
    }

    if (tool === "wall") {
      if (wallFirstCell === null) {
        setWallFirstCell(cell);
        return;
      }
      if (wallFirstCell === cell) {
        setWallFirstCell(null);
        return;
      }
      const r1 = Math.floor(wallFirstCell / size);
      const c1 = wallFirstCell % size;
      const r2 = Math.floor(cell / size);
      const c2 = cell % size;
      if (Math.abs(r1 - r2) + Math.abs(c1 - c2) === 1) {
        const k = edgeKey(wallFirstCell, cell);
        setWalls((prev) => {
          const next = new Set(prev);
          if (next.has(k)) next.delete(k);
          else next.add(k);
          return next;
        });
        setWallFirstCell(null);
      } else {
        setWallFirstCell(cell);
      }
    }
  };

  const toggleWallDirect = (a: number, b: number, e: React.MouseEvent) => {
    e.stopPropagation();
    setResult(null);
    const k = edgeKey(a, b);
    setWalls((prev) => {
      const next = new Set(prev);
      if (next.has(k)) next.delete(k);
      else next.add(k);
      return next;
    });
  };

  const handleVerify = async () => {
    setVerifying(true);
    setCopiedMsg(null);
    try {
      const checkpoints: Record<string, number> = {};
      cpOrder.forEach((cell, idx) => {
        checkpoints[String(cell)] = idx + 1;
      });
      const wallPairs: [number, number][] = Array.from(walls).map((k) => {
        const [a, b] = k.split("-").map(Number);
        return [a, b];
      });
      const res = await verifyCustomBoard({
        h: size,
        w: size,
        blocked: Array.from(blocked),
        walls: wallPairs,
        checkpoints,
      });
      setResult(res);
    } catch (err) {
      setResult({
        valid_board: false,
        error: err instanceof Error ? err.message : "Verification failed",
        solvable: false,
        unique_solution: false,
        solutions_found: 0,
        board: null,
        share_code: "",
      });
    } finally {
      setVerifying(false);
    }
  };

  const handleCopy = async (text: string, label: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedMsg(label);
      setTimeout(() => setCopiedMsg(null), 2000);
    } catch {
      setCopiedMsg("Copy manually from the box below");
    }
  };

  const handleImport = async () => {
    const raw = importCode.trim();
    if (!raw) return;
    setImportError(null);
    try {
      // Support pasting full URL containing ?puzzle=... or raw code
      let code = raw;
      if (raw.includes("puzzle=")) {
        const u = new URL(raw, window.location.origin);
        code = u.searchParams.get("puzzle") || raw;
      }
      const res = await decodeBoardCode(code);
      if (!res.valid_board || !res.board) {
        setImportError(res.error || "Invalid puzzle code");
        return;
      }
      const b = res.board;
      setSize(b.h);
      setBlocked(new Set(b.blocked));
      setWalls(new Set(b.walls.map(([x, y]) => edgeKey(x, y))));
      setCpOrder(b.checkpoint_cells);
      setResult(res);
      setImportCode("");
    } catch (err) {
      setImportError(err instanceof Error ? err.message : "Failed to decode puzzle");
    }
  };

  const shareUrl = result?.share_code
    ? `${window.location.origin}/?puzzle=${result.share_code}`
    : "";

  const widthPx = size * cellSize;
  const heightPx = size * cellSize;

  return (
    <section className="flex-1 w-full max-w-6xl mx-auto px-4 sm:px-6 pt-5 pb-12 animate-slide-up">
      <div className="mb-5">
        <h1 className="font-display text-2xl sm:text-3xl font-bold tracking-tight">
          Custom Level Editor
        </h1>
        <p className="text-sm text-muted-foreground mt-1">
          Design your own Hamiltonian grid puzzle, verify solvability &amp; unique solution, share via URL, or send straight to the 10-AI Race.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left: Interactive Canvas */}
        <div className="lg:col-span-7 flex flex-col items-center p-5 rounded-2xl bg-card border border-border shadow-sm">
          {/* Grid size selector */}
          <div className="flex flex-wrap items-center justify-center gap-1.5 mb-4">
            <span className="text-xs font-semibold text-muted-foreground mr-1">Grid:</span>
            {GRID_SIZES.map((s) => (
              <button
                key={s}
                type="button"
                onClick={() => handleResize(s)}
                className={`px-2.5 py-1 rounded-lg text-xs font-semibold transition-colors ${
                  size === s
                    ? "bg-primary text-primary-foreground shadow-sm"
                    : "bg-secondary text-muted-foreground hover:text-foreground"
                }`}
              >
                {s}×{s}
              </button>
            ))}
          </div>

          {/* Tool bar */}
          <div className="flex flex-wrap items-center justify-center gap-2 mb-5">
            {(
              [
                ["checkpoint", "Checkpoint (1..K)", Play],
                ["block", "Obstacle", Square],
                ["wall", "Wall (2 cells)", Link2],
                ["erase", "Erase", Eraser],
              ] as const
            ).map(([id, label, Icon]) => (
              <button
                key={id}
                type="button"
                onClick={() => {
                  setTool(id);
                  setWallFirstCell(null);
                }}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border transition-all ${
                  tool === id
                    ? "bg-primary/10 text-primary border-primary/40 shadow-xs"
                    : "bg-card text-muted-foreground border-border hover:bg-secondary hover:text-foreground"
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                {label}
              </button>
            ))}
            <button
              type="button"
              onClick={handleClear}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium text-muted-foreground hover:text-coral-600 hover:bg-coral-500/10 transition-colors"
            >
              <Trash2 className="w-3.5 h-3.5" />
              Reset
            </button>
          </div>

          {/* Editable Grid */}
          <div
            className="relative rounded-xl p-[3px] shadow-md select-none"
            style={{
              backgroundColor: "hsl(var(--board-frame))",
              width: widthPx + 6,
              height: heightPx + 6,
            }}
          >
            <div
              className="relative rounded-[9px] overflow-hidden"
              style={{
                width: widthPx,
                height: heightPx,
                backgroundColor: "hsl(var(--grid-bg))",
                display: "grid",
                gridTemplateColumns: `repeat(${size}, ${cellSize}px)`,
                gridTemplateRows: `repeat(${size}, ${cellSize}px)`,
              }}
            >
              {Array.from({ length: size * size }, (_, cell) => {
                const r = Math.floor(cell / size);
                const c = cell % size;
                const isBlocked = blocked.has(cell);
                const cpNum = cpMap.get(cell);
                const isWallAnchor = wallFirstCell === cell;

                return (
                  <div
                    key={cell}
                    onClick={() => handleCellClick(cell)}
                    className={`relative flex items-center justify-center cursor-pointer transition-colors ${
                      isBlocked ? "blocked-cell-pattern" : "hover:bg-primary/5"
                    } ${isWallAnchor ? "ring-2 ring-inset ring-amber-500 bg-amber-500/15" : ""}`}
                    style={{
                      width: cellSize,
                      height: cellSize,
                      borderRight: c < size - 1 ? "1px solid hsl(var(--grid-border))" : undefined,
                      borderBottom: r < size - 1 ? "1px solid hsl(var(--grid-border))" : undefined,
                    }}
                  >
                    {cpNum !== undefined && (
                      <span
                        className="flex items-center justify-center rounded-full bg-warm-800 text-white dark:bg-warm-100 dark:text-warm-900 font-bold shadow-sm"
                        style={{
                          width: Math.max(22, Math.round(cellSize * 0.48)),
                          height: Math.max(22, Math.round(cellSize * 0.48)),
                          fontSize: Math.max(11, Math.round(cellSize * 0.25)),
                        }}
                      >
                        {cpNum}
                      </span>
                    )}

                    {/* Clickable right border hotspot to toggle vertical wall */}
                    {c < size - 1 && (
                      <div
                        onClick={(e) => toggleWallDirect(cell, cell + 1, e)}
                        title="Click border to toggle wall"
                        className="absolute top-1 bottom-1 -right-[5px] w-[10px] z-30 cursor-col-resize hover:bg-amber-500/35 rounded"
                      />
                    )}
                    {/* Clickable bottom border hotspot to toggle horizontal wall */}
                    {r < size - 1 && (
                      <div
                        onClick={(e) => toggleWallDirect(cell, cell + size, e)}
                        title="Click border to toggle wall"
                        className="absolute left-1 right-1 -bottom-[5px] h-[10px] z-30 cursor-row-resize hover:bg-amber-500/35 rounded"
                      />
                    )}
                  </div>
                );
              })}

              {/* Render walls SVG */}
              <svg
                className="absolute inset-0 pointer-events-none z-20"
                width={widthPx}
                height={heightPx}
              >
                {Array.from(walls).map((k) => {
                  const [a, b] = k.split("-").map(Number);
                  const r1 = Math.floor(a / size);
                  const c1 = a % size;
                  const r2 = Math.floor(b / size);
                  const c2 = b % size;
                  if (r1 === r2) {
                    const x = Math.max(c1, c2) * cellSize;
                    const y1 = r1 * cellSize;
                    return (
                      <line
                        key={k}
                        x1={x}
                        y1={y1}
                        x2={x}
                        y2={y1 + cellSize}
                        stroke="hsl(var(--wall-color))"
                        strokeWidth={5}
                        strokeLinecap="round"
                      />
                    );
                  }
                  const y = Math.max(r1, r2) * cellSize;
                  const x1 = c1 * cellSize;
                  return (
                    <line
                      key={k}
                      x1={x1}
                      y1={y}
                      x2={x1 + cellSize}
                      y2={y}
                      stroke="hsl(var(--wall-color))"
                      strokeWidth={5}
                      strokeLinecap="round"
                    />
                  );
                })}
              </svg>
            </div>
          </div>

          <p className="text-[11px] text-muted-foreground mt-3 text-center">
            Tip: You can click directly on any inner cell border to toggle a wall at any time.
          </p>
        </div>

        {/* Right: Verify, Share & Launch Controls */}
        <div className="lg:col-span-5 flex flex-col gap-4">
          <div className="p-5 rounded-2xl bg-card border border-border shadow-sm space-y-4">
            <div className="flex items-center justify-between text-xs text-muted-foreground">
              <span>Checkpoints: <strong className="text-foreground">{cpOrder.length}</strong></span>
              <span>Obstacles: <strong className="text-foreground">{blocked.size}</strong></span>
              <span>Walls: <strong className="text-foreground">{walls.size}</strong></span>
            </div>

            <button
              type="button"
              disabled={verifying || cpOrder.length < 2}
              onClick={handleVerify}
              className="w-full py-2.5 rounded-xl bg-primary text-primary-foreground font-semibold text-sm shadow-sm hover:opacity-95 disabled:opacity-50 transition-opacity"
            >
              {verifying ? "Checking Solvability & Uniqueness..." : "Verify Solvability & Generate Share Link"}
            </button>

            {result && (
              <div
                className={`p-3.5 rounded-xl border text-xs space-y-2 ${
                  result.solvable
                    ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-800 dark:text-emerald-200"
                    : "bg-coral-500/10 border-coral-500/30 text-coral-800 dark:text-coral-200"
                }`}
              >
                <div className="flex items-center gap-2 font-bold text-sm">
                  {result.solvable ? (
                    <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                  ) : (
                    <ShieldAlert className="w-4 h-4 text-coral-600 shrink-0" />
                  )}
                  {!result.valid_board
                    ? `Invalid Board: ${result.error}`
                    : !result.solvable
                    ? "Unsolvable — no valid Hamiltonian path exists."
                    : result.unique_solution
                    ? "Solvable · Unique Solution!"
                    : "Solvable · Multiple Solutions (2+)"}
                </div>

                {result.board?.metrics && (
                  <div className="font-mono text-[11px] opacity-85">
                    Difficulty: {result.board.metrics.score.toFixed(1)} ({result.board.metrics.estimated_label}) ·
                    DFS nodes: {result.board.metrics.dfs_nodes}
                  </div>
                )}

                {result.solvable && result.board && (
                  <div className="pt-2 space-y-2">
                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => onPlayBoard(result.board!)}
                        className="flex-1 inline-flex items-center justify-center gap-1.5 py-2 rounded-lg bg-emerald-600 text-white font-semibold hover:bg-emerald-700 transition-colors"
                      >
                        <Gamepad2 className="w-3.5 h-3.5" />
                        Play Board
                      </button>
                      <button
                        type="button"
                        onClick={() => onRaceBoard(result.board!)}
                        className="flex-1 inline-flex items-center justify-center gap-1.5 py-2 rounded-lg bg-primary text-primary-foreground font-semibold hover:opacity-95 transition-opacity"
                      >
                        <Cpu className="w-3.5 h-3.5" />
                        Race 10 AIs
                      </button>
                    </div>

                    <div className="flex gap-2">
                      <button
                        type="button"
                        onClick={() => handleCopy(shareUrl, "Share URL copied!")}
                        className="flex-1 inline-flex items-center justify-center gap-1.5 py-1.5 rounded-lg border border-border bg-card text-foreground font-medium hover:bg-secondary transition-colors"
                      >
                        <Link2 className="w-3.5 h-3.5" />
                        Copy Link
                      </button>
                      <button
                        type="button"
                        onClick={() => handleCopy(result.share_code, "Puzzle code copied!")}
                        className="flex-1 inline-flex items-center justify-center gap-1.5 py-1.5 rounded-lg border border-border bg-card text-foreground font-medium hover:bg-secondary transition-colors"
                      >
                        <Copy className="w-3.5 h-3.5" />
                        Copy Code
                      </button>
                    </div>

                    <input
                      type="text"
                      readOnly
                      value={shareUrl}
                      onFocus={(e) => e.currentTarget.select()}
                      className="w-full px-2.5 py-1.5 rounded-lg bg-background/80 border border-border font-mono text-[11px] text-foreground"
                    />
                    {copiedMsg && <div className="text-[11px] font-semibold">{copiedMsg}</div>}
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Import / Load from Code or URL */}
          <div className="p-5 rounded-2xl bg-card border border-border shadow-sm space-y-3">
            <h3 className="text-sm font-bold flex items-center gap-1.5">
              <Upload className="w-4 h-4 text-primary" />
              Load Shared Puzzle
            </h3>
            <div className="flex gap-2">
              <input
                type="text"
                value={importCode}
                onChange={(e) => setImportCode(e.target.value)}
                placeholder="Paste share URL or puzzle code..."
                className="flex-1 px-3 py-1.5 rounded-lg bg-background border border-border text-xs font-mono"
              />
              <button
                type="button"
                onClick={handleImport}
                className="px-3.5 py-1.5 rounded-lg bg-secondary hover:bg-secondary/80 text-foreground text-xs font-semibold transition-colors"
              >
                Load
              </button>
            </div>
            {importError && <p className="text-xs text-coral-600">{importError}</p>}
          </div>
        </div>
      </div>
    </section>
  );
};
