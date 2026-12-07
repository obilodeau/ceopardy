<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<script setup lang="ts">
// The team's Final Jeopardy sheets: name and wager while the category is
// up, then the answer once the clue is revealed. Everything else read-only.
import { computed, ref } from "vue";

import DrawPad from "@/buzzer/DrawPad.vue";
import type { FinalConnection, Stage } from "@/buzzer/useFinal";
import { type CanvasName, WIDTHS } from "@/canvas/strokes";

const props = defineProps<{ conn: FinalConnection; teamName: string }>();

const LABELS: Record<CanvasName, string> = {
  name: "team name",
  wager: "wager",
  answer: "answer",
};

const width = ref(1);
const confirming = ref<CanvasName | null>(null);
const state = computed(() => props.conn.state);
const phase = computed(() => state.value.phase);
const stage = computed<Stage | null>(() =>
  phase.value === "category"
    ? "wager"
    : phase.value === "clue"
      ? "answer"
      : null,
);
const editable = computed<CanvasName[]>(() =>
  phase.value === "category"
    ? ["name", "wager"]
    : phase.value === "clue"
      ? ["answer"]
      : [],
);
// Once the clue is up, the name and wager shrink to a strip above the answer.
const answering = computed(
  () => phase.value === "clue" || phase.value === "reveal",
);
const sheets = computed<CanvasName[]>(() =>
  answering.value ? ["answer"] : ["name", "wager"],
);
const status = computed(() => {
  switch (phase.value) {
    case "category":
      return "Write your team name and your wager.";
    case "wagers":
      return "Wagers are locked. Watch the screen for the clue.";
    case "clue":
      return "Write your answer.";
    default:
      return "Answers are locked. Watch the screen.";
  }
});
const done = computed(() =>
  stage.value ? state.value.done[stage.value] : false,
);

function toggleDone(): void {
  if (stage.value) props.conn.setDone(stage.value, !done.value);
}

function confirmClear(): void {
  if (confirming.value) props.conn.clear(confirming.value);
  confirming.value = null;
}
</script>

<template>
  <main class="final">
    <header>
      <h1 class="team">{{ teamName || "Ceopardy" }}</h1>
      <p class="category">
        Final Jeopardy · <strong>{{ state.category }}</strong>
      </p>
      <p class="status" role="status">{{ status }}</p>
    </header>

    <div v-if="answering" class="recap">
      <figure
        v-for="canvas in ['name', 'wager'] as CanvasName[]"
        :key="canvas"
        :class="canvas"
      >
        <figcaption>Your {{ LABELS[canvas] }}</figcaption>
        <DrawPad
          :canvas="canvas"
          :strokes="state.drawings[canvas]"
          :width="width"
          :editable="false"
        />
      </figure>
    </div>

    <div class="work" :class="answering ? 'one' : 'two'">
      <section
        v-for="canvas in sheets"
        :key="canvas"
        class="sheet"
        :class="canvas"
      >
        <div class="sheet-head">
          <h2>Your {{ LABELS[canvas] }}</h2>
          <div v-if="editable.includes(canvas)" class="sheet-tools">
            <button type="button" @click="conn.undo(canvas)">Undo</button>
            <button type="button" @click="confirming = canvas">Clear</button>
          </div>
        </div>
        <DrawPad
          :canvas="canvas"
          :strokes="state.drawings[canvas]"
          :width="width"
          :editable="editable.includes(canvas)"
          @segment="conn.draw($event)"
        />
        <p v-if="state.full[canvas]" class="full">
          This canvas is full. Undo or clear to keep writing.
        </p>
      </section>
    </div>

    <footer v-if="stage" class="tools">
      <div class="pens" role="group" aria-label="Pen size">
        <button
          v-for="(w, i) in WIDTHS"
          :key="w"
          type="button"
          class="pen"
          :class="[`pen-${i}`, { active: width === i }]"
          :aria-pressed="width === i"
          :aria-label="['Thin', 'Medium', 'Thick'][i] + ' pen'"
          @click="width = i"
        >
          <span />
        </button>
      </div>
      <button
        type="button"
        class="done"
        :class="{ active: done }"
        :aria-pressed="done"
        @click="toggleDone"
      >
        {{ done ? "✓ We're done" : "We're done" }}
      </button>
    </footer>

    <div v-if="confirming" class="dialog-backdrop">
      <div class="dialog" role="alertdialog" aria-labelledby="clear-title">
        <p id="clear-title">
          Clear the {{ LABELS[confirming] }} for your whole team?
        </p>
        <div class="dialog-buttons">
          <button type="button" @click="confirming = null">Cancel</button>
          <button type="button" class="danger" @click="confirmClear">
            Clear
          </button>
        </div>
      </div>
    </div>
  </main>
