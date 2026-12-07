# Ceopardy

The Hacker Jeopardy Game Board we use at NorthSec.

## Screenshots

This is what the crowd sees:

![The Viewer Interface Displaying the Game Board](docs/images/viewer-board.png)

When a clue is displayed:

![The Viewer Interface Displaying a Clue](docs/images/viewer-clue.png)

This is the host interface, how you control the game:

![The Host Interface](docs/images/host.png)

Note that there are two drawers that can be opened by clicking on the brown
arrows at the top and at the bottom of the screen. The top drawer contains
the functions to change team names and, online, to hand out buzzer and
soundboard links. The
bottom drawer provides functions to display a custom message on the board or
to pause a game. Messages can span several lines and use `**bold**`,
`*italic*`, `` `code` `` and `-` lists; HTML is shown as typed. Ctrl+Enter
(⌘+Enter on a Mac) puts the custom message on screen.

Teams buzz in with keys `1`, `2`, `3`... (USB buzzers that type a digit), or
from a web page in online mode. A team marked *Bad* can't buzz again on that
clue and its panel turns red; move its slider back to undo. After each race,
the host sees every team's place and margin in milliseconds, and online
players see their own team's, even if they buzz after the winner was picked.
On the crowd screen, the second and third teams that came within
`BUZZER_CLOSE_RACE_MS` (500 ms) of the winner show their margin on their card
until the host returns to the board or the buzzers unlock.


## Architecture

Starting with v0.5, Ceopardy is split in two parts:

- A Python/Flask back-end that exposes a small REST API (`/api/v1/...`) and
  broadcasts state changes over a single Socket.IO namespace (`/game`).
- A Vite + Vue 3 + TypeScript front-end (in `frontend/`) that powers the
  crowd-facing viewer, the host UI, and the start screen.

Ceopardy is designed for single-operator local-network use: the server binds
to `127.0.0.1` and there is no authentication on the host UI. If you need to
expose it on a LAN, put your own reverse proxy (and auth) in front.

