# Ceopardy
# https://github.com/obilodeau/ceopardy/
#
# Olivier Bilodeau <olivier@bottomlesspit.org>
# Copyright (C) 2017, 2018, 2019, 2025, 2026 Olivier Bilodeau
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
import glob
import hmac
import html
import os
import re
import secrets
import sqlite3
from collections.abc import Iterable, Mapping
from datetime import datetime
from urllib.parse import urlsplit, urlunsplit

from markdown_it import MarkdownIt

from ceopardy.config import config
from ceopardy.exceptions import (
    GamefileParsingError,
    GameProblem,
    InvalidQuestionId,
    QuestionParsingError,
    SoundProblem,
)


def parse_questions(filename):
    """Parses a question file.
    Returns a dict (of categories) of lists of questions (in score order)
    """
    # TODO should drop the old format entirely?
    # if so use html and integrate answers into question file
    # people can then use asciidoctor or markdown to render questions from
    # a simpler format
    questions = {}
    cur_category = None
    try:
        with open(filename, "r") as f:
            for line in f:
                line = line.rstrip("\r\n")

                # skip comments or whitespace lines
                if re.match(r"^\s*(#|$)", line):
                    continue

                # it's a category
                m = re.match(r"^>(.*)$", line)
                if m:
                    # create category entry
                    questions[m.group(1)] = list()
                    cur_category = m.group(1)
                    continue

                # convert fake new-lines into real ones
                line = re.sub(r"\\n", "\n", line)

                # it's a question
                questions[cur_category].append(line)

    except Exception as e:
        context = "Problem parsing the question file: {}".format(filename)
        raise QuestionParsingError(context) from e

    return questions


def parse_gamefile(filename):
    """Parses a game file. A game file holds the categories that are going to be
     played in order.
    Returns a list of category strings and a final question dict
    """
    # TODO should drop the old format entirely?
    # if so we need to be able to express final question somehow
    categories = list()
    final = None
    try:
        with open(filename, "r") as f:
            for line in f:
                line = line.rstrip("\r\n")

                # match: final: [category] text
                m = re.match(r"final: \[([^]]+)\] (.*)$", line)
                if m:
                    final = {"category": m.group(1), "question": m.group(2)}
                    continue

                categories.append(line)

    except Exception as e:
        context = "Problem parsing the game file: {}".format(filename)
        raise GamefileParsingError(context) from e

    return categories, final


def question_to_html(question_text):
    """Parses the questions from the Beopardy Game Board format"""
    question_text = html.escape(question_text)

    # Warning, we don't support nested line heading options
    # UTF-8 is just killed since everything is UTF-8 now
    if question_text.startswith("[utf8]"):
        question_text = question_text.lstrip("[utf8]")

    # Fixed width strings
    if question_text.startswith("[fixed]"):
        question_text = question_text.lstrip("[fixed]")
        question_text = "<tt>{}</tt>".format(question_text)

    # Parsing images
    m = re.search(r"^\[img:([^\]]*)\]$", question_text)
    if m:
        # TODO file names will have to be hard to guess if we go multi-client
        # TODO push style into CSS
        img_tmpl = (
            '<img src="/static/game-media/{}" width="100%"'
            ' style="max-height: 100%; max-width: 100%; object-fit: contain;">'
        )
        return img_tmpl.format(m.group(1))

    # Parsing videos
    m = re.search(r"^\[video:([^\]]*)\]$", question_text)
    if m:
        # TODO file names will have to be hard to guess if we go multi-client
        # TODO push style into CSS
        return """
            <video src="/static/game-media/{}"
                autoplay
                controls
                style="max-height: 100%; max-width: 100%; object-fit: contain;">
            </video>
        """.format(m.group(1))

    # Transform new lines into <br>
    question_text = re.sub(r"\n", "<br/>", question_text)

    return "<p>" + question_text + "</p>"


