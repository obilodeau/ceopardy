#!/usr/bin/env python3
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
Open the viewer, the soundboard and one window per team in ~720p browser
windows, to play a whole online game from one machine alongside the host page.
Run it on the machine with the browser (not the dev container), once a game
has been started.

Each window gets its own browser profile: a Chromium browser only honors a
window's size and position when it starts, and separate profiles keep the
players apart as they would be on separate phones.

    python3 helpers/open-windows.py
    python3 helpers/open-windows.py --screen 2560x1440 --teams 2
"""

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from urllib.parse import urlsplit, urlunsplit

WIDTH, HEIGHT = 1280, 720
# Vite first: in development it serves the fresh UI and proxies the API.
BASES = ("http://localhost:5173", "http://localhost:5000")

BROWSERS = {
    "Darwin": [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    ],
    "Linux": [
        "google-chrome",
        "google-chrome-stable",
        "chromium",
        "chromium-browser",
        "brave-browser",
        "microsoft-edge",
    ],
    "Windows": [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    ],
}


def find_browser(override: str | None) -> str:
    candidates = [override] if override else BROWSERS.get(platform.system(), [])
    for candidate in candidates:
        path = shutil.which(candidate) or (candidate if os.path.exists(candidate) else None)
        if path:
            return path
    sys.exit("No Chrome, Chromium, Brave or Edge found; pass its path with --browser.")


def get_json(url: str) -> dict | None:
    try:
        with urllib.request.urlopen(url, timeout=3) as res:
            return json.load(res)
    except (urllib.error.URLError, OSError, ValueError):
        return None


def find_base(override: str | None) -> str:
    bases = [override] if override else list(BASES)
    for base in bases:
        if get_json(base + "/api/v1/version") is not None:
            return base
    sys.exit("Ceopardy is not reachable on {}.".format(" or ".join(bases)))


def on_guest_url(link: str, guest_url: str, page: str | None = None) -> str:
    """`link` moved to `guest_url`, keeping its token; `page` replaces the file name."""
    g = urlsplit(guest_url)
    path = g.path or "/"
    if page:
        path = path.rsplit("/", 1)[0] + "/" + page
    return urlunsplit((g.scheme, g.netloc, path, "", urlsplit(link).fragment))


def guest_links(base: str, guest_url: str | None, teams: int) -> list[tuple[str, str]]:
    """The soundboard link, then the first `teams` team links."""
    data = get_json(base + "/api/v1/buzzers/links") or {}
    links = sorted(data.get("links", {}).items(), key=lambda kv: int(kv[0].removeprefix("team")))
    if not links:
        sys.exit("No team links yet: start a game from the host first.")
    links = links[:teams]
    soundboard = (get_json(base + "/api/v1/soundboard/link") or {}).get("link")
    if guest_url:
        links = [(tid, on_guest_url(link, guest_url)) for tid, link in links]
        if soundboard:
            soundboard = on_guest_url(soundboard, guest_url, "soundboard.html")
    page = links[0][1].split("#")[0]
    try:
        urllib.request.urlopen(page, timeout=3).close()
    except (urllib.error.URLError, OSError):
        print(
            f"warning: the team page {page} is not reachable from here. Is the server "
            "online, and is its guest port forwarded? Pass --guest-url to use another address.",
            file=sys.stderr,
        )
    return [("sounds", soundboard), *links] if soundboard else links


def positions(screen: tuple[int, int], count: int) -> list[tuple[int, int]]:
    """Viewer top left, soundboard top right, the teams spread along the bottom."""
    w, h = screen
    right, bottom = max(0, w - WIDTH), max(0, h - HEIGHT)
    spots = [(0, 0), (right, 0)]
    teams = count - 2
    for i in range(teams):
        x = right * i // max(1, teams - 1) if teams > 1 else right // 2
        spots.append((x, bottom))
    return spots


def open_window(browser: str, url: str, pos: tuple[int, int], profile: str) -> None:
    subprocess.Popen(
        [
            browser,
            f"--user-data-dir={profile}",
            f"--window-size={WIDTH},{HEIGHT}",
            f"--window-position={pos[0]},{pos[1]}",
            "--no-first-run",
            "--no-default-browser-check",
            # The viewer plays the game's sounds online.
            "--autoplay-policy=no-user-gesture-required",
            f"--app={url}",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def parse_screen(value: str) -> tuple[int, int]:
    try:
        w, h = (int(v) for v in value.lower().split("x"))
    except ValueError:
        raise argparse.ArgumentTypeError("use WIDTHxHEIGHT, e.g. 1920x1080") from None
    return w, h


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--base", help="Viewer URL (default: :5173, else :5000).")
    parser.add_argument(
        "--guest-url",
        help="Open team links on this address instead of the one the server "
        "gives, e.g. a forwarded http://localhost:5001/.",
    )
    parser.add_argument("--teams", type=int, default=3, help="Team windows to open (default 3).")
    parser.add_argument(
        "--screen", type=parse_screen, default=(1920, 1080), help="Screen size (default 1920x1080)."
    )
    parser.add_argument("--browser", help="Path to a Chromium-based browser.")
    args = parser.parse_args()

    browser = find_browser(args.browser)
    base = find_base(args.base)
    windows = [("viewer", base + "/"), *guest_links(base, args.guest_url, args.teams)]

    root = tempfile.mkdtemp(prefix="ceopardy-windows-")
    for (name, url), pos in zip(windows, positions(args.screen, len(windows)), strict=True):
        print(f"{name:7} {url.split('#')[0]}")
        open_window(browser, url, pos, os.path.join(root, name))
    print(f"Profiles in {root}; delete it when done.")


if __name__ == "__main__":
    main()
