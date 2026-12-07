# Ceopardy
# https://github.com/obilodeau/ceopardy/
#
# Olivier Bilodeau <olivier@bottomlesspit.org>
# Copyright (C) 2017, 2019, 2024, 2026 Olivier Bilodeau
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
import json
import os
import threading
from enum import Enum

from flask import current_app as app
from sqlalchemy import and_

from ceopardy import db, utils
from ceopardy.canvas import MAX_REDACTIONS, redaction_valid
from ceopardy.config import config
from ceopardy.exceptions import GamefileParsingError, GameProblem, UnknownTeamError
from ceopardy.model import (
    Answer,
    BuzzerLink,
    Canvas,
    Drawing,
    FinalDisplay,
    FinalEntry,
    FinalPhase,
    FinalQuestion,
    Game,
    GameState,
    Question,
    Redaction,
    Response,
    SoundboardLink,
    State,
    Team,
)
from ceopardy.utils import (
    backup_timestamp,
    new_buzzer_token,
    parse_gamefile,
    parse_question_id,
    parse_questions,
    question_to_html,
)

# Link secrets are read on connect from the guest server's threads and
# created or replaced from the host's; one at a time keeps one per link.
_links_lock = threading.Lock()


class FinalScore(Enum):
    """Which final results a score counts."""

    none = "none"
    public = "public"
    projected = "projected"


