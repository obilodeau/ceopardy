# Ceopardy
# https://github.com/obilodeau/ceopardy/
#
# Olivier Bilodeau <olivier@bottomlesspit.org>
# Copyright (C) 2017, 2026 Olivier Bilodeau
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
import collections
from enum import Enum

from flask import current_app as app

from ceopardy import VERSION, db

SCHEMA_VERSION = 2
# TODO save a game in progress
# TODO load a game in progress
# TODO refactor to GameModel?


class GameState(Enum):
    uninitialized = 0
    in_round = 1
    in_final = 2
    finished = 3
    between_rounds = 4


# Names match utils.FINAL_PHASES and utils.FINAL_DISPLAYS.
class FinalPhase(Enum):
    category = 0
    wagers = 1
    clue = 2
    reveal = 3


class FinalDisplay(Enum):
    category = 0
    clue = 1
    answer = 2
    wager = 3
    scores = 4


class Canvas(Enum):
    name = 0
    wager = 1
    answer = 2


class Game(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    state = db.Column(db.Enum(GameState))
    ceopardy_version = db.Column(db.String(16))
    schema_version = db.Column(db.Integer)
    round_filename = db.Column(db.String(255))
    rounds = db.Column(db.Integer)
    round = db.Column(db.Integer)
    # Kept once the game ends after a final round, so resuming returns to it.
    final_phase = db.Column(db.Enum(FinalPhase), nullable=True)
    final_display = db.Column(db.Enum(FinalDisplay), nullable=True)
    final_team_id = db.Column(db.Integer, db.ForeignKey("team.id"), nullable=True)
    final_team = db.relationship("Team")

    def __init__(self):
        self.state = GameState.uninitialized
        self.rounds = 1
        self.round = 1
        self.ceopardy_version = VERSION
        self.schema_version = SCHEMA_VERSION

    def __repr__(self):
        return "<Game in state %r>" % self.state


class Team(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    tid = db.Column(db.String(7), unique=True)
    name = db.Column(db.String(80), unique=True)
    handicap = db.Column(db.Integer)

    answers = db.relationship("Answer", back_populates="team")

    def __init__(self, tid, name, handicap=0):
        self.tid = tid
        self.name = name
        self.handicap = handicap
        app.logger.debug(
            "Team created: name is {}, handicap is {}".format(self.name, self.handicap)
        )

    def __repr__(self):
        return "<Team %r>" % self.name


class Question(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    text = db.Column(db.String(255))
    score_original = db.Column(db.Integer)
    category = db.Column(db.String(80))
    final = db.Column(db.Boolean)
    double = db.Column(db.Boolean)
    row = db.Column(db.Integer)
    col = db.Column(db.Integer)
    round = db.Column(db.Integer)

    answers = db.relationship("Answer", back_populates="question")

    def __init__(
        self, text, score_original, category, row, col, final=False, double=False, round=1
    ):
        self.text = text
        self.score_original = score_original
        self.category = category
        self.row = row
        self.col = col
        self.final = final
        self.double = double
        self.round = round

    def __repr__(self):
        return "<Question {} for {} at col {} row {}>".format(
            self.category, self.score_original, self.col, self.row
        )


# For the database, a final question is just a flag on a regular question.
# This convenience object is created so that we manage it in a more OO-ish way
# after parsing and before database insertion.
FinalQuestion = collections.namedtuple("FinalQuestion", "category question")


class Response(Enum):
    bad = -1
    nop = 0
    good = 1


class Answer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    score_attributed = db.Column(db.Integer)
    response = db.Column(db.Enum(Response))

    team_id = db.Column(db.Integer, db.ForeignKey("team.id"))
    team = db.relationship("Team", back_populates="answers")

    question_id = db.Column(db.Integer, db.ForeignKey("question.id"))
    question = db.relationship("Question", back_populates="answers")

    def __init__(self, response, team, question):
        """Meant to be used on normal questions where score is not changeable"""
        self.score_attributed = question.score_original
        self.response = response
        self.team = team
        self.question = question

    def __repr__(self):
        return "<Answer by team id {} to question id {} is {}. Points {}>".format(
            self.team_id, self.question_id, self.response.name, self.score_attributed
        )


class Category:
    def __init__(self, value, column):
        self.value = value
        self.column = column


class BuzzerLink(db.Model):
    """
    The secret in a team's buzzer link. A table of its own rather than a
    column on Team: create_all() adds missing tables to an existing database
    but never alters one.
    """

    id = db.Column(db.Integer, primary_key=True)
    tid = db.Column(db.String(7), unique=True)
    token = db.Column(db.String(64))

    def __init__(self, tid, token):
        self.tid = tid
        self.token = token

    def __repr__(self):
        return "<BuzzerLink for {}>".format(self.tid)


class SoundboardLink(db.Model):
    """
    The secret in the soundboard link. Kept out of BuzzerLink, whose every
    row is a valid team buzzer, and out of State, which the viewer receives.
    """

    id = db.Column(db.Integer, primary_key=True)
    token = db.Column(db.String(64))

    def __init__(self, token: str) -> None:
        self.token = token

    def __repr__(self) -> str:
        return "<SoundboardLink>"


class Drawing(db.Model):
    """A team's strokes on one final canvas, saved when that canvas locks."""

    __table_args__ = (db.UniqueConstraint("team_id", "canvas"),)

    id = db.Column(db.Integer, primary_key=True)
    team_id = db.Column(db.Integer, db.ForeignKey("team.id"), nullable=False)
    team = db.relationship("Team")
    canvas = db.Column(db.Enum(Canvas), nullable=False)
    strokes = db.Column(db.Text, nullable=False, default="[]")

    def __init__(self, team: Team, canvas: Canvas, strokes: str) -> None:
        self.team = team
        self.canvas = canvas
        self.strokes = strokes


class FinalEntry(db.Model):
    """The host's input for one team in the final: typed wager, judgment, what was shown."""

    id = db.Column(db.Integer, primary_key=True)
    team_id = db.Column(db.Integer, db.ForeignKey("team.id"), unique=True, nullable=False)
    team = db.relationship("Team")
    wager = db.Column(db.Integer, nullable=True)
    response = db.Column(db.Enum(Response), nullable=True)
    answer_shown = db.Column(db.Boolean, nullable=False, default=False)
    wager_shown = db.Column(db.Boolean, nullable=False, default=False)

    def __init__(self, team: Team) -> None:
        self.team = team
        self.answer_shown = False
        self.wager_shown = False


class Redaction(db.Model):
    """A rectangle the viewer pixelates on a team's canvas, in logical units."""

    id = db.Column(db.Integer, primary_key=True)
    team_id = db.Column(db.Integer, db.ForeignKey("team.id"), nullable=False)
    team = db.relationship("Team")
    canvas = db.Column(db.Enum(Canvas), nullable=False)
    x = db.Column(db.Integer, nullable=False)
    y = db.Column(db.Integer, nullable=False)
    w = db.Column(db.Integer, nullable=False)
    h = db.Column(db.Integer, nullable=False)

    def __init__(self, team: Team, canvas: Canvas, x: int, y: int, w: int, h: int) -> None:
        self.team = team
        self.canvas = canvas
        self.x, self.y, self.w, self.h = x, y, w, h


class State(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(32), unique=True)
    value = db.Column(db.String(4096))

    def __init__(self, name, value):
        self.name = name
        self.value = value

    def __repr__(self):
        return "<State {} is {}.>".format(self.name, self.value)