def list_roundfiles():
    """List available roundfiles in config's data directory"""

    _glob = config["BASE_DIR"] + "data/*.round"
    # return file names only
    return sorted(os.path.basename(_f) for _f in glob.glob(_glob))


def parse_question_id(qid):
    """
    Parses a question id in the form category X question Y (cXqY) and
    returns a tuple with category, question or None if it didn't work.
    """
    match = re.match("c([0-9]+)q([0-9]+)", qid)
    if match is None:
        raise InvalidQuestionId("Invalid Question Id: {}".format(qid))
    col, row = match.groups()
    return (col, row)


def filter_answer_form(data, dailydouble=False):
    answers = {}
    for key, value in data.items():
        if dailydouble is False:
            if not key.endswith("-dailydouble"):
                answers[key] = value
        else:
            if key.endswith("-dailydouble"):
                key = key.rstrip("-dailydouble")
                answers[key] = value
    return answers


# The one registry of sounds the host can ask clients to play. The front-end
# gets it from /api/v1/state rather than keeping its own copy, so adding a
# sound means touching this dict and nothing else.
#
# Logical name -> file in ceopardy/static/sounds/. The two differ often
# enough (dailydouble, thinking) that a bare directory listing would rename
# half of them.
#
# Only three buzzer files exist while the team count is configurable, so a
# game with more teams simply has no buzzer sound for the extra ones.
SOUND_FILES = {
    "buzzer1": "buzzer1.wav",
    "buzzer2": "buzzer2.wav",
    "buzzer3": "buzzer3.wav",
    "timeout": "timeout.mp3",
    "reveal": "reveal.mp3",
    "thinking": "thinking-music.wav",
    "dailydouble": "daily-double.mp3",
}

SOUND_NAMES = frozenset(SOUND_FILES)

SOUND_ACTIONS = frozenset({"play", "stop"})


def list_sounds() -> dict[str, str]:
    """Map of sound name -> URL, for the front-end to play from."""
    return {name: "/static/sounds/{}".format(filename) for name, filename in SOUND_FILES.items()}


def validate_sound_request(name: object, action: object) -> tuple[str, str]:
    """
    Validate a /api/v1/sound payload.

    Returns the (name, action) pair on success, raises SoundProblem with a
    user-facing message otherwise.
    """
    if name not in SOUND_NAMES:
        raise SoundProblem("Unknown sound: {}".format(name))
    if action not in SOUND_ACTIONS:
        raise SoundProblem("Unknown sound action: {}".format(action))
    return (name, action)


def split_locked_out(value: str) -> list[str]:
    """The "locked-out" State row (comma-separated tids) as a list."""
    return [tid for tid in value.split(",") if tid]


def parse_locked_out(value: object, known_tids: Iterable[str]) -> list[str]:
    """
    Validate the list of teams the host has marked wrong on this clue.

    Returns the tids in the order given, without duplicates; raises
    GameProblem on anything that is not a list of known team ids.
    """
    if not isinstance(value, list):
        raise GameProblem("locked_out must be a list of team ids")
    known = set(known_tids)
    result = []
    for tid in value:
        if tid not in known:
            raise GameProblem("Unknown team: {}".format(tid))
        if tid not in result:
            result.append(tid)
    return result


def new_buzzer_token() -> str:
    """128 random bits: the only thing standing between a team and its buzzer."""
    return secrets.token_urlsafe(16)


def match_buzzer_token(token: object, tokens: Mapping[str, str]) -> str | None:
    """The tid whose token this is, compared in constant time; None if none."""
    if not isinstance(token, str) or not token:
        return None
    found = None
    for tid, candidate in tokens.items():
        if hmac.compare_digest(token.encode(), candidate.encode()):
            found = tid
    return found


def buzzer_link(public_url: str, token: str) -> str:
    """
    A team's link. The token goes in the fragment, which browsers never send
    to the server, so it stays out of tunnel and server logs.
    """
    parts = urlsplit(public_url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path or "/", parts.query, token))


