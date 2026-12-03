// Shapes mirror the JSON returned by api/server.py.

export interface AwsStatus {
  credentials: boolean;
  bedrock_access: boolean;
  account: string | null;
  region: string;
  error: string | null;
}

export interface PatternInfo {
  keys: string[];
  descriptions: Record<string, string>;
}

export interface CallRow {
  turn: number;
  agent: string;
  decision_type: string;
  model_id: string;
  used_llm: boolean;
  input_tokens: number;
  output_tokens: number;
  cache_read_tokens: number;
  cache_write_tokens: number;
  total_tokens: number;
  cost_usd: number;
  latency_ms: number;
}

export interface GameSummary {
  num_calls: number;
  num_llm_calls: number;
  num_heuristic_calls: number;
  total_input_tokens: number;
  total_output_tokens: number;
  total_tokens: number;
  total_cache_read_tokens: number;
  total_cache_write_tokens: number;
  cache_hit_rate: number;
  total_cost_usd: number;
  calls: CallRow[];
}

export interface RunRecord {
  run_id: string;
  mode_label: string;
  pattern_label: string;
  status: string;
  turns_played: number;
  total_tokens: number;
  total_cost_usd: number;
  num_llm_calls: number;
  num_heuristic_calls: number;
  cache_hit_rate: number;
}

export interface BoardRow {
  location: string;
  contents: string;
  horcruxes: string;
}

export interface AgentMove {
  action: unknown;
  narration: string;
}

export interface TurnEvent {
  turn: number;
  harry: AgentMove | null;
  voldemort: AgentMove | null;
  board: BoardRow[];
  status: string;
}

export interface ActivityEvent {
  turn: number;
  agent: "harry" | "voldemort";
  kind: "routing" | "thinking" | "tool";
  label: string;
  location?: string | null;
  model_id?: string;
}
export interface DoneEvent {
  game_id: string;
  status: string;
  turns_played: number;
  summary: GameSummary;
  run_record: RunRecord;
}

export interface DashboardRun {
  run_id: string;
  mode_label: string;
  pattern_label: string;
  status: string;
  turns_played: number;
  total_tokens: number;
  total_cost_usd: number;
  cache_hit_rate: number;
  num_llm_calls: number;
  num_heuristic_calls: number;
  timestamp: number;
}

export interface GameResult {
  summary: GameSummary;
  runRecord: RunRecord;
  status: string;
  gameId: string;
}
