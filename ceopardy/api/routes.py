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
REST + Socket.IO layer for the Vite + Vue front-end.

The original server used Jinja to render every page and relied on two Socket.IO
namespaces ("/host" and "/viewer") for realtime updates. The SPA version funnels
all actions through JSON endpoints here and listens on a single "/game"
namespace for broadcast events.
"""

import os
import random
import threading
from urllib.parse import quote

from flask import Blueprint, jsonify, request
from flask import current_app as app
from flask.typing import ResponseReturnValue
from sqlalchemy.exc import NoResultFound

from ceopardy import utils
from ceopardy.buzzer import BuzzOutcome, Decision, close_entries, result_payload
from ceopardy.config import config
from ceopardy.controller import FinalScore
from ceopardy.exceptions import (
    GamefileParsingError,
    GameProblem,
    InvalidQuestionId,
    QuestionParsingError,
    SoundProblem,
    UnknownTeamError,
)

api_bp = Blueprint("api", __name__, url_prefix="/api/v1")

GAME_NS = "/game"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _controller():
    return app.controller


def _guest_public_url() -> str:
    return config["GUEST_PUBLIC_URL"] or "http://127.0.0.1:{}/".format(config["GUEST_PORT"])


def _public_config():
    """Subset of config safe to expose to the front-end."""
    keys = (
        "NB_TEAMS",
        "VARIABLE_TEAMS",
        "CATEGORIES_PER_GAME",
        "QUESTIONS_PER_CATEGORY",
        "SCORE_TICK",
        "ONLINE_MODE",
        "DAILYDOUBLE_WAIGER_MIN",
    )
    return {k: config[k] for k in keys if k in config}


def _teams_payload(controller):
    """List of {tid, name, score}, indexed in display order."""
    if not controller.is_game_initialized():
        # Pre-game: show the placeholder team names with a zero score.
        teams_map = controller.get_teams_for_form()
        return [{"tid": tid, "name": name, "score": 0} for tid, name in teams_map.items()]

    scores_by_tid = controller.get_teams_score()
    teams_map = controller.get_teams_for_form()
    # Ordered by tid to match the template for-loop semantics.
    ordered = sorted(
        teams_map.items(),
        key=lambda kv: int("".join(c for c in kv[0] if c.isdigit()) or 0),
    )
    result = []
    for tid, name in ordered:
        result.append(
            {
                "tid": tid,
                "name": name,
                "score": int(scores_by_tid.get(tid, 0) or 0),
            }
        )
    return result


def _questions_payload(controller):
    """Per-question dict keyed by qid.

    Shape:
        { "c1q1": {"answered": True/False, "team_scores": {"team1": -100, ...}} }
    """
    viewer = controller.get_questions_status_for_viewer()
    host = controller.get_questions_status_for_host()
    out = {}
    for qid, answered in viewer.items():
        out[qid] = {
            "answered": bool(answered),
            "team_scores": host.get(qid, {}) or {},
        }
    return out


def _game():
    from ceopardy.model import Game  # local import: model needs an app context

    return Game.query.one()


def _final_public_payload() -> dict | None:
    """
    The final round as the viewer may see it: the clue only once revealed,
    and only the drawings, rectangles and wagers of teams the host has shown.
    """
    from ceopardy.model import GameState

    controller = _controller()
    game = _game()
    question = controller.get_final_question()
    if game.state != GameState.in_final or game.final_phase is None or question is None:
        return None
    phase = game.final_phase.name
    entries = controller.get_final_entries()
    drawings = controller.load_drawings()
    redactions = controller.get_redactions()
    names = controller.get_teams_for_form()
    shown = {}
    for tid, entry in entries.items():
        if not entry["answer_shown"]:
            continue
        canvases = ["name", "answer"] + (["wager"] if entry["wager_shown"] else [])
        shown[tid] = {
            "name": names.get(tid, tid),
            "drawings": {c: drawings.get((tid, c), []) for c in canvases},
            "redactions": {c: redactions.get(tid, {}).get(c, []) for c in canvases},
            "wager": entry["wager"] if entry["wager_shown"] else None,
        }
    return {
        "phase": phase,
        "display": game.final_display.name if game.final_display else "category",
        "tid": game.final_team.tid if game.final_team else None,
        "category": question.category,
        "clue": utils.question_to_html(question.text) if phase in ("clue", "reveal") else None,
        "shown": shown,
    }


def _music_installed() -> bool:
    return os.path.exists(os.path.join(app.static_folder, "sounds", utils.SOUND_FILES["thinking"]))


def _final_host_payload() -> dict:
    controller = _controller()
    game = _game()
    question = controller.get_final_question()
    before = controller.get_teams_score(FinalScore.none)
    tids = list(before)
    return {
        "phase": game.final_phase.name if game.final_phase else None,
        "display": game.final_display.name if game.final_display else None,
        "tid": game.final_team.tid if game.final_team else None,
        "category": question.category if question else "",
        "clue": utils.question_to_html(question.text) if question else "",
        "entries": controller.get_final_entries(),
        "scores_before": before,
        "projected": controller.get_teams_score(FinalScore.projected),
        "ranges": {tid: list(controller.final_wager_range(tid)) for tid in tids},
        "order": utils.final_reveal_order(before, tids),
        "redactions": controller.get_redactions(),
        "music_installed": _music_installed(),
    }


def _final_changed() -> None:
    """Tell the viewer what to show, the host to refetch, and everyone the scores."""
    app.socketio.emit("final", _final_public_payload(), namespace=GAME_NS)
    # No data: the viewer receives this too.
    app.socketio.emit("final-host-changed", {}, namespace=GAME_NS)
    _broadcast_board_update()


def _full_state_payload():
    controller = _controller()
    initialized = controller.is_game_initialized()
    in_progress = controller.is_game_in_progress()

    game = _game()
    game_state = game.state.name if initialized else "uninitialized"

    data = {
        "initialized": initialized,
        "in_progress": in_progress,
        "game_state": game_state,
        "round": game.round,
        "rounds": game.rounds,
        "round_file": game.round_filename,
        "config": _public_config(),
        "messages": config.get("MESSAGES", []),
        # Sound registry lives server-side; the front-end plays whatever it
        # is handed instead of keeping a second copy of the list.
        "sounds": utils.list_sounds(),
    }

    if initialized:
        data["teams"] = _teams_payload(controller)
        data["categories"] = controller.get_categories()
        data["questions"] = _questions_payload(controller)
        data["state"] = controller.get_complete_state()
        data["active_question"] = controller.get_active_question()

        # Daily-double waiger range for the team currently in control (if any).
        # Always report a usable range so the host slider is interactive even
        # before any team has been put in control.
        state = controller.get_complete_state()
        _min = config.get("DAILYDOUBLE_WAIGER_MIN", 0)
        _max = controller.get_dailydouble_waiger_max_min()
        if state.get("dailydouble") in ("enabled", "revealed"):
            try:
                ctrl_team = controller.get_team_in_control()
                _min, _max = controller.get_dailydouble_waiger_range(ctrl_team.tid)
            except NoResultFound:
                # No team in control yet: keep the config defaults.
                pass
        data["dailydouble_range"] = {"min": _min, "max": _max}
        wager = controller.get_dailydouble_wager()
        data["dailydouble_wager"] = {"team": wager[0], "amount": wager[1]} if wager else None
        data["final"] = _final_public_payload()
        # Whether finishing this round starts a final round; not what it is.
        data["final_next"] = (
            app.guest is not None
            and game.round >= game.rounds
            and game.state.name == "in_round"
            and controller.is_final_question()
        )
    else:
        data["teams"] = _teams_payload(controller)
        data["categories"] = []
        data["questions"] = {}
        data["state"] = controller.get_complete_state()
        data["active_question"] = {}
        data["dailydouble_range"] = {
            "min": config.get("DAILYDOUBLE_WAIGER_MIN", 0),
            "max": controller.get_dailydouble_waiger_max_min(),
        }
        data["dailydouble_wager"] = None
        data["final"] = None
        data["final_next"] = False

    return data


def _broadcast_state():
    """Push a full state refresh on the /game namespace."""
    payload = _full_state_payload()
    app.socketio.emit("state", payload, namespace=GAME_NS)


def _in_final() -> bool:
    from ceopardy.model import GameState

    return _game().state == GameState.in_final


def _locked_out() -> list[str]:
    return utils.split_locked_out(_controller().get_state("locked-out"))


# Two buzzes landing together must not both see the buzzers open, and
# everything said about a race must go out before the next one opens.
_buzz_lock = threading.RLock()


def _set_buzzers(
    is_open: bool,
    locked_out: list[str] | None = None,
    winner: str | None = None,
    update_race: bool = True,
) -> None:
    """
    Open or close the buzzers; `locked_out` replaces the lock-out list.

    With `update_race` False only the lock state changes: the race, its
    result and the buzzer pages are left alone.
    """
    with _buzz_lock:
        controller = _controller()
        if is_open and _in_final():
            is_open = False
        if locked_out is not None:
            controller.set_state("locked-out", ",".join(locked_out))
        else:
            locked_out = _locked_out()
        # Nobody left to race when every team has already answered wrong.
        if len(locked_out) >= controller.get_nb_teams():
            is_open = False
        controller.set_state("buzzers", "open" if is_open else "")
        app.socketio.emit("buzzers", {"open": is_open, "locked_out": locked_out}, namespace=GAME_NS)
        if not update_race:
            app.arbiter.set_locked_out(locked_out)
            return
        if is_open:
            app.arbiter.open(locked_out)
        else:
            app.arbiter.close(keep_result=winner is not None)
        if app.guest is not None:
            app.guest.buzzers.set_open(is_open, winner)


def _award_buzz(tid: str, result: dict | None = None) -> None:
    """The one place a buzz takes effect: select the team, close, sound."""
    _controller().set_state("team", tid)
    _set_buzzers(False, winner=tid)
    app.socketio.emit("team-select", {"tid": tid}, namespace=GAME_NS)
    sound = "buzzer{}".format(tid.removeprefix("team"))
    if sound in utils.SOUND_NAMES:
        app.socketio.emit("sound", {"name": sound, "action": "play"}, namespace=GAME_NS)
    if result is not None:
        app.socketio.emit("buzz-result", result, namespace=GAME_NS)


def handle_buzz_outcome(outcome: BuzzOutcome) -> Decision | None:
    """
    Follow up a buzz the arbiter counted, from a page or the keyboard.

    Returns the decision when the buzz was awarded at once.
    """
    with _buzz_lock:
        if outcome.late is not None:
            _publish_late(outcome.late)
            return None
        if outcome.delay:
            _schedule_decision(outcome.delay)
            return None
        return _decide()


def _schedule_decision(delay: float) -> None:
    flask_app = app._get_current_object()

    def fire() -> None:
        with flask_app.app_context():
            _decide()

    timer = threading.Timer(delay, fire)
    timer.daemon = True
    timer.start()


def _decide() -> Decision | None:
    with _buzz_lock:
        # The host may have closed the buzzers while the race was being judged.
        if _controller().get_state("buzzers") != "open":
            return None
        decision = app.arbiter.decide()
        if decision is None:
            return None
        _award_buzz(decision.winner, _result(decision))
        if app.guest is not None:
            app.guest.buzzers.send_standings(decision, [e.tid for e in decision.entries])
        return decision


def _result(decision: Decision) -> dict:
    return result_payload(decision, close_entries(decision, config["BUZZER_CLOSE_RACE_MS"]))


def _publish_late(late: Decision) -> None:
    with _buzz_lock:
        # Another late buzz may have been added since; publish the latest.
        result = app.arbiter.result
        if result is None or result.epoch != late.epoch:
            return
        app.socketio.emit("buzz-result", _result(result), namespace=GAME_NS)
        if app.guest is not None:
            tids = [late.entries[-1].tid]
            # A winner that raced alone only now has a margin.
            if len(late.entries) == 2:
                tids.append(late.winner)
            app.guest.buzzers.send_standings(result, tids)


def relay_soundboard(action: str, sound_id: str | None, volume: int) -> None:
    """Called from the guest server when a soundboard page plays, stops or sets the volume."""
    payload: dict[str, object] = {"action": action}
    if sound_id is not None:
        payload["url"] = "/static/soundboard/" + quote(sound_id)
    if action != "stop":
        payload["volume"] = volume
    app.socketio.emit("soundboard", payload, namespace=GAME_NS)


def _broadcast_board_update():
    """Push just the board + team scores without disturbing active overlays."""
    controller = _controller()
    app.socketio.emit(
        "board-update",
        {
            "questions": _questions_payload(controller),
            "teams": _teams_payload(controller),
        },
        namespace=GAME_NS,
    )


# ---------------------------------------------------------------------------
# Reads
# ---------------------------------------------------------------------------
@api_bp.route("/state", methods=["GET"])
def get_state():
    return jsonify(_full_state_payload())


@api_bp.route("/roundfiles", methods=["GET"])
def list_roundfiles():
    return jsonify(utils.list_roundfiles())


# ---------------------------------------------------------------------------
# Game lifecycle
# ---------------------------------------------------------------------------
@api_bp.route("/init", methods=["POST"])
def init_game():
    controller = _controller()
    data = request.get_json(force=True, silent=True) or {}
    action = data.get("action")

    if action == "new":
        roundfile = data.get("name")
        if not roundfile:
            return jsonify(result="failure", error="Missing round file name"), 400
        try:
            rounds = utils.parse_round_count(data.get("rounds"))
        except GameProblem as e:
            return jsonify(result="failure", error=str(e)), 400
        app.logger.info("New game requested with round file: %s", roundfile)

        if controller.is_game_initialized():
            controller.db_backup_and_create_new()
        if app.guest is not None:
            app.guest.final.reset()

        teamnames = {
            "team{}".format(i): "Team {}".format(i) for i in range(1, config["NB_TEAMS"] + 1)
        }
        try:
            controller.setup_teams(teamnames)
            controller.setup_rounds(rounds)
            controller.setup_questions(roundfile)
            controller.start_game()
        except (GameProblem, GamefileParsingError, QuestionParsingError):
            app.logger.exception("Initialization error!")
            return jsonify(result="failure", error="Initialization error!"), 500

    elif action == "next-round":
        roundfile = data.get("name")
        if not roundfile:
            return jsonify(result="failure", error="Missing round file name"), 400
        try:
            controller.start_next_round(roundfile)
        except (GamefileParsingError, QuestionParsingError):
            app.logger.exception("Initialization error!")
            return jsonify(result="failure", error="Initialization error!"), 500
        except GameProblem as e:
            return jsonify(result="failure", error=str(e)), 400

    elif action == "resume":
        controller.resume_game()
        if _in_final():
            _sync_guest_final()
            _broadcast_state()
            _final_changed()
            return jsonify(result="success", final=True)
    else:
        return jsonify(result="failure", error="Unknown action"), 400

    # Default overlay: show the "game starting" message.
    content = utils.message_to_html(config["MESSAGES"][0]["text"])
    controller.set_state("message", "message1")
    controller.set_state("overlay-big", content)
    controller.set_state("question", "")
    controller.set_state("overlay-question", "")

    _broadcast_state()
    app.socketio.emit(
        "overlay-big",
        {"id": "message1", "html": content},
        namespace=GAME_NS,
    )

    return jsonify(result="success")


@api_bp.route("/finish", methods=["POST"])
def finish():
    from ceopardy.model import FinalPhase

    controller = _controller()
    game = _game()
    if _in_final():
        if game.final_phase != FinalPhase.reveal:
            return jsonify(result="failure", error="End the game once answers are locked"), 400
        _end_game_or_round(controller, ends_round=False)
        if app.guest is not None:
            app.guest.final.set_final(None, "")
        _broadcast_state()
        return jsonify(result="success")
    ends_round = game.round < game.rounds
    if not ends_round and app.guest is not None and controller.is_final_question():
        controller.set_state("question", "")
        controller.end_dailydouble()
        controller.set_state("overlay-question", "")
        controller.set_state("overlay-big", "")
        controller.set_state("message", "")
        with _buzz_lock:
            _set_buzzers(False, locked_out=[])
            app.socketio.emit("question-hide", {}, namespace=GAME_NS)
        controller.start_final()
        _sync_guest_final()
        app.socketio.emit("dailydouble-wager", {"team": None, "amount": None}, namespace=GAME_NS)
        app.socketio.emit("overlay-big", {"id": "", "html": ""}, namespace=GAME_NS)
        _broadcast_state()
        _final_changed()
        return jsonify(result="success", final=True)
    _end_game_or_round(controller, ends_round)
    _broadcast_state()
    return jsonify(result="success")


def _end_game_or_round(controller, ends_round: bool) -> None:  # noqa: ANN001
    if ends_round:
        text = "<p>That's the end of round {}!</p>".format(_game().round)
    else:
        text = "<p>That's all folks! Thanks for playing!</p>"
    # Clear any active question / DD before showing the end-of-game
    # overlay, otherwise stale ui_state can resurrect the DD card on the
    # viewer the next time it loads.
    controller.set_state("question", "")
    controller.end_dailydouble()
    controller.set_state("overlay-question", text)
    controller.set_state("overlay-big", text)
    if ends_round:
        _set_buzzers(False, locked_out=[])
        controller.end_round()
    else:
        controller.finish_game()
    app.socketio.emit("dailydouble-wager", {"team": None, "amount": None}, namespace=GAME_NS)
    with _buzz_lock:
        _set_buzzers(False, locked_out=[])
        app.socketio.emit("question-hide", {}, namespace=GAME_NS)
    app.socketio.emit("overlay-big", {"id": "final", "html": text}, namespace=GAME_NS)


def _sync_guest_final() -> None:
    """Give the players' pages the phase the game is in."""
    if app.guest is None:
        return
    game = _game()
    question = _controller().get_final_question()
    phase = game.final_phase.name if game.final_phase and _in_final() else None
    app.guest.final.set_final(phase, question.category if question else "")


