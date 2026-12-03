import type {
  BoardData,
  DailyChallengeResponse,
  DebugTraceResponse,
  HintResponse,
  LevelName,
  PresetInfo,
  ValidateResponse,
  VerifyBoardResponse,
} from "./types";

export async function fetchPresets(): Promise<PresetInfo[]> {
  const res = await fetch("/api/presets");
  if (!res.ok) throw new Error("Failed to load presets");
  const data = await res.json();
  return data.presets as PresetInfo[];
}

export async function generateBoard(level: LevelName, seed?: number): Promise<BoardData> {
  const res = await fetch("/api/board/generate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ level, seed: seed ?? null }),
  });
  if (!res.ok) throw new Error("Failed to generate board");
  return (await res.json()) as BoardData;
}

export async function requestHint(board: BoardData, path: number[]): Promise<HintResponse> {
  const res = await fetch("/api/play/hint", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ board, path }),
  });
  if (!res.ok) throw new Error("Failed to get hint");
  return (await res.json()) as HintResponse;
}

export async function validatePathApi(board: BoardData, path: number[]): Promise<ValidateResponse> {
  const res = await fetch("/api/play/validate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ board, path }),
  });
  if (!res.ok) throw new Error("Failed to validate path");
  return (await res.json()) as ValidateResponse;
}

export function buildWsUrl(path: string): string {
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}${path}`;
}

export async function verifyCustomBoard(board: Record<string, unknown>): Promise<VerifyBoardResponse> {
  const res = await fetch("/api/board/verify", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ board }),
  });
  if (!res.ok) throw new Error("Failed to verify board");
  return (await res.json()) as VerifyBoardResponse;
}

export async function decodeBoardCode(code: string): Promise<VerifyBoardResponse> {
  const res = await fetch("/api/board/decode", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ code }),
  });
  if (!res.ok) throw new Error("Invalid share code");
  return (await res.json()) as VerifyBoardResponse;
}

export async function fetchDebugTrace(board: BoardData, maxSteps = 350): Promise<DebugTraceResponse> {
  const res = await fetch("/api/debug/trace", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ board, max_steps: maxSteps }),
  });
  if (!res.ok) throw new Error("Failed to build debug trace");
  return (await res.json()) as DebugTraceResponse;
}

export async function fetchDailyChallenge(date?: string): Promise<DailyChallengeResponse> {
  const q = date ? `?date=${encodeURIComponent(date)}` : "";
  const res = await fetch(`/api/daily${q}`);
  if (!res.ok) throw new Error("Failed to load daily challenge");
  return (await res.json()) as DailyChallengeResponse;
}

export async function fetchDailyLeaderboard(date?: string): Promise<{
  date: string;
  leaderboard: DailyChallengeResponse["leaderboard"];
}> {
  const q = date ? `?date=${encodeURIComponent(date)}` : "";
  const res = await fetch(`/api/daily/leaderboard${q}`);
  if (!res.ok) throw new Error("Failed to load daily leaderboard");
  return (await res.json()) as {
    date: string;
    leaderboard: DailyChallengeResponse["leaderboard"];
  };
}

export async function submitDailyScore(payload: {
  date: string;
  player_name: string;
  path: number[];
  elapsed_ms: number;
  moves: number;
}): Promise<{ accepted: boolean; date: string; rank: number | null; leaderboard: DailyChallengeResponse["leaderboard"] }> {
  const res = await fetch("/api/daily/submit", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Submission failed" }));
    throw new Error(err.detail || "Submission failed");
  }
  return await res.json();
}