</template>

<style scoped>
/* Sized to the screen so nothing scrolls while drawing, down to an iPad. */
.final {
  --head: 44px;
  box-sizing: border-box;
  height: 100%;
  height: 100dvh;
  padding: 8px 12px 0;
  color: #ffffff;
  display: flex;
  flex-direction: column;
  gap: 8px;
  overflow: hidden;
}
header {
  text-align: center;
}
.team {
  margin: 0;
  color: #d9a24f;
  text-shadow: 2px 2px 0 #000000;
  font-size: clamp(20px, 3.5vh, 32px);
  overflow-wrap: anywhere;
}
.category {
  margin: 2px 0;
  font-size: clamp(16px, 2.5vh, 22px);
}
.status {
  margin: 0;
  opacity: 0.85;
}
.recap {
  display: flex;
  justify-content: center;
  align-items: flex-end;
  gap: 12px;
}
.recap figure {
  margin: 0;
  opacity: 0.85;
}
.recap figcaption {
  font-size: 13px;
  margin-bottom: 2px;
}
.recap .draw-pad {
  height: clamp(40px, 10vh, 96px);
}
.recap .name .draw-pad {
  aspect-ratio: 4 / 1;
}
.recap .wager .draw-pad {
  aspect-ratio: 3 / 2;
}
.work {
  flex: 1;
  min-height: 0;
  container-type: size;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 8px;
}
/* Each sheet as wide as fits: name (4:1) over wager (3:2), or the answer.
   The px are the gap and the pads' 3px borders. */
.work.two .sheet {
  width: min(100cqw, calc((100cqh - 2 * var(--head) - 20px) * 12 / 11));
}
.work.one .sheet {
  width: min(100cqw, calc((100cqh - var(--head) - 6px) * 1.5));
}
.sheet {
  position: relative;
}
.sheet-head {
  height: var(--head);
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
h2 {
  margin: 0;
  font-size: 18px;
}
.sheet-tools {
  display: flex;
  gap: 8px;
}
button {
  font: inherit;
  min-height: 40px;
  padding: 6px 14px;
  border-radius: 6px;
  border: 2px solid #000000;
  background: #4a4a5a;
  color: #ffffff;
  cursor: pointer;
}
button:focus-visible {
  outline: 3px solid #d9a24f;
  outline-offset: 2px;
}
.full {
  position: absolute;
  left: 8px;
  bottom: 8px;
  margin: 0;
  padding: 4px 8px;
  border-radius: 4px;
  background: rgba(0, 0, 0, 0.7);
  color: #ffb4a9;
}
.tools {
  margin: 0 -12px;
  padding: 8px 12px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  background: rgba(0, 0, 0, 0.8);
}
.pens {
  display: flex;
  gap: 8px;
}
.pen {
  width: 48px;
  display: flex;
  align-items: center;
  justify-content: center;
}
.pen span {
  display: block;
  border-radius: 50%;
  background: #ffffff;
}
.pen-0 span {
  width: 6px;
  height: 6px;
}
.pen-1 span {
  width: 12px;
  height: 12px;
}
.pen-2 span {
  width: 20px;
  height: 20px;
}
.pen.active {
  border-color: #d9a24f;
  background: #0001a1;
}
.done {
  min-width: 150px;
  font-weight: bold;
}
.done.active {
  background: #1fa64a;
}
.dialog-backdrop {
  position: fixed;
  inset: 0;
  background: rgba(0, 0, 0, 0.6);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}
.dialog {
  background: #222233;
  border: 2px solid #d9a24f;
  border-radius: 8px;
  padding: 16px;
  max-width: 360px;
}
.dialog p {
  margin: 0 0 16px;
  font-size: 18px;
}
.dialog-buttons {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
.danger {
  background: #d32f2f;
}
</style>