# ---------------------------------------------------------------------------
# Final Jeopardy
# ---------------------------------------------------------------------------
def _final_request(fn) -> ResponseReturnValue:  # noqa: ANN001
    """Run a final-round change, answering 400 with the reason when it is refused."""
    if app.guest is None:
        return jsonify(result="failure", error="Not in online mode"), 400
    try:
        extra = fn() or {}
    except (GameProblem, UnknownTeamError) as e:
        return jsonify(result="failure", error=str(e)), 400
    _final_changed()
    return jsonify(result="success", **extra)


@api_bp.route("/final/phase", methods=["POST"])
def final_phase() -> ResponseReturnValue:
    data = request.get_json(force=True, silent=True) or {}

    def change() -> None:
        phase = _controller().set_final_phase(data.get("phase"))
        _sync_guest_final()
        if phase.name == "wagers":
            _controller().save_drawings(app.guest.final.snapshot(["name", "wager"]))
        elif phase.name == "reveal":
            _controller().save_drawings(app.guest.final.snapshot(["answer"]))

    return _final_request(change)


@api_bp.route("/final/display", methods=["POST"])
def final_display() -> ResponseReturnValue:
    data = request.get_json(force=True, silent=True) or {}
    return _final_request(
        lambda: _controller().set_final_display(data.get("display"), data.get("tid"))
    )


