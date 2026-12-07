# Ceopardy
# https://github.com/obilodeau/ceopardy/
#
# Olivier Bilodeau <olivier@bottomlesspit.org>
# Copyright (C) 2026 Olivier Bilodeau
# All rights reserved.
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
"""
The Final Jeopardy canvases: what a stroke may be, who may draw where and
when, and every payload sent on /final (players) and /final-host (the host).

Strokes come from the internet-facing guest port, so they are only ever
bounded integers that render as white lines: no image, no color, no text.
"""

import re
import threading
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import Enum

# Logical surfaces, in the units strokes are drawn in. Pages letterbox them.
CANVASES: dict[str, tuple[int, int]] = {
    "name": (1200, 300),
    "wager": (1200, 800),
    "answer": (1200, 800),
}
WIDTHS = (6, 12, 24)
MAX_SEGMENT_POINTS = 32
MAX_CANVAS_POINTS = 20_000
MAX_CANVAS_STROKES = 2_000
MAX_STROKE_ID = 2**31 - 1

# A stage is what a team marks done: the name and wager, then the answer.
STAGES: dict[str, tuple[str, ...]] = {"wager": ("name", "wager"), "answer": ("answer",)}
PHASE_STAGE = {"category": "wager", "clue": "answer"}

MAX_REDACTIONS = 20
MIN_REDACTION_SIDE = 20

_PLAYER_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def open_canvases(phase: str | None) -> tuple[str, ...]:
    stage = PHASE_STAGE.get(phase or "")
    return STAGES[stage] if stage else ()


def valid_player_id(value: object) -> bool:
    return isinstance(value, str) and _PLAYER_ID.match(value) is not None


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


@dataclass(frozen=True)
class Segment:
    canvas: str
    id: int
    width: int
    points: tuple[int, ...]


def parse_segment(data: object) -> Segment | None:
    """A stroke segment from a page, or None if anything about it is off."""
    if not isinstance(data, dict):
        return None
    canvas, sid, width, points = (data.get(k) for k in ("canvas", "id", "width", "points"))
    if canvas not in CANVASES or not _is_int(sid) or not 0 <= sid <= MAX_STROKE_ID:
        return None
    if not _is_int(width) or not 0 <= width < len(WIDTHS):
        return None
    if not isinstance(points, list) or len(points) % 2 or not points:
        return None
    if len(points) > 2 * MAX_SEGMENT_POINTS:
        return None
    w, h = CANVASES[canvas]
    for i, value in enumerate(points):
        if not _is_int(value) or not 0 <= value <= (w if i % 2 == 0 else h):
            return None
    return Segment(canvas, sid, width, tuple(points))


def redaction_valid(canvas: object, x: object, y: object, w: object, h: object) -> bool:
    """A pixelation rectangle inside the canvas and not too small to see."""
    if canvas not in CANVASES or not all(_is_int(v) for v in (x, y, w, h)):
        return False
    cw, ch = CANVASES[canvas]
    return (
        x >= 0
        and y >= 0
        and w >= MIN_REDACTION_SIDE
        and h >= MIN_REDACTION_SIDE
        and x + w <= cw
        and y + h <= ch
    )


class Added(Enum):
    ok = "ok"
    dropped = "dropped"
    full = "full"


