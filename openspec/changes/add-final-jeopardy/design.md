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
  python-socketio server on `127.0.0.1:5001` (`--guest-port`), in its own
  thread of the same process, with a strict CSP, origin checks and
  `max_http_buffer_size=1024` for every namespace. It serves only the
  manifest closure of each `GuestPage`'s Vite entry: `BuzzersPage` (`/buzz`)
  and `SoundboardPage` (`/soundboard`). `app.guest is not None` is how the
  main app knows it is online. `start_guest_server` in `ceopardy/__init__.py`
  wires each page to the controller through app-context callbacks.
- `BuzzersPage` checks the token with `utils.match_buzzer_token`, caps
  players per team, puts each player in a room named after its tid, and
  disconnects a team's players when its link is replaced (`revoke`).
- The main app's Flask-SocketIO server runs in threading mode. Host and viewer
  share the `/game` namespace and receive the same broadcasts. Host-only data
  (`/buzzers/links`, `/soundboard/link`) is fetched over HTTP, and those
  routes are kept out of the dev CORS rule.
- The waiting music is the `thinking` sound (`thinking-music.wav`, not in the
  repository for licensing reasons). It is stateful: its on/off flag is
  persisted in `State` and every client follows it. Missing sound files fail
  silently.
- A Daily Double wager is bounded by
  `get_dailydouble_waiger_range(tid)`: up to the team's score or
  `get_dailydouble_waiger_max_min()` (the board's top clue value), whichever
  is higher.
- Team scores are sums of `response × score_attributed` over every round,
  computed twice: `get_teams_score` (by name) and a copy marked "TODO
  remove", `get_teams_score_by_tid`.
- The board payloads (`_questions_payload`) iterate every question of the
  current round, so the last round's final question leaks in as `c0q0`.
- `resume_game` puts a finished game back `in_round` so the host can fix a
  mistake.
- Schema v2 has not been released, so this change changes v2 where the model
  calls for it rather than working around `create_all()`.

## Goals / Non-Goals

**Goals:**

- A smooth host flow: one page, one obvious next step, and every input
  correctable until the game ends (and after, through resume).
- Keep everything players reach on the existing guest port and team link
  check. The canvas adds a namespace and no HTTP route, no upload, no new
  URL, and no widening of the CSP.
- Put the canvas rules, the phase transitions, the display rules and the
  reveal order in Flask- and Socket.IO-free code, so they can be unit tested.
- Never send a team's drawings to the viewer, another team or the soundboard
  before the host shows them, and never let a team's final result change the
  public scores before its wager is shown.

**Non-Goals:**

- Final Jeopardy offline (decided: online only).
- A final round after round 1 of a two-round game.
- A server-enforced countdown. The host closes each phase, cued by the music.
- Starting or stopping music automatically on a phase change. The music
  toggle sits next to the phase controls.
- A separate final track. The existing waiting music is reused.
- Handwriting recognition (OCR) or a typed wager field for players. The host
  reads the wager and types it.
- Replacing the viewer's typed team names with handwritten ones outside the
  final round. That needs the name written before the buzzer is used and is
  tracked in [#80](https://github.com/obilodeau/ceopardy/issues/80).
- Colors, an eraser, shapes, or a text tool. White ink, undo and clear are
  enough.
- Moderating by removing strokes. The host covers content with a pixelation
  rectangle instead, which leaves the team's drawing untouched.

## Decisions

### The final follows the last round

`/finish` keeps its round logic. Before the last round (`round < rounds`) it
ends the round as today, whatever the round file says. On the last round, it
starts the final round when `app.guest` is set and `is_final_question()` is
true, and otherwise ends the game. Since the final question is stored with
its round, only the last round's `final:` line can ever be played.

### Four phases, a few allowed steps back

`Game` gains `final_phase`, a `FinalPhase` enum, null outside the round:

| Phase      | Spec name                    | Name + wager canvases | Answer canvas |
| ---------- | ---------------------------- | --------------------- | ------------- |
| `category` | Final category revealed      | open                  | hidden        |
| `wagers`   | Wagers locked in             | read-only             | hidden        |
| `clue`     | Clue revealed and answered   | read-only             | open          |
| `reveal`   | Reveals and scoring          | read-only             | read-only     |

`Game.state` is `in_final` for the whole round and `finished` after it.
Forward moves are `category → wagers → clue → reveal`, then `/finish` ends
the game from `reveal`. Two moves back are allowed, because a host can lock
too early and fixing it is still fair:

- `wagers → category` (reopen wagers), only before the clue is revealed.
- `reveal → clue` (reopen answers), only while no team's answer has been
  shown.

Every other move is rejected. The rule is a pure function in `utils`,
`final_phase_allowed(current, requested, answer_shown: bool) -> bool`.

*Alternative:* `State("final")` keys. Rejected: `State` holds UI flags as
strings and is sent whole to the viewer, while the phase decides what the
server accepts and is typed.

### What the viewer shows is chosen by the host

The phase decides what players can do. What the public sees is a separate
choice, `Game.final_display` (a `FinalDisplay` enum) and `Game.final_team_id`:

| Display    | Allowed                                    | Viewer shows                                  |
| ---------- | ------------------------------------------ | --------------------------------------------- |
| `category` | any phase                                  | "Final Jeopardy" and the category             |
| `clue`     | `clue` and `reveal`                        | the category and the clue                     |
| `answer`   | `reveal`                                   | the team's name drawing and answer drawing    |
| `wager`    | `reveal`, after the team's answer is shown, with its wager and judgment entered | the name, answer and wager drawings, and the team's score |
| `scores`   | any phase                                  | the scoreboard                                |

Entering the round shows `category`, and revealing the clue shows `clue`, so
the usual flow needs no extra click. Every other change is the host's. The
rule is a pure function, `final_display_allowed(phase, display, entry) ->
bool`. Showing a team's answer or wager sets `answer_shown` or `wager_shown`
on its entry. Those flags are what release its drawings to the viewer and its
result to the public score. A per-team **Take back** clears both flags, for a
team shown by mistake.

When a team's name canvas is empty, the viewer shows its typed name instead.

### The final question is not a board cell

The final question stays a `Question` row with `final=True`, stored with null
`row` and `col` and score 0 instead of posing as cell `(0, 0)`.
`_get_questions_status` filters on `Question.final == False`, so no board
payload sees it, and it is read only through `get_final_question()`.

### Wagers and judgments live in `FinalEntry`, not `Answer`

A new `FinalEntry(team_id unique, wager: int | null, response: int | null,
answer_shown: bool, wager_shown: bool)` row per team holds the host's input.
`Answer` is not used for the final, because the wager is typed long before
the judgment and both must be editable independently.

- The wager can be entered from the `category` phase on, while the music
  plays, and changed until the game ends. Clearing it is allowed.
- The judgment (right `1`, wrong `-1`, not attempted `0`) can be entered from
  `reveal` on and changed until the game ends.
- The bound is `final_wager_range(score, top_value) -> (0, max(score,
  top_value))`, a pure function in `utils`, with `score` the team's score
  before the final and `top_value` from `get_dailydouble_waiger_max_min()`.
  Negative and zero scores play. The minimum is 0, not
  `DAILYDOUBLE_WAIGER_MIN`, because a final wager of 0 is a normal choice.

### One score function, public or projected

`get_teams_score` and its copy `get_teams_score_by_tid` merge into one
`get_teams_score(final: FinalScore = FinalScore.public) -> dict[str, int]`
keyed by tid, with teams that have no answer at 0:

- `none`: board answers only. This is the score before the final, used for
  the wager bound and the reveal order, so re-judging never moves either.
- `public`: plus `response × wager` for every entry with `wager_shown` and
  both values set. This is what the viewer and the team panels show.
- `projected`: plus every entry with both values set, shown only on the host
  page.

Routes and logs that want names map tids with `get_teams_for_form`.

### Reveal order: lowest score first, one button

`final_reveal_order(scores: dict[str, int], tids: list[str]) -> list[str]`
sorts by the score before the final, ascending, ties in team order. The host
page lists the teams in that order and has one **Next** button whose label
names the step: "Show Team 2's answer", then "Show Team 2's wager" once Team 2
is judged and has a wager, then the next team, then "Show scores", then "End
game". Each team tile also has its own Show answer / Show wager buttons, so
the host can go out of order.

### The canvas is a guest page namespace of its own

A new `FinalPage(GuestPage)` in `ceopardy/guest/final.py` owns the `/final`
namespace on the guest server. Its `urls` is empty: it serves no page, and the
buzzer page connects to it. On connect it matches the token with
`utils.match_buzzer_token` against the team tokens only, applies the same
per-team player cap, and joins the team's room. `revoke(tid)` disconnects
that team's canvas players, called next to `app.guest.buzzers.revoke(tid)`.

The buzzer page opens `/final` with the same token as `/buzz`. Socket.IO
clients share one Engine.IO connection per origin, so this is a namespace
handshake on the existing connection. The page connects on load and learns
when the round starts from `final` events, so `BuzzersPage` is unchanged.

### Three canvases per team, vectors of bounded integers

Each team has a `name` canvas on a 1200 × 300 surface (4:1) and a `wager`
and an `answer` canvas on 1200 × 800 (3:2). The name canvas is smaller
because it holds one line and sits above the wager. Every canvas is drawn in
white ink on the blue of the board's clue boxes (`#0001a1`), the look of the
TV final, so a drawing shown on the viewer blends into the box around it. A stroke
segment is

`{canvas: "name"|"wager"|"answer", id: int, width: int, points: [x0, y0, x1, y1, ...]}`

with `width` an index into a fixed list of three pen sizes shared by server
and page. There is no color: the ink is always white. The buzzer page, the
host page and the viewer redraw from these numbers with one shared module
(`frontend/src/canvas/strokes.ts`), letterboxing each surface so a drawing
looks the same everywhere.

- *Why not PNG/data URLs:* an image upload means a large message on the
  internet-facing port, image parsing, and content the viewer would display
  without being able to check it. Bounded integers are trivially validated
  and can only ever render as lines.

### No drawing library

Libraries were considered for the canvas, and none earns a place:

- *Full canvas libraries (Fabric.js, Konva):* tens of kilobytes on the
  internet-facing page, an object model of their own, and JSON or bitmap
  export that would need translating into the validated wire format anyway.
- *Signature pads (`signature_pad`):* close in spirit, but they own the
  stroke data and emit bitmaps or their own point format, and they have no
  notion of a stroke streamed in segments or a stroke drawn by someone else.
- *`perfect-freehand`:* small, dependency-free and deterministic, and would
  give nicer ink. It is the one worth adding later if plain lines look poor.
  Not now, because it changes nothing about correctness and every
  dependency in the guest bundle is served on the internet-facing port.

What the page needs is pointer capture, Canvas 2D `lineTo` with round caps
and joins, and midpoint quadratic smoothing: a few dozen lines in
`strokes.ts`.

### Undo walks back the player's strokes, clear asks first

Undo removes the sender's most recent remaining stroke on that canvas.
Pressed again, it removes the one before, until the player has none left:
there is no undo depth limit. It never removes a teammate's stroke, so two
players writing at once do not undo each other. Clear empties the canvas for
the whole team, so the page asks "Clear the wager for your whole team?"
first, with a dialog built in the page (no inline script, so the CSP holds)
rather than `window.confirm`, which some phone browsers suppress.

### Teams say when they are done

Each team has a "We're done" toggle for the stage that is open: the name and
wager in `category`, the answer in `clue`. Any teammate can set or clear it,
and every teammate sees it. The host's tile shows it, and the phase bar
counts it ("3 of 4 teams done") next to Lock wagers or Lock answers. It is
advisory: the host still locks, and drawing after "done" is allowed and does
not clear it. Reopening a stage clears its flags, since the host reopened it
for a reason. The flags live in `CanvasBoard`, in memory only, as they only
matter while a stage is open.

### Host covers content with pixelation rectangles

The host can draw rectangles over any canvas of any team on the final page,
at any time in the round. Each rectangle is a `Redaction(id, team_id, canvas,
x, y, w, h)` row in the canvas's logical coordinates, validated by a pure
`redaction_valid(canvas, x, y, w, h) -> bool` (inside the surface, at least
20 units a side) with at most 20 per canvas. A **Cover all** button adds one
rectangle over the whole canvas.

On the viewer, `strokes.ts` renders the drawing, then pixelates each
rectangle with blocks of 60 logical units (one twentieth of the canvas
width): it downsamples the region and redraws it with smoothing off. At that
size a word becomes a few blue and pale squares. On the host page the
rectangles are outlined and pixelated the same way, and holding **Peek**
shows the original, so the host can decide whether to keep or remove a
rectangle. Players never see redactions.

The viewer still receives the strokes under a rectangle, since it renders
them before pixelating. The viewer is the host's own localhost tab, and
only its pixels reach the stream. Clipping strokes on the server was
rejected because a cut stroke would read as a different drawing rather than
an obviously covered one.

### Segments fit the guest server's 1 KiB message cap

The page sends the stroke in progress every ~50 ms as a segment of at most 32
points. `FinalPage` appends it to the stroke with the same `(player, id)` or
starts a new one, relays it to the team room with `skip_sid` set to the
sender, and passes it to the host relay. 32 points of 4-digit integers plus
framing is about 400 bytes, so `max_http_buffer_size` stays at 1024.

### The host watches live on a host-only namespace

The host must see every canvas while teams write, to tell when they are
ready, read wagers early, and spot anything not fit for the stream. The
viewer must not receive them. Host and viewer share `/game`, so live
drawings go on a new `/final-host` namespace on the main server, which only
the `/host/final` page connects to. Like `/buzzers/links`, this is a
host-only channel by convention on the localhost-only main port, not an
authentication boundary.

`FinalPage` takes a `host_relay` callback, built in `start_guest_server`,
that emits on `/final-host` through the main app's Flask-SocketIO, which is
safe from the guest thread in threading mode. Events:

- `drawings {tid: {name, wager, answer}}`, every team's full canvases, sent
  on connect.
- `stroke {tid, canvas, id, width, points}`, a validated segment.
- `drawing {tid, canvas, strokes}`, on undo or clear.
- `players {tid: count}`, on every `/final` connect and disconnect, so the
  host sees which teams are on.
- `done {tid, stage, done}`, on every change, and `done-flags {tid: {stage:
  done}}` on connect.

`CanvasBoard` takes a lock, since the host's connect handler reads it from a
main-server thread.

### The canvas board is in memory and saved at phase boundaries

A `CanvasBoard` (new `ceopardy/canvas.py`) owned by `FinalPage` keeps, per
`(tid, canvas)`, an ordered list of strokes with their owner player id. It
enforces the caps (32 points per segment, 20,000 points and 2,000 strokes per
canvas) and which canvases are open. It is saved to a new
`Drawing(team_id, canvas, strokes)` table (JSON `Text`, unique on
`(team_id, canvas)`) when the wagers are locked (name and wager) and when the
answers are locked (answer). Reopening a phase reopens the in-memory
canvases. `start_guest_server` loads saved drawings and the phase into the
page before it listens.

*Alternative:* write to the database on every segment. Rejected: commits
would run from guest-server threads up to 20 times a second per player.

### Undo follows the player across reconnects

The page makes a random player id once per tab, keeps it in
`sessionStorage` beside the token, and sends it in the `/final` handshake.
Each stroke records it, and undo removes the most recent stroke on that
canvas with the sender's player id, so a reload does not orphan a player's
strokes. The id is not a secret: a teammate who forges it can only undo
strokes they could already clear.

### `/final` protocol

Server to page:

- `team {name}`, on connect and on rename.
- `final {phase, category}`, where `phase` is `null` outside the round. Sent
  on connect and on every phase change.
- `drawing {canvas, strokes}`, the team's full canvas. Sent for every canvas
  on connect during the round, and on undo or clear.
- `stroke {canvas, id, width, points}`, a teammate's segment.
- `done {stage, done}`, the team's "We're done" flag for `wager` or
  `answer`. Sent on connect and on every change.
- `canvas-full {canvas}`, sent only to the sender.
- `revoked {}`, before a revocation disconnect.

Page to server: the handshake `auth {token, player}`, then `stroke`,
`undo {canvas}`, `clear {canvas}`, `done {stage, done}`. A `done` for a stage
that is not open is dropped. The payload helpers live in `canvas.py` and
are the only place these dictionaries are built. The clue, scores, wagers
typed by the host and judgments are never included.

### Host and viewer endpoints

On `/api/v1`:

- `POST /finish` ends round 1 of 2 as today. On the last round, it starts the
  final round when online with a final question, and ends the game otherwise.
  During the final round it ends the game from `reveal`, and is a 400 in any
  other phase.
- `POST /final/phase {phase}`, checked with `final_phase_allowed`.
- `POST /final/display {display, tid?}`, checked with
  `final_display_allowed`.
- `POST /final/takeback {tid}` clears a team's shown flags.
- `POST /final/wager {tid, amount | null}`, checked with `final_wager_range`.
- `POST /final/judge {tid, response | null}`, from `reveal` on.
- `POST /final/redactions {tid, canvas, x, y, w, h}` and
  `DELETE /final/redactions/<id>`, at any time in the round.
- `GET /final/host`, host-only and excluded from dev CORS: every entry, the
  score before the final, the wager range, the projected score, the reveal
  order, the redactions, whether the waiting music file is installed, and the
  saved drawings.

On `/game`, every accepted final-round change emits three things: `final`,
the whole public final object; `final-host-changed {}`, with no data since
the viewer receives it too, which tells every host final page to refetch
`/final/host`; and the usual `board-update` with the public scores. The
public final object, also in `/api/v1/state` as `final`, holds the phase,
display, displayed team, category, the clue from `clue` on, and under `shown`
only the shown teams' drawings, redactions and shown wager amounts. Sending
it whole keeps the viewer's reload and live paths the same. The state also
gains `final_next`, a boolean saying whether finishing this round starts a
final round, so the host's confirmation can say so without the category.

The host page receives live drawings from `/final-host`.

### The host page

`/host/final` is a new route with its own view, `HostFinalView.vue`. The
router sends `/host` there while `in_final`, and sends `/host/final` back to
`/host` otherwise, so a reload or a second host tab lands on the right page.
Finishing the last round with a final question navigates straight to it.

From top to bottom:

1. **Phase bar.** The four phases as steps, the current one highlighted. One
   primary button for the next move ("Lock wagers", "Reveal clue", "Lock
   answers", "End game"), and a secondary one for the allowed step back
   ("Reopen wagers", "Reopen answers"). While a stage is open, the bar counts
   the teams that are done. The waiting music toggle sits next to them,
   marked unavailable when `thinking-music.wav` is missing; the host runs it
   by hand, cued by eye contact. Destructive moves (Lock answers, End game)
   ask for confirmation.
2. **On screen.** What the viewer shows now, and buttons for the allowed
   displays: Category, Clue, Scores. The **Next** reveal button lives here.
3. **Teams**, in reveal order. Each tile's header holds the name canvas as a
   thumbnail, the typed name in small type, the number of connected players
   and its "done" badge. Below it, the score before the final and the live
   wager and answer canvases side by side, the largest things on the tile. Below them: the
   wager input (with its range, saved on Enter or when the field loses
   focus, rejected values shown inline), right / wrong / not attempted, the
   projected score, Show answer / Show wager, and Take back. A badge says
   what of this team the viewer has seen.

The page reuses the board's palette, shared as CSS variables in `main.css`:
dark and medium browns for the page and panels, cream text and outlined
buttons, gold for the primary action and anything on screen, and the board
blue for the current phase.

Clicking a canvas enlarges it, so the host can read a messy wager. The
enlarged view is where the host covers content: drag to add a pixelation
rectangle, click one to remove it, **Cover all**, and hold **Peek** to see
under the rectangles.

### Buzzers are closed for the whole round

Starting the final round closes the buzzers with `locked_out=[]`, as the end
of a round does. `_set_buzzers` then refuses to open while `in_final`, so
`/buzzers` and `/buzz` inherit the rule. The buzzer page keeps its `/buzz`
connection for presence.

### Resume returns to the reveal phase

`resume_game` on a game that ended after a final round puts it back
`in_final` in `reveal`, with the entries and saved drawings intact, so a
wrong judgment found after the end can still be fixed. Other games resume
`in_round` as today.

### Frontend placement

- **Buzzer page:** `BuzzerApp.vue` opens `io("/final", { auth: { token,
  player } })` beside `/buzz` and switches on `final.phase` between the
  button and a new `FinalCanvas.vue`. In `category` it shows the category,
  the name canvas above the wager canvas, with pen size, Undo, Clear and
  We're done. Later phases show the canvases read-only with a line saying
  what is happening ("Wagers are locked. Watch the screen for the clue.").
  From `clue` on, the name and wager shrink to a read-only strip at the top
  and the answer takes the rest. The page is one screen high and sizes each
  canvas with container query units to the space left, so nothing scrolls on
  a tablet in either orientation.
- **Host:** `HostFinalView.vue` and its tile component, fed by the store and
  the `/final-host` socket. `onFinish` in `HostView.vue` says the final round
  comes next when it does.
- **Viewer:** a new `FinalOverlay.vue` renders `final.display` over the
  whole board, the categories row included, down to the team panels, which
  stay in view.
- **Store:** new `final` state with getters in `stores/game.ts`, and types in
  `types.ts`.

## Risks / Trade-offs

- [Server restart during `category` or `clue` loses unsaved strokes] → The
  name and wager are saved when wagers lock, and the answer phase is short.
  The host can reopen the phase and ask teams to redraw. Documented in the
  README.
- [A team draws something offensive] → The host sees every canvas live, can
  cover any part of it with a pixelation rectangle before or after showing
  it, and only an explicit Show sends it to the viewer.
- [A pixelation block still hints at the content] → Blocks are one twentieth
  of the canvas width on a two-color drawing, so what remains is a few pale
  squares. Cover all is one click when in doubt.
- [A modified client floods strokes] → Per-message point cap, per-canvas
  point and stroke caps, the 1 KiB message cap, and at most 16 players per
  team bound memory and relay fan-out, including the host relay.
- [Live strokes to the host add load on the main server] → At 20 segments a
  second per drawing player and a few dozen players, this is a few hundred
  small messages a second on localhost.
- [The host forgets to type a wager] → Show wager is disabled until the
  team has a wager and a judgment, and the Next button says what is missing.
- [A Vite chunk shared with the main entry gets served on the guest port] →
  `allowed_files` serves exactly the closure of the guest entries, and the
  existing test that host chunks return 404 keeps guarding the boundary.
- [Development databases made before this change lack the new columns] →
  Schema v2 is unreleased. Developers delete their `ceopardy.db` once.

## Migration Plan

Schema v2 has not been released, so the new `Game` columns, the null
`row`/`col` of final questions and the `drawing`, `final_entry` and
`redaction` tables join v2 and `SCHEMA_VERSION` stays 2. A released (v1)
database is moved aside at startup as before. Round files do not change.
Rolling back is a code revert.
