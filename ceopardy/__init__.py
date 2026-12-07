# Ceopardy
# https://github.com/obilodeau/ceopardy/
#
# Olivier Bilodeau <olivier@bottomlesspit.org>
# Copyright (C) 2017, 2018, 2019, 2024, 2026 Olivier Bilodeau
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
Flask back-end for Ceopardy.

Since v0.5 the front-end has been rewritten as a Vite + Vue SPA. This module
now only does three things:

  * expose a REST API under /api/v1 (see api.routes)
  * broadcast realtime state changes on the /game Socket.IO namespace
  * serve the built SPA (and some legacy static assets)

For development run Flask (`python run.py`) and Vite (`npm run dev`)
side by side. Vite proxies /api and /socket.io to Flask.
"""

import logging
import os
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as _pkg_version

from flask import Flask, Response, g, jsonify, request, send_from_directory
from flask_socketio import SocketIO
from flask_sqlalchemy import SQLAlchemy

from ceopardy.config import config

try:
    VERSION = _pkg_version("ceopardy")
except PackageNotFoundError:
    VERSION = "0.0.0+unknown"

# Frontend bundle ships inside the package (ceopardy/static/dist). Vite's
# `npm run build` writes it there; during dev Vite serves directly on :5173
# and proxies /api to us.
_PACKAGE_DIR = os.path.dirname(__file__)
FRONTEND_DIST = os.path.join(_PACKAGE_DIR, "static", "dist")

# User-supplied media (referenced as /static/game-media/<file> from question
# files) lives in the operator's working directory, not inside the package.
GAME_MEDIA_DIR = os.path.join(config["BASE_DIR"], "game-media")
# Sounds for the remote soundboard, played by the viewer from this port only.
SOUNDBOARD_DIR = os.path.join(config["BASE_DIR"], "soundboard")


app = Flask(
    __name__,
    static_folder=os.path.join(_PACKAGE_DIR, "static"),
    static_url_path="/static",
)
app.config["SECRET_KEY"] = "Alex Trebek forever!"
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + os.path.join(
    config["BASE_DIR"], config["DATABASE_FILENAME"]
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

# CORS for dev so that http://localhost:5173 can hit http://127.0.0.1:5000.
# We deliberately don't make this configurable — the app isn't meant to be
# exposed over a network.
try:
    from flask_cors import CORS

    # Never on the buzzer or soundboard links, or the final round's typed
    # wagers: any page the host visits could read them.
    CORS(
        app,
        resources={r"/api/(?!v1/(buzzers/links|soundboard/link|final/host)).*": {"origins": "*"}},
    )
except ImportError:
    # flask-cors is optional; prod serves everything from the same origin.
    pass

# Use threading mode so the WSGI layer stays plain Werkzeug — its debugger
# and exception logging just work. Ceopardy is single-operator local-only,
# so we don't need eventlet/gevent's concurrency model.
socketio = SocketIO(
    app,
    cors_allowed_origins="*",
    async_mode="threading",
)
db = SQLAlchemy(app)


# ---------------------------------------------------------------------------
# SPA hosting
# ---------------------------------------------------------------------------
SPA_ROUTES = {"", "viewer", "host", "host/final", "start"}


def _spa_response():
    """Return the SPA's index.html if it has been built, otherwise a hint."""
    index = os.path.join(FRONTEND_DIST, "index.html")
    if os.path.exists(index):
        return send_from_directory(FRONTEND_DIST, "index.html")
    return (
        "<h1>Ceopardy front-end not built.</h1>"
        "<p>Run <code>cd frontend && npm install && npm run build</code>,"
        " or use <code>npm run dev</code> and browse"
        " <a href='http://localhost:5173/'>http://localhost:5173/</a>.</p>",
        503,
    )


@app.route("/")
@app.route("/viewer")
@app.route("/host")
@app.route("/host/final")
@app.route("/start")
def serve_spa():
    return _spa_response()


@app.route("/assets/<path:filename>")
def serve_spa_asset(filename):
    return send_from_directory(os.path.join(FRONTEND_DIST, "assets"), filename)


# game-media lives in the operator's CWD (per-game user content), not in the
# package. Register this *before* the default /static handler can resolve it,
# so question files keep using /static/game-media/<f> URLs.
@app.route("/static/game-media/<path:filename>")
def serve_game_media(filename):
    return send_from_directory(GAME_MEDIA_DIR, filename)


@app.route("/static/soundboard/<path:filename>")
def serve_soundboard(filename: str) -> Response:
    return send_from_directory(SOUNDBOARD_DIR, filename)


@app.route("/api/v1/version")
def version():
    return jsonify(version=VERSION)


# ---------------------------------------------------------------------------
# Socket.IO - single namespace both host and viewer listen on
# ---------------------------------------------------------------------------
GAME_NS = "/game"


@socketio.on("connect", namespace=GAME_NS)
def on_connect():
    # Initial state is fetched over REST; nothing to do here.
    pass


