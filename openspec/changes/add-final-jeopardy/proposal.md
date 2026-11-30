# Proposal

## Why

Round files can already declare a `final: [category] clue` line, and the game
model has an `in_final` state, but nothing plays it: finishing the last round
of a game whose round file has a final question does nothing at all (the
`TODO` in `/finish`). Online events now give every team a secret buzzer link
on the guest port, the one listener built to face the internet
([#58](https://github.com/obilodeau/ceopardy/issues/58)). That is the missing
piece for a Final Jeopardy where remote teams write their wager and answer by
hand.

## What Changes

- In online mode, finishing the last round (the only round of a one-round
  game, or round 2 of a two-round game) starts a Final Jeopardy round instead
  of ending the game, when that round's file has a final question. Finishing
  round 1 of a two-round game still only ends the round, and round 1's
  `final:` line is never played. The host steps the final round through: show
  the category, reveal the clue, lock the answers, reveal each team's wager
  and answer in turn and judge it, then end the game.
- Each team's buzzer page turns into a paint canvas for the round, reached
  through the same secret link and guest port as the buzzer, under the same
  security headers. The canvas has its own namespace on the guest server,
  which checks the same team link. All players on a team share one live
  canvas. There are two canvases per team: a wager canvas, open while the
  category is shown and locked when the clue is revealed, and an answer
  canvas, open from the clue reveal until the host locks answers.
- The wager is written by hand; the host reads it and types the amount when
  judging. The amount is bounded by the team's score from every round before
  the final, never below zero.
- Drawings stay secret until the host reveals that team: the viewer (the
  screen-shared tab), the other teams and the soundboard page never receive
  them before then. The soundboard and its link are otherwise unchanged.
- The final result is scored like a Daily Double: plus or minus the wager.
- Offline (no `--online`), finishing the last round ends the game whether or
  not its round file has a final question. This fixes the current no-op.
- The README documents the Final Jeopardy flow, the `final:` line in round
  files, and which round's final is played in a two-round game.

## Capabilities

### New Capabilities

- `final-jeopardy`: The Final Jeopardy round. It covers how the round starts
  after the last round and the host-driven phases, what the viewer shows in
  each phase, wager bounds, scoring, and how the game ends.
- `player-canvas`: The shared drawing surface players reach through their
  team's buzzer link. It covers who may draw and when, how strokes are
  shared within a team, size limits, and what the canvas may receive.

### Modified Capabilities

- `remote-buzzers`: the buzzer page shows the canvas instead of the button
  during the final round, and may also receive the final phase, the category
  and its own team's drawings.
- `game-rounds`: finishing the last round starts the final round instead of
  ending the game when online with a final question.

## Impact

- **Backend**: `ceopardy/api/routes.py` (`/finish` and new final-round
  endpoints), `ceopardy/controller.py` (final state, judging, and the two duplicate
team-score functions merged into one),
  `ceopardy/model.py` (a new table for team drawings), a new
  `ceopardy/guest/final.py` with a `FinalPage` on its own `/final` namespace,
  registered in `GuestServer` beside the buzzers and the soundboard, and
  `start_guest_server` in `ceopardy/__init__.py`, which also gets the CORS
  exclusion for the host-only drawings endpoint. Drawing validation goes in a
  new Flask- and Socket.IO-free `ceopardy/canvas.py` so it can be unit tested.
- **Frontend**: the buzzer page (`frontend/src/buzzer/`) gains a canvas mode,
  the host view gains a Final Jeopardy panel, and the viewer gains category,
  clue and per-team reveal screens. Stroke rendering is shared by the buzzer
  page and the viewer.
- **Protocol**: a new `/final` namespace on the guest port (players), and new
  events on `/game` (host and viewer). Strokes are sent in small segments, so
  the guest server's 1 KiB message cap stays as is. `/buzz` and `/soundboard`
  are unchanged.
- **Database**: changes to schema v2, which has not been released, so the
  version stays 2. `Game` gains the final phase and revealed team, final
  questions stop posing as board cell `(0, 0)`, and a new `drawing` table
  holds team drawings. Development databases made before this change must be
  deleted once.
- **Docs**: the README's round-file, two-round and online sections.
- **No new dependencies.**