def soundboard_link(public_url: str, token: str) -> str:
    """The soundboard's link: the buzzer URL with soundboard.html as its page."""
    parts = urlsplit(public_url)
    path = parts.path.rsplit("/", 1)[0] + "/soundboard.html"
    return urlunsplit((parts.scheme, parts.netloc, path, parts.query, token))


def backup_timestamp() -> str:
    return datetime.now().strftime("%Y-%m-%d_%H%M")


def move_aside_outdated_db(db_path: str, schema_version: int) -> str | None:
    """
    Rename a game database written with another schema version to a
    timestamped backup next to it. Returns the backup's path, or None when
    there is nothing to move.
    """
    if not os.path.exists(db_path):
        return None
    conn = sqlite3.connect(db_path)
    try:
        try:
            row = conn.execute("SELECT schema_version FROM game LIMIT 1").fetchone()
        except sqlite3.OperationalError:
            return None
    finally:
        conn.close()
    if row is None or row[0] == schema_version:
        return None
    backup = os.path.join(
        os.path.dirname(db_path),
        "ceopardy_{}_schema-v{}.db".format(backup_timestamp(), row[0]),
    )
    os.rename(db_path, backup)
    return backup


def parse_round_count(value: object) -> int:
    """The number of rounds asked for a new game: 1 when left out, else 1 or 2."""
    if value is None:
        return 1
    if isinstance(value, int) and not isinstance(value, bool) and value in (1, 2):
        return value
    raise GameProblem("rounds must be 1 or 2")


# The "zero" preset escapes raw HTML, and headings, links and images stay
# plain text: the crowd screen is not a web page anyone clicks on.
_message_markdown = MarkdownIt("zero", {"breaks": True}).enable(
    ["emphasis", "backticks", "list", "newline", "escape"]
)


def message_to_html(text: str) -> str:
    """Render a crowd screen message, written in limited markdown, to HTML."""
    return '<div class="crowd-message">{}</div>'.format(_message_markdown.render(text))


# ---------------------------------------------------------------------------
# Final Jeopardy rules. Phases and displays are plain strings here, the names
# of model.FinalPhase and model.FinalDisplay, so these need no app.
# ---------------------------------------------------------------------------
FINAL_PHASES = ("category", "wagers", "clue", "reveal")
FINAL_DISPLAYS = ("category", "clue", "answer", "wager", "scores")


def final_phase_allowed(current: str | None, requested: object, answer_shown: bool) -> bool:
    """
    Forward one phase at a time, or back where it is still fair: reopen the
    wagers before the clue, or the answers before any answer was shown.
    """
    if current not in FINAL_PHASES or requested not in FINAL_PHASES:
        return False
    step = FINAL_PHASES.index(requested) - FINAL_PHASES.index(current)
    if step == 1:
        return True
    if (current, requested) == ("wagers", "category"):
        return True
    return (current, requested) == ("reveal", "clue") and not answer_shown


def final_display_allowed(
    phase: str | None,
    display: object,
    answer_shown: bool = False,
    has_wager: bool = False,
    judged: bool = False,
) -> bool:
    """What the host may put on the viewer; the last three describe the team shown."""
    if phase not in FINAL_PHASES or display not in FINAL_DISPLAYS:
        return False
    if display in ("category", "scores"):
        return True
    if display == "clue":
        return phase in ("clue", "reveal")
    if phase != "reveal":
        return False
    if display == "answer":
        return True
    return answer_shown and has_wager and judged


def final_wager_range(score: int, top_value: int) -> tuple[int, int]:
    """Like a Daily Double: up to the score or the top clue value, whichever is higher."""
    return 0, max(score, top_value)


def final_reveal_order(scores: Mapping[str, int], tids: list[str]) -> list[str]:
    """Lowest score before the final first, ties in team order."""
    return sorted(tids, key=lambda tid: (scores.get(tid, 0), tids.index(tid)))
