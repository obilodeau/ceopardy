// SPDX-License-Identifier: GPL-3.0-or-later
// The host's live view of every team's canvases, on the host-only
// /final-host namespace. The viewer never opens it.
import { onBeforeUnmount, reactive } from "vue";
import { io } from "socket.io-client";

import {
  appendSegment,
  type CanvasName,
  type Drawings,
  emptyDrawings,
  type Stroke,
  type StrokeSegment,
} from "@/canvas/strokes";

type Stage = "wager" | "answer";

export interface FinalHostLive {
  drawings: Record<string, Drawings>;
  players: Record<string, number>;
  done: Record<string, Record<Stage, boolean>>;
}

export function useFinalHost(): FinalHostLive {
  const live = reactive<FinalHostLive>({ drawings: {}, players: {}, done: {} });
  const socket = io("/final-host", { transports: ["websocket", "polling"] });

  function team(tid: string): Drawings {
    if (!live.drawings[tid]) live.drawings[tid] = emptyDrawings();
    return live.drawings[tid]!;
  }

  socket.on("drawings", (data: Record<string, Drawings>) => {
    live.drawings = data;
  });
  socket.on("stroke", (data: StrokeSegment & { tid: string }) => {
    appendSegment(team(data.tid)[data.canvas], data);
  });
  socket.on(
    "drawing",
    (data: { tid: string; canvas: CanvasName; strokes: Stroke[] }) => {
      team(data.tid)[data.canvas] = data.strokes;
    },
  );
  socket.on("players", (data: Record<string, number>) => {
    live.players = data;
  });
  socket.on("done-flags", (data: Record<string, Record<Stage, boolean>>) => {
    live.done = data;
  });
  socket.on("done", (data: { tid: string; stage: Stage; done: boolean }) => {
    live.done[data.tid] = {
      ...(live.done[data.tid] ?? { wager: false, answer: false }),
      [data.stage]: data.done,
    };
  });

  // The /game socket made the shared manager with autoConnect off, and a
  // namespace on that manager inherits it.
  socket.connect();
  onBeforeUnmount(() => socket.disconnect());
  return live;
}
