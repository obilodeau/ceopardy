# Ceopardy
# https://github.com/obilodeau/ceopardy/
#
# Olivier Bilodeau <olivier@bottomlesspit.org>
# Copyright (C) 2017, 2019, 2026 Olivier Bilodeau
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
import os

config = {
    "NB_TEAMS": 3,
    "VARIABLE_TEAMS": False,
    "CATEGORIES_PER_GAME": 5,
    "QUESTIONS_PER_CATEGORY": 5,
    "QUESTIONS_FILENAME": "data/Questions.cp",
    "SCORE_TICK": 200,
    "MESSAGES": [
        {"title": "Game not started", "text": "Please wait while the game is being set up..."},
        {
            "title": "Technical difficulties",
            "text": "It seems we're having some trouble, hang in there!",
        },
        {"title": "Break", "text": "On a short break, we'll be right back after these messages."},
        # The entry flagged custom shows the host's edit box instead of its text.
        {"title": "Custom", "text": "", "custom": True},
    ],
    # User data (data/, game-media/, ceopardy.db, ...) is resolved relative
    # to the operator's working directory. Run `ceopardy` from a directory
    # that contains a `data/` folder with your round files.
    "BASE_DIR": os.getcwd() + "/",
    "DATABASE_FILENAME": "ceopardy.db",
    # Online mode: sounds play on the viewer instead of the host. During an
    # online event the viewer is the tab being screen-shared, so that's where
    # the crowd needs to hear the buzzers. Set by `ceopardy serve --online`.
    "ONLINE_MODE": False,
    # Guest pages (buzzers, soundboard) are served from their own port, the
    # only one meant to be reachable from the internet. GUEST_PUBLIC_URL is the
    # address guests use; empty means the local one.
    "GUEST_PORT": 5001,
    "GUEST_PUBLIC_URL": "",
    # How GUEST_PUBLIC_URL came about: "ngrok", "manual" or "none".
    "GUEST_TUNNEL": "none",
    "BUZZER_MAX_PLAYERS_PER_TEAM": 16,
    # Web buzzer race judging, see ceopardy/buzzer.py. The RTT cap bounds both
    # how much latency a player is credited and how much a modified client can
    # gain by faking it.
    "BUZZER_RTT_CAP_MS": 250,
    "BUZZER_JITTER_TOLERANCE_MS": 50,
    "BUZZER_EARLY_LOCKOUT_MS": 250,
    # Faster than this is flagged to the host, not rejected.
    "BUZZER_HUMAN_FLOOR_MS": 100,
    # A runner-up this close behind the winner shows its margin on the viewer.
    "BUZZER_CLOSE_RACE_MS": 500,
    "DAILYDOUBLE_HOST_TEXT": "<p>Daily Double!</br>Please input user bet.</p>",
    "DAILYDOUBLE_WAIGER_MIN": 5,
}
