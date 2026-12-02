import React, { useId, useMemo, useRef } from "react";
import type { BoardData } from "../types";

export interface PathGradient {
  from: string;
  to: string;
  cellTint: string;
}

export const DEFAULT_PLAY_GRADIENT: PathGradient = {
  from: "#E84A28",
  to: "#F5A623",
  cellTint: "rgba(242, 92, 59, 0.14)",
};

export const SOLVED_GRADIENT: PathGradient = {
  from: "#10B981",
  to: "#0EA5E9",
  cellTint: "rgba(16, 185, 129, 0.14)",
};

export const ALGO_GRADIENTS: Record<string, PathGradient> = {
  DFS: { from: "#3B82F6", to: "#60A5FA", cellTint: "rgba(59, 130, 246, 0.14)" },
  BFS: { from: "#10B981", to: "#34D399", cellTint: "rgba(16, 185, 129, 0.14)" },
  "A*": { from: "#F59E0B", to: "#FBBF24", cellTint: "rgba(245, 158, 11, 0.14)" },
  "IDA*": { from: "#06B6D4", to: "#22D3EE", cellTint: "rgba(6, 182, 212, 0.14)" },
  Beam: { from: "#14B8A6", to: "#2DD4BF", cellTint: "rgba(20, 184, 166, 0.14)" },
  SA: { from: "#8B5CF6", to: "#C084FC", cellTint: "rgba(139, 92, 246, 0.14)" },
  Tabu: { from: "#F97316", to: "#FB923C", cellTint: "rgba(249, 115, 22, 0.14)" },
  ACO: { from: "#EC4899", to: "#F472B6", cellTint: "rgba(236, 72, 153, 0.14)" },
  GA: { from: "#84CC16", to: "#A3E635", cellTint: "rgba(132, 204, 22, 0.14)" },
  "CP-SAT": { from: "#6366F1", to: "#818CF8", cellTint: "rgba(99, 102, 241, 0.14)" },
};

interface ZipBoardProps {
  board: BoardData;
  path: number[];
  cellSize: number;
  interactive?: boolean;
  solved?: boolean;
  hintCell?: number | null;
  gradient?: PathGradient;
  showHeadPulse?: boolean;
  pheromones?: [number, number, number][];
  highlightCells?: number[];
  highlightTone?: "danger" | "warning" | "info";
  candidateCell?: number | null;
  onCellInteract?: (cell: number) => void;
}