@api_bp.route("/final/takeback", methods=["POST"])
def final_takeback() -> ResponseReturnValue:
    data = request.get_json(force=True, silent=True) or {}
    return _final_request(lambda: _controller().take_back_final(data.get("tid")))


@api_bp.route("/final/wager", methods=["POST"])
def final_wager() -> ResponseReturnValue:
    data = request.get_json(force=True, silent=True) or {}
    return _final_request(
        lambda: _controller().set_final_wager(data.get("tid"), data.get("amount"))
    )


@api_bp.route("/final/judge", methods=["POST"])
def final_judge() -> ResponseReturnValue:
    data = request.get_json(force=True, silent=True) or {}
    return _final_request(
        lambda: _controller().set_final_judgment(data.get("tid"), data.get("response"))
    )


@api_bp.route("/final/redactions", methods=["POST"])
def final_add_redaction() -> ResponseReturnValue:
    data = request.get_json(force=True, silent=True) or {}
    args = (data.get(k) for k in ("tid", "canvas", "x", "y", "w", "h"))
    return _final_request(lambda: {"id": _controller().add_redaction(*args)})


@api_bp.route("/final/redactions/<int:redaction_id>", methods=["DELETE"])
def final_remove_redaction(redaction_id: int) -> ResponseReturnValue:
    return _final_request(lambda: _controller().remove_redaction(redaction_id) and None)