class Controller:
    def __init__(self):
        Controller._init()

    @staticmethod
    def _init():
        """
        This was extracted away from __init__ because it is called on a game
        reset which happens in a static method.
        """

        # If there's not a game state, create one
        if Game.query.one_or_none() is None:
            game = Game()
            db.session.add(game)
            # Default overlay state for a new game
            db.session.add(State("overlay-small", ""))
            db.session.add(
                State("overlay-big", "<p>There is currently no host running the show!</p>")
            )
            # No question is selected, the game hasn't started
            db.session.add(State("question", ""))
            db.session.add(State("container-header", "slide-down"))
            db.session.add(State("container-footer", "slide-up"))
            db.session.commit()

    @staticmethod
    def is_game_in_progress():
        game = Game.query.one()
        return game.state == GameState.in_round or game.state == GameState.in_final

    @staticmethod
    def is_game_initialized():
        game = Game.query.one()
        return game.state != GameState.uninitialized

    @staticmethod
    def setup_teams(teamnames):
        """Teamnames is {teamid: team_name} dict"""
        app.logger.info("Setup teams: {}".format(teamnames))
        game = Game.query.one()
        if game.state == GameState.uninitialized:
            for _tid, _tn in teamnames.items():
                team = Team(_tid, _tn)
                db.session.add(team)
            db.session.commit()
        else:
            raise GameProblem("Trying to setup a game that is already started")
        return True

    @staticmethod
    def update_teams(teamnames):
        """Teamnames is {teamid: team_name} dict"""
        app.logger.info("Update teams: {}".format(teamnames))
        for _id, _name in teamnames.items():
            db.session.query(Team).filter_by(tid=_id).update({"name": _name})
        db.session.commit()

    @staticmethod
    def current_round() -> int:
        return Game.query.one().round

    @staticmethod
    def _in_current_round():
        return Question.round == Controller.current_round()

    @staticmethod
    def _load_round(
        game: Game, round_file: str, round_number: int, q_file: str = config["QUESTIONS_FILENAME"]
    ) -> None:
        """Add a round file's board to the session and commit it with any pending game changes."""
        app.logger.info("Load round {} from file: {}".format(round_number, round_file))
        try:
            gamefile, final = parse_gamefile(config["BASE_DIR"] + "data/" + round_file)
            questions = parse_questions(config["BASE_DIR"] + q_file)

            rows = []
            # TODO do some validation based on config constants
            for _col, _cat in enumerate(gamefile, start=1):
                if _cat not in questions:
                    raise GamefileParsingError(
                        "Category {!r} of {} is not in {}".format(_cat, round_file, q_file)
                    )
                for _row, _q in enumerate(questions[_cat], start=1):
                    score = _row * config["SCORE_TICK"]

                    daily_double = False
                    if _q.startswith("[dbl]"):
                        _q = _q.lstrip("[dbl]").lstrip()
                        daily_double = True

                    rows.append(
                        Question(
                            _q, score, _cat, _row, _col, double=daily_double, round=round_number
                        )
                    )

            if final is not None:
                final = FinalQuestion(**final)
                rows.append(
                    Question(
                        final.question,
                        0,
                        final.category,
                        None,
                        None,
                        final=True,
                        round=round_number,
                    )
                )

            db.session.add_all(rows)
            game.round_filename = round_file
            db.session.add(game)
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def setup_questions(round_file, q_file=config["QUESTIONS_FILENAME"]):
        app.logger.info("Setup questions from file: {}".format(q_file))
        game = Game.query.one()
        if game.state == GameState.uninitialized:
            Controller._load_round(game, round_file, 1, q_file)
        else:
            raise GameProblem("Trying to setup a game that is already started")
        return True

    @staticmethod
    def setup_rounds(rounds: int) -> None:
        game = Game.query.one()
        if game.state != GameState.uninitialized:
            raise GameProblem("Trying to setup a game that is already started")
        game.rounds = rounds
        db.session.commit()

    @staticmethod
    def end_round() -> None:
        game = Game.query.one()
        app.logger.info(
            "Round {} is finished. Teams / Scores: {}".format(
                game.round, Controller.get_teams_score_by_name()
            )
        )
        game.state = GameState.between_rounds
        db.session.commit()

    @staticmethod
    def start_next_round(round_file: str, q_file: str = config["QUESTIONS_FILENAME"]) -> None:
        game = Game.query.one()
        if game.state != GameState.between_rounds:
            raise GameProblem("Trying to start a round while the game is not between rounds")
        game.round += 1
        game.state = GameState.in_round
        Controller._load_round(game, round_file, game.round, q_file)
        Controller.set_state("team", "")

    @staticmethod
    def start_game():
        app.logger.info("Starting the game. Good luck everyone!")
        # Are there teams and questions?
        if Team.query.all() and Question.query.all():
            # Yes, mark game as started
            game = Game.query.one()
            game.state = GameState.in_round
            db.session.commit()
            return True

        else:
            raise GameProblem("Trying to start a game that is not ready")

    @staticmethod
    def finish_game():
        scores = Controller.get_teams_score_by_name()
        app.logger.info("Game is finished. Teams / Scores: {}".format(scores))

        # Mark as finished
        game = Game.query.one()
        game.state = GameState.finished
        db.session.commit()
        return True

    @staticmethod
    def resume_game():
        """Resuming a game is simply allowing to start over a finished game
        or one between rounds.

        Sometimes people click on finish by mistake or mess-up the score
        in the final round. Resuming a game enables to fix that.
        """
        if Controller.is_game_initialized() is False:
            app.logger.warn("Attempting to resume an uninitialized game...")
            return False

        game = Game.query.one()
        # A game that ended after its final round goes back to the reveals,
        # where a wrong judgment can still be fixed.
        if game.state == GameState.finished and game.final_phase is not None:
            game.state = GameState.in_final
            game.final_phase = FinalPhase.reveal
        else:
            game.state = GameState.in_round
        db.session.commit()
        scores = Controller.get_teams_score_by_name()
        app.logger.info("A game has been resumed. Current teams / scores: {}".format(scores))
        return True

    @staticmethod
    def get_config():
        return config

    @staticmethod
    def get_teams_score(final: FinalScore = FinalScore.public) -> dict[str, int]:
        """{tid: score} in team order, board answers plus the final results `final` asks for."""
        teams = Team.query.order_by(Team.id).all()
        if not teams:
            return {tid: 0 for tid in Controller.get_teams_for_form()}
        by_id = {team.id: team.tid for team in teams}
        results = {team.tid: 0 for team in teams}
        answers = (
            db.session.query(Answer.team_id, Answer.response, Answer.score_attributed)
            .join(Question)
            .filter(Question.final == False)  # noqa: E712
            .all()
        )
        for team_id, response, score in answers:
            results[by_id[team_id]] += response.value * score
        if final is not FinalScore.none:
            for entry in FinalEntry.query.all():
                if entry.wager is None or entry.response is None:
                    continue
                if final is FinalScore.public and not entry.wager_shown:
                    continue
                results[by_id[entry.team_id]] += entry.response.value * entry.wager
        return results

    @staticmethod
    def get_teams_score_by_name() -> dict[str, int]:
        names = Controller.get_teams_for_form()
        return {names.get(tid, tid): score for tid, score in Controller.get_teams_score().items()}

    @staticmethod
    def get_good_answer_team(col, row):
        """
        Returns the team id of the team who correctly answered the specified question
        """
        team = (
            db.session.query(Team)
            .join(Answer)
            .join(Question)
            .filter(
                and_(
                    Controller._in_current_round(),
                    Question.col == col,
                    Question.row == row,
                    Answer.response == Response.good,
                )
            )
            .first()
        )
        if team:
            return team.tid
        else:
            None

    @staticmethod
    def get_teams_for_form():
        """Get list of teams
        If there are no teams, then return place holder teams. This is useful
        to render template for game setup."""
        if Team.query.first() is not None:
            return {team.tid: team.name for team in Team.query.all()}
        else:
            return {
                "team{}".format(_i): "Team {}".format(_i) for _i in range(1, config["NB_TEAMS"] + 1)
            }

    @staticmethod
    def get_team_in_control():
        return Team.query.filter(Team.tid == Controller.get_state("team")).one()

    @staticmethod
    def get_dailydouble_waiger_range(team_id):
        _min = config.get("DAILYDOUBLE_WAIGER_MIN")
        scores = Controller.get_teams_score(FinalScore.none)
        try:
            _max = scores[team_id]
        except KeyError as e:
            raise UnknownTeamError(f"Unknown team {team_id!r}") from e
        return (_min, max(_max, Controller.get_dailydouble_waiger_max_min()))

    @staticmethod
    def get_dailydouble_waiger_max_min() -> int:
        """A team can always wager up to the board's top clue value."""
        return config["QUESTIONS_PER_CATEGORY"] * config["SCORE_TICK"]

    @staticmethod
    def set_dailydouble_wager(tid: str, amount: int) -> tuple[str, int]:
        """Validate and persist the DD wager for the controlling team."""
        _min, _max = Controller.get_dailydouble_waiger_range(tid)
        if not (_min <= amount <= _max):
            raise GameProblem(f"Wager {amount} outside [{_min}, {_max}] for {tid}")
        Controller.set_state("dailydouble-wager", f"{tid}:{amount}")
        return tid, amount

    @staticmethod
    def get_dailydouble_wager() -> tuple[str, int] | None:
        """Return the persisted (tid, amount) wager, or None."""
        raw = Controller.get_state("dailydouble-wager") or ""
        if ":" not in raw:
            return None
        tid, amount = raw.split(":", 1)
        try:
            return tid, int(amount)
        except ValueError:
            return None

    @staticmethod
    def clear_dailydouble_wager() -> None:
        Controller.set_state("dailydouble-wager", "")

    @staticmethod
    def end_dailydouble() -> None:
        """Turn DD off and clear any wager. Use everywhere DD ends."""
        Controller.set_state("dailydouble", "")
        Controller.clear_dailydouble_wager()

    @staticmethod
    def teams_exists():
        if Team.query.all():
            return True
        return False

    @staticmethod
    def get_nb_teams():
        return config["NB_TEAMS"]

    @staticmethod
    def get_categories():
        return [
            _q.category
            for _q in db.session.query(Question.category)
            .distinct()
            .filter(Question.final == False, Controller._in_current_round())  # noqa: E712
            .order_by(Question.col)
        ]

    @staticmethod
    def get_question(column, row):
        app.logger.info("Question requested for row: {} and col: {}".format(row, column))

        condition = and_(
            Controller._in_current_round(), Question.row == row, Question.col == column
        )
        _q = Question.query.filter(condition).one()
        return {
            "text": question_to_html(_q.text),
            "category": _q.category,
            "dailydouble": _q.double,
        }

    @staticmethod
    def get_active_question():
        _q = {}
        qid = Controller.get_complete_state().get("question", "")
        if qid != "":
            col, row = parse_question_id(qid)
            _q = Controller.get_question(col, row)
        return _q

    @staticmethod
    def is_final_question():
        """Is there a final question for this game?"""
        return (
            Question.query.filter(
                Question.final == True,  # noqa: E712
                Controller._in_current_round(),
            ).one_or_none()
            is not None
        )

    @staticmethod
    def get_answer(column, row):
        app.logger.info("Answer requested for row: {} and col: {}".format(row, column))

        condition = and_(
            Controller._in_current_round(), Question.row == row, Question.col == column
        )
        _q = Question.query.filter(condition).one()
        _a = Answer.query.filter(Answer.question_id == _q.id).all()
        if len(_a) == 0:
            return {}
        answer = {}
        for a in _a:
            answer[a.team.tid] = a.response.value
        return answer

    @staticmethod
    def get_question_viewid_from_dbid(question_id):
        # Sorry for the ugly name but it says it all
        question = db.session.get(Question, question_id)
        qid = "c{}q{}".format(question.col, question.row)
        return qid

    @staticmethod
    def answer_normal(column, row, answers):
        app.logger.info("Answers submitted for question ({}, {}): {}".format(column, row, answers))
        # Answers looks like: ('team1', '-1'), ('team2', '1'), ('team3', '0')]

        condition = and_(
            Controller._in_current_round(), Question.row == row, Question.col == column
        )
        _q = Question.query.filter(condition).one()

        # Is there already an answer? If so update answers
        prev_answers = Answer.query.filter(Answer.question_id == _q.id).all()
        if prev_answers:
            for _answer in prev_answers:
                _answer.response = Response(int(answers[_answer.team.tid]))
                db.session.add(_answer)

        # Otherwise create new ones
        else:
            for tid, points in answers.items():
                team = Team.query.filter(Team.tid == tid).one()
                response = Response(int(points))
                db.session.add(Answer(response, team, _q))

        db.session.commit()
        return True

    @staticmethod
    def answer_dailydouble(column, row, team, answer, waiger):
        app.logger.info(
            "Daily Double Answer submitted for question ({}, {}) by {}: {} waiger: {}.".format(
                column, row, team.tid, answer, waiger
            )
        )

        condition = and_(
            Controller._in_current_round(), Question.row == row, Question.col == column
        )
        _q = Question.query.filter(condition).one()

        # Delete existing answers
        Answer.query.filter(Answer.question_id == _q.id).delete()

        # Create a new one
        response = Response(int(answer))
        _answer = Answer(response, team, _q)
        _answer.score_attributed = waiger
        db.session.add(_answer)

        db.session.commit()
        return True

    @staticmethod
    def _get_questions_status():
        """Full status about all questions"""
        return (
            db.session.query(Question.row, Question.col, Answer)
            .outerjoin(Answer)
            .filter(Controller._in_current_round(), Question.final == False)  # noqa: E712
            .all()
        )

    @staticmethod
    def get_questions_status_for_viewer():
        """Limited status view about all questions: answered or not"""
        questions = Controller._get_questions_status()

        results = {}
        for question in questions:
            _row, _col, _answer = question
            qid = "c{}q{}".format(_col, _row)
            results[qid] = _answer is not None

        return results

    @staticmethod
    def get_questions_status_for_host():
        """Status view about all questions
        Format looks like:
        {c1q3: {'team1': '-300' , 'team2': '500', ...}
        """
        questions = Controller._get_questions_status()

        results = {}
        for question in questions:
            _row, _col, _answer = question
            qid = "c{}q{}".format(_col, _row)
            # if new entry, add list
            if results.get(qid) is None:
                results[qid] = {}

            # skip empty answers
            if _answer is None:
                continue

            points = _answer.response.value * _answer.score_attributed
            tid = "team{}".format(_answer.team_id)
            results[qid][tid] = points

        return results

    # ---- Final Jeopardy --------------------------------------------------
    @staticmethod
    def get_final_question() -> Question | None:
        return Question.query.filter(
            Question.final == True,  # noqa: E712
            Controller._in_current_round(),
        ).one_or_none()

    @staticmethod
    def _final_game() -> Game:
        game = Game.query.one()
        if game.state != GameState.in_final or game.final_phase is None:
            raise GameProblem("The game is not in its final round")
        return game

    @staticmethod
    def _team(tid: object) -> Team:
        team = Team.query.filter_by(tid=tid).one_or_none() if isinstance(tid, str) else None
        if team is None:
            raise UnknownTeamError(f"Unknown team {tid!r}")
        return team

    @staticmethod
    def _entry(team: Team) -> FinalEntry:
        entry = FinalEntry.query.filter_by(team_id=team.id).one_or_none()
        if entry is None:
            entry = FinalEntry(team)
            db.session.add(entry)
        return entry

    @staticmethod
    def start_final() -> None:
        game = Game.query.one()
        if game.state != GameState.in_round or Controller.get_final_question() is None:
            raise GameProblem("Cannot start the final round now")
        for team in Team.query.all():
            Controller._entry(team)
        game.state = GameState.in_final
        game.final_phase = FinalPhase.category
        game.final_display = FinalDisplay.category
        game.final_team = None
        db.session.commit()
        app.logger.info(
            "Final round started. Teams / Scores: {}".format(Controller.get_teams_score_by_name())
        )

    @staticmethod
    def set_final_phase(requested: object) -> FinalPhase:
        game = Controller._final_game()
        answer_shown = FinalEntry.query.filter_by(answer_shown=True).count() > 0
        if not utils.final_phase_allowed(game.final_phase.name, requested, answer_shown):
            raise GameProblem(f"Cannot go from {game.final_phase.name} to {requested}")
        revealing_clue = game.final_phase == FinalPhase.wagers and requested == "clue"
        game.final_phase = FinalPhase[requested]
        if revealing_clue:
            game.final_display = FinalDisplay.clue
            game.final_team = None
        db.session.commit()
        app.logger.info("Final round phase: {}".format(requested))
        return game.final_phase

    @staticmethod
    def set_final_display(display: object, tid: object = None) -> None:
        game = Controller._final_game()
        team = entry = None
        if display in ("answer", "wager"):
            team = Controller._team(tid)
            entry = Controller._entry(team)
        allowed = utils.final_display_allowed(
            game.final_phase.name,
            display,
            answer_shown=bool(entry and entry.answer_shown),
            has_wager=entry is not None and entry.wager is not None,
            judged=entry is not None and entry.response is not None,
        )
        if not allowed:
            raise GameProblem(f"Cannot show {display} now")
        if display == "answer":
            entry.answer_shown = True
        elif display == "wager":
            entry.wager_shown = True
        game.final_display = FinalDisplay[display]
        game.final_team = team
        db.session.commit()

    @staticmethod
    def take_back_final(tid: object) -> None:
        game = Controller._final_game()
        team = Controller._team(tid)
        entry = Controller._entry(team)
        entry.answer_shown = False
        entry.wager_shown = False
        if game.final_team_id == team.id:
            game.final_display = FinalDisplay.category
            game.final_team = None
        db.session.commit()

    @staticmethod
    def final_wager_range(tid: str) -> tuple[int, int]:
        score = Controller.get_teams_score(FinalScore.none).get(tid, 0)
        return utils.final_wager_range(score, Controller.get_dailydouble_waiger_max_min())

    @staticmethod
    def set_final_wager(tid: object, amount: object) -> None:
        Controller._final_game()
        team = Controller._team(tid)
        if amount is not None:
            if not isinstance(amount, int) or isinstance(amount, bool):
                raise GameProblem("The wager must be a whole number")
            low, high = Controller.final_wager_range(team.tid)
            if not low <= amount <= high:
                raise GameProblem(f"The wager must be from {low} to {high}")
        Controller._entry(team).wager = amount
        db.session.commit()

    @staticmethod
    def set_final_judgment(tid: object, response: object) -> None:
        game = Controller._final_game()
        if game.final_phase != FinalPhase.reveal:
            raise GameProblem("Answers are judged once they are locked")
        team = Controller._team(tid)
        if response is not None and response not in (-1, 0, 1):
            raise GameProblem("The judgment must be -1, 0 or 1")
        Controller._entry(team).response = None if response is None else Response(response)
        db.session.commit()

    @staticmethod
    def get_final_entries() -> dict[str, dict]:
        entries = {e.team.tid: e for e in FinalEntry.query.all()}
        result = {}
        for tid in Controller.get_teams_score(FinalScore.none):
            e = entries.get(tid)
            result[tid] = {
                "wager": e.wager if e else None,
                "response": e.response.value if e and e.response is not None else None,
                "answer_shown": bool(e and e.answer_shown),
                "wager_shown": bool(e and e.wager_shown),
            }
        return result

    @staticmethod
    def add_redaction(
        tid: object, canvas: object, x: object, y: object, w: object, h: object
    ) -> int:
        Controller._final_game()
        team = Controller._team(tid)
        if not redaction_valid(canvas, x, y, w, h):
            raise GameProblem("Invalid rectangle")
        kind = Canvas[canvas]
        if Redaction.query.filter_by(team_id=team.id, canvas=kind).count() >= MAX_REDACTIONS:
            raise GameProblem(f"At most {MAX_REDACTIONS} rectangles per canvas")
        redaction = Redaction(team, kind, x, y, w, h)
        db.session.add(redaction)
        db.session.commit()
        return redaction.id

    @staticmethod
    def remove_redaction(redaction_id: int) -> str:
        """Remove a rectangle; returns its team's tid."""
        Controller._final_game()
        redaction = db.session.get(Redaction, redaction_id)
        if redaction is None:
            raise GameProblem("Unknown rectangle")
        tid = redaction.team.tid
        db.session.delete(redaction)
        db.session.commit()
        return tid

    @staticmethod
    def get_redactions() -> dict[str, dict[str, list[dict]]]:
        result: dict[str, dict[str, list[dict]]] = {}
        for r in Redaction.query.order_by(Redaction.id).all():
            result.setdefault(r.team.tid, {}).setdefault(r.canvas.name, []).append(
                {"id": r.id, "x": r.x, "y": r.y, "w": r.w, "h": r.h}
            )
        return result

    @staticmethod
    def save_drawings(drawings: dict[tuple[str, str], list[dict]]) -> None:
        teams = {team.tid: team for team in Team.query.all()}
        for (tid, canvas), strokes in drawings.items():
            team = teams.get(tid)
            if team is None:
                continue
            row = Drawing.query.filter_by(team_id=team.id, canvas=Canvas[canvas]).one_or_none()
            if row is None:
                db.session.add(Drawing(team, Canvas[canvas], json.dumps(strokes)))
            else:
                row.strokes = json.dumps(strokes)
        db.session.commit()

    @staticmethod
    def load_drawings() -> dict[tuple[str, str], list[dict]]:
        return {
            (row.team.tid, row.canvas.name): json.loads(row.strokes) for row in Drawing.query.all()
        }

    @staticmethod
    def get_buzzer_tokens() -> dict[str, str]:
        """{tid: token} for every team, creating the missing ones."""
        with _links_lock:
            tokens = {link.tid: link.token for link in BuzzerLink.query.all()}
            missing = [team.tid for team in Team.query.all() if team.tid not in tokens]
            for tid in missing:
                tokens[tid] = new_buzzer_token()
                db.session.add(BuzzerLink(tid, tokens[tid]))
            if missing:
                db.session.commit()
            return tokens

    @staticmethod
    def rotate_buzzer_token(tid: str) -> str:
        if Team.query.filter_by(tid=tid).one_or_none() is None:
            raise UnknownTeamError(f"Unknown team {tid!r}")
        with _links_lock:
            token = new_buzzer_token()
            link = BuzzerLink.query.filter_by(tid=tid).one_or_none()
            if link is None:
                db.session.add(BuzzerLink(tid, token))
            else:
                link.token = token
            db.session.commit()
            return token

    @staticmethod
    def get_soundboard_token() -> str:
        with _links_lock:
            link = SoundboardLink.query.first()
            if link is None:
                link = SoundboardLink(new_buzzer_token())
                db.session.add(link)
                db.session.commit()
            return link.token

    @staticmethod
    def rotate_soundboard_token() -> str:
        with _links_lock:
            token = new_buzzer_token()
            link = SoundboardLink.query.first()
            if link is None:
                db.session.add(SoundboardLink(token))
            else:
                link.token = token
            db.session.commit()
            return token

    @staticmethod
    def get_state(name):
        result = State.query.filter_by(name=name).one_or_none()
        if result is not None:
            return result.value
        else:
            return ""

    @staticmethod
    def get_complete_state():
        state = {}
        for s in State.query.all():
            state[s.name] = s.value
        return state

    @staticmethod
    def set_state(name, value):
        result = State.query.filter_by(name=name).one_or_none()
        if result is not None:
            if value is None:
                result.value = ""
            else:
                result.value = value
        else:
            db.session.add(State(name, value))
        db.session.commit()

    @staticmethod
    def db_backup_and_create_new():
        """
        Drop db connections, move file, create new db connection
        and re-init empty db
        """
        # TODO we might need to lock this thing to avoid state issues with viewers
        previous_roundfile = Game.query.one().round_filename
        _bkp_name = "ceopardy_{}_{}.db".format(backup_timestamp(), previous_roundfile)
        # The live DB and its backups sit next to the user's data/ directory
        # (matches SQLALCHEMY_DATABASE_URI in ceopardy/__init__.py).
        db_path = os.path.join(config["BASE_DIR"], config["DATABASE_FILENAME"])
        bkp_path = os.path.join(config["BASE_DIR"], _bkp_name)
        app.logger.info("Backing up current game to {}".format(bkp_path))
        db.session.remove()
        db.engine.dispose()
        if os.path.exists(db_path):
            os.rename(db_path, bkp_path)
        else:
            app.logger.warning("Expected DB file at %s was missing; skipping rename", db_path)
        db.create_all()
        Controller._init()
        app.logger.info("SQL Engine reconnected, empty database recreated. We are ready to go!")
