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
"""Tests for the Final Jeopardy canvas rules (ceopardy/canvas.py)."""

import ast
import pathlib

import pytest

from ceopardy import canvas
from ceopardy.canvas import (
    MAX_CANVAS_POINTS,
    MAX_CANVAS_STROKES,
    Added,
    CanvasBoard,
    parse_segment,
    redaction_valid,
    valid_player_id,
)

P1 = "player-one-aaaa"
P2 = "player-two-bbbb"


def seg(canvas="answer", sid=1, width=0, points=None):
    return {"canvas": canvas, "id": sid, "width": width, "points": points or [10, 10, 20, 20]}


def add(board, tid="team1", player=P1, **kwargs):
    return board.add_segment(tid, player, parse_segment(seg(**kwargs)))


@pytest.fixture
def board():
    b = CanvasBoard()
    b.open(["answer"])
    return b


def test_module_imports_no_flask_or_socketio():
    tree = ast.parse(pathlib.Path(canvas.__file__).read_text())
    names = {
        alias.name.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in node.names
    } | {
        node.module.split(".")[0]
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and node.module
    }
    assert not names & {"flask", "flask_socketio", "socketio"}


def test_segments_with_the_same_id_extend_one_stroke(board):
    assert add(board, sid=1) is Added.ok
    assert add(board, sid=1, points=[20, 20, 30, 30]) is Added.ok
    assert add(board, sid=2) is Added.ok
    strokes = board.strokes("team1", "answer")
    assert [s["points"] for s in strokes] == [[10, 10, 20, 20, 20, 20, 30, 30], [10, 10, 20, 20]]
    assert "player" not in strokes[0]


def test_same_id_from_another_player_is_another_stroke(board):
    add(board, player=P1, sid=1)
    add(board, player=P2, sid=1)
    assert len(board.strokes("team1", "answer")) == 2


def test_segment_to_a_closed_canvas_is_dropped(board):
    assert add(board, canvas="wager") is Added.dropped
    assert board.strokes("team1", "wager") == []


@pytest.mark.parametrize(
    "data",
    [
        seg(points=[1201, 10]),
        seg(points=[-1, 10]),
        seg(points=[10, 801]),
        seg(canvas="name", points=[10, 500]),
        seg(points=[10.5, 10]),
        seg(points=[True, 10]),
        seg(points=[float("nan"), 10]),
        seg(points=["10", 10]),
        seg(points=[10, 10, 20]),
        seg(points=[10, 10] * 33),
        seg(canvas="scores"),
        seg(width=3),
        seg(width=-1),
        seg(width=True),
        seg(sid=-1),
        seg(sid="1"),
        {"canvas": "answer"},
        [1, 2],
        None,
    ],
)
def test_malformed_segments_are_rejected(data):
    assert parse_segment(data) is None


def test_name_canvas_accepts_its_own_size():
    assert parse_segment(seg(canvas="name", points=[1200, 300])) is not None
    assert parse_segment(seg(canvas="wager", points=[10, 500])) is not None


def test_a_color_field_is_ignored():
    segment = parse_segment({**seg(), "color": 5})
    assert segment is not None
    assert "color" not in canvas.stroke_payload(segment)


def test_point_cap_reports_full(board):
    points = [1, 1] * 32
    for i in range(MAX_CANVAS_POINTS // 32):
        assert add(board, sid=i, points=points) is Added.ok
    assert add(board, sid=99999, points=[1, 1]) is Added.full


def test_stroke_cap_reports_full(board):
    for i in range(MAX_CANVAS_STROKES):
        assert add(board, sid=i, points=[1, 1]) is Added.ok
    assert add(board, sid=MAX_CANVAS_STROKES, points=[1, 1]) is Added.full
    assert add(board, sid=0, points=[2, 2]) is Added.ok


def test_undo_removes_only_the_senders_last_stroke(board):
    add(board, player=P1, sid=1)
    add(board, player=P2, sid=1, points=[5, 5])
    add(board, player=P1, sid=2, points=[7, 7])
    assert board.undo("team1", P1, "answer")
    assert [s["points"] for s in board.strokes("team1", "answer")] == [[10, 10, 20, 20], [5, 5]]


def test_repeated_undo_walks_back_every_stroke_then_does_nothing(board):
    for i in range(5):
        add(board, player=P1, sid=i, points=[i, i])
    add(board, player=P2, sid=0, points=[99, 99])
    for _ in range(5):
        assert board.undo("team1", P1, "answer")
    assert not board.undo("team1", P1, "answer")
    assert [s["points"] for s in board.strokes("team1", "answer")] == [[99, 99]]


def test_undo_follows_the_player_id_across_sids(board):
    # The page sends the same player id after a reconnect; the sid is not used.
    add(board, player=P1, sid=1)
    assert board.undo("team1", P1, "answer")


def test_undo_and_clear_need_an_open_canvas(board):
    board.open(["name", "wager"])
    add(board, canvas="wager")
    board.open([])
    assert not board.undo("team1", P1, "wager")
    assert not board.clear("team1", "wager")
    assert len(board.strokes("team1", "wager")) == 1


def test_clear_empties_one_canvas_only():
    b = CanvasBoard()
    b.open(["name", "wager"])
    add(b, canvas="name")
    add(b, canvas="wager")
    assert b.clear("team1", "name")
    assert b.strokes("team1", "name") == []
    assert len(b.strokes("team1", "wager")) == 1


def test_reopening_keeps_strokes_and_clears_done():
    b = CanvasBoard()
    b.open(["name", "wager"])
    add(b, canvas="wager")
    assert b.set_done("team1", "wager", True)
    b.close_all()
    b.reset_done("wager")
    b.open(["name", "wager"])
    assert len(b.strokes("team1", "wager")) == 1
    assert b.done("team1") == {"wager": False, "answer": False}


def test_done_only_for_the_open_stage(board):
    assert not board.set_done("team1", "wager", True)
    assert board.set_done("team1", "answer", True)
    assert not board.set_done("team1", "answer", "yes")
    assert not board.set_done("team1", "scores", True)
    assert board.done("team1") == {"wager": False, "answer": True}
    assert board.done("team2") == {"wager": False, "answer": False}


def test_teams_are_isolated(board):
    add(board, tid="team1")
    assert board.strokes("team2", "answer") == []
    assert not board.undo("team2", P1, "answer")


@pytest.mark.parametrize("value", ["short", "x" * 65, "has space!", 12345678, None])
def test_malformed_player_ids_refused(value):
    assert not valid_player_id(value)


def test_player_id_accepted():
    assert valid_player_id("Abc_123-xyz")


def test_snapshot_and_load_round_trip(board):
    board.open(["answer", "wager"])
    add(board, canvas="answer")
    add(board, canvas="wager", player=P2)
    snap = board.snapshot(["wager"])
    assert list(snap) == [("team1", "wager")]
    other = CanvasBoard()
    other.load(snap)
    assert other.strokes("team1", "wager") == board.strokes("team1", "wager")
    other.open(["wager"])
    assert other.undo("team1", P2, "wager")


@pytest.mark.parametrize(
    "args, valid",
    [
        (("answer", 0, 0, 1200, 800), True),
        (("name", 0, 0, 1200, 300), True),
        (("name", 0, 0, 1200, 301), False),
        (("answer", 10, 10, 19, 50), False),
        (("answer", -1, 0, 50, 50), False),
        (("answer", 1190, 0, 20, 20), False),
        (("answer", 0, 0, 50.0, 50), False),
        (("scores", 0, 0, 50, 50), False),
    ],
)
def test_redaction_valid(args, valid):
    assert redaction_valid(*args) is valid