# Host-only, like the buzzer links: wagers typed ahead of their reveal.
@api_bp.route("/final/host", methods=["GET"])
def final_host() -> ResponseReturnValue:
    return jsonify(_final_host_payload())


# ---------------------------------------------------------------------------
# Team management
# ---------------------------------------------------------------------------
@api_bp.route("/teams", methods=["POST"])
def update_teams():
    controller = _controller()
    data = request.get_json(force=True, silent=True) or {}
    if not data:
        return jsonify(result="failure", error="No team names provided"), 400

    # Enforce uniqueness + required fields (server-side equivalent of the
    # old UniqueTeamName validator).
    names = list(data.values())
    if any(not n for n in names):
        return jsonify(result="failure", error="Team names cannot be empty"), 400
    if len(set(names)) != len(names):
        return jsonify(result="failure", error="Team names must be unique"), 400

    controller.update_teams(data)
    if app.guest is not None:
        app.guest.buzzers.rename(data)
        app.guest.final.rename(data)

    app.socketio.emit("team-names", {"names": data}, namespace=GAME_NS)
    _broadcast_state()
    return jsonify(result="success", teams=data)


@api_bp.route("/team/select", methods=["POST"])
def team_select():
    controller = _controller()
    data = request.get_json(force=True, silent=True) or {}
    tid = data.get("tid") or ""
    controller.set_state("team", tid)
    # If we're mid-DD and control is reassigned, drop the previous team's
    # wager (a new one is needed) and re-broadcast the wager range computed
    # for the new controlling team — the host's slider min/max must follow.
    state = controller.get_complete_state()
    if state.get("dailydouble") == "enabled" and tid:
        controller.clear_dailydouble_wager()
        app.socketio.emit("dailydouble-wager", {"team": None, "amount": None}, namespace=GAME_NS)
        try:
            dbl_min, dbl_max = controller.get_dailydouble_waiger_range(tid)
            app.socketio.emit(
                "dailydouble-range",
                {"team": tid, "range": {"min": dbl_min, "max": dbl_max}},
                namespace=GAME_NS,
            )
        except UnknownTeamError:
            app.logger.warning(
                "DD range recompute skipped: unknown team %s; "
                "client keeps its previous slider range",
                tid,
            )
    app.socketio.emit("team-select", {"tid": tid or None}, namespace=GAME_NS)
    return jsonify(result="success", tid=tid)


