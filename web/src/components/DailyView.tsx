import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Calendar, CheckCircle2, ChevronLeft, ChevronRight, Flame, RotateCcw, Send, Trophy, Undo2 } from "lucide-react";
import { fetchDailyChallenge, fetchDailyLeaderboard, submitDailyScore } from "../api";
import { countOrderedCheckpoints, evaluateStep, formatTime, makeWallSet } from "../gameLogic";
import type { DailyChallengeResponse, DailyLeaderboardEntry } from "../types";
import { DEFAULT_PLAY_GRADIENT, SOLVED_GRADIENT, ZipBoard } from "./ZipBoard";

function shiftIsoDate(dateStr: string, deltaDays: number): string {
  const ms = new Date(`${dateStr}T00:00:00Z`).getTime() + deltaDays * 86_400_000;
  return new Date(ms).toISOString().slice(0, 10);
}

interface StreakStore {
  streak: number;
  lastSolvedDate: string | null;
  solvedDates: string[];
}

const STREAK_KEY = "pathfill-daily-streak-v1";

function loadStreak(): StreakStore {
  try {
    const raw = window.localStorage.getItem(STREAK_KEY);
    if (raw) return JSON.parse(raw) as StreakStore;
  } catch {
    // ignore
  }
  return { streak: 0, lastSolvedDate: null, solvedDates: [] };
}

function recordDailyWin(dateStr: string): StreakStore {
  const cur = loadStreak();
  if (cur.solvedDates.includes(dateStr)) return cur;
  const solvedDates = [...cur.solvedDates, dateStr].sort();
  let streak = 1;
  if (cur.lastSolvedDate) {
    const prev = new Date(`${cur.lastSolvedDate}T00:00:00Z`).getTime();
    const now = new Date(`${dateStr}T00:00:00Z`).getTime();
    const diffDays = Math.round((now - prev) / 86_400_000);
    if (diffDays === 1) streak = cur.streak + 1;
  }
  const next: StreakStore = { streak, lastSolvedDate: dateStr, solvedDates };
  window.localStorage.setItem(STREAK_KEY, JSON.stringify(next));
  return next;
}

