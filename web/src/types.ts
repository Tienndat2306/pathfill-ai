export type LevelName = "easy" | "medium" | "hard" | "expert" | "insane";

export interface PresetInfo {
  name: LevelName;
  label: string;
  h: number;
  w: number;
  min_blocked: number;
  max_blocked: number;
  wall_ratio: number;
  min_checkpoints: number;
  max_checkpoints: number;
}

export interface DifficultyMetrics {
  dfs_nodes: number;
  backtracks: number;
  trap_depth: number;
  forced_moves: number;
  guess_moves: number;
  forced_ratio: number;
  score: number;
  estimated_label: string;
  solved_within_budget: boolean;
}

export interface BoardData {
  h: number;
  w: number;
  blocked: number[];
  walls: [number, number][];
  checkpoints: Record<string, number>;
  checkpoint_cells: number[];
  start: number;
  goal: number;
  free_cells: number;
  num_checkpoints: number;
  seed: number | null;
  unique_solution: boolean | null;
  difficulty_label: string | null;
  metrics?: DifficultyMetrics;
}

export interface HintResponse {
  cell: number | null;
  message: string;
}

export interface ValidateResponse {
  valid: boolean;
  reason: string;
  coverage: number;
  free_cells: number;
  checkpoints_reached: number;
  total_checkpoints: number;
  legal_moves: number[];
}

export interface RacerState {
  algo: string;
  status: "IDLE" | "RUNNING" | "SOLVED" | "FAILED";
  path: number[];
  cpu_ms: number;
  nodes: number;
  backtracks: number;
  memory_states: number;
  best_coverage: number;
  best_checkpoints: number;
  violations: number;
  reason: string;
  extra: Record<string, number | string | boolean | null | [number, number, number][]>;
}

export interface ScoreBreakdown {
  algo: string;
  solved: boolean;
  violations: number;
  correctness: number;
  speed: number;
  efficiency: number;
  memory: number;
  reliability: number;
  progress: number;
  total: number;
  cpu_seconds: number;
  cpu_ms: number;
  nodes: number;
  memory_states: number;
  reason: string;
}

export interface CumulativeStanding {
  algo: string;
  rounds: number;
  solved: number;
  total_score: number;
  total_time: number;
  total_nodes: number;
  violations: number;
}

export interface RaceSnapshot {
  type: "race_state";
  level: LevelName;
  base_seed: number;
  current_round: number;
  total_rounds: number;
  timeout: number;
  speed: number;
  running: boolean;
  round_finished: boolean;
  available_algos?: string[];
  selected_algos?: string[];
  board?: BoardData;
  racers: RacerState[];
  round_rankings: ScoreBreakdown[];
  cumulative: CumulativeStanding[];
  rounds_completed: number;
}

export interface VerifyBoardResponse {
  valid_board: boolean;
  error: string;
  solvable: boolean;
  unique_solution: boolean;
  solutions_found: number;
  board: BoardData | null;
  share_code: string;
}

export interface DebugFrame {
  step: number;
  kind: "place" | "prune" | "backtrack" | "solved";
  path: number[];
  candidate_cell: number | null;
  reason: string;
  detail: string;
  highlight_cells: number[];
}

export interface DebugTraceResponse {
  solved: boolean;
  truncated: boolean;
  prune_counts: Record<string, number>;
  frames: DebugFrame[];
}

export interface DailyLeaderboardEntry {
  player: string;
  elapsed_ms: number;
  moves: number;
  submitted_at: string;
}

export interface DailyChallengeResponse {
  date: string;
  seed: number;
  board: BoardData;
  leaderboard: DailyLeaderboardEntry[];
}