@api_bp.route("/team/roulette", methods=["POST"])
def team_roulette():
    controller = _controller()
    nb = controller.get_nb_teams()
    winner = "team{}".format(random.randrange(1, nb + 1))
    sequence = ["team{}".format(i % nb + 1) for i in range(12)]
    sequence.append(winner)
    controller.set_state("team", winner)
    app.socketio.emit("team-roulette", {"sequence": sequence, "winner": winner}, namespace=GAME_NS)
    return jsonify(result="success", winner=winner)


# ---------------------------------------------------------------------------
# Questions
# ---------------------------------------------------------------------------
@api_bp.route("/question/select", methods=["POST"])
def question_select():
    controller = _controller()
    data = request.get_json(force=True, silent=True) or {}
    qid = data.get("id")
    try:
        col, row = utils.parse_question_id(qid)
    except InvalidQuestionId:
        return jsonify(result="failure", error="Invalid qid"), 400

    question = controller.get_question(col, row)
    answer = controller.get_answer(col, row)

    if question["dailydouble"] is True:
        # A Daily Double normally requires a team to be in control (they had
        # to pick the clue to trigger it). If that invariant is broken — most
        # likely because the operator forgot to use the roulette — fall back
        # to team1 and log loudly so it's noticed.
        try:
            ctrl_team = controller.get_team_in_control()
        except NoResultFound:
            app.logger.warning(
                "Daily Double selected with no team in control; falling back to team1. "
                "Normally, you should use the roulette to assign control before picking a clue."
            )
            controller.set_state("team", "team1")
            ctrl_team = controller.get_team_in_control()
        dbl_min, dbl_max = controller.get_dailydouble_waiger_range(ctrl_team.tid)

        controller.set_state("question", qid)
        controller.set_state("dailydouble", "enabled")
        # No buzzer race in a Daily Double: only the controlling team plays.
        _set_buzzers(False, locked_out=[])

        # Hide any previous question overlay, show the daily-double animation.
        app.socketio.emit("question-hide", {}, namespace=GAME_NS)
        app.socketio.emit(
            "dailydouble",
            {
                "qid": qid,
                "category": question["category"],
                "team": ctrl_team.tid,
                "range": {"min": dbl_min, "max": dbl_max},
            },
            namespace=GAME_NS,
        )
        return jsonify(
            result="success",
            dailydouble=True,
            team=ctrl_team.tid,
            dailydouble_range={"min": dbl_min, "max": dbl_max},
            question=config.get("DAILYDOUBLE_HOST_TEXT"),
        )

    controller.set_state("question", qid)
    controller.end_dailydouble()
    # The clue must reach the host before any result of the race it opens.
    with _buzz_lock:
        _set_buzzers(True, locked_out=[])
        app.socketio.emit(
            "question-show",
            {
                "qid": qid,
                "text": question["text"],
                "category": question["category"],
                "dailydouble": False,
            },
            namespace=GAME_NS,
        )
    return jsonify(
        result="success",
        dailydouble=False,
        question=question["text"],
        answer=answer,
    )


