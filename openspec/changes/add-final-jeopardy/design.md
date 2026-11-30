# Design

## Context

See proposal.md for motivation and specs/ for the behavior. What exists today:

- `parse_gamefile` reads `final: [Category] clue`, and `_load_round` stores
  it as a `Question` with `final=True`, `row=0`, `col=0`, score 0, and the
  round number it was loaded for. `is_final_question()` only looks at the
  current round. `GameState.in_final` exists but nothing sets it.
- `/finish` ends the round when `game.round < game.rounds`
  (`between_rounds`), and otherwise ends the game. When the last round has a
  final question it does nothing (`TODO`).
- Online mode starts a `GuestServer` (`ceopardy/guest/server.py`): one
  python-socketio server on `127.0.0.1:5001` (`--guest-port`) with a strict
  CSP, origin checks and `max_http_buffer_size=1024` for every namespace. It
  serves only the manifest closure of each `GuestPage`'s Vite entry. The pages
  are `BuzzersPage` (`/buzz`, at `/`) and `SoundboardPage` (`/soundboard`, at
  `/soundboard.html`). `app.guest is not None` is how the main app knows it is
  online. `start_guest_server` in `ceopardy/__init__.py` wires each page to
  the controller through app-context callbacks.
- `BuzzersPage` checks the token with `utils.match_buzzer_token`, caps
  players per team, puts each player in a room named after its tid, and
  disconnects a team's players when its link is replaced (`revoke`). The
  soundboard has a secret of its own that no buzzer connection accepts.
- UI flags live in the `State` key/value table, which is sent whole to the
  viewer in `/api/v1/state`. `Game` holds the state, `round` and `rounds`.
  `SCHEMA_VERSION` is 2. A database from any other version is moved aside at
  startup.
- `Answer.score_attributed` already carries a Daily Double's wager. Team
  scores are sums of `response × score_attributed` over every round, computed
  twice: `get_teams_score` (by name) and a copy marked "TODO remove",
  `get_teams_score_by_tid`.
- The board payloads (`_questions_payload`) iterate every question of the
  current round, so the last round's final question leaks in as `c0q0`, which
  the boards happen to ignore.
- The next release is a breaking one and schema v2 has not been released, so
  this change changes v2 where the model calls for it rather than working
  around `create_all()`.

## Goals / Non-Goals

**Goals:**

- Keep everything players reach on the existing guest port and team link
  check. The canvas adds a namespace and no HTTP route, no upload, no new
  URL, and no widening of the CSP.
- Put the canvas rules (validation, caps, open/closed, undo, clear) in a
  Flask- and Socket.IO-free module, like `BuzzArbiter` in `buzzer.py`, so they
  can be unit tested.
- Never hold a team's drawings on `/game`, in `/api/v1/state`, or on the
  `/buzz` or `/soundboard` namespaces before that team is revealed.

**Non-Goals:**

- Final Jeopardy offline (decided: online only).
- A final round after round 1 of a two-round game. Only the last round's
  `final:` line is played.
- A server-enforced countdown. The host locks the answers, cued by the
  thinking music on the host's music control.
- Starting music automatically, or any change to the soundboard. The sound
  operator can play a Final Jeopardy track from `soundboard/` like any other.
- Handwriting recognition or a typed wager field. The host reads the wager.
- An eraser, shapes, or text tool. Undo and clear are enough.
- Moderating what teams draw. The host previews every drawing before
  revealing it.

## Decisions

### The final follows the last round

`/finish` keeps its round logic. Before the last round (`round < rounds`) it
ends the round as today, whatever the round file says. On the last round, it
starts the final round when `app.guest` is set and `is_final_question()` is
true, and otherwise ends the game. Since the final question is stored with
its round, only the last round's `final:` line can ever be played.

### The phase is game state, on `Game`

`Game` gains `final_phase`, a `FinalPhase` enum (`category`, `clue`,
`locked`) that is null outside the final round, and `final_team_id`, a
foreign key to the revealed `Team`. `Game.state` is `in_final` for the whole
round and `finished` at the end. These columns join the unreleased schema
v2, so `SCHEMA_VERSION` stays 2. The allowed
transitions are a pure function in `utils`
(`next_final_phase(current, requested) -> bool`), so the order is tested
without Flask.

*Alternative:* `State("final")` and `State("final-team")` keys. Rejected:
`State` holds UI flags as strings and is sent whole to the viewer, while the
phase decides what the server accepts and is typed.

### The final question is not a board cell

The final question stays a `Question` row with `final=True`, so its answers
score through `Answer` like any other. It is stored with null `row` and `col`
and score 0 instead of posing as cell `(0, 0)`. `_get_questions_status`
filters on `Question.final == False`, so no board payload sees it, and the
final question is read only through `get_final_question()`.

### The canvas is a guest page namespace of its own

