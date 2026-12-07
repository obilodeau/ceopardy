// SPDX-License-Identifier: GPL-3.0-or-later
// Thin REST client for the Flask back-end. Everything funnels through here
// so we have a single place to add auth, retries, or error handling.

import type {
  ApiOk,
  BuzzerLinksResponse,
  FinalDisplay,
  FinalHost,
  FinalPhase,
  InitPayload,
  SelectQuestionResponse,
  ServerState,
  SoundboardLinkResponse,
  SubmitAnswerPayload,
} from "@/types";

const BASE = "/api/v1";

interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "DELETE";
  body?: unknown;
}

async function request<T = unknown>(
  path: string,
  { method = "GET", body }: RequestOptions = {},
): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  const opts: RequestInit = { method, headers };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(`${BASE}${path}`, opts);
  const text = await res.text();
  let data: unknown = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    // Non-JSON body (e.g. HTML error page from the dev proxy or a crashed
    // backend). Surface the HTTP status + a snippet so it's actually
    // debuggable instead of a bare SyntaxError from JSON.parse.
    throw new Error(
      `${method} ${path} → ${res.status} ${res.statusText}: ${text.slice(0, 200)}`,
    );
  }
  if (!res.ok) {
    const msg = (data as { error?: string } | null)?.error ?? res.statusText;
    throw new Error(`${method} ${path} → ${res.status}: ${msg}`);
  }
  return data as T;
}

export const api = {
  state: () => request<ServerState>("/state"),
  roundfiles: () => request<string[]>("/roundfiles"),

  init: (payload: InitPayload) =>
    request<ApiOk>("/init", { method: "POST", body: payload }),
  updateTeams: (names: Record<string, string>) =>
    request<ApiOk>("/teams", { method: "POST", body: names }),

  selectQuestion: (id: string) =>
    request<SelectQuestionResponse>("/question/select", {
      method: "POST",
      body: { id },
    }),
  deselectQuestion: () =>
    request<ApiOk>("/question/deselect", { method: "POST" }),
  submitAnswer: (payload: SubmitAnswerPayload) =>
    request<ApiOk>("/answer", { method: "POST", body: payload }),

  selectTeam: (tid: string) =>
    request<ApiOk>("/team/select", { method: "POST", body: { tid } }),
  roulette: () => request<ApiOk>("/team/roulette", { method: "POST" }),

  // Leave `action` out to keep the buzzers as they are and only replace the
  // list of teams locked out of the clue.
  setBuzzers: (action?: "open" | "close", lockedOut?: string[]) =>
    request<ApiOk>("/buzzers", {
      method: "POST",
      body: { action, locked_out: lockedOut },
    }),
  buzzerLinks: () => request<BuzzerLinksResponse>("/buzzers/links"),
  rotateBuzzerLink: (tid: string) =>
    request<ApiOk>(`/buzzers/links/${encodeURIComponent(tid)}`, {
      method: "POST",
    }),
  soundboardLink: () => request<SoundboardLinkResponse>("/soundboard/link"),
  rotateSoundboardLink: () =>
    request<ApiOk>("/soundboard/link", { method: "POST" }),
  // A keyboard buzzer press. The server decides whether it counts.
  buzz: (tid: string) =>
    request<ApiOk>("/buzz", { method: "POST", body: { tid } }),

  setWager: (amount: number) =>
    request<ApiOk>("/dailydouble/wager", {
      method: "POST",
      body: { amount },
    }),
  revealDailyDouble: () =>
    request<ApiOk>("/dailydouble/reveal", { method: "POST" }),

  showMessage: (id: string, text: string) =>
    request<ApiOk>("/message/show", {
      method: "POST",
      body: { id, text },
    }),
  hideMessage: () => request<ApiOk>("/message/hide", { method: "POST" }),

  finish: () => request<ApiOk>("/finish", { method: "POST" }),

  finalHost: () => request<FinalHost>("/final/host"),
  finalPhase: (phase: FinalPhase) =>
    request<ApiOk>("/final/phase", { method: "POST", body: { phase } }),
  finalDisplay: (display: FinalDisplay, tid?: string) =>
    request<ApiOk>("/final/display", {
      method: "POST",
      body: { display, tid },
    }),
  finalTakeBack: (tid: string) =>
    request<ApiOk>("/final/takeback", { method: "POST", body: { tid } }),
  finalWager: (tid: string, amount: number | null) =>
    request<ApiOk>("/final/wager", { method: "POST", body: { tid, amount } }),
  finalJudge: (tid: string, response: -1 | 0 | 1 | null) =>
    request<ApiOk>("/final/judge", { method: "POST", body: { tid, response } }),
  finalAddRedaction: (body: {
    tid: string;
    canvas: string;
    x: number;
    y: number;
    w: number;
    h: number;
  }) => request<ApiOk>("/final/redactions", { method: "POST", body }),
  finalRemoveRedaction: (id: number) =>
    request<ApiOk>(`/final/redactions/${id}`, { method: "DELETE" }),

  setSliderState: (id: string, value: string | number) =>
    request<ApiOk>("/slider", { method: "POST", body: { id, value } }),

  // Ask the server to broadcast a sound cue. The host never plays directly
  // any more; it goes through here so the viewer can be the one making noise.
  sound: (name: string, action: "play" | "stop" = "play") =>
    request<ApiOk>("/sound", { method: "POST", body: { name, action } }),
};
