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
"""The Final Jeopardy canvases on the buzzer page, and their /final namespace."""

import threading
from collections.abc import Callable, Mapping

import socketio

from ceopardy import canvas, utils
from ceopardy.canvas import CANVASES, PHASE_STAGE, Added, CanvasBoard
from ceopardy.guest import GuestPage

FINAL_NS = "/final"


class FinalPage(GuestPage):
    """
    Relays each team's strokes to its own players and to the host.

    `tokens()` and `team_names()` are called from the guest server's threads
    and must set up their own Flask app context. `host_relay(event, data)`
    reaches the host's final page only.
    """

    urls: dict[str, str] = {}

    def __init__(
        self,
        tokens: Callable[[], dict[str, str]],
        team_names: Callable[[], dict[str, str]],
        host_relay: Callable[[str, dict], None],
        max_players_per_team: int = 16,
    ) -> None:
        super().__init__(FINAL_NS)
        self.board = CanvasBoard()
        self._tokens = tokens
        self._team_names = team_names
        self._host_relay = host_relay
        self._max_players = max_players_per_team
        self._players: dict[str, tuple[str, str]] = {}
        self._lock = threading.Lock()
        self._phase: str | None = None
        self._category = ""

    # ---- events from pages ------------------------------------------------
    def on_connect(self, sid: str, environ: dict, auth: object = None) -> None:
        token = auth.get("token") if isinstance(auth, dict) else None
        player = auth.get("player") if isinstance(auth, dict) else None
        tid = utils.match_buzzer_token(token, self._tokens())
        if tid is None or not canvas.valid_player_id(player):
            raise socketio.exceptions.ConnectionRefusedError("invalid link")
        with self._lock:
            if sum(1 for t, _p in self._players.values() if t == tid) >= self._max_players:
                raise socketio.exceptions.ConnectionRefusedError("team full")
            self._players[sid] = (tid, player)
            phase, category = self._phase, self._category
        self.enter_room(sid, tid)
        self.emit("team", canvas.team_payload(self._team_names().get(tid, tid)), to=sid)
        self.emit("final", canvas.final_payload(phase, category), to=sid)
        if phase is not None:
            for name in CANVASES:
                self.emit(
                    "drawing", canvas.drawing_payload(name, self.board.strokes(tid, name)), to=sid
                )
            for stage, done in self.board.done(tid).items():
                self.emit("done", canvas.done_payload(stage, done), to=sid)
        self._host_relay("players", self.players())

    def on_disconnect(self, sid: str, *_args: object) -> None:
        with self._lock:
            self._players.pop(sid, None)
        self._host_relay("players", self.players())

    def on_stroke(self, sid: str, data: object = None) -> None:
        who = self._player(sid)
        segment = canvas.parse_segment(data)
        if who is None or segment is None:
            return
        tid, player = who
        added = self.board.add_segment(tid, player, segment)
        if added is Added.full:
            self.emit("canvas-full", canvas.canvas_full_payload(segment.canvas), to=sid)
        elif added is Added.ok:
            self.emit("stroke", canvas.stroke_payload(segment), room=tid, skip_sid=sid)
            self._host_relay("stroke", canvas.host_stroke_payload(tid, segment))

    def on_undo(self, sid: str, data: object = None) -> None:
        who = self._player(sid)
        name = data.get("canvas") if isinstance(data, dict) else None
        if who is not None and self.board.undo(who[0], who[1], name):
            self._drawing_changed(who[0], name)

    def on_clear(self, sid: str, data: object = None) -> None:
        who = self._player(sid)
        name = data.get("canvas") if isinstance(data, dict) else None
        if who is not None and self.board.clear(who[0], name):
            self._drawing_changed(who[0], name)

    def on_done(self, sid: str, data: object = None) -> None:
        who = self._player(sid)
        if who is None or not isinstance(data, dict):
            return
        stage, done = data.get("stage"), data.get("done")
        if self.board.set_done(who[0], stage, done):
            self.emit("done", canvas.done_payload(stage, done), room=who[0])
            self._host_relay("done", canvas.host_done_payload(who[0], stage, done))

    # ---- driven by the game -----------------------------------------------
    def set_final(self, phase: str | None, category: str) -> None:
        """Open the canvases for `phase` (None outside the round) and tell every page."""
        with self._lock:
            self._phase, self._category = phase, category
        self.board.open(canvas.open_canvases(phase))
        stage = PHASE_STAGE.get(phase or "")
        if stage is not None:
            self.board.reset_done(stage)
        self.emit("final", canvas.final_payload(phase, category))
        if stage is not None:
            for tid in self._team_names():
                self.emit("done", canvas.done_payload(stage, False), room=tid)
                self._host_relay("done", canvas.host_done_payload(tid, stage, False))

    def load(
        self, drawings: Mapping[tuple[str, str], list[dict]], phase: str | None, category: str
    ) -> None:
        self.board.load(drawings)
        with self._lock:
            self._phase, self._category = phase, category
        self.board.open(canvas.open_canvases(phase))

    def reset(self) -> None:
        """A new game: forget every drawing."""
        self.board.reset()
        self.set_final(None, "")

    def snapshot(self, canvases: list[str]) -> dict[tuple[str, str], list[dict]]:
        return self.board.snapshot(canvases)

    def team_drawings(self) -> dict[str, dict[str, list[dict]]]:
        return self.board.team_drawings(self._team_names())

    def done_flags(self) -> dict[str, dict[str, bool]]:
        return {tid: self.board.done(tid) for tid in self._team_names()}

    def players(self) -> dict[str, int]:
        with self._lock:
            counts = {tid: 0 for tid in self._team_names()}
            for tid, _player in self._players.values():
                counts[tid] = counts.get(tid, 0) + 1
            return counts

    def rename(self, names: dict[str, str]) -> None:
        for tid, name in names.items():
            self.emit("team", canvas.team_payload(name), room=tid)

    def revoke(self, tid: str) -> None:
        with self._lock:
            sids = [sid for sid, (t, _p) in self._players.items() if t == tid]
        for sid in sids:
            self.emit("revoked", canvas.revoked_payload(), to=sid)
            self.disconnect(sid)

    # ---- internals --------------------------------------------------------
    def _player(self, sid: str) -> tuple[str, str] | None:
        with self._lock:
            return self._players.get(sid)

    def _drawing_changed(self, tid: str, name: str) -> None:
        strokes = self.board.strokes(tid, name)
        self.emit("drawing", canvas.drawing_payload(name, strokes), room=tid)
        self._host_relay("drawing", canvas.host_drawing_payload(tid, name, strokes))