A new `FinalPage(GuestPage)` in `ceopardy/guest/final.py` owns the `/final`
namespace. `GuestServer` registers it beside `BuzzersPage` and
`SoundboardPage`, and `app.guest.final` is how routes drive it. Its `urls` is
empty: it serves no page, and the buzzer page connects to it. On connect it
matches the token with `utils.match_buzzer_token` against the team tokens
only, applies the same per-team player cap, and joins the team's room on
`/final`. `revoke(tid)` disconnects that team's canvas players.
`/buzzers/links/<tid>` calls it next to `app.guest.buzzers.revoke(tid)`.

The buzzer page opens `/final` with the same token as `/buzz`. Socket.IO
clients share one Engine.IO connection per origin, so this is a namespace
handshake on the existing connection, not a second socket. The page connects
to `/final` on load and stays connected, so it learns when the round starts
from `final` events, and `BuzzersPage` is left unchanged. Host presence stays
the `/buzz` count.

*Alternative:* add canvas events to `BuzzersPage` on `/buzz`. It would reuse
the link check, cap, rooms and revocation as they are, but it would mix a
drawing protocol into the race code and its arbiter-held player list.

### Strokes are vectors of bounded integers, never images

A stroke segment is
`{canvas: "wager"|"answer", id: int, color: int, width: int, points: [x0, y0, x1, y1, ...]}`
on a fixed logical surface of 1200 × 800 (3:2), with palette and width
indices into fixed lists shared by server and page. Both the buzzer page and
the viewer redraw from these numbers with one shared module
(`frontend/src/canvas/strokes.ts`).

- *Why not PNG/data URLs:* an image upload means a large message on the
  internet-facing port, image parsing, and content the viewer would display
  without being able to check it. Bounded integers are trivially validated
  and can only ever render as lines.
- *Why a fixed logical surface:* phones are portrait and the viewer is
  landscape. The page letterboxes the 3:2 surface and scales it, so a drawing
  looks the same everywhere.

### Segments fit the guest server's 1 KiB message cap

The page sends the stroke in progress every ~50 ms as a segment of at most 32
points. `FinalPage` appends a segment to the stroke with the same `(sid, id)`
or starts a new one, then relays the validated segment to the team room with
`skip_sid` set to the sender. 32 points of 4-digit integers plus framing is
about 400 bytes, so `max_http_buffer_size` stays at 1024 for every guest
namespace.

*Alternative:* send whole strokes on pointer-up. Rejected: teammates would
not see a stroke until it is finished, and a long stroke would need a larger
cap on the whole guest server.

### The canvas board is in memory and saved at phase boundaries

A `CanvasBoard` (new `ceopardy/canvas.py`) owned by `FinalPage` keeps, per
`(tid, canvas)`, an ordered list of strokes with their owner sid. It enforces
the caps (32 points per segment, 20,000 points and 2,000 strokes per canvas)
and which canvas is open. It is saved to a new
`Drawing(team_id, canvas, strokes)` table, with a foreign key to `Team`, a
`Canvas` enum, strokes as JSON `Text`, and a unique `(team_id, canvas)`. It is
saved at two moments: the wager canvases when the clue is revealed, and the
answer canvases when the answers are locked.
`start_guest_server` loads saved drawings and the current phase into the page
before it starts listening.

*Alternative:* write to the database on every segment. Rejected: commits
would run from guest-server threads up to 20 times a second per player, and
the host and viewer only need drawings once they are locked.

### Undo removes the sender's own last stroke, across reconnects

The page makes a random player id once per tab, keeps it in
`sessionStorage` beside the token, and sends it in the `/final` handshake.
`FinalPage` validates it as a short opaque string and maps the sid to it.
Each stroke records that player id, and undo removes the most recent stroke
on the canvas with the sender's player id, so a dropped connection or a
reload does not orphan a player's strokes. The id is not a secret. A
teammate who forges another's id can only undo strokes they could already
clear, and the id never crosses teams because strokes are kept per team.

*Alternative:* own strokes by sid. Rejected: every reconnect, frequent on
phones, would leave the player unable to undo their earlier strokes.

### `/final` protocol

Server to page:

- `team {name}`, on connect and on rename, so the canvas can head itself.
- `final {phase, category}`, where `phase` is `null` outside the round. Sent
  on connect and on every phase change.
- `drawing {canvas, strokes}`, the team's full canvas. Sent on connect during
  the round, and on undo or clear.
- `stroke {canvas, id, color, width, points}`, a teammate's segment.
- `canvas-full {canvas}`, sent only to the sender.
- `revoked {}`, before a revocation disconnect.

Page to server: the handshake `auth {token, player}`, then `stroke`,
`undo {canvas}`, `clear {canvas}`. The payload
helpers live in `canvas.py`, next to the rules, as `buzzer.py`'s do for
`/buzz`. They are the only place these dictionaries are built. The clue text
and scores are never included.

### Host and viewer endpoints

On `/api/v1`:

