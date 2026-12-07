<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<script setup lang="ts">
// One team on the host's final page: its live canvases, the wager the host
// reads off them, the judgment, and what the viewer has seen of it.
import { computed, ref, watch } from "vue";

import { api } from "@/api";
import StrokeView from "@/canvas/StrokeView.vue";
import {
  type CanvasName,
  type Drawings,
  type Redaction,
} from "@/canvas/strokes";
import type { FinalDisplay, FinalEntry, FinalPhase } from "@/types";

const props = defineProps<{
  tid: string;
  name: string;
  phase: FinalPhase;
  display: FinalDisplay | null;
  onScreen: boolean;
  entry: FinalEntry;
  before: number;
  projected: number;
  range: [number, number];
  drawings: Drawings | undefined;
  players: number;
  done: boolean | null;
  redactions: Partial<Record<CanvasName, Redaction[]>>;
}>();
const emit = defineEmits<{ (e: "zoom", canvas: CanvasName): void }>();

const LABELS: Record<CanvasName, string> = {
  name: "Team name",
  wager: "Wager",
  answer: "Answer",
};
const JUDGMENTS: { value: -1 | 0 | 1; label: string }[] = [
  { value: 1, label: "Right" },
  { value: -1, label: "Wrong" },
  { value: 0, label: "No answer" },
];

const wagerText = ref<string | number>("");
const error = ref("");
watch(
  () => props.entry.wager,
  (w) => {
    wagerText.value = w === null ? "" : String(w);
  },
  { immediate: true },
);

const reveal = computed(() => props.phase === "reveal");
const canShowWager = computed(
  () =>
    reveal.value &&
    props.entry.answer_shown &&
    props.entry.wager !== null &&
    props.entry.response !== null,
);
const seen = computed(() => {
  if (props.entry.wager_shown) return "Viewer saw answer + wager";
  if (props.entry.answer_shown) return "Viewer saw answer";
  return "";
});

async function call(fn: () => Promise<unknown>): Promise<void> {
  error.value = "";
  try {
    await fn();
  } catch (e) {
    error.value = (e as Error).message.replace(/^.*?→ \d+: /, "");
  }
}

function saveWager(): Promise<void> | undefined {
  // v-model on a number input hands back a number once something is typed.
  const text = String(wagerText.value).trim();
  const amount = text === "" ? null : Number(text);
  if (amount === props.entry.wager) return;
  if (amount !== null && !Number.isInteger(amount)) {
    error.value = "The wager must be a whole number";
    return;
  }
  return call(() => api.finalWager(props.tid, amount));
}
</script>

<template>
  <article class="tile" :class="{ 'on-screen': onScreen }">
    <header>
      <button
        type="button"
        class="canvas name"
        title="Enlarge team name"
        @click="emit('zoom', 'name')"
      >
        <StrokeView
          canvas="name"
          :strokes="drawings?.name ?? []"
          :redactions="redactions.name ?? []"
        />
      </button>
      <h3>{{ name }}</h3>
      <span class="badge" :class="{ off: players === 0 }">
        {{ players }} {{ players === 1 ? "player" : "players" }}
      </span>
      <span v-if="done !== null" class="badge" :class="{ done }">
        {{ done ? "Done" : "Writing…" }}
      </span>
      <span v-if="onScreen" class="badge live">On screen</span>
    </header>
    <p class="score">
      Before the final: <strong>${{ before }}</strong>
      <span v-if="projected !== before">
        → projected <strong>${{ projected }}</strong>
      </span>
    </p>

    <div class="canvases">
      <button
        v-for="canvas in ['wager', 'answer'] as CanvasName[]"
        :key="canvas"
        type="button"
        class="canvas"
        :title="`Enlarge ${LABELS[canvas].toLowerCase()}`"
        @click="emit('zoom', canvas)"
      >
        <span class="label">
          {{ LABELS[canvas] }}
          <i
            v-if="redactions[canvas]?.length"
            class="fa-solid fa-eye-slash"
            title="Has pixelated areas"
          />
        </span>
        <StrokeView
          :canvas="canvas"
          :strokes="drawings?.[canvas] ?? []"
          :redactions="redactions[canvas] ?? []"
          outline
        />
      </button>
    </div>

    <div class="row">
      <label class="wager">
        Wager
        <input
          v-model="wagerText"
          type="number"
          inputmode="numeric"
          :min="range[0]"
          :max="range[1]"
          :placeholder="`${range[0]}–${range[1]}`"
          @keydown.enter.prevent="saveWager"
          @blur="saveWager"
        />
      </label>
      <span class="range">${{ range[0] }} to ${{ range[1] }}</span>
    </div>

    <div class="row" role="group" :aria-label="`Judge ${name}`">
      <button
        v-for="j in JUDGMENTS"
        :key="j.value"
        type="button"
        class="judge"
        :class="{ active: entry.response === j.value, [`j${j.value}`]: true }"
        :disabled="!reveal"
        :aria-pressed="entry.response === j.value"
        @click="call(() => api.finalJudge(tid, j.value))"
      >
        {{ j.label }}
      </button>
    </div>

    <div class="row">
      <button
        type="button"
        :disabled="!reveal"
        @click="call(() => api.finalDisplay('answer', tid))"
      >
        Show answer
      </button>
      <button
        type="button"
        :disabled="!canShowWager"
        :title="
          canShowWager
            ? ''
            : 'Show the answer, judge it and enter the wager first'
        "
        @click="call(() => api.finalDisplay('wager', tid))"
      >
        Show wager
      </button>
      <button
        type="button"
        :disabled="!entry.answer_shown"
        title="Hide this team's reveal from the viewer and the scores"
        @click="call(() => api.finalTakeBack(tid))"
      >
        Take back
      </button>
    </div>
    <p v-if="seen" class="seen">{{ seen }}</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
  </article>
