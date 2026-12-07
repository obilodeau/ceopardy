// SPDX-License-Identifier: GPL-3.0-or-later
// The buzzer page's /final connection: the team's canvases, live.
import { reactive } from "vue";
import { io, type Socket } from "socket.io-client";

import {
  appendSegment,
  type CanvasName,
  type Drawings,
  emptyDrawings,
  type Stroke,
  type StrokeSegment,
} from "@/canvas/strokes";

export type FinalPhase = "category" | "wagers" | "clue" | "reveal";
export type Stage = "wager" | "answer";

const PLAYER_KEY = "ceopardy-player-id";

function playerId(): string {
  try {
    const saved = sessionStorage.getItem(PLAYER_KEY);
    if (saved) return saved;
  } catch {
    // Storage blocked: a fresh id per load still draws, undo just resets.
  }
  const bytes = crypto.getRandomValues(new Uint8Array(12));
  const id = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
  try {
    sessionStorage.setItem(PLAYER_KEY, id);
  } catch {
    // See above.
  }
  return id;
}

export interface FinalState {
  phase: FinalPhase | null;
  category: string;
  drawings: Drawings;
  done: Record<Stage, boolean>;
  full: Partial<Record<CanvasName, boolean>>;
}

export interface FinalConnection {
  state: FinalState;
  draw(seg: StrokeSegment): void;
  undo(canvas: CanvasName): void;
  clear(canvas: CanvasName): void;
  setDone(stage: Stage, done: boolean): void;
  close(): void;
}

export function useFinal(token: string): FinalConnection {
  const state = reactive<FinalState>({
    phase: null,
    category: "",
    drawings: emptyDrawings(),
    done: { wager: false, answer: false },
    full: {},
  });
  const socket: Socket = io("/final", {
    path: "/guest-io",
    auth: { token, player: playerId() },
    transports: ["websocket", "polling"],
  });

  socket.on("final", (data: { phase: FinalPhase | null; category: string }) => {
    state.phase = data.phase;
    state.category = data.category;
    if (data.phase === null) {
      state.drawings = emptyDrawings();
      state.full = {};
    }
  });
  socket.on("drawing", (data: { canvas: CanvasName; strokes: Stroke[] }) => {
    state.drawings[data.canvas] = data.strokes;
    state.full[data.canvas] = false;
  });
  socket.on("stroke", (data: StrokeSegment) => {
    appendSegment(state.drawings[data.canvas], data);
  });
  socket.on("done", (data: { stage: Stage; done: boolean }) => {
    state.done[data.stage] = data.done;
  });
  socket.on("canvas-full", (data: { canvas: CanvasName }) => {
    state.full[data.canvas] = true;
  });
  socket.on("connect_error", (err: Error) => {
    if (err.message === "invalid link" || err.message === "team full")
      socket.disconnect();
  });

  return {
    state,
    draw(seg) {
      appendSegment(state.drawings[seg.canvas], seg);
      socket.emit("stroke", seg);
    },
    undo(canvas) {
      socket.emit("undo", { canvas });
    },
    clear(canvas) {
      socket.emit("clear", { canvas });
    },
    setDone(stage, done) {
      state.done[stage] = done;
      socket.emit("done", { stage, done });
    },
    close() {
      socket.disconnect();
    },
  };
}