export const ZipBoard: React.FC<ZipBoardProps> = ({
  board,
  path,
  cellSize,
  interactive = false,
  solved = false,
  hintCell = null,
  gradient = DEFAULT_PLAY_GRADIENT,
  showHeadPulse = true,
  pheromones,
  highlightCells,
  highlightTone = "danger",
  candidateCell = null,
  onCellInteract,
}) => {
  const uid = useId().replace(/:/g, "");
  const draggingRef = useRef(false);
  const lastCellRef = useRef<number | null>(null);

  const blockedSet = useMemo(() => new Set(board.blocked), [board.blocked]);
  const pathSet = useMemo(() => new Set(path), [path]);
  const highlightSet = useMemo(() => new Set(highlightCells ?? []), [highlightCells]);

  const widthPx = board.w * cellSize;
  const heightPx = board.h * cellSize;

  const polylinePoints = useMemo(() => {
    return path
      .map((cell) => {
        const r = Math.floor(cell / board.w);
        const c = cell % board.w;
        return `${c * cellSize + cellSize / 2},${r * cellSize + cellSize / 2}`;
      })
      .join(" ");
  }, [path, board.w, cellSize]);

  const headCoords = useMemo(() => {
    if (path.length === 0) return null;
    const head = path[path.length - 1];
    const r = Math.floor(head / board.w);
    const c = head % board.w;
    return { x: c * cellSize + cellSize / 2, y: r * cellSize + cellSize / 2 };
  }, [path, board.w, cellSize]);

  const wallSegments = useMemo(() => {
    return board.walls.map(([a, b]) => {
      const ra = Math.floor(a / board.w);
      const ca = a % board.w;
      const rb = Math.floor(b / board.w);
      const cb = b % board.w;
      if (ra === rb) {
        const x = Math.max(ca, cb) * cellSize;
        return { x1: x, y1: ra * cellSize + 1, x2: x, y2: (ra + 1) * cellSize - 1 };
      } else {
        const y = Math.max(ra, rb) * cellSize;
        return { x1: ca * cellSize + 1, y1: y, x2: (ca + 1) * cellSize - 1, y2: y };
      }
    });
  }, [board.walls, board.w, cellSize]);

  const triggerCell = (cell: number) => {
    if (!interactive || !onCellInteract) return;
    if (lastCellRef.current === cell) return;
    lastCellRef.current = cell;
    onCellInteract(cell);
  };

  const handlePointerDown = (cell: number, e: React.PointerEvent) => {
    if (!interactive) return;
    e.preventDefault();
    draggingRef.current = true;
    lastCellRef.current = null;
    triggerCell(cell);
  };

  const handlePointerMove = (e: React.PointerEvent) => {
    if (!interactive || !draggingRef.current) return;
    const el = document.elementFromPoint(e.clientX, e.clientY) as HTMLElement | null;
    const cellAttr = el?.closest("[data-cell]")?.getAttribute("data-cell");
    if (cellAttr !== null && cellAttr !== undefined) {
      triggerCell(Number(cellAttr));
    }
  };

  const stopDragging = () => {
    draggingRef.current = false;
    lastCellRef.current = null;
  };

  const strokeW = Math.max(6, Math.round(cellSize * 0.44));
  const wallW = Math.max(3, Math.round(cellSize * 0.1));
  const badgeSize = Math.max(16, Math.round(cellSize * 0.56));
  const fontSize = Math.max(9, Math.round(cellSize * 0.34));
  const diagonal = Math.hypot(widthPx, heightPx);

  return (
    <div
      className="relative inline-block rounded-xl p-[3px] shadow-lg transition-shadow"
      style={{
        backgroundColor: "hsl(var(--board-frame))",
        width: widthPx + 6,
        height: heightPx + 6,
      }}
      onPointerMove={handlePointerMove}
      onPointerUp={stopDragging}
      onPointerCancel={stopDragging}
      onPointerLeave={stopDragging}
    >
      <div
        role="grid"
        aria-label="PathFill game grid"
        className="relative rounded-[9px] overflow-hidden select-none touch-none"
        style={{
          width: widthPx,
          height: heightPx,
          backgroundColor: "hsl(var(--grid-bg))",
          display: "grid",
          gridTemplateColumns: `repeat(${board.w}, ${cellSize}px)`,
          gridTemplateRows: `repeat(${board.h}, ${cellSize}px)`,
        }}
      >
        {/* Grid cells */}
        {Array.from({ length: board.h * board.w }, (_, cell) => {
          const r = Math.floor(cell / board.w);
          const c = cell % board.w;
          const isBlocked = blockedSet.has(cell);
          const isVisited = pathSet.has(cell);
          const isHint = hintCell === cell;
          const isHighlighted = highlightSet.has(cell);
          const isCandidate = candidateCell === cell;
          const cp = board.checkpoints[String(cell)];

          const highlightBg =
            highlightTone === "danger"
              ? "rgba(239, 68, 68, 0.30)"
              : highlightTone === "warning"
              ? "rgba(245, 158, 11, 0.28)"
              : "rgba(59, 130, 246, 0.24)";

          return (
            <div
              key={cell}
              data-cell={cell}
              role="gridcell"
              onPointerDown={(e) => handlePointerDown(cell, e)}
              className={`relative flex items-center justify-center transition-colors duration-100 ${
                interactive && !isBlocked ? "cursor-pointer" : "cursor-default"
              } ${isBlocked ? "blocked-cell-pattern" : ""} ${
                isHint ? "animate-hint-pulse z-20" : ""
              } ${isCandidate ? "ring-2 ring-inset ring-rose-500 z-20" : ""}`}
              style={{
                width: cellSize,
                height: cellSize,
                borderRight: c < board.w - 1 ? "1px solid hsl(var(--grid-border))" : undefined,
                borderBottom: r < board.h - 1 ? "1px solid hsl(var(--grid-border))" : undefined,
                backgroundColor: isBlocked
                  ? undefined
                  : isHighlighted
                  ? highlightBg
                  : isVisited
                  ? gradient.cellTint
                  : undefined,
              }}
            >
              {/* Checkpoint badge */}
              {cp !== undefined && (
                <span
                  className={`relative z-20 flex items-center justify-center rounded-full font-bold tabular-nums transition-transform duration-150 ${
                    isVisited
                      ? "bg-white text-warm-900 shadow-sm scale-105 ring-2 ring-white/80"
                      : "bg-warm-800 text-white dark:bg-warm-100 dark:text-warm-900 shadow-sm"
                  }`}
                  style={{
                    width: badgeSize,
                    height: badgeSize,
                    fontSize,
                    lineHeight: 1,
                  }}
                >
                  {cp}
                </span>
              )}
            </div>
          );
        })}

        {/* Path SVG overlay (inspired by sample's smooth gradient polyline) */}
        <svg
          className="absolute inset-0 pointer-events-none z-10"
          width={widthPx}
          height={heightPx}
          style={{ overflow: "visible" }}
        >
          <defs>
            <linearGradient
              id={`grad-${uid}`}
              x1="0"
              y1="0"
              x2={widthPx}
              y2={heightPx}
              gradientUnits="userSpaceOnUse"
            >
              <stop offset="0%" stopColor={gradient.from} />
              <stop offset="100%" stopColor={gradient.to} />
            </linearGradient>
          </defs>

          {/* ACO Pheromone Heatmap overlay on edges */}
          {pheromones && pheromones.length > 0 && (
            <g>
              {pheromones.map(([u, v, intensity], idx) => {
                const ru = Math.floor(u / board.w);
                const cu = u % board.w;
                const rv = Math.floor(v / board.w);
                const cv = v % board.w;
                const x1 = cu * cellSize + cellSize / 2;
                const y1 = ru * cellSize + cellSize / 2;
                const x2 = cv * cellSize + cellSize / 2;
                const y2 = rv * cellSize + cellSize / 2;
                const clamped = Math.max(0.1, Math.min(1, intensity));
                return (
                  <line
                    key={`ph-${idx}`}
                    x1={x1}
                    y1={y1}
                    x2={x2}
                    y2={y2}
                    stroke="#EC4899"
                    strokeOpacity={0.18 + clamped * 0.58}
                    strokeWidth={Math.max(3, strokeW * (0.45 + clamped * 0.65))}
                    strokeLinecap="round"
                  />
                );
              })}
            </g>
          )}

          {path.length >= 2 && (
            <polyline
              points={polylinePoints}
              fill="none"
              stroke={`url(#grad-${uid})`}
              strokeWidth={strokeW}
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          )}

          {path.length === 1 && headCoords && (
            <circle
              cx={headCoords.x}
              cy={headCoords.y}
              r={strokeW / 2}
              fill={gradient.from}
            />
          )}

          {showHeadPulse && headCoords && !solved && (
            <circle
              cx={headCoords.x}
              cy={headCoords.y}
              r={Math.max(4, strokeW * 0.62)}
              fill="none"
              stroke={gradient.to}
              strokeWidth={2}
              opacity={0.75}
            />
          )}
        </svg>

        {/* Walls SVG overlay */}
        {wallSegments.length > 0 && (
          <svg
            className="absolute inset-0 pointer-events-none z-30"
            width={widthPx}
            height={heightPx}
          >
            {wallSegments.map((seg, i) => (
              <line
                key={i}
                x1={seg.x1}
                y1={seg.y1}
                x2={seg.x2}
                y2={seg.y2}
                stroke="hsl(var(--wall-color))"
                strokeWidth={wallW}
                strokeLinecap="round"
              />
            ))}
          </svg>
        )}

        {/* Solved Shimmer Sweep (inspired by sample) */}
        {solved && (
          <svg
            className="absolute inset-0 pointer-events-none z-40 overflow-hidden rounded-[9px]"
            width={widthPx}
            height={heightPx}
          >
            <defs>
              <linearGradient id={`shimmer-${uid}`} x1="0%" y1="0%" x2="100%" y2="0%">
                <stop offset="0%" stopColor="#E84A28" stopOpacity="0" />
                <stop offset="30%" stopColor="#E84A28" stopOpacity="0.45" />
                <stop offset="50%" stopColor="#F5A623" stopOpacity="0.7" />
                <stop offset="70%" stopColor="#F5A623" stopOpacity="0.45" />
                <stop offset="100%" stopColor="#F5A623" stopOpacity="0" />
              </linearGradient>
            </defs>
            <rect
              x={-widthPx * 0.2}
              y={-heightPx}
              width={Math.max(48, widthPx * 0.16)}
              height={diagonal * 2}
              fill={`url(#shimmer-${uid})`}
              className="animate-shimmer-sweep"
              style={{ transformOrigin: `${widthPx / 2}px ${heightPx / 2}px` }}
            />
          </svg>
        )}
      </div>
    </div>
  );
};
