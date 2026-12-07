<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<script setup lang="ts">
// The host's Final Jeopardy page: the phase, the music, what the viewer
// shows, and every team's live canvases, wager and judgment.
import { computed, onMounted, ref, watch } from "vue";
import { useRouter } from "vue-router";

import { api } from "@/api";
import type { CanvasName } from "@/canvas/strokes";
import CanvasZoom from "@/components/final/CanvasZoom.vue";
import FinalTeamTile from "@/components/final/FinalTeamTile.vue";
import { useFinalHost } from "@/composables/useFinalHost";
import { useGameStore } from "@/stores/game";
import type { FinalDisplay, FinalHost, FinalPhase } from "@/types";

const router = useRouter();
const game = useGameStore();
const live = useFinalHost();
const host = ref<FinalHost | null>(null);
const error = ref("");
const zoom = ref<{ tid: string; canvas: CanvasName } | null>(null);

const STEPS: { phase: FinalPhase; label: string }[] = [
  { phase: "category", label: "Final category revealed" },
  { phase: "wagers", label: "Wagers locked in" },
  { phase: "clue", label: "Clue revealed and answered" },
  { phase: "reveal", label: "Reveals and scoring" },
];
const DISPLAY_LABELS: Record<FinalDisplay, string> = {
  category: "the category",
  clue: "the clue",
  answer: "an answer",
  wager: "a wager",
  scores: "the scores",
};

async function load(): Promise<void> {
  host.value = await api.finalHost();
}

onMounted(async () => {
  game.isHost = true;
  if (!game.initialized) await game.refresh();
  if (!game.isFinal) {
    router.replace({ name: "host" });
    return;
  }
  await load();
});

watch(() => game.finalHostVersion, load);
watch(
  () => game.game_state,
  (state) => {
    if (state === "finished") router.push({ name: "start" });
  },
);

async function run(fn: () => Promise<unknown>): Promise<void> {
  error.value = "";
  try {
    await fn();
  } catch (e) {
    error.value = (e as Error).message.replace(/^.*?→ \d+: /, "");
  }
}

const phase = computed(() => host.value?.phase ?? null);
const stepIndex = computed(() =>
  STEPS.findIndex((s) => s.phase === phase.value),
);
const anyAnswerShown = computed(() =>
  Object.values(host.value?.entries ?? {}).some((e) => e.answer_shown),
);
const name = (tid: string): string => game.teamByTid(tid)?.name ?? tid;

const stage = computed<"wager" | "answer" | null>(() =>
  phase.value === "category"
    ? "wager"
    : phase.value === "clue"
      ? "answer"
      : null,
);
const doneCount = computed(() => {
  const s = stage.value;
  const tids = host.value?.order ?? [];
  return s ? tids.filter((tid) => live.done[tid]?.[s]).length : 0;
});

const forward = computed(() => {
  switch (phase.value) {
    case "category":
      return { label: "Lock wagers", to: "wagers" as const };
    case "wagers":
      return { label: "Reveal clue", to: "clue" as const };
    case "clue":
      return {
        label: "Lock answers",
        to: "reveal" as const,
        confirm: "Lock every team's answer?",
      };
    default:
      return null;
  }
});
const back = computed(() => {
  if (phase.value === "wagers")
    return { label: "Reopen wagers", to: "category" as const };
  if (phase.value === "reveal")
    return {
      label: "Reopen answers",
      to: "clue" as const,
      disabled: anyAnswerShown.value,
    };
  return null;
});

function move(to: FinalPhase, confirmText?: string): void {
  if (confirmText && !window.confirm(confirmText)) return;
  run(() => api.finalPhase(to));
}

async function endGame(): Promise<void> {
  if (!window.confirm("End the game now? The viewer shows the final scores."))
    return;
  await run(() => api.finish());
}

function show(display: FinalDisplay, tid?: string): void {
  run(() => api.finalDisplay(display, tid));
}