@socketio.on("disconnect", namespace=GAME_NS)
def on_disconnect():
    pass


# Only the host's final page connects here: live drawings before the host
# shows them, which the viewer on /game must never receive.
FINAL_HOST_NS = "/final-host"


@socketio.on("connect", namespace=FINAL_HOST_NS)
def on_final_host_connect():
    if app.guest is None:
        return
    final = app.guest.final
    socketio.emit("drawings", final.team_drawings(), namespace=FINAL_HOST_NS, to=request.sid)
    socketio.emit("players", final.players(), namespace=FINAL_HOST_NS, to=request.sid)
    socketio.emit("done-flags", final.done_flags(), namespace=FINAL_HOST_NS, to=request.sid)


def create_app():
    # Logging — both to file (full DEBUG) and to stderr (INFO+) so app errors
    # (notably the /init traceback) show up in the terminal running the server.
    fmt = logging.Formatter("{asctime} {levelname}: {message} [in {pathname}:{lineno}]", style="{")
    file_handler = logging.FileHandler("ceopardy.log")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(fmt)
    app.logger.addHandler(file_handler)
    stream_handler = logging.StreamHandler()
    stream_handler.setLevel(logging.INFO)
    stream_handler.setFormatter(fmt)
    app.logger.addHandler(stream_handler)
    app.logger.setLevel(logging.DEBUG)

    with app.app_context():
        # Hand a couple of things on the app object so modules that don't
        # import from here can still reach them.
        app.db = db
        app.socketio = socketio
        # Set by start_guest_server() in online mode.
        app.guest = None

        from ceopardy.buzzer import BuzzArbiter, FairnessSettings

        # Keyboard buzzers race through it in both modes, web buzzers online.
        app.arbiter = BuzzArbiter(FairnessSettings.from_config(config))

        from ceopardy.controller import Controller
        from ceopardy.model import SCHEMA_VERSION
        from ceopardy.utils import move_aside_outdated_db

        backup = move_aside_outdated_db(
            os.path.join(config["BASE_DIR"], config["DATABASE_FILENAME"]), SCHEMA_VERSION
        )
        if backup:
            app.logger.warning(
                "ceopardy.db was written by an earlier version; moved it to %s", backup
            )

        db.create_all()
        app.controller = Controller()

        # Register the REST blueprint. It depends on app.controller being set.
        from ceopardy.api.routes import api_bp

        app.register_blueprint(api_bp)

        @app.teardown_appcontext
        def teardown_controller(exception):  # noqa: ARG001
            _ctl = getattr(g, "_ctl", None)
            if _ctl is not None:
                _ctl = None

    return app


def start_guest_server():
    """Serve the guest pages on GUEST_PORT (online mode only)."""
    from ceopardy.api import routes
    from ceopardy.guest.buzzers import BuzzersPage
    from ceopardy.guest.final import FinalPage
    from ceopardy.guest.server import GuestServer
    from ceopardy.guest.soundboard import SoundboardPage

    # The guest server calls back from its own threads.
    def in_app_context(fn):
        def wrapped(*args):
            with app.app_context():
                return fn(*args)

        return wrapped

    buzzers = BuzzersPage(
        app.arbiter,
        tokens=in_app_context(app.controller.get_buzzer_tokens),
        team_names=in_app_context(app.controller.get_teams_for_form),
        on_outcome=in_app_context(routes.handle_buzz_outcome),
        on_presence=lambda counts: socketio.emit("buzzer-presence", counts, namespace=GAME_NS),
        max_players_per_team=config["BUZZER_MAX_PLAYERS_PER_TEAM"],
    )
    soundboard = SoundboardPage(
        token=in_app_context(app.controller.get_soundboard_token),
        folder=SOUNDBOARD_DIR,
        relay=in_app_context(routes.relay_soundboard),
        on_presence=lambda count: socketio.emit(
            "soundboard-presence", {"count": count}, namespace=GAME_NS
        ),
    )
    final = FinalPage(
        tokens=in_app_context(app.controller.get_buzzer_tokens),
        team_names=in_app_context(app.controller.get_teams_for_form),
        host_relay=lambda event, data: socketio.emit(event, data, namespace=FINAL_HOST_NS),
        max_players_per_team=config["BUZZER_MAX_PLAYERS_PER_TEAM"],
    )
    with app.app_context():
        from ceopardy.model import Game, GameState

        game = Game.query.one()
        question = app.controller.get_final_question()
        in_final = game.state == GameState.in_final and game.final_phase is not None
        final.load(
            app.controller.load_drawings(),
            game.final_phase.name if in_final else None,
            question.category if in_final and question else "",
        )
    server = GuestServer(buzzers, soundboard, final, public_url=config["GUEST_PUBLIC_URL"])
    server.serve(config["GUEST_PORT"], FRONTEND_DIST)
    app.guest = server
    return server
