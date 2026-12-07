<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<script setup lang="ts">
// One team canvas, enlarged for the host: read a messy wager, and cover
// anything not fit for the stream with pixelation rectangles.
import { computed, ref } from "vue";

import { api } from "@/api";
import StrokeView from "@/canvas/StrokeView.vue";
import {
  type CanvasName,
  type Redaction,
  type Stroke,
  SURFACES,
} from "@/canvas/strokes";

const props = defineProps<{
  tid: string;
  teamName: string;
  canvas: CanvasName;
  strokes: Stroke[];
  redactions: Redaction[];
}>();
const emit = defineEmits<{ (e: "close"): void }>();

const MIN_SIDE = 20;
const LABELS: Record<CanvasName, string> = {
  name: "Team name",
  wager: "Wager",
  answer: "Answer",
};

const area = ref<HTMLDivElement | null>(null);
const peek = ref(false);
const error = ref("");
const drag = ref<{ x0: number; y0: number; x1: number; y1: number } | null>(
  null,
);
const size = computed(() => SURFACES[props.canvas]);

function logical(e: PointerEvent): [number, number] {
  const rect = area.value!.getBoundingClientRect();
  const [w, h] = size.value;
  const x = ((e.clientX - rect.left) / rect.width) * w;
  const y = ((e.clientY - rect.top) / rect.height) * h;
  return [
    Math.round(Math.min(w, Math.max(0, x))),
    Math.round(Math.min(h, Math.max(0, y))),
  ];
}

function box(d: { x0: number; y0: number; x1: number; y1: number }) {
  return {
    x: Math.min(d.x0, d.x1),
    y: Math.min(d.y0, d.y1),
    w: Math.abs(d.x1 - d.x0),
    h: Math.abs(d.y1 - d.y0),
  };
}

function pct(r: { x: number; y: number; w: number; h: number }) {
  const [w, h] = size.value;
  return {
    left: `${(r.x / w) * 100}%`,
    top: `${(r.y / h) * 100}%`,
    width: `${(r.w / w) * 100}%`,
    height: `${(r.h / h) * 100}%`,
  };
}

function down(e: PointerEvent): void {
  if ((e.target as HTMLElement).closest(".rect")) return;
  area.value?.setPointerCapture(e.pointerId);
  const [x, y] = logical(e);
  drag.value = { x0: x, y0: y, x1: x, y1: y };
}

function move(e: PointerEvent): void {
  if (!drag.value) return;
  const [x, y] = logical(e);
  drag.value = { ...drag.value, x1: x, y1: y };
}

async function up(): Promise<void> {
  const d = drag.value;
  drag.value = null;
  if (!d) return;
  const r = box(d);
  if (r.w < MIN_SIDE || r.h < MIN_SIDE) return;
  await add(r);
}

async function add(r: { x: number; y: number; w: number; h: number }) {
  error.value = "";
  try {
    await api.finalAddRedaction({ tid: props.tid, canvas: props.canvas, ...r });
  } catch (e) {
    error.value = (e as Error).message.replace(/^.*?→ \d+: /, "");
  }
}

function coverAll(): Promise<void> {
  const [w, h] = size.value;
  return add({ x: 0, y: 0, w, h });
}

async function remove(id: number): Promise<void> {
  error.value = "";
  try {
    await api.finalRemoveRedaction(id);
  } catch (e) {
    error.value = (e as Error).message.replace(/^.*?→ \d+: /, "");
  }
}
</script>

<template>
  <div class="zoom-backdrop" @click.self="emit('close')">
    <div
      class="zoom"
      role="dialog"
      :aria-label="`${teamName}: ${LABELS[canvas]}`"
    >
      <header>
        <h2>{{ teamName }} · {{ LABELS[canvas] }}</h2>
        <div class="tools">
          <button type="button" @click="coverAll">Cover all</button>
          <button
            type="button"
            :disabled="redactions.length === 0"
            @pointerdown="peek = true"
            @pointerup="peek = false"
            @pointerleave="peek = false"
            @keydown.space.prevent="peek = true"
            @keyup.space.prevent="peek = false"
          >
            Hold to peek
          </button>
          <button type="button" @click="emit('close')">Close</button>
        </div>
      </header>
      <p class="hint">
        Drag over the drawing to pixelate that area on the viewer. Click a
        rectangle's × to remove it.
      </p>
      <div
        ref="area"
        class="area"
        :class="`surface-${canvas}`"
        @pointerdown.prevent="down"
        @pointermove.prevent="move"
        @pointerup="up"
        @pointercancel="drag = null"
      >
        <StrokeView
          :canvas="canvas"
          :strokes="strokes"
          :redactions="redactions"
          :peek="peek"
          outline
        />
        <div v-for="r in redactions" :key="r.id" class="rect" :style="pct(r)">
          <button
            type="button"
            class="remove"
            :aria-label="'Remove rectangle'"
            @click="remove(r.id)"
          >
            ×
          </button>
        </div>
        <div v-if="drag" class="rect drawing" :style="pct(box(drag))" />
      </div>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
    </div>
  </div>
</template>

<style scoped>
.zoom-backdrop {
  position: fixed;
  inset: 0;
  z-index: 50;
  background: rgba(0, 0, 0, 0.75);
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 16px;
}
.zoom {
  width: min(1100px, 100%);
  max-height: 100%;
  overflow: auto;
  background: var(--ceopardy-brown);
  color: var(--ceopardy-cream);
  border: 2px solid var(--ceopardy-gold);
  border-radius: 0.5rem;
  padding: 16px;
}
header {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
}
h2 {
  margin: 0;
  font-size: 20px;
  color: var(--ceopardy-gold);
}
.tools {
  display: flex;
  gap: 8px;
}
.hint {
  margin: 8px 0;
  opacity: 0.8;
}
.area {
  position: relative;
  user-select: none;
  cursor: crosshair;
  touch-action: none;
}
.rect {
  position: absolute;
  box-sizing: border-box;
  border: 2px dashed var(--ceopardy-gold);
  pointer-events: none;
}
.rect.drawing {
  background: rgba(217, 162, 79, 0.25);
}
.remove {
  pointer-events: auto;
  position: absolute;
  top: -14px;
  right: -14px;
  width: 28px;
  height: 28px;
  padding: 0;
  border-radius: 50%;
  background: var(--ceopardy-wrong);
  color: #ffffff;
  border: 2px solid #000000;
  font-size: 18px;
  line-height: 1;
  cursor: pointer;
}
button {
  padding: 6px 12px;
  border-radius: 6px;
  border: 2px solid var(--ceopardy-cream);
  background: transparent;
  color: var(--ceopardy-cream);
  cursor: pointer;
}
button:hover:not(:disabled) {
  color: var(--ceopardy-gold);
  border-color: var(--ceopardy-gold);
}
button:disabled {
  opacity: 0.4;
  cursor: default;
}
.error {
  color: var(--ceopardy-wrong);
}
</style>
