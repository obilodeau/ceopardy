// SPDX-License-Identifier: GPL-3.0-or-later
import type { CanvasName, Drawings, Redaction } from "@/canvas/strokes";

// Type shapes shared across the front-end. Mirror the JSON the Python back-end
// emits (see ceopardy/api/routes.py and the /game Socket.IO namespace).

export interface Team {
  tid: string;
  name: string;
  score: number;
}

export interface QuestionState {
  answered: boolean;
  team_scores?: Record<string, number>;
}

export type QuestionsMap = Record<string, QuestionState>;

export interface AppConfig {
  NB_TEAMS?: number;
  VARIABLE_TEAMS?: boolean;
  CATEGORIES_PER_GAME?: number;
  QUESTIONS_PER_CATEGORY?: number;
  SCORE_TICK?: number;
  ONLINE_MODE?: boolean;
  DAILYDOUBLE_WAIGER_MIN?: number;
}

export type GameState =
  | "uninitialized"
  | "in_round"
  | "in_final"
  | "finished"
  | "between_rounds";

export interface UiState {
  question: string;
  team: string;
  dailydouble: "" | "enabled" | "revealed";
  message: string;
  "message-text": string;
  thinking: string;
  buzzers: "" | "open";
  // Comma-separated tids marked wrong on this clue, who can't buzz again.
  "locked-out": string;
  "overlay-big": string;
  "overlay-small": string;
  "overlay-question": string;
  "container-header": string;
  "container-footer": string;
  [key: string]: string;
}

export interface ActiveQuestion {
  text?: string;
  category?: string;
  dailydouble?: boolean;
}

export interface Range {
  min: number;
  max: number;
}

export interface DailyDoubleWager {
  team: string;
  amount: number;
}

export interface ServerMessage {
  id?: string;
  title?: string;
  text?: string;
  custom?: boolean;
}

// /api/v1/state payload (and the equivalent on the "state" socket event).
export interface ServerState {
  config?: AppConfig;
  game_state?: GameState;
  round?: number;
  rounds?: number;
  round_file?: string | null;
  teams?: Team[];
  categories?: string[];
  questions?: QuestionsMap;
  state?: Partial<UiState>;
  active_question?: ActiveQuestion | null;
  messages?: ServerMessage[];
  sounds?: SoundMap;
  dailydouble_range?: Range;
  dailydouble_wager?: DailyDoubleWager | null;
  final?: FinalPublic | null;
  final_next?: boolean;
}

// ---- Final Jeopardy -------------------------------------------------------
export type FinalPhase = "category" | "wagers" | "clue" | "reveal";
export type FinalDisplay = "category" | "clue" | "answer" | "wager" | "scores";

export interface FinalShownTeam {
  name: string;
  drawings: Partial<Drawings>;
  redactions: Partial<Record<CanvasName, Redaction[]>>;
  wager: number | null;
}

// What the viewer may know: only teams the host has shown.
export interface FinalPublic {
  phase: FinalPhase;
  display: FinalDisplay;
  tid: string | null;
  category: string;
  clue: string | null;
  shown: Record<string, FinalShownTeam>;
}

export interface FinalEntry {
  wager: number | null;
  response: -1 | 0 | 1 | null;
  answer_shown: boolean;
  wager_shown: boolean;
}

// GET /api/v1/final/host: everything the host's final page needs but the
// live drawings, which come over /final-host.
export interface FinalHost {
  phase: FinalPhase | null;
  display: FinalDisplay | null;
  tid: string | null;
  category: string;
  clue: string;
  entries: Record<string, FinalEntry>;
  scores_before: Record<string, number>;
  projected: Record<string, number>;
  ranges: Record<string, [number, number]>;
  order: string[];
  redactions: Record<string, Partial<Record<CanvasName, Redaction[]>>>;
  music_installed: boolean;
}

// Socket event payloads (one per `s.on("...")` subscription in the store).
export interface QuestionShowEvent {
  qid: string;
  text: string;
  category: string;
  dailydouble: boolean;
}

export interface DailyDoubleEvent {
  qid: string;
  category: string;
  team?: string;
  range?: Range;
}

export interface DailyDoubleRevealEvent {
  qid: string;
  text: string;
  category: string;
}

export interface DailyDoubleRangeEvent {
  team?: string;
  range?: Range;
}

export interface DailyDoubleWagerEvent {
  team: string | null;
  amount: number | null;
}

export interface BoardUpdateEvent {
  questions: QuestionsMap;
  teams?: Team[];
}

export interface TeamSelectEvent {
  tid?: string | null;
}

export interface TeamRouletteEvent {
  sequence: string[];
  winner: string;
}

export interface TeamNamesEvent {
  names: Record<string, string>;
}

// Players connected per team on the web buzzers.
export type BuzzerPresence = Record<string, number>;

export interface BuzzResultEntry {
  tid: string;
  reaction_ms: number;
  suspicious: boolean;
}

// The numbers behind a web buzzer race, fastest first.
export interface BuzzResultEvent {
  winner: string;
  entries: BuzzResultEntry[];
  // Second and third teams close enough to the winner to show on the viewer.
  close: string[];
}

export interface BuzzersEvent {
  open: boolean;
  locked_out: string[];
}

export interface OverlayBigEvent {
  html?: string;
  id?: string;
}

/** Sound registry served by the back-end: logical name -> URL. */
export type SoundMap = Record<string, string>;

export interface SoundEvent {
  name: string;
  action: "play" | "stop";
}

export type SoundboardEvent =
  | { action: "play"; url: string; volume: number }
  | { action: "stop" }
  | { action: "volume"; volume: number };

export interface SoundboardPresenceEvent {
  count: number;
}

export interface SliderEvent {
  id: string;
  value: string | number;
}

export interface RedirectEvent {
  url?: string;
}

// REST request/response shapes.
export interface SubmitAnswerPayload {
  id: string;
  answers: Record<string, number>;
}

export interface SelectQuestionResponse {
  result?: string;
  dailydouble?: boolean;
  dailydouble_range?: Range;
  team?: string;
}

export interface InitPayload {
  action: "new" | "next-round" | "resume";
  name?: string;
  rounds?: 1 | 2;
}

export interface BuzzerLinksResponse {
  public_url: string;
  tunnel: "ngrok" | "manual" | "none";
  links: Record<string, string>;
  presence: BuzzerPresence;
}

export interface SoundboardLinkResponse {
  link: string;
  presence: number;
}

export interface ApiOk {
  result?: string;
  [key: string]: unknown;
}