The one exception is the guest port, `5001`, in online mode. It is a separate
server for the people who are not the host: it serves only the guest pages
(the buzzers and the soundboard) and is meant to be reachable from the
internet; see [Remote buzzers](#remote-buzzers).


## Running Ceopardy (operators)

For people who just want to host a game.

Install [pipx](https://pipx.pypa.io/), then install the latest release wheel
(requires `curl` and `jq`):

    pipx install "$(curl -fsSL https://api.github.com/repos/obilodeau/ceopardy/releases/latest | jq -r '.assets[] | select(.name | endswith(".whl")) | .browser_download_url')"

Or pin a specific version from the
[releases page](https://github.com/obilodeau/ceopardy/releases):

    pipx install https://github.com/obilodeau/ceopardy/releases/download/v0.8.0/ceopardy-0.8.0-py3-none-any.whl

Then scaffold a per-game directory and start the server:

    mkdir my-game && cd my-game
    ceopardy init               # writes data/, game-media/ and soundboard/
    # edit data/Questions.cp, data/1st.round and data/2nd.round to set up your game
    ceopardy serve              # starts the server on http://127.0.0.1:5000/
    ceopardy serve --debug      # add verbose logging + auto-reload
    ceopardy serve --online     # sounds on the viewer, web buzzers for players

Open the two URLs `ceopardy serve` prints:

- Viewer: <http://localhost:5000/> — what the crowd sees on the projector.
- Host:   <http://localhost:5000/host> — what you (the operator) drive.

### Round files

A round file lists the round's categories, one per line, as named in
`data/Questions.cp`. One more line adds a Final Jeopardy question, played
online only (see [Final Jeopardy](#final-jeopardy)):

    final: [Category] The clue

### Two-round games

In the *New game* panel, choose *Two rounds*, pick the round 1 file and click
*Start game*. The finish control then ends round 1 instead of the game, and
the start screen offers *Start round 2* with its own file list. Teams and
links stay as they are and scores carry over. Finishing round 2 ends the game,
or starts Final Jeopardy online when round 2's file has a `final:` line;
round 1's `final:` line is never played. *Resume round N* goes back to the
round you just finished.

### Online events

Normally the buzzers, daily double, timeout and waiting music play on the
host machine, which is what you want when the crowd is in the room with a
projector. When you run the game online you share the *viewer* tab instead,
so the sounds have to come from there: start the server with
`ceopardy serve --online`.

The viewer then shows a "Click to enable sound" screen once — browsers do
not let a page play audio until someone has clicked in it. Click it while
you set up the screen share and it won't come back. Remember to share the
tab *with audio* so your audience actually hears it.

### Remote buzzers

Online, players buzz from a web page. Each team gets a secret link, any number
of players can share it, and the server judges who was first, correcting for
each player's network latency. Ceopardy opens the tunnel to players itself,
through ngrok:

1. Once: create a free account on [ngrok](https://ngrok.com) and put your
   [authtoken](https://dashboard.ngrok.com/get-started/your-authtoken) in your
   shell profile, `export NGROK_AUTHTOKEN=...` (or run
   `ngrok config add-authtoken` if you have the ngrok agent). Optionally set
   `NGROK_DOMAIN` to the free static domain from your ngrok dashboard, so the
   links keep working across a restart.
2. `ceopardy serve --online`. The banner shows the guest pages' URL.
3. On the host, open the top drawer and click the copy icon next to each team.
   Send each link **only to that team**: anyone with it plays as that team.
   The key icon replaces a leaked link; the person icon counts who has joined.

Players click through ngrok's "You are about to visit" page once.

To use another tunnel (Cloudflare Tunnel, Tailscale Funnel...), point it at
`http://127.0.0.1:5001`, the guest port, and pass its address with
`--guest-url`; `--guest-port` moves the guest port, and `--no-tunnel` keeps
the links local. **Never tunnel port 5000**: it is the
host's interface.

### Soundboard

Online, whoever runs sounds can play them on the stream from a web page of
their own, through the same tunnel as the buzzers:

1. Put short audio files (`.mp3`, `.wav`, `.ogg`, `.m4a` or `.opus`) in the
   game directory's `soundboard/` folder. Each file becomes a button named
   after it.
2. On the host, open the top drawer and click the copy icon on the
   *Soundboard* row. Send the link **only to your sound operator**. The key
   icon replaces a leaked link; the person icon counts open soundboards.

Sounds play on the viewer tab, the one you share, and only after its
"Click to enable sound" screen. *Stop all* cuts every soundboard sound but not
the game's own. The *Volume* slider, at 85 % to start, sets the volume of
soundboard sounds on the viewer, again not the game's own. Files added during
the game appear when the operator clicks *Refresh*.

### Final Jeopardy

Online, finishing the last round starts Final Jeopardy when its round file
has a `final:` line, and the host moves to a page of its own. Each team's
buzzer link becomes three canvases, white ink on blue: team name, wager and
answer. Every team plays, even at zero or below, and may wager from $0 up to
its score or the top clue value, whichever is higher.

The host page shows every canvas live and steps through four phases:

1. **Final category revealed.** Teams write their name and wager and press
   *We're done*. Type each wager in its team's box as you read it.
2. **Wagers locked in.** *Reopen wagers* stays available until the clue.
3. **Clue revealed and answered.** Teams write their answer.
4. **Reveals and scoring.** Teams are listed from the lowest score up. *Next*
   shows a team's answer, waits for your judgment, shows its wager, and the
   score changes. Then *Show scores* and *End game*.

The music button plays the waiting music, `thinking-music.wav`, which is not
shipped for licensing reasons. It never starts or stops by itself. Wagers and
judgments stay editable, *Take back* hides a team shown by mistake, and
resuming the finished game returns to the reveals. Click a canvas to enlarge
it and drag over anything not fit for the stream: the viewer pixelates it.

Offline, finishing the last round ends the game. Strokes not yet locked are
lost if the server restarts: reopen the phase and ask teams to redraw.

`ceopardy init` never overwrites existing files; it's safe to re-run. The
SQLite database, round files, and uploaded media all resolve relative to the
directory you run `ceopardy` from, so **keep one directory per game**.

> **Note:** Ceopardy persists transactions to a SQLite database as the host
> submits points, so a crash doesn't lose the game state. The flipside is
> that starting a new game in the same directory first backs up the current
> one as `ceopardy_<timestamp>_<round file>.db`.
>
> A `ceopardy.db` written by an earlier version can't be read. On first start
> it is renamed to `ceopardy_<timestamp>_schema-v<N>.db` and a fresh one is
> created, so finish games before upgrading.


## Hacking on Ceopardy (developers)

You need Python 3.11+, pip, virtualenv, and Node.js 24 or later.

    git clone https://github.com/obilodeau/ceopardy.git
    cd ceopardy
    make venv                          # creates .venv/ + installs deps
    source .venv/bin/activate          # bash/zsh
    source .venv/bin/activate.fish     # fish
    make init                          # seeds data/, game-media/, soundboard/
    make run                           # starts Flask (:5000) + Vite (:5173)
    CEOPARDY_ONLINE=1 make run         # same, with online mode on

Then open <http://localhost:5173/> — Vite hot-reloads the UI and proxies
`/api` and `/socket.io` to Flask on `:5000`. **In dev, always use the Vite
URL** (`:5173`); the Flask port serves the *built* SPA which gets stale.

For the guest pages (buzzers, soundboard), build their links on Vite too:

    CEOPARDY_ONLINE=1 CEOPARDY_GUEST_URL=http://localhost:5173/buzzer.html make run

As with `ceopardy serve`, an ngrok authtoken in the environment opens a real
tunnel to `:5001`, which serves the *built* guest pages, unless
`CEOPARDY_GUEST_URL` is set. `CEOPARDY_TUNNEL=0` keeps the links local. Never
tunnel `:5173`: Vite proxies `/api` to the host.

To play a whole online game from one machine, see
[docs/development.md](docs/development.md).

### Optional: dev container

The repo ships a [dev container](https://containers.dev/) (Python 3.11,
Node 24, the GitHub CLI, and Claude Code) for VS Code. Copy
`.devcontainer/devcontainer.env.example` to `.devcontainer/devcontainer.env`
(gitignored) and fill in what you need, then run **Dev Containers: Reopen in
Container**.

| Variable                  | What it unlocks                                    |
| ------------------------- | -------------------------------------------------- |
| `GITHUB_TOKEN`            | `git` push/pull over HTTPS and `gh`; fine-grained, scoped to this repo |
| `GIT_USER_NAME`           | committing at all — without it git says *Author identity unknown* |
| `GIT_USER_EMAIL`          | same                                                |
| `CLAUDE_CODE_OAUTH_TOKEN` | Claude Code, signed in across rebuilds; mint it on the *host* with `claude setup-token` |

Docker reads that file verbatim: no quotes, no spaces around `=`, and no
trailing comments — they'd end up inside the value.

The container builds and runs without any of them; each one just unlocks
the matching row. Nothing under `~/` is persisted, which is why the identity
lives here rather than in a `~/.gitconfig` — see
[`.devcontainer/README.md`](.devcontainer/README.md) for the token's scopes,
why that is, and what the container sets up.

### Optional: direnv

If you use [direnv](https://direnv.net/), the repo ships an `.envrc` that
auto-activates `.venv` on `cd`. Run `make venv` first (direnv won't), then
`direnv allow`.

### Before committing

Run the full CI suite — same checks GitHub Actions runs:

    make ci      # ruff lint + format check + prettier + vue-tsc + pytest

To auto-fix Python formatting first:

    make format

See `AGENTS.md` for the conventions the codebase follows.

### Building a wheel locally

`make build` reproduces the release path (frontend bundle + sdist + wheel):

    make build
    pipx install --force dist/ceopardy-*.whl   # test the wheel end-to-end

### To make a release

Push a valid version tag. Release notes are automatically generated from merged PRs,
see `.github/release.yml`.