class CanvasBoard:
    """
    Every team's strokes, in memory, and which canvases are open. Each stroke
    is {"id", "width", "points", "player"}; payloads leave the player out.
    Called from guest-server and main-server threads, hence the lock.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._strokes: dict[tuple[str, str], list[dict]] = {}
        self._open: set[str] = set()
        self._done: dict[tuple[str, str], bool] = {}

    def reset(self) -> None:
        with self._lock:
            self._strokes.clear()
            self._open.clear()
            self._done.clear()

    def open(self, canvases: Iterable[str]) -> None:
        with self._lock:
            self._open = set(canvases)

    def close_all(self) -> None:
        self.open(())

    def is_open(self, canvas: str) -> bool:
        with self._lock:
            return canvas in self._open

    def add_segment(self, tid: str, player: str, segment: Segment) -> Added:
        with self._lock:
            if segment.canvas not in self._open:
                return Added.dropped
            strokes = self._strokes.setdefault((tid, segment.canvas), [])
            total = sum(len(s["points"]) for s in strokes) // 2
            if total + len(segment.points) // 2 > MAX_CANVAS_POINTS:
                return Added.full
            for stroke in reversed(strokes):
                if stroke["player"] == player and stroke["id"] == segment.id:
                    stroke["points"].extend(segment.points)
                    return Added.ok
            if len(strokes) >= MAX_CANVAS_STROKES:
                return Added.full
            strokes.append(
                {
                    "id": segment.id,
                    "width": segment.width,
                    "points": list(segment.points),
                    "player": player,
                }
            )
            return Added.ok

    def undo(self, tid: str, player: str, canvas: object) -> bool:
        """Remove `player`'s most recent stroke on an open canvas."""
        with self._lock:
            if canvas not in self._open:
                return False
            strokes = self._strokes.get((tid, canvas), [])
            for i in range(len(strokes) - 1, -1, -1):
                if strokes[i]["player"] == player:
                    del strokes[i]
                    return True
            return False

    def clear(self, tid: str, canvas: object) -> bool:
        with self._lock:
            if canvas not in self._open:
                return False
            self._strokes[(tid, canvas)] = []
            return True

    def set_done(self, tid: str, stage: object, done: object) -> bool:
        with self._lock:
            if stage not in STAGES or not isinstance(done, bool):
                return False
            if not set(STAGES[stage]) <= self._open:
                return False
            self._done[(tid, stage)] = done
            return True

    def reset_done(self, stage: str) -> None:
        with self._lock:
            for key in [k for k in self._done if k[1] == stage]:
                del self._done[key]

    def done(self, tid: str) -> dict[str, bool]:
        with self._lock:
            return {stage: self._done.get((tid, stage), False) for stage in STAGES}

    def strokes(self, tid: str, canvas: str) -> list[dict]:
        with self._lock:
            return [_public(s) for s in self._strokes.get((tid, canvas), [])]

    def team_drawings(self, tids: Iterable[str]) -> dict[str, dict[str, list[dict]]]:
        return {tid: {canvas: self.strokes(tid, canvas) for canvas in CANVASES} for tid in tids}

    def snapshot(self, canvases: Iterable[str]) -> dict[tuple[str, str], list[dict]]:
        """Strokes to save, owners included so undo still works after a restart."""
        wanted = set(canvases)
        with self._lock:
            return {
                key: [dict(s, points=list(s["points"])) for s in strokes]
                for key, strokes in self._strokes.items()
                if key[1] in wanted
            }

    def load(self, drawings: Mapping[tuple[str, str], list[dict]]) -> None:
        with self._lock:
            for (tid, canvas), strokes in drawings.items():
                if canvas in CANVASES:
                    self._strokes[(tid, canvas)] = [
                        dict(s, points=list(s["points"])) for s in strokes
                    ]


def _public(stroke: dict) -> dict:
    return {"id": stroke["id"], "width": stroke["width"], "points": list(stroke["points"])}


# ---------------------------------------------------------------------------
# /final: what a team's page is told. Never the clue, scores, wagers typed by
# the host, judgments, redactions or another team's anything.
# ---------------------------------------------------------------------------
def team_payload(name: str) -> dict:
    return {"name": name}


def final_payload(phase: str | None, category: str) -> dict:
    return {"phase": phase, "category": category if phase else ""}


def drawing_payload(canvas: str, strokes: list[dict]) -> dict:
    return {"canvas": canvas, "strokes": strokes}


def stroke_payload(segment: Segment) -> dict:
    return {
        "canvas": segment.canvas,
        "id": segment.id,
        "width": segment.width,
        "points": list(segment.points),
    }


def done_payload(stage: str, done: bool) -> dict:
    return {"stage": stage, "done": done}


def canvas_full_payload(canvas: str) -> dict:
    return {"canvas": canvas}


def revoked_payload() -> dict:
    return {}


# ---------------------------------------------------------------------------
# /final-host: the host's final page only.
# ---------------------------------------------------------------------------
def host_stroke_payload(tid: str, segment: Segment) -> dict:
    return {"tid": tid, **stroke_payload(segment)}


def host_drawing_payload(tid: str, canvas: str, strokes: list[dict]) -> dict:
    return {"tid": tid, "canvas": canvas, "strokes": strokes}


def host_done_payload(tid: str, stage: str, done: bool) -> dict:
    return {"tid": tid, "stage": stage, "done": done}