@api_bp.route("/dailydouble/reveal", methods=["POST"])
def dailydouble_reveal():
    """Reveal the DD clue: flip state to 'revealed' and broadcast the text."""
    controller = _controller()
    state = controller.get_complete_state()
    if state.get("dailydouble") != "enabled":
        return jsonify(result="failure", error="Daily Double not active or already revealed"), 400
    qid = state.get("question") or ""
    try:
        col, row = utils.parse_question_id(qid)
    except InvalidQuestionId:
        return jsonify(result="failure", error="No active DD question"), 400
    question = controller.get_question(col, row)
    controller.set_state("dailydouble", "revealed")
    app.socketio.emit(
        "dailydouble-reveal",
        {"qid": qid, "text": question["text"], "category": question["category"]},
        namespace=GAME_NS,
    )
    return jsonify(result="success")


@api_bp.route("/dailydouble/wager", methods=["POST"])
def dailydouble_wager():
    """Persist + broadcast the controlling team's live DD wager."""
    controller = _controller()
    data = request.get_json(force=True, silent=True) or {}
    try:
        amount = int(data.get("amount"))
    except (TypeError, ValueError):
        return jsonify(result="failure", error="Invalid amount"), 400
    try:
        ctrl_team = controller.get_team_in_control()
    except NoResultFound:
        return jsonify(result="failure", error="No team in control"), 400
    try:
        tid, amount = controller.set_dailydouble_wager(ctrl_team.tid, amount)
    except GameProblem as e:
        return jsonify(result="failure", error=str(e)), 400
    app.socketio.emit(
        "dailydouble-wager",
        {"team": tid, "amount": amount},
        namespace=GAME_NS,
    )
    return jsonify(result="success", team=tid, amount=amount)


