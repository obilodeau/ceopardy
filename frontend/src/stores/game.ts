// SPDX-License-Identifier: GPL-3.0-or-later
import { defineStore } from "pinia";
import type { Socket } from "socket.io-client";

import { api } from "@/api";
import { useSound } from "@/composables/useSound";
import { getSocket } from "@/socket";
import type {
  ActiveQuestion,
  AppConfig,
  BoardUpdateEvent,
  BuzzerPresence,
  BuzzersEvent,
  BuzzResultEvent,
  DailyDoubleEvent,
  DailyDoubleRangeEvent,
  DailyDoubleRevealEvent,
  DailyDoubleWager,
  DailyDoubleWagerEvent,
  FinalDisplay,
  FinalPhase,
  FinalPublic,
  GameState,
  OverlayBigEvent,
  QuestionShowEvent,
  QuestionsMap,
  Range,
  RedirectEvent,
  ServerMessage,
  ServerState,
  SliderEvent,
  SoundboardEvent,
  SoundboardPresenceEvent,
  SoundEvent,
  SoundMap,
  Team,
  TeamNamesEvent,
  TeamRouletteEvent,
  TeamSelectEvent,
  UiState,
} from "@/types";

// Single source of truth for the game state that both the host and viewer
// views read from. Server broadcasts keep this in sync across windows.

interface GameStoreState {
  initialized: boolean;
  config: AppConfig;
  game_state: GameState;
  round: number;
  rounds: number;
  // The file the current round was loaded from.
  round_file: string;
  teams: Team[];
  categories: string[];
  questions: QuestionsMap;
  ui_state: UiState;
  active_question: ActiveQuestion;
  messages: ServerMessage[];
  // Sound name -> URL, served by the back-end so the registry lives in
  // exactly one place (SOUND_FILES in ceopardy/utils.py).
  sounds: SoundMap;
  dailydouble_range: Range;
  dailydouble_wager: DailyDoubleWager | null;
  // Incremented every time the server fires a new daily-double. Lets the
  // viewer trigger the flip animation without watching for state changes
  // that might bounce during reconnects.
  dailydoubleTrigger: number;
  buzzerPresence: BuzzerPresence;
  // The last buzzer race, shown to the host until the next clue.
  lastBuzz: BuzzResultEvent | null;
  // tid -> ms behind the winner, for close teams on the viewer's cards. Kept
  // apart from lastBuzz: it goes on question-hide and when buzzers unlock.
  closeMargins: Record<string, number>;
  // Bumped when a team's link is replaced, so drawers fetch them again.
  buzzerLinksVersion: number;
  soundboardPresence: number;
  // Bumped when the soundboard link is replaced.
  soundboardLinkVersion: number;
  socket: Socket | null;
  rouletteTarget: string | null;
  // Set by HostView on mount. Host skips the roulette animation and jumps
  // straight to the winner so the operator can re-roll quickly for showmanship.
  isHost: boolean;
  _rouletteTimer: ReturnType<typeof setInterval> | null;
  // The final round as the viewer sees it; null outside it.
  final: FinalPublic | null;
  // Whether finishing this round starts the final round.
  finalNext: boolean;
  // Bumped when the host's final data changed, so the final page refetches.
  finalHostVersion: number;
}

