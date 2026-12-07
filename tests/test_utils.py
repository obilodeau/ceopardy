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
Tests for utils.py pure helper functions.

These tests cover functions that have no Flask or database dependencies
and can run without any app context.
"""

import os
import re
import sqlite3

import pytest

from ceopardy.exceptions import GameProblem, InvalidQuestionId, SoundProblem
from ceopardy.utils import (
    SOUND_FILES,
    buzzer_link,
    filter_answer_form,
    list_sounds,
    match_buzzer_token,
    message_to_html,
    move_aside_outdated_db,
    new_buzzer_token,
    parse_locked_out,
    parse_question_id,
    parse_round_count,
    question_to_html,
    soundboard_link,
    split_locked_out,
    validate_sound_request,
)

# ---------------------------------------------------------------------------
# parse_question_id
# ---------------------------------------------------------------------------


def test_parse_question_id_returns_col_and_row():
    col, row = parse_question_id("c3q2")
    assert col == "3"
    assert row == "2"


def test_parse_question_id_single_digit():
    col, row = parse_question_id("c1q1")
    assert col == "1"
    assert row == "1"


def test_parse_question_id_multi_digit():
    col, row = parse_question_id("c10q25")
    assert col == "10"
    assert row == "25"


def test_parse_question_id_invalid_raises():
    with pytest.raises(InvalidQuestionId):
        parse_question_id("invalid")


def test_parse_question_id_empty_raises():
    with pytest.raises(InvalidQuestionId):
        parse_question_id("")


def test_parse_question_id_partial_raises():
    with pytest.raises(InvalidQuestionId):
        parse_question_id("c3")


# ---------------------------------------------------------------------------
# question_to_html
# ---------------------------------------------------------------------------


def test_question_to_html_plain_text():
    result = question_to_html("What is Python?")
    assert result == "<p>What is Python?</p>"


def test_question_to_html_escapes_angle_brackets():
    result = question_to_html("<script>alert('xss')</script>")
    assert "<script>" not in result
    assert "&lt;script&gt;" in result


def test_question_to_html_fixed_prefix():
    result = question_to_html("[fixed]some code here")
    assert "<tt>some code here</tt>" in result
    assert "[fixed]" not in result


def test_question_to_html_utf8_prefix_stripped():
    result = question_to_html("[utf8]Hello world")
    assert "[utf8]" not in result
    assert "Hello world" in result


def test_question_to_html_newline_becomes_br():
    result = question_to_html("line one\nline two")
    assert "<br/>" in result


def test_question_to_html_image_tag():
    result = question_to_html("[img:photo.png]")
    assert "<img" in result
    assert "photo.png" in result


# ---------------------------------------------------------------------------
# filter_answer_form
# ---------------------------------------------------------------------------


def test_filter_answer_form_excludes_dailydouble_keys():
    data = {"t1": "correct", "t2": "wrong", "t3-dailydouble": "ignored"}
    result = filter_answer_form(data)
    assert "t1" in result
    assert "t2" in result
    assert "t3-dailydouble" not in result


def test_filter_answer_form_dailydouble_mode_keeps_only_dd_keys():
    data = {"t1": "regular", "t1-dailydouble": "dd_answer"}
    result = filter_answer_form(data, dailydouble=True)
    assert "t1" in result
    assert result["t1"] == "dd_answer"
    assert len(result) == 1


def test_filter_answer_form_empty_input():
    assert filter_answer_form({}) == {}
    assert filter_answer_form({}, dailydouble=True) == {}


# ---------------------------------------------------------------------------
# validate_sound_request
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "name",
    ["buzzer1", "buzzer2", "buzzer3", "timeout", "reveal", "thinking", "dailydouble"],
)
@pytest.mark.parametrize("action", ["play", "stop"])
def test_validate_sound_request_accepts_known_pairs(name, action):
    assert validate_sound_request(name, action) == (name, action)


@pytest.mark.parametrize("name", ["buzzer4", "", None, "THINKING", "../../etc/passwd"])
def test_validate_sound_request_rejects_unknown_names(name):
    with pytest.raises(SoundProblem):
        validate_sound_request(name, "play")


@pytest.mark.parametrize("action", ["pause", "", None, "PLAY"])
def test_validate_sound_request_rejects_unknown_actions(action):
    with pytest.raises(SoundProblem):
        validate_sound_request("timeout", action)


# ---------------------------------------------------------------------------
# list_sounds
# ---------------------------------------------------------------------------
def test_list_sounds_covers_every_known_sound():
    sounds = list_sounds()
    assert set(sounds) == set(SOUND_FILES)


def test_list_sounds_returns_served_urls():
    for url in list_sounds().values():
        assert url.startswith("/static/sounds/")


def test_list_sounds_names_are_all_accepted_by_the_validator():
    # The front-end plays whatever this map contains, so every entry must be
    # something the /api/v1/sound endpoint will accept back.
    for name in list_sounds():
        assert validate_sound_request(name, "play") == (name, "play")


# ---------------------------------------------------------------------------
# split_locked_out / parse_locked_out
# ---------------------------------------------------------------------------
TIDS = ["team1", "team2", "team3"]


@pytest.mark.parametrize(
    "value,expected",
    [("", []), ("team1", ["team1"]), ("team1,team3", ["team1", "team3"]), (",team2,", ["team2"])],
)
def test_split_locked_out(value, expected):
    assert split_locked_out(value) == expected


def test_parse_locked_out_keeps_order_and_drops_duplicates():
    assert parse_locked_out(["team3", "team1", "team3"], TIDS) == ["team3", "team1"]


def test_parse_locked_out_accepts_empty_list():
    assert parse_locked_out([], TIDS) == []


@pytest.mark.parametrize("value", [None, "team1", {"team1": True}, ["team4"], ["team1", None]])
def test_parse_locked_out_rejects_bad_input(value):
    with pytest.raises(GameProblem):
        parse_locked_out(value, TIDS)


# ---------------------------------------------------------------------------
# buzzer links
# ---------------------------------------------------------------------------
def test_new_buzzer_token_is_long_url_safe_and_random():
    tokens = {new_buzzer_token() for _ in range(100)}
    assert len(tokens) == 100
    for token in tokens:
        assert len(token) >= 22  # 128 bits in base64
        assert re.fullmatch(r"[A-Za-z0-9_-]+", token)


TOKENS = {"team1": "aaaa", "team2": "bbbb"}


def test_match_buzzer_token_finds_the_team():
    assert match_buzzer_token("bbbb", TOKENS) == "team2"


@pytest.mark.parametrize("token", ["", "aaa", "aaaab", "AAAA", None, 1234, ["aaaa"]])
def test_match_buzzer_token_rejects_anything_else(token):
    assert match_buzzer_token(token, TOKENS) is None


@pytest.mark.parametrize(
    "public_url,expected",
    [
        ("https://quiet-owl.ngrok-free.app", "https://quiet-owl.ngrok-free.app/#tok"),
        ("https://quiet-owl.ngrok-free.app/", "https://quiet-owl.ngrok-free.app/#tok"),
        ("http://127.0.0.1:5001/", "http://127.0.0.1:5001/#tok"),
        ("http://localhost:5173/buzzer.html", "http://localhost:5173/buzzer.html#tok"),
        ("https://example.com/#old", "https://example.com/#tok"),
    ],
)
def test_buzzer_link_puts_the_token_in_the_fragment(public_url, expected):
    assert buzzer_link(public_url, "tok") == expected


@pytest.mark.parametrize(
    "public_url,expected",
    [
        (
            "https://quiet-owl.ngrok-free.app",
            "https://quiet-owl.ngrok-free.app/soundboard.html#tok",
        ),
        (
            "https://quiet-owl.ngrok-free.app/",
            "https://quiet-owl.ngrok-free.app/soundboard.html#tok",
        ),
        ("http://127.0.0.1:5001/", "http://127.0.0.1:5001/soundboard.html#tok"),
        ("http://localhost:5173/buzzer.html", "http://localhost:5173/soundboard.html#tok"),
        ("https://example.com/#old", "https://example.com/soundboard.html#tok"),
    ],
)
def test_soundboard_link_swaps_the_page_and_puts_the_token_in_the_fragment(public_url, expected):
    link = soundboard_link(public_url, "tok")
    assert link == expected
    assert link.endswith("#tok") and link.count("tok") == 1


def _make_db(path, version=None):
    conn = sqlite3.connect(path)
    if version is not None:
        conn.execute("CREATE TABLE game (id INTEGER PRIMARY KEY, schema_version INTEGER)")
        conn.execute("INSERT INTO game (schema_version) VALUES (?)", (version,))
    else:
        conn.execute("CREATE TABLE other (id INTEGER PRIMARY KEY)")
    conn.commit()
    conn.close()


def test_move_aside_outdated_db_moves_old_version(tmp_path):
    db = tmp_path / "ceopardy.db"
    _make_db(db, 1)
    backup = move_aside_outdated_db(str(db), 2)
    assert backup is not None
    assert not db.exists()
    assert re.fullmatch(r"ceopardy_\d{4}-\d{2}-\d{2}_\d{4}_schema-v1\.db", os.path.basename(backup))
    assert os.path.exists(backup)


def test_move_aside_outdated_db_keeps_current_version(tmp_path):
    db = tmp_path / "ceopardy.db"
    _make_db(db, 2)
    assert move_aside_outdated_db(str(db), 2) is None
    assert db.exists()


def test_move_aside_outdated_db_missing_file(tmp_path):
    assert move_aside_outdated_db(str(tmp_path / "ceopardy.db"), 2) is None


def test_move_aside_outdated_db_no_game_table(tmp_path):
    db = tmp_path / "ceopardy.db"
    _make_db(db)
    assert move_aside_outdated_db(str(db), 2) is None
    assert db.exists()


def test_move_aside_outdated_db_empty_game_table(tmp_path):
    db = tmp_path / "ceopardy.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE game (id INTEGER PRIMARY KEY, schema_version INTEGER)")
    conn.commit()
    conn.close()
    assert move_aside_outdated_db(str(db), 2) is None
    assert db.exists()


def test_parse_round_count_defaults_to_one():
    assert parse_round_count(None) == 1


@pytest.mark.parametrize("value", [1, 2])
def test_parse_round_count_accepts_one_and_two(value):
    assert parse_round_count(value) == value


@pytest.mark.parametrize("value", [0, 3, True, False, "2", 1.0, [2]])
def test_parse_round_count_rejects_the_rest(value):
    with pytest.raises(GameProblem):
        parse_round_count(value)


def _message_body(text):
    html = message_to_html(text)
    assert html.startswith('<div class="crowd-message">') and html.endswith("</div>")
    return html[len('<div class="crowd-message">') : -len("</div>")].strip()


def test_message_plain_text_is_one_paragraph():
    assert _message_body("Back in five") == "<p>Back in five</p>"


def test_message_newline_is_a_line_break():
    assert _message_body("Back\nin five") == "<p>Back<br>\nin five</p>"


def test_message_blank_line_starts_a_paragraph():
    assert _message_body("Back\n\nin five") == "<p>Back</p>\n<p>in five</p>"


def test_message_inline_markdown():
    assert _message_body("**Team 1** is *on fire*, try `nc`") == (
        "<p><strong>Team 1</strong> is <em>on fire</em>, try <code>nc</code></p>"
    )


def test_message_list():
    assert _message_body("- one\n- two") == "<ul>\n<li>one</li>\n<li>two</li>\n</ul>"


def test_message_html_is_shown_as_typed():
    assert _message_body("<b>hi</b> & <script>x</script>") == (
        "<p>&lt;b&gt;hi&lt;/b&gt; &amp; &lt;script&gt;x&lt;/script&gt;</p>"
    )


@pytest.mark.parametrize("text", ["# Scores", "[flag](http://x)", "![img](x.png)"])
def test_message_other_markdown_stays_plain_text(text):
    assert _message_body(text) == "<p>{}</p>".format(text)


def test_message_escaped_markdown():
    assert _message_body("\\*not italic\\*") == "<p>*not italic*</p>"


def test_message_empty():
    assert _message_body("") == ""


# ---------------------------------------------------------------------------
# Final Jeopardy rules
# ---------------------------------------------------------------------------
from ceopardy.utils import (  # noqa: E402
    final_display_allowed,
    final_phase_allowed,
    final_reveal_order,
    final_wager_range,
)


@pytest.mark.parametrize(
    "current, requested",
    [("category", "wagers"), ("wagers", "clue"), ("clue", "reveal"), ("wagers", "category")],
)
def test_final_phase_allowed_moves(current, requested):
    assert final_phase_allowed(current, requested, answer_shown=True)


def test_final_reopen_answers_only_before_any_answer_is_shown():
    assert final_phase_allowed("reveal", "clue", answer_shown=False)
    assert not final_phase_allowed("reveal", "clue", answer_shown=True)


@pytest.mark.parametrize(
    "current, requested",
    [
        ("category", "clue"),
        ("category", "reveal"),
        ("wagers", "reveal"),
        ("clue", "wagers"),
        ("clue", "category"),
        ("reveal", "wagers"),
        ("reveal", "category"),
        ("category", "category"),
        ("clue", "finished"),
        (None, "category"),
        ("category", None),
    ],
)
def test_final_phase_rejected_moves(current, requested):
    assert not final_phase_allowed(current, requested, answer_shown=False)


@pytest.mark.parametrize("phase", ["category", "wagers", "clue", "reveal"])
def test_final_category_and_scores_always_allowed(phase):
    assert final_display_allowed(phase, "category")
    assert final_display_allowed(phase, "scores")


@pytest.mark.parametrize(
    "phase, allowed", [("category", False), ("wagers", False), ("clue", True), ("reveal", True)]
)
def test_final_clue_display_from_the_clue_phase(phase, allowed):
    assert final_display_allowed(phase, "clue") is allowed


@pytest.mark.parametrize("phase", ["category", "wagers", "clue"])
def test_final_team_displays_only_in_reveal(phase):
    assert not final_display_allowed(phase, "answer")
    assert not final_display_allowed(phase, "wager", True, True, True)


def test_final_answer_display_in_reveal():
    assert final_display_allowed("reveal", "answer")


@pytest.mark.parametrize(
    "answer_shown, has_wager, judged, allowed",
    [
        (True, True, True, True),
        (False, True, True, False),
        (True, False, True, False),
        (True, True, False, False),
    ],
)
def test_final_wager_display_needs_answer_wager_and_judgment(
    answer_shown, has_wager, judged, allowed
):
    assert final_display_allowed("reveal", "wager", answer_shown, has_wager, judged) is allowed


@pytest.mark.parametrize("display", ["", "nope", None, 3])
def test_final_unknown_display_rejected(display):
    assert not final_display_allowed("reveal", display)


@pytest.mark.parametrize(
    "score, expected", [(1200, (0, 1200)), (800, (0, 1000)), (0, (0, 1000)), (-200, (0, 1000))]
)
def test_final_wager_range(score, expected):
    assert final_wager_range(score, 1000) == expected


def test_final_reveal_order_lowest_first_ties_in_team_order():
    scores = {"team1": 1200, "team2": -200, "team3": 800, "team4": 800}
    assert final_reveal_order(scores, ["team1", "team2", "team3", "team4"]) == [
        "team2",
        "team3",
        "team4",
        "team1",
    ]
