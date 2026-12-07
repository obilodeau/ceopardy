<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<script setup lang="ts">
// A canvas players draw on with a finger, mouse or pen. The stroke in
// progress goes out every ~50 ms in segments of at most 32 points; each
// segment repeats the previous one's last point so the pieces join up.
import { onBeforeUnmount, ref } from "vue";

import StrokeView from "@/canvas/StrokeView.vue";
import {
  type CanvasName,
  MAX_SEGMENT_POINTS,
  newStrokeId,
  type Stroke,
  type StrokeSegment,
  SURFACES,
} from "@/canvas/strokes";

const props = defineProps<{
  canvas: CanvasName;
  strokes: Stroke[];
  width: number;
  editable: boolean;
}>();
const emit = defineEmits<{ (e: "segment", seg: StrokeSegment): void }>();

const pad = ref<HTMLDivElement | null>(null);
let strokeId = 0;
let pending: number[] = [];
let last: [number, number] | null = null;
let timer: ReturnType<typeof setInterval> | null = null;
let sent = false;

function point(e: PointerEvent): [number, number] {
  const rect = pad.value!.getBoundingClientRect();
  const [w, h] = SURFACES[props.canvas];
  const s = rect.width / w;
  const x = Math.round((e.clientX - rect.left) / s);
  const y = Math.round((e.clientY - rect.top) / s);
  return [Math.min(w, Math.max(0, x)), Math.min(h, Math.max(0, y))];
}

function flush(): void {
  // After the first segment, a lone point is just the repeated join point.
  if (pending.length === 0 || (sent && pending.length === 2)) return;
  sent = true;
  emit("segment", {
    canvas: props.canvas,
    id: strokeId,
    width: props.width,
    points: pending,
  });
  pending = last ? [...last] : [];
}

function add(p: [number, number]): void {
  if (last && last[0] === p[0] && last[1] === p[1]) return;
  pending.push(p[0], p[1]);
  last = p;
  if (pending.length >= MAX_SEGMENT_POINTS * 2) flush();
}

function down(e: PointerEvent): void {
  if (!props.editable || !e.isPrimary) return;
  pad.value?.setPointerCapture(e.pointerId);
  strokeId = newStrokeId();
  pending = [];
  last = null;
  sent = false;
  add(point(e));
  timer = setInterval(flush, 50);
}

function move(e: PointerEvent): void {
  if (timer === null || !e.isPrimary) return;
  const events = e.getCoalescedEvents?.() ?? [e];
  for (const ev of events) add(point(ev));
}

function up(e: PointerEvent): void {
  if (timer === null || !e.isPrimary) return;
  add(point(e));
  clearInterval(timer);
  timer = null;
  flush();
  pending = [];
  last = null;
}

onBeforeUnmount(() => {
  if (timer) clearInterval(timer);
});
</script>

<template>
  <div
    ref="pad"
    class="draw-pad"
    :class="{ editable }"
    @pointerdown.prevent="down"
    @pointermove.prevent="move"
    @pointerup.prevent="up"
    @pointercancel.prevent="up"
  >
    <StrokeView :canvas="canvas" :strokes="strokes" />
  </div>
</template>

<style scoped>
.draw-pad {
  touch-action: none;
  border: 3px solid #000000;
  border-radius: 6px;
  overflow: hidden;
}
.draw-pad.editable {
  border-color: #d9a24f;
  cursor: crosshair;
}
</style>