function toggleMusic(): void {
  run(() => api.sound("thinking", game.isThinking ? "stop" : "play"));
}

// The next step of the reveals, lowest score first.
const next = computed(() => {
  const h = host.value;
  if (!h || h.phase !== "reveal") return null;
  for (const tid of h.order) {
    const e = h.entries[tid];
    if (!e) continue;
    if (!e.answer_shown)
      return {
        label: `Show ${name(tid)}'s answer`,
        act: () => show("answer", tid),
      };
    if (!e.wager_shown) {
      if (e.response === null)
        return { label: `Judge ${name(tid)}'s answer first` };
      if (e.wager === null)
        return { label: `Enter ${name(tid)}'s wager first` };
      return {
        label: `Show ${name(tid)}'s wager`,
        act: () => show("wager", tid),
      };
    }
  }
  if (h.display !== "scores")
    return { label: "Show scores", act: () => show("scores") };
  return { label: "End game", act: endGame };
});

const zoomRedactions = computed(() =>
  zoom.value
    ? (host.value?.redactions[zoom.value.tid]?.[zoom.value.canvas] ?? [])
    : [],
);
</script>

<template>
  <div class="final-host">
    <header class="top">
      <div>
        <h1>Final Jeopardy · {{ host?.category }}</h1>
        <div class="clue">
          <span class="muted"
            >Clue{{ stepIndex < 2 ? " (not shown yet)" : "" }}:</span
          >
          <span v-html="host?.clue" />
        </div>
      </div>
      <button
        type="button"
        class="music"
        :class="{ on: game.isThinking }"
        :disabled="host !== null && !host.music_installed"
        :title="
          host && !host.music_installed
            ? 'Add thinking-music.wav to ceopardy/static/sounds/ to play waiting music'
            : 'Start or stop the waiting music'
        "
        @click="toggleMusic"
      >
        <i class="fa-solid fa-music" />
        {{ game.isThinking ? "Stop music" : "Play music" }}
      </button>
    </header>
    <p v-if="host && !host.music_installed" class="muted note">
      No waiting music: thinking-music.wav is not installed.
    </p>

    <section class="phases" aria-label="Phase">
      <ol>
        <li
          v-for="(s, i) in STEPS"
          :key="s.phase"
          :class="{ current: i === stepIndex, past: i < stepIndex }"
        >
          {{ s.label }}
        </li>
      </ol>
      <div class="phase-actions">
        <span v-if="stage" class="done-count">
          {{ doneCount }} of {{ host?.order.length ?? 0 }} teams done
        </span>
        <button
          v-if="back"
          type="button"
          :disabled="back.disabled"
          :title="back.disabled ? 'An answer was already shown' : ''"
          @click="move(back.to)"
        >
          {{ back.label }}
        </button>
        <button
          v-if="forward"
          type="button"
          class="primary"
          @click="move(forward.to, forward.confirm)"
        >
          {{ forward.label }}
        </button>
        <button v-if="phase === 'reveal'" type="button" @click="endGame">
          End game
        </button>
      </div>
    </section>

    <section class="screen" aria-label="On screen">
      <span>
        Viewer shows
        <strong>{{ DISPLAY_LABELS[host?.display ?? "category"] }}</strong>
        <template v-if="host?.tid"> of {{ name(host.tid) }}</template>
      </span>
      <button type="button" @click="show('category')">Category</button>
      <button type="button" :disabled="stepIndex < 2" @click="show('clue')">
        Clue
      </button>
      <button type="button" @click="show('scores')">Scores</button>
      <button
        v-if="next"
        type="button"
        class="primary next"
        :disabled="!next.act"
        @click="next.act?.()"
      >
        Next: {{ next.label }}
      </button>
    </section>

    <p v-if="error" class="error" role="alert">{{ error }}</p>

    <section
      v-if="host && phase"
      class="teams"
      aria-label="Teams, lowest score first"
    >
      <FinalTeamTile
        v-for="tid in host.order"
        :key="tid"
        :tid="tid"
        :name="name(tid)"
        :phase="phase"
        :display="host.display"
        :on-screen="host.tid === tid"
        :entry="host.entries[tid]!"
        :before="host.scores_before[tid] ?? 0"
        :projected="host.projected[tid] ?? 0"
        :range="host.ranges[tid] ?? [0, 0]"
        :drawings="live.drawings[tid]"
        :players="live.players[tid] ?? 0"
        :done="stage ? (live.done[tid]?.[stage] ?? false) : null"
        :redactions="host.redactions[tid] ?? {}"
        @zoom="zoom = { tid, canvas: $event }"
      />
    </section>

    <CanvasZoom
      v-if="zoom"
      :tid="zoom.tid"
      :team-name="name(zoom.tid)"
      :canvas="zoom.canvas"
      :strokes="live.drawings[zoom.tid]?.[zoom.canvas] ?? []"
      :redactions="zoomRedactions"
      @close="zoom = null"
    />
  </div>