export const useGameStore = defineStore("game", {
  state: (): GameStoreState => ({
    initialized: false,
    config: {}, // populated from /api/v1/state on connect
    game_state: "uninitialized",
    round: 1,
    rounds: 1,
    round_file: "",
    teams: [], // [{tid, name, score}]
    categories: [], // ['Cat1', ...]
    questions: {}, // { c1q1: { answered: bool, team_scores: {team1: 100} } }
    ui_state: {
      question: "",
      team: "",
      dailydouble: "",
      message: "",
      "message-text": "",
      thinking: "",
      buzzers: "",
      "locked-out": "",
      "overlay-big": "",
      "overlay-small": "",
      "overlay-question": "",
      "container-header": "",
      "container-footer": "",
    },
    active_question: {},
    messages: [],
    sounds: {},
    dailydouble_range: { min: 0, max: 0 },
    // {team, amount} as the host moves the wager slider during a DD; null
    // outside DD or before the operator has set anything.
    dailydouble_wager: null,
    dailydoubleTrigger: 0,
    buzzerPresence: {},
    lastBuzz: null,
    closeMargins: {},
    buzzerLinksVersion: 0,
    soundboardPresence: 0,
    soundboardLinkVersion: 0,
    socket: null,
    rouletteTarget: null,
    isHost: false,
    _rouletteTimer: null,
    final: null,
    finalNext: false,
    finalHostVersion: 0,
  }),

  getters: {
    // Config getters with sane defaults so components can use them without
    // having to guard against the brief window between mount and the first
    // /api/v1/state response.
    questionsPerCategory: (s): number => s.config.QUESTIONS_PER_CATEGORY ?? 5,
    scoreTick: (s): number => s.config.SCORE_TICK ?? 200,
    // Online mode moves every sound from the host to the viewer, which is
    // the tab being screen-shared during an online event.
    onlineMode: (s): boolean => s.config.ONLINE_MODE ?? false,

    isInProgress: (s): boolean =>
      s.game_state === "in_round" || s.game_state === "in_final",
    isFinished: (s): boolean => s.game_state === "finished",
    isFinal: (s): boolean => s.game_state === "in_final",
    finalPhase: (s): FinalPhase | null => s.final?.phase ?? null,
    finalDisplay: (s): FinalDisplay | null => s.final?.display ?? null,
    isBetweenRounds: (s): boolean => s.game_state === "between_rounds",
    hasNextRound: (s): boolean => s.round < s.rounds,
    teamByTid:
      (s) =>
      (tid: string): Team | undefined =>
        s.teams.find((t) => t.tid === tid),
    activeQuestionId: (s): string => s.ui_state.question || "",
    selectedTeam: (s): string => s.ui_state.team || "",
    isDailyDouble: (s): boolean =>
      s.ui_state.dailydouble === "enabled" ||
      s.ui_state.dailydouble === "revealed",
    isDailyDoubleRevealed: (s): boolean =>
      s.ui_state.dailydouble === "revealed",
    bigOverlayHtml: (s): string => s.ui_state["overlay-big"] || "",
    // Waiting music is the only sound with duration, so the server keeps
    // its on/off state and clients joining mid-break pick it up.
    isThinking: (s): boolean => !!s.ui_state.thinking,
    buzzersOpen: (s): boolean => s.ui_state.buzzers === "open",
    closeMarginOf:
      (s) =>
      (tid: string): number | undefined =>
        s.closeMargins[tid],
    lockedOut: (s): string[] =>
      (s.ui_state["locked-out"] || "").split(",").filter(Boolean),
    questionAnswered:
      (s) =>
      (qid: string): boolean =>
        !!s.questions[qid]?.answered,
  },

  actions: {
    async refresh(): Promise<void> {
      const data = await api.state();
      this.applyServerState(data);
      this.initialized = true;
    },

    applyServerState(data: ServerState): void {
      if (data.config) this.config = { ...this.config, ...data.config };
      if (data.game_state) this.game_state = data.game_state;
      if (data.round) this.round = data.round;
      if (data.rounds) this.rounds = data.rounds;
      if (data.round_file !== undefined)
        this.round_file = data.round_file ?? "";
      if (data.teams) this.teams = data.teams;
      if (data.categories) this.categories = data.categories;
      if (data.questions) this.questions = data.questions;
      if (data.state) {
        for (const [k, v] of Object.entries(data.state)) {
          if (v !== undefined) this.ui_state[k] = v;
        }
        // A reconnect may have missed question-hide or the buzzers unlocking.
        if (data.state.question === "" || data.state.buzzers === "open") {
          this.closeMargins = {};
        }
      }
      if (data.active_question !== undefined)
        this.active_question = data.active_question || {};
      if (data.messages) this.messages = data.messages;
      if (data.sounds) this.sounds = data.sounds;
      if (data.dailydouble_range)
        this.dailydouble_range = data.dailydouble_range;
      if (data.dailydouble_wager !== undefined)
        this.dailydouble_wager = data.dailydouble_wager;
      if (data.final !== undefined) this.final = data.final ?? null;
      if (data.final_next !== undefined) this.finalNext = data.final_next;
    },

    connectSocket(): void {
      if (this.socket) return;
      const s = getSocket();
      this.socket = s;

      s.on("connect", () => {
        // State is loaded via REST. Margins can't be trusted after a
        // reconnect: the race they came from may have ended meanwhile.
        this.closeMargins = {};
      });

      s.on("state", (data: ServerState) => this.applyServerState(data));

      s.on("question-show", (data: QuestionShowEvent) => {
        this.lastBuzz = null;
        this.active_question = {
          text: data.text,
          category: data.category,
          dailydouble: data.dailydouble,
        };
        this.ui_state.question = data.qid;
        this.ui_state.dailydouble = data.dailydouble ? "enabled" : "";
      });

      s.on("question-hide", () => {
        this.lastBuzz = null;
        this.closeMargins = {};
        this.active_question = {};
        this.ui_state.question = "";
        this.ui_state.dailydouble = "";
        this.dailydouble_wager = null;
      });

      s.on("dailydouble", (data: DailyDoubleEvent) => {
        this.ui_state.question = data.qid;
        this.ui_state.dailydouble = "enabled";
        this.active_question = { category: data.category, dailydouble: true };
        if (data.team) this.ui_state.team = data.team;
        if (data.range) this.dailydouble_range = data.range;
        this.dailydouble_wager = null;
        this.dailydoubleTrigger += 1;
      });

      s.on("dailydouble-reveal", (data: DailyDoubleRevealEvent) => {
        this.ui_state.dailydouble = "revealed";
        this.active_question = {
          ...this.active_question,
          text: data.text,
          category: data.category,
          dailydouble: true,
        };
        this.ui_state.question = data.qid;
      });

      s.on("dailydouble-range", (data: DailyDoubleRangeEvent) => {
        if (data?.range) this.dailydouble_range = data.range;
      });

      s.on("dailydouble-wager", (data: DailyDoubleWagerEvent) => {
        this.dailydouble_wager =
          data && data.team != null && data.amount != null
            ? { team: data.team, amount: data.amount }
            : null;
      });

      s.on("board-update", (data: BoardUpdateEvent) => {
        this.questions = { ...this.questions, ...data.questions };
        if (data.teams) this.teams = data.teams;
      });

      s.on("team-select", (data: TeamSelectEvent) => {
        this.ui_state.team = data.tid ?? "";
      });

      s.on("buzzers", (data: BuzzersEvent) => {
        this.ui_state.buzzers = data.open ? "open" : "";
        if (data.open) this.closeMargins = {};
        this.ui_state["locked-out"] = data.locked_out.join(",");
      });

      s.on("buzz-result", (data: BuzzResultEvent) => {
        this.lastBuzz = data;
        const fastest = data.entries[0]?.reaction_ms ?? 0;
        this.closeMargins = Object.fromEntries(
          data.entries
            .filter((e) => data.close.includes(e.tid))
            .map((e) => [
              e.tid,
              Math.max(0, Math.round(e.reaction_ms - fastest)),
            ]),
        );
      });

      s.on("buzzer-presence", (data: BuzzerPresence) => {
        this.buzzerPresence = data;
      });

      s.on("buzzer-links", () => {
        this.buzzerLinksVersion += 1;
      });

      s.on("soundboard", (data: SoundboardEvent) => {
        const sound = useSound();
        if (data.action === "play") sound.playSoundboard(data.url, data.volume);
        else if (data.action === "volume")
          sound.setSoundboardVolume(data.volume);
        else sound.stopSoundboard();
      });

      s.on("soundboard-presence", (data: SoundboardPresenceEvent) => {
        this.soundboardPresence = data.count;
      });

      s.on("final", (data: FinalPublic | null) => {
        this.final = data;
        if (data) this.game_state = "in_final";
      });

      s.on("final-host-changed", () => {
        this.finalHostVersion += 1;
      });

      s.on("soundboard-links", () => {
        this.soundboardLinkVersion += 1;
      });

      s.on("team-roulette", (data: TeamRouletteEvent) => {
        this.runRoulette(data.sequence);
      });

      s.on("team-names", (data: TeamNamesEvent) => {
        for (const [tid, name] of Object.entries(data.names)) {
          const t = this.teamByTid(tid);
          if (t) t.name = name;
        }
      });

      s.on("overlay-big", (data: OverlayBigEvent) => {
        this.ui_state["overlay-big"] = data.html || "";
        this.ui_state.message = data.id || "";
      });

      s.on("sound", (data: SoundEvent) => {
        // The waiting music is stateful, so mirror it locally instead of
        // waiting for a full state broadcast; App.vue watches isThinking and
        // drives the audio from there. One-shot sounds just fire.
        if (data.name === "thinking") {
          this.ui_state.thinking = data.action === "play" ? "1" : "";
          return;
        }
        useSound().handle(data.name, data.action);
      });

      s.on("slider", (data: SliderEvent) => {
        this.ui_state[data.id] = String(data.value);
      });

      s.on("redirect", (data: RedirectEvent) => {
        // game was reset; reload to land on the right view
        if (data?.url) {
          window.location.href = data.url;
        } else {
          window.location.reload();
        }
      });

      s.connect();
    },

    runRoulette(sequence: string[]): void {
      if (!sequence || sequence.length === 0) return;
      // Clear any pending roulette first.
      if (this._rouletteTimer) clearInterval(this._rouletteTimer);
      if (this.isHost) {
        this.ui_state.team = sequence[sequence.length - 1] ?? "";
        return;
      }
      const queue = [...sequence];
      this._rouletteTimer = setInterval(() => {
        if (queue.length === 0) {
          if (this._rouletteTimer) clearInterval(this._rouletteTimer);
          this._rouletteTimer = null;
          return;
        }
        this.ui_state.team = queue.shift() ?? "";
      }, 100);
    },
  },
});