</template>

<style scoped>
.tile {
  background: var(--ceopardy-brown);
  border: 2px solid var(--ceopardy-brown);
  border-radius: 0.5rem;
  padding: 10px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.tile.on-screen {
  border-color: var(--ceopardy-gold);
}
header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.canvas.name {
  width: 96px;
  flex: none;
}
h3 {
  margin: 0 auto 0 0;
  font-size: 13px;
  font-weight: normal;
  opacity: 0.8;
}
.badge {
  font-size: 12px;
  padding: 2px 8px;
  border-radius: 10px;
  background: var(--ceopardy-brown-dark);
}
.badge.off {
  background: var(--ceopardy-wrong-dark);
}
.badge.done {
  background: var(--ceopardy-right);
  color: #ffffff;
}
.badge.live {
  background: var(--ceopardy-gold);
  color: var(--ceopardy-brown-dark);
}
.score {
  margin: 0;
}
.score strong {
  color: var(--ceopardy-gold);
}
.canvases {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 6px;
}
.canvas {
  padding: 0;
  border: 2px solid #000000;
  border-radius: 0.25rem;
  overflow: hidden;
  background: #000000;
  color: inherit;
  cursor: zoom-in;
  text-align: left;
}
.label {
  display: block;
  font-size: 12px;
  padding: 2px 4px;
}
.row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.wager input {
  width: 110px;
  margin-left: 6px;
  padding: 4px 6px;
  border: 2px solid var(--ceopardy-cream);
  border-radius: 0.25rem;
  background: var(--ceopardy-brown-dark);
  color: var(--ceopardy-gold);
  font: inherit;
  font-weight: bold;
}
.wager input:focus {
  outline: none;
  border-color: var(--ceopardy-gold);
}
.range {
  opacity: 0.7;
  font-size: 13px;
}
button {
  padding: 5px 10px;
  border-radius: 6px;
  border: 2px solid var(--ceopardy-cream);
  background: transparent;
  color: var(--ceopardy-cream);
  cursor: pointer;
}
button:not(.canvas):hover:not(:disabled) {
  color: var(--ceopardy-gold);
  border-color: var(--ceopardy-gold);
}
button:disabled {
  opacity: 0.4;
  cursor: default;
}
.judge.active {
  color: #ffffff;
}
.judge.active.j1 {
  border-color: var(--ceopardy-right);
  background: var(--ceopardy-right);
}
.judge.active.j-1 {
  border-color: var(--ceopardy-wrong);
  background: var(--ceopardy-wrong);
}
.judge.active.j0 {
  border-color: var(--ceopardy-cream);
  background: var(--ceopardy-cream);
  color: var(--ceopardy-brown-dark);
}
.seen {
  margin: 0;
  font-size: 13px;
  opacity: 0.8;
}
.error {
  margin: 0;
  color: var(--ceopardy-wrong);
}
</style>