@api_bp.route("/question/deselect", methods=["POST"])
def question_deselect():
    controller = _controller()
    controller.set_state("question", "")
    controller.end_dailydouble()
    _set_buzzers(False, locked_out=[])
    app.socketio.emit("question-hide", {}, namespace=GAME_NS)
    _broadcast_board_update()
    return jsonify(result="success")


@api_bp.route("/answer", methods=["POST"])
def submit_answer():
    controller = _controller()
    data = request.get_json(force=True, silent=True) or {}
    qid = data.get("id")
    answers = data.get("answers") or {}
    try:
        col, row = utils.parse_question_id(qid)
    except InvalidQuestionId:
        return jsonify(result="failure", error="Invalid qid"), 400

    question = controller.get_question(col, row)
    if question["dailydouble"] is False:
        # Normal questions: one -1/0/1 score per team.
        normal = {
            tid: int(val)
            for tid, val in answers.items()
            if "-" not in tid  # filter helpers
        }
        if not controller.answer_normal(col, row, normal):
            return jsonify(result="failure", error="Answer submission failed"), 500
    else:
        team = controller.get_team_in_control()
        tid = team.tid
        answer = answers.get(f"{tid}-dailydouble", -1)
        waiger = answers.get(f"{tid}-waiger-dailydouble", 0)
        if not controller.answer_dailydouble(col, row, team, answer, waiger):
            return jsonify(result="failure", error="Answer submission failed"), 500
        controller.end_dailydouble()
        app.socketio.emit("dailydouble-wager", {"team": None, "amount": None}, namespace=GAME_NS)

    # Team that ultimately "won" this question stays in control.
    ctl_team = controller.get_good_answer_team(col, row)
    controller.set_state("team", ctl_team or "")

    app.socketio.emit("team-select", {"tid": ctl_team or None}, namespace=GAME_NS)
    _broadcast_board_update()
    return jsonify(result="success", ctl_team=ctl_team)


# ---------------------------------------------------------------------------
# Buzzers
# ---------------------------------------------------------------------------
@api_bp.route("/buzzers", methods=["POST"])
def buzzers():
    """
    Open or close the buzzers, and/or replace the list of teams locked out
    of this clue (the ones the host marked wrong).

    Either key may be left out: no `action` keeps the buzzers as they are.
    """
    controller = _controller()
    data = request.get_json(force=True, silent=True) or {}
    action = data.get("action")
    if action not in (None, "open", "close"):
        return jsonify(result="failure", error="Unknown action"), 400
    if action == "open" and _in_final():
        return jsonify(result="failure", error="Buzzers stay closed in the final round"), 400
    locked_out = None
    if "locked_out" in data:
        try:
            locked_out = utils.parse_locked_out(data["locked_out"], controller.get_teams_for_form())
        except GameProblem as e:
            return jsonify(result="failure", error=str(e)), 400
    with _buzz_lock:
        was_open = controller.get_state("buzzers") == "open"
        is_open = was_open if action is None else action == "open"
        # Correcting a slider after a buzz must not end the decided race.
        _set_buzzers(is_open, locked_out, update_race=action is not None or was_open)
    return jsonify(result="success")


@api_bp.route("/buzz", methods=["POST"])
def buzz():
    """A buzzer press from the host's keyboard."""
    controller = _controller()
    data = request.get_json(force=True, silent=True) or {}
    tid = data.get("tid")
    if tid not in controller.get_teams_for_form():
        return jsonify(result="failure", error="Unknown team"), 400
    with _buzz_lock:
        outcome = app.arbiter.buzz_local(tid)
        if outcome is None:
            racing = app.arbiter.is_open and not app.arbiter.is_locked_out(tid)
            return jsonify(result="pending" if racing else "ignored")
        decision = handle_buzz_outcome(outcome)
    if decision is not None:
        return jsonify(result="success", tid=decision.winner)
    return jsonify(result="late" if outcome.late is not None else "pending")


