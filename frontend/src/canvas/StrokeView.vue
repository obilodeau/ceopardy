<!-- SPDX-License-Identifier: GPL-3.0-or-later -->
<script setup lang="ts">
// One canvas, read-only, letterboxed to its surface and redrawn whenever the
// strokes or rectangles change. Covered areas are pixelated unless `peek`.
import { onBeforeUnmount, onMounted, ref, watch } from "vue";

import {
  type CanvasName,
  drawStrokes,
  pixelate,
  type Redaction,
  type Stroke,
  SURFACES,
} from "@/canvas/strokes";

const props = withDefaults(
  defineProps<{
    canvas: CanvasName;
    strokes: Stroke[];
    redactions?: Redaction[];
    peek?: boolean;
    outline?: boolean;
  }>(),
  { redactions: () => [], peek: false, outline: false },
);

const el = ref<HTMLCanvasElement | null>(null);
const box = ref<HTMLDivElement | null>(null);
let observer: ResizeObserver | null = null;
let frame = 0;

function scale(): number {
  const width = box.value?.clientWidth ?? 0;
  return width / SURFACES[props.canvas][0];
}

function render(): void {
  frame = 0;
  const canvas = el.value;
  const ctx = canvas?.getContext("2d");
  if (!canvas || !ctx || !box.value) return;
  const [w, h] = SURFACES[props.canvas];
  const dpr = window.devicePixelRatio || 1;
  const s = scale();
  canvas.width = Math.max(1, Math.round(w * s * dpr));
  canvas.height = Math.max(1, Math.round(h * s * dpr));
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  drawStrokes(ctx, props.canvas, props.strokes, s * dpr);
  for (const r of props.redactions) {
    if (!props.peek) pixelate(ctx, r, s * dpr);
    if (props.outline) {
      ctx.strokeStyle = "#ffcc00";
      ctx.lineWidth = 2 * dpr;
      ctx.setLineDash([6 * dpr, 4 * dpr]);
      ctx.strokeRect(
        r.x * s * dpr,
        r.y * s * dpr,
        r.w * s * dpr,
        r.h * s * dpr,
      );
      ctx.setLineDash([]);
    }
  }
}

function schedule(): void {
  if (!frame) frame = requestAnimationFrame(render);
}

watch(() => [props.strokes, props.redactions, props.peek], schedule, {
  deep: true,
});

onMounted(() => {
  observer = new ResizeObserver(schedule);
  if (box.value) observer.observe(box.value);
  schedule();
});

onBeforeUnmount(() => {
  observer?.disconnect();
  if (frame) cancelAnimationFrame(frame);
});

defineExpose({ scale });
</script>

<template>
  <div ref="box" class="stroke-view" :class="`surface-${canvas}`">
    <canvas ref="el" />
  </div>
</template>

<style scoped>
.stroke-view {
  position: relative;
  width: 100%;
  background: #0001a1;
}
.surface-name {
  aspect-ratio: 4 / 1;
}
.surface-wager,
.surface-answer {
  aspect-ratio: 3 / 2;
}
canvas {
  display: block;
  width: 100%;
  height: 100%;
}
</style>
