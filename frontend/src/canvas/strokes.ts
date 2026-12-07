// SPDX-License-Identifier: GPL-3.0-or-later
// Final Jeopardy drawings: white ink on the show's blue, redrawn from the
// integers the server validated (ceopardy/canvas.py holds the same numbers).
// Shared by the players' page, the host's final page and the viewer.

export type CanvasName = "name" | "wager" | "answer";

export const CANVAS_NAMES: CanvasName[] = ["name", "wager", "answer"];

export const SURFACES: Record<CanvasName, [number, number]> = {
  name: [1200, 300],
  wager: [1200, 800],
  answer: [1200, 800],
};

export const WIDTHS = [6, 12, 24];
export const MAX_SEGMENT_POINTS = 32;
// The board's question-box blue, so a canvas blends in where it is shown.
export const BLUE = "#0001a1";
export const INK = "#ffffff";
// One twentieth of the canvas width: a covered word becomes a few squares.
export const PIXEL_BLOCK = 60;

export interface Stroke {
  id: number;
  width: number;
  points: number[];
}

export interface StrokeSegment extends Stroke {
  canvas: CanvasName;
}

export interface Redaction {
  id: number;
  x: number;
  y: number;
  w: number;
  h: number;
}

export type Drawings = Record<CanvasName, Stroke[]>;

export function emptyDrawings(): Drawings {
  return { name: [], wager: [], answer: [] };
}

/** Random so two teammates' strokes never share an id. */
export function newStrokeId(): number {
  return Math.floor(Math.random() * 2 ** 31);
}

/** Add a segment to the stroke it continues, or start a new one. */
export function appendSegment(strokes: Stroke[], seg: Stroke): void {
  for (let i = strokes.length - 1; i >= 0; i--) {
    const stroke = strokes[i]!;
    if (stroke.id === seg.id) {
      stroke.points.push(...seg.points);
      return;
    }
  }
  strokes.push({ id: seg.id, width: seg.width, points: [...seg.points] });
}

export function drawStrokes(
  ctx: CanvasRenderingContext2D,
  canvas: CanvasName,
  strokes: Stroke[],
  scale: number,
): void {
  const [w, h] = SURFACES[canvas];
  ctx.fillStyle = BLUE;
  ctx.fillRect(0, 0, w * scale, h * scale);
  ctx.strokeStyle = INK;
  ctx.fillStyle = INK;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  for (const stroke of strokes) {
    const width = (WIDTHS[stroke.width] ?? WIDTHS[0]!) * scale;
    const p = stroke.points.map((v) => v * scale);
    if (p.length < 2) continue;
    if (p.length === 2) {
      ctx.beginPath();
      ctx.arc(p[0]!, p[1]!, width / 2, 0, Math.PI * 2);
      ctx.fill();
      continue;
    }
    ctx.lineWidth = width;
    ctx.beginPath();
    ctx.moveTo(p[0]!, p[1]!);
    // Midpoint quadratic curves smooth the polyline without a library.
    for (let i = 2; i < p.length - 2; i += 2) {
      const mx = (p[i]! + p[i + 2]!) / 2;
      const my = (p[i + 1]! + p[i + 3]!) / 2;
      ctx.quadraticCurveTo(p[i]!, p[i + 1]!, mx, my);
    }
    ctx.lineTo(p[p.length - 2]!, p[p.length - 1]!);
    ctx.stroke();
  }
}

/** Replace a rectangle of what is drawn with large flat blocks. */
export function pixelate(
  ctx: CanvasRenderingContext2D,
  rect: Redaction,
  scale: number,
): void {
  const x = Math.floor(rect.x * scale);
  const y = Math.floor(rect.y * scale);
  const w = Math.max(1, Math.ceil(rect.w * scale));
  const h = Math.max(1, Math.ceil(rect.h * scale));
  const cols = Math.max(1, Math.ceil(rect.w / PIXEL_BLOCK));
  const rows = Math.max(1, Math.ceil(rect.h / PIXEL_BLOCK));
  const small = document.createElement("canvas");
  small.width = cols;
  small.height = rows;
  const sctx = small.getContext("2d");
  if (!sctx) return;
  sctx.imageSmoothingEnabled = true;
  sctx.imageSmoothingQuality = "high";
  sctx.drawImage(ctx.canvas, x, y, w, h, 0, 0, cols, rows);
  ctx.save();
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(small, 0, 0, cols, rows, x, y, w, h);
  ctx.restore();
}

export function isEmpty(strokes: Stroke[] | undefined): boolean {
  return !strokes || strokes.length === 0;
}