# Links carry the team's secret, so they are served here, on the host's port,
# and never put in /api/v1/state or on /game: the viewer receives both, and
# the viewer is the tab being screen-shared.
@api_bp.route("/buzzers/links", methods=["GET"])
def buzzer_links():
    public_url = _guest_public_url()
    tokens = _controller().get_buzzer_tokens()
    links = {tid: utils.buzzer_link(public_url, token) for tid, token in tokens.items()}
    presence = app.guest.buzzers.presence(tokens) if app.guest is not None else {}
    return jsonify(
        public_url=public_url,
        tunnel=config["GUEST_TUNNEL"],
        links=links,
        presence=presence,
    )


@api_bp.route("/buzzers/links/<tid>", methods=["POST"])
def rotate_buzzer_link(tid: str):
    """Replace a team's link, e.g. after it leaked to another team."""
    try:
        token = _controller().rotate_buzzer_token(tid)
    except UnknownTeamError:
        return jsonify(result="failure", error="Unknown team"), 400
    if app.guest is not None:
        app.guest.buzzers.revoke(tid)
        app.guest.final.revoke(tid)
    # Tells other host windows to fetch the links again; no data, since the
    # viewer gets this too.
    app.socketio.emit("buzzer-links", {}, namespace=GAME_NS)
    return jsonify(result="success", link=utils.buzzer_link(_guest_public_url(), token))


# The same rule as the buzzer links: the host's port only, never the viewer.
@api_bp.route("/soundboard/link", methods=["GET"])
def soundboard_link() -> ResponseReturnValue:
    if app.guest is None:
        return jsonify(result="failure", error="Not in online mode"), 400
    token = _controller().get_soundboard_token()
    return jsonify(
        link=utils.soundboard_link(_guest_public_url(), token),
        presence=app.guest.soundboard.presence(),
    )


@api_bp.route("/soundboard/link", methods=["POST"])
def rotate_soundboard_link() -> ResponseReturnValue:
    """Replace the soundboard link, disconnecting whoever holds the old one."""
    if app.guest is None:
        return jsonify(result="failure", error="Not in online mode"), 400
    token = _controller().rotate_soundboard_token()
    app.guest.soundboard.revoke()
    app.socketio.emit("soundboard-links", {}, namespace=GAME_NS)
    return jsonify(result="success", link=utils.soundboard_link(_guest_public_url(), token))


# ---------------------------------------------------------------------------
# Messages
# ---------------------------------------------------------------------------
@api_bp.route("/message/show", methods=["POST"])
def message_show():
    controller = _controller()
    data = request.get_json(force=True, silent=True) or {}
    mid = data.get("id") or ""
    text = data.get("text") or ""
    html = utils.message_to_html(text)

    controller.set_state("message", mid)
    controller.set_state("overlay-big", html)
    # message_hide() leaves this one alone, so the host's draft survives a
    # hide and a reload.
    controller.set_state("message-text", text)

    app.socketio.emit("overlay-big", {"id": mid, "html": html}, namespace=GAME_NS)
    return jsonify(result="success")


@api_bp.route("/message/hide", methods=["POST"])
def message_hide():
    controller = _controller()
    controller.set_state("message", "")
    controller.set_state("overlay-big", "")
    app.socketio.emit("overlay-big", {"id": "", "html": ""}, namespace=GAME_NS)
    return jsonify(result="success")


# ---------------------------------------------------------------------------
# Misc host state (drawer positions etc.)
# ---------------------------------------------------------------------------
@api_bp.route("/sound", methods=["POST"])
def sound():
    """
    Ask every connected client to play (or stop) a sound.

    Which window actually makes noise is a client-side decision: the host in
    normal mode, the viewer when ONLINE_MODE is on. The server just relays.
    """
    controller = _controller()
    data = request.get_json(force=True, silent=True) or {}
    try:
        name, action = utils.validate_sound_request(data.get("name"), data.get("action"))
    except SoundProblem as e:
        return jsonify(result="failure", error=str(e)), 400

    # The thinking music is the only sound with duration, so it is the only
    # one worth persisting: a viewer that joins or reloads mid-break resumes
    # it from /api/v1/state instead of sitting in silence.
    if name == "thinking":
        controller.set_state("thinking", "1" if action == "play" else "")

    app.socketio.emit("sound", {"name": name, "action": action}, namespace=GAME_NS)
    return jsonify(result="success")


@api_bp.route("/slider", methods=["POST"])
def slider():
    controller = _controller()
    data = request.get_json(force=True, silent=True) or {}
    name = data.get("id")
    value = data.get("value", "")
    if not name:
        return jsonify(result="failure", error="Missing slider id"), 400
    controller.set_state(name, value)
    app.socketio.emit("slider", {"id": name, "value": value}, namespace=GAME_NS)
    return jsonify(result="success")