- `POST /finish` ends round 1 of 2 as today. On the last round, it starts the
  final round when online with a final question, and ends the game otherwise.
  During the final round it ends the game from `locked`. Any other phase is a
  400.
- `POST /final/phase {phase}` moves to `clue` or `locked` and validates with
  `next_final_phase`.
- `POST /final/reveal {tid}` is accepted only in `locked`.
- `POST /final/judge {tid, response, wager}` stores an `Answer` on the final
  question with `score_attributed = wager`, replacing an earlier one.
- `GET /final/drawings` is host-only. Like `/buzzers/links` and
  `/soundboard/link`, the viewer never calls it, and it is excluded from the
  dev CORS rule in `ceopardy/__init__.py`.

On `/game`: `final {phase, category, clue?}` and
`final-reveal {tid, wager, answer}`. In `/api/v1/state`, a `final` object
carries the phase, category, the clue once revealed, the revealed tid and
only that team's drawings, and the judgments. This is what restores a
reloaded viewer.

### Wager bound uses the score before the final

`final_wager_max(score) = max(score, 0)`, a pure function in `utils`. The
score is the sum over every round played, without the final question's
answers, so re-judging does not move the bound.

`get_teams_score` and its copy `get_teams_score_by_tid` merge into one
`get_teams_score(include_final: bool = True) -> dict[str, int]` keyed by tid,
with teams that have no answer at 0. The routes and logs that want names map
tids to names with `get_teams_for_form`.

### Buzzers are closed for the whole round

Starting the final round closes the buzzers with `locked_out=[]`, as the end
of a round does. That ends the race, so no late buzz brings back a standing
or a close margin. `_set_buzzers` then refuses to open while `Game.state` is
`in_final`, so `/buzzers` and `/buzz` inherit the rule. The arbiter is
untouched, and the buzzer page keeps its `/buzz` connection for presence.

### Frontend placement

- **Buzzer page:** `BuzzerApp.vue` opens a second namespace socket,
  `io("/final", { auth: { token, player } })`, beside `/buzz`. It switches on
  `final.phase` between the existing button and a new `FinalCanvas.vue` in
  `frontend/src/buzzer/`, driven by pointer events and with palette, width,
  undo and clear controls. The page has no extra dependency and no inline
  styles or scripts that the CSP would block.
- **Host:** `HostView.vue` shows a new `HostFinalPanel.vue` in place of the
  board while `in_final`. The panel has the phase buttons, each team's
  drawings (fetched from `/final/drawings` from `locked` on), a Reveal button
  per team, and a judge form with right/wrong/none plus a wager bounded by
  `final_wager_max`. `onFinish` stays on `/host` when the final round starts,
  and its confirmation says the final round comes next.
- **Viewer:** a new `FinalOverlay.vue` shows the category, the clue, or the
  revealed team's drawings by phase.
- **Store:** new `final` state with getters in `stores/game.ts`, and types in
  `types.ts`.

## Risks / Trade-offs

- [Server restart during `category` or `clue` loses unsaved strokes] → The
  wager is saved at the clue reveal, and the answer phase is short. The host
  can ask teams to redraw. This is documented in the README.
- [A team draws something offensive and it reaches the stream] → The host
  previews every drawing from `locked` on, and only an explicit Reveal sends
  one to the viewer.
- [A modified client floods strokes] → Per-message point cap, per-canvas
  point and stroke caps, the 1 KiB message cap, and at most 16 players per
  team bound memory and relay fan-out. Per-IP rate limiting stays deferred, as
  in the buzzer plan.
- [A modified client connects to `/final` without `/buzz`] → It passes the
  same link check and cap on `/final` alone, so it gains nothing a teammate
  could not already do. Revocation disconnects both namespaces.
- [A Vite chunk shared with the main entry gets served on the guest port] →
  `allowed_files` already serves exactly the closure of the guest entries
  (`buzzer.html`, `soundboard.html`). `strokes.ts` holds nothing secret, and
  the existing test that host chunks return 404 keeps guarding the boundary.
- [Development databases made before this change lack the new columns] →
  Schema v2 has not been released, so they are not upgraded. Developers delete
  their `ceopardy.db` once. Released v1 databases already go through the
  move-aside path.
- [Resuming a finished game keeps the final answers in the score] → Resume
  returns to the last round (`in_round`) and clears `final_phase` and
  `final_team_id`. The final answers and saved drawings stay so a mis-click
  is recoverable.
  Finishing again restarts the final round at `category`, and the saved
  drawings are reloaded into the board. This is a judgment call recorded here
  rather than specified.

## Migration Plan

Schema v2 was introduced with two-round games and has not been released, so
the new `Game` columns, the null `row`/`col` of final questions and the
`drawing` table join v2 and `SCHEMA_VERSION` stays 2. A released (v1)
database is moved aside at startup as before. Round files do not change,
since `final:` is already parsed. Rolling back is a code revert.