</template>

<style scoped>
/* The host board's palette: browns, cream text, gold actions, board blue. */
.final-host {
  min-height: 100vh;
  padding: 16px;
  background: var(--ceopardy-brown-dark);
  color: var(--ceopardy-cream);
}
.top {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
}
h1 {
  margin: 0 0 6px;
  font-family: "Oleo Script", Helvetica, sans-serif;
  font-weight: normal;
  font-size: 28px;
  color: var(--ceopardy-gold);
  text-shadow: var(--ceopardy-text-shadow);
}
.clue :deep(p) {
  display: inline;
  margin: 0 0 0 6px;
  color: #ffffff;
}
.muted {
  opacity: 0.7;
}
.note {
  margin: 4px 0 0;
}
.phases,
.screen {
  margin-top: 14px;
  padding: 10px 12px;
  background: var(--ceopardy-brown);
  border-radius: 0.5rem;
}
.phases ol {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 0 0 10px;
  padding: 0;
  list-style: none;
  counter-reset: step;
}
.phases li {
  counter-increment: step;
  padding: 6px 10px;
  border-radius: 0.25rem;
  background: var(--ceopardy-brown-dark);
  opacity: 0.6;
}
.phases li::before {
  content: counter(step) ". ";
}
.phases li.past {
  opacity: 0.85;
}
.phases li.current {
  opacity: 1;
  background: var(--ceopardy-blue);
  color: var(--ceopardy-gold);
  text-shadow: var(--ceopardy-text-shadow);
  font-weight: bold;
}
.phase-actions,
.screen {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}
.done-count {
  margin-right: auto;
}
.screen > span {
  margin-right: auto;
}
.screen strong {
  color: var(--ceopardy-gold);
}
button {
  padding: 6px 14px;
  border-radius: 6px;
  border: 2px solid var(--ceopardy-cream);
  background: transparent;
  color: var(--ceopardy-cream);
  cursor: pointer;
  transition: all 0.3s ease-out;
}
button:hover:not(:disabled) {
  color: var(--ceopardy-gold);
  border-color: var(--ceopardy-gold);
}
button:disabled {
  opacity: 0.4;
  cursor: default;
}
button.primary {
  border-color: var(--ceopardy-gold);
  background: var(--ceopardy-gold);
  color: var(--ceopardy-brown-dark);
  font-weight: bold;
}
button.primary:hover:not(:disabled) {
  color: var(--ceopardy-brown-dark);
  filter: brightness(1.1);
}
.music.on {
  border-color: var(--ceopardy-right);
  background: var(--ceopardy-right);
  color: #ffffff;
}
.error {
  margin: 10px 0 0;
  color: var(--ceopardy-wrong);
}
.teams {
  margin-top: 14px;
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(360px, 1fr));
  gap: 12px;
}
</style>