export const DailyView: React.FC = () => {
  const [daily, setDaily] = useState<DailyChallengeResponse | null>(null);
  const [path, setPath] = useState<number[]>([]);
  const [moves, setMoves] = useState(0);
  const [elapsed, setElapsed] = useState(0);
  const [started, setStarted] = useState(false);
  const [solved, setSolved] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [playerName, setPlayerName] = useState(() => window.localStorage.getItem("pathfill-player-name") || "");
  const [submitted, setSubmitted] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [streakInfo, setStreakInfo] = useState<StreakStore>(() => loadStreak());
  const [leaderboardDate, setLeaderboardDate] = useState<string>("");
  const [leaderboard, setLeaderboard] = useState<DailyLeaderboardEntry[]>([]);
  const [leaderboardLoading, setLeaderboardLoading] = useState(false);
  const [leaderboardError, setLeaderboardError] = useState<string | null>(null);
  const lbRequestIdRef = useRef(0);

  const loadDaily = useCallback(() => {
    setLoadError(null);
    fetchDailyChallenge()
      .then((data) => {
        setDaily(data);
        setPath([data.board.start]);
        setLeaderboardDate(data.date);
        setLeaderboard(data.leaderboard);
        setLeaderboardError(null);
      })
      .catch((err) => {
        setLoadError(
          err instanceof Error
            ? `${err.message}. If you just updated the app, please restart "python -m pathfill".`
            : "Failed to load Daily Challenge."
        );
      });
  }, []);

  const handleSelectLeaderboardDate = useCallback(
    (nextDate: string) => {
      if (!daily || !nextDate) return;
      const clamped = nextDate > daily.date ? daily.date : nextDate;
      setLeaderboardDate(clamped);
      setLeaderboardError(null);
      setLeaderboardLoading(true);
      const reqId = ++lbRequestIdRef.current;
      fetchDailyLeaderboard(clamped)
        .then((res) => {
          if (reqId !== lbRequestIdRef.current) return;
          setLeaderboardDate(res.date);
          setLeaderboard(res.leaderboard);
        })
        .catch((err) => {
          if (reqId !== lbRequestIdRef.current) return;
          setLeaderboardError(err instanceof Error ? err.message : "Failed to load leaderboard");
        })
        .finally(() => {
          if (reqId === lbRequestIdRef.current) setLeaderboardLoading(false);
        });
    },
    [daily]
  );

  useEffect(() => {
    loadDaily();
  }, [loadDaily]);

  useEffect(() => {
    if (!started || solved) return;
    const t = window.setInterval(() => setElapsed((e) => e + 0.1), 100);
    return () => window.clearInterval(t);
  }, [started, solved]);

  const board = daily?.board ?? null;
  const blockedSet = useMemo(() => new Set(board?.blocked ?? []), [board]);
  const wallSet = useMemo(() => makeWallSet(board?.walls ?? []), [board]);

  const handleCellInteract = useCallback(
    (cell: number) => {
      if (!board || solved) return;
      setFeedback(null);
      setPath((prev) => {
        if (prev.length === 0) return [board.start];
        const idx = prev.indexOf(cell);
        if (idx !== -1 && idx < prev.length - 1) {
          return prev.slice(0, idx + 1);
        }
        const ev = evaluateStep(board, prev, cell, blockedSet, wallSet);
        if (!ev.allowed) {
          if (ev.message) setFeedback(ev.message);
          return prev;
        }
        if (!started) setStarted(true);
        setMoves((m) => m + 1);
        const next = [...prev, cell];
        if (next.length === board.free_cells && cell === board.goal) {
          setSolved(true);
          if (daily) setStreakInfo(recordDailyWin(daily.date));
        }
        return next;
      });
    },
    [board, solved, blockedSet, wallSet, started, daily]
  );

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!daily || !solved || submitting || submitted) return;
    setSubmitting(true);
    try {
      const name = playerName.trim() || "Player";
      window.localStorage.setItem("pathfill-player-name", name);
      const res = await submitDailyScore({
        date: daily.date,
        player_name: name,
        path,
        elapsed_ms: Math.max(100, Math.round(elapsed * 1000)),
        moves: Math.max(1, moves),
      });
      setDaily((prev) => (prev ? { ...prev, leaderboard: res.leaderboard } : prev));
      lbRequestIdRef.current += 1;
      setLeaderboardDate(daily.date);
      setLeaderboard(res.leaderboard);
      setLeaderboardError(null);
      setLeaderboardLoading(false);
      setSubmitted(true);
    } catch (err) {
      setFeedback(err instanceof Error ? err.message : "Failed to submit score");
    } finally {
      setSubmitting(false);
    }
  };

  const cellSize = useMemo(() => {
    if (!board) return 52;
    return Math.max(36, Math.min(58, Math.floor(410 / Math.max(board.h, board.w))));
  }, [board]);

  if (loadError) {
    return (
      <div className="flex-1 flex flex-col items-center justify-center py-24 px-4 text-center gap-3">
        <p className="text-sm font-medium text-coral-600 max-w-md">{loadError}</p>
        <button
          type="button"
          onClick={loadDaily}
          className="px-4 py-1.5 rounded-lg bg-primary text-primary-foreground text-xs font-semibold"
        >
          Retry
        </button>
      </div>
    );
  }

  if (!daily || !board) {
    return (
      <div className="flex-1 flex items-center justify-center py-24 text-sm text-muted-foreground">
        Loading today&apos;s Daily Challenge...
      </div>
    );
  }

  const cps = countOrderedCheckpoints(board, path);

  return (
    <section className="flex-1 w-full max-w-6xl mx-auto px-4 sm:px-6 pt-5 pb-12 animate-slide-up">
      <div className="flex flex-wrap items-center justify-between gap-4 mb-6">
        <div>
          <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-amber-500/15 text-amber-700 dark:text-amber-300 text-xs font-bold mb-1.5">
            <Calendar className="w-3.5 h-3.5" />
            Daily Puzzle · {daily.date} · Seed #{daily.seed}
          </div>
          <h1 className="font-display text-2xl sm:text-3xl font-bold tracking-tight">
            Daily Challenge
          </h1>
        </div>

        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2 px-3.5 py-2 rounded-xl bg-card border border-border shadow-xs">
            <Flame className="w-5 h-5 text-orange-500" />
            <div className="leading-tight">
              <div className="text-[10px] uppercase tracking-wider text-muted-foreground font-semibold">Streak</div>
              <div className="text-base font-bold tabular-nums">{streakInfo.streak} day{streakInfo.streak === 1 ? "" : "s"}</div>
            </div>
          </div>
          <div className="px-3.5 py-2 rounded-xl bg-card border border-border shadow-xs leading-tight">
            <div className="text-[10px] uppercase tracking-wider text-muted-foreground font-semibold">Timer</div>
            <div className="text-base font-mono font-bold tabular-nums">{formatTime(elapsed)}</div>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Daily Board */}
        <div className="lg:col-span-7 flex flex-col items-center p-5 rounded-2xl bg-card border border-border shadow-sm">
          <ZipBoard
            board={board}
            path={path}
            cellSize={cellSize}
            interactive={!solved}
            solved={solved}
            gradient={solved ? SOLVED_GRADIENT : DEFAULT_PLAY_GRADIENT}
            onCellInteract={handleCellInteract}
          />

          <div className="w-full max-w-md mt-4 flex items-center justify-between text-xs text-muted-foreground">
            <span>Cells: <strong className="text-foreground">{path.length}/{board.free_cells}</strong></span>
            <span>Checkpoints: <strong className="text-foreground">{cps}/{board.num_checkpoints}</strong></span>
            <span>Moves: <strong className="text-foreground">{moves}</strong></span>
          </div>

          <div className="mt-4 flex items-center gap-2">
            <button
              type="button"
              disabled={solved || path.length <= 1}
              onClick={() => setPath((p) => (p.length > 1 ? p.slice(0, -1) : p))}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border bg-card text-xs font-semibold hover:bg-secondary disabled:opacity-40"
            >
              <Undo2 className="w-3.5 h-3.5" />
              Undo
            </button>
            <button
              type="button"
              disabled={solved}
              onClick={() => {
                setPath([board.start]);
                setFeedback(null);
              }}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border bg-card text-xs font-semibold hover:bg-secondary disabled:opacity-40"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              Clear
            </button>
          </div>

          {feedback && (
            <div className="mt-3 px-3 py-2 rounded-lg bg-amber-500/10 border border-amber-500/30 text-xs text-amber-800 dark:text-amber-200">
              {feedback}
            </div>
          )}

          {solved && (
            <div className="w-full max-w-md mt-4 p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/30 space-y-3">
              <div className="flex items-center gap-2 font-bold text-emerald-700 dark:text-emerald-300 text-sm">
                <CheckCircle2 className="w-4 h-4" />
                Daily Puzzle Solved in {formatTime(elapsed)}!
              </div>
              {!submitted ? (
                <form onSubmit={handleSubmit} className="flex gap-2">
                  <input
                    type="text"
                    value={playerName}
                    onChange={(e) => setPlayerName(e.target.value)}
                    placeholder="Your name for leaderboard..."
                    maxLength={24}
                    className="flex-1 px-3 py-1.5 rounded-lg bg-background border border-border text-xs"
                  />
                  <button
                    type="submit"
                    disabled={submitting}
                    className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-semibold hover:bg-emerald-700 disabled:opacity-50"
                  >
                    <Send className="w-3.5 h-3.5" />
                    Submit
                  </button>
                </form>
              ) : (
                <p className="text-xs text-emerald-700 dark:text-emerald-300 font-medium">
                  Score recorded on today&apos;s leaderboard!
                </p>
              )}
            </div>
          )}
        </div>

        {/* Daily Leaderboard */}
        <div className="lg:col-span-5 p-5 rounded-2xl bg-card border border-border shadow-sm">
          <div className="flex items-center justify-between gap-2 mb-3">
            <div className="flex items-center gap-1.5 min-w-0">
              <Trophy className="w-4 h-4 sm:w-5 sm:h-5 text-amber-500 shrink-0" />
              <h2 className="font-bold text-sm sm:text-base truncate">
                {leaderboardDate === daily.date
                  ? "Today's Leaderboard"
                  : "Leaderboard History"}
              </h2>
            </div>

            <div className="flex items-center gap-1 shrink-0">
              <button
                type="button"
                title="Previous day"
                onClick={() => handleSelectLeaderboardDate(shiftIsoDate(leaderboardDate || daily.date, -1))}
                className="p-1 rounded-lg border border-border bg-background hover:bg-secondary text-muted-foreground hover:text-foreground transition-colors"
              >
                <ChevronLeft className="w-3.5 h-3.5" />
              </button>
              <input
                type="date"
                aria-label="Leaderboard date"
                value={leaderboardDate || daily.date}
                max={daily.date}
                onChange={(e) => handleSelectLeaderboardDate(e.target.value)}
                className="w-[118px] px-1.5 py-1 rounded-lg border border-border bg-background text-[11px] font-mono tabular-nums text-foreground"
              />
              <button
                type="button"
                title="Next day"
                disabled={(leaderboardDate || daily.date) >= daily.date}
                onClick={() => handleSelectLeaderboardDate(shiftIsoDate(leaderboardDate || daily.date, 1))}
                className="p-1 rounded-lg border border-border bg-background hover:bg-secondary text-muted-foreground hover:text-foreground transition-colors disabled:opacity-40 disabled:pointer-events-none"
              >
                <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>

          {leaderboardDate && leaderboardDate !== daily.date && (
            <div className="flex justify-end -mt-1.5 mb-3">
              <button
                type="button"
                onClick={() => handleSelectLeaderboardDate(daily.date)}
                className="px-2 py-0.5 rounded-md bg-primary/10 text-primary text-[11px] font-semibold hover:bg-primary/20 transition-colors"
              >
                Back to Today
              </button>
            </div>
          )}

          {leaderboardError ? (
            <p className="text-xs text-coral-600 py-8 text-center">{leaderboardError}</p>
          ) : leaderboardLoading ? (
            <p className="text-xs text-muted-foreground py-8 text-center">
              Loading leaderboard for {leaderboardDate}...
            </p>
          ) : leaderboard.length === 0 ? (
            <p className="text-xs text-muted-foreground py-8 text-center">
              {leaderboardDate === daily.date
                ? "No scores yet today — be the first to solve and claim #1!"
                : `No scores recorded for ${leaderboardDate}.`}
            </p>
          ) : (
            <div className="space-y-1.5">
              {leaderboard.map((entry, idx) => (
                <div
                  key={`${entry.player}-${entry.submitted_at}-${idx}`}
                  className="flex items-center justify-between px-3 py-2 rounded-lg bg-secondary/50 text-xs"
                >
                  <div className="flex items-center gap-2.5">
                    <span className="font-mono font-bold text-muted-foreground w-5">#{idx + 1}</span>
                    <span className="font-semibold text-foreground">{entry.player}</span>
                  </div>
                  <div className="flex items-center gap-3 font-mono tabular-nums text-muted-foreground">
                    <strong className="text-foreground">{(entry.elapsed_ms / 1000).toFixed(1)}s</strong>
                    <span>{entry.moves} mv</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </section>
  );
};
