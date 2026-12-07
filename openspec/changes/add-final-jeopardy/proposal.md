# Proposal

## Why

Round files can already declare a `final: [category] clue` line, and the game
model has an `in_final` state, but nothing plays it: finishing the last round
of a game whose round file has a final question does nothing at all (the
`TODO` in `/finish`). Online events now give every team a secret buzzer link
on the guest port, the one listener built to face the internet
([#58](https://github.com/obilodeau/ceopardy/issues/58)). That is the missing
piece for a Final Jeopardy where remote teams write their team name, wager
and answer by hand.

## What Changes

- In online mode, the host finishes the last round (the only round of a
  one-round game, or round 2 of a two-round game) to enter the Final Jeopardy
  round instead of ending the game, when that round's file has a final
  question. Finishing round 1 of a two-round game still only ends the round,
  and round 1's `final:` line is never played.
- The round has four phases, which the host moves through from a new host
  page, `/host/final`:
  1. **Final category revealed.** The viewer and every team's page show the
     category. Teams write their wager and their team name. The host watches
     every team's canvases live to see when everyone is ready, and types each
     wager amount as they read it.
  2. **Wagers locked in.** The wager and name canvases are closed. The host
     finishes typing the wagers.
  3. **Clue revealed and answered.** The viewer shows the clue and teams write
     their answer.
  4. **Reveals and scoring.** The answer canvases are closed. The host reveals
     the teams from the lowest score to the highest. For each team, the
     viewer shows its answer as drawn, the host judges it, then the viewer
     shows its wager as drawn and the score changes.
- The host page shows each team's name, wager and answer canvases live, a
  wager input box, the judgment, the scores, and which teams are done. It controls the phase, the
  waiting music, and what the viewer shows. It suggests the reveal order and
  steps through it with one button. Any wager or judgment can be corrected at
  any time, a phase can be reopened when that is still fair, and a reveal
  shown by mistake can be taken back.
- Each team's buzzer page turns into a canvas for the round, reached through
  the same secret link and guest port as the buzzer. It shows three canvases:
  a small team-name canvas and a wager canvas, open during the category
  phase, and an answer canvas, open during the clue phase. Canvases are
  white ink on blue, like the TV final. All players on a team share one live
  drawing. Each player can undo their own strokes back to the first, and
  clear a canvas after a confirmation. A "We're done" toggle tells the host
  the team is ready.
- The host can cover any part of any team's drawing with a rectangle that the
  viewer heavily pixelates, for content not fit for the stream, and can
  remove it again.
- The waiting music is the existing optional `thinking-music.wav`, which
  cannot be committed for licensing reasons. The host page toggles it in
  every phase and says when the file is missing.
- Unlike the TV rules, teams with zero or a negative score play the final.
  As for a Daily Double, a team may wager from 0 up to its score or the
  board's top clue value, whichever is higher.
- The host reads each wager and types the amount. There is no handwriting
  recognition and no new dependency.
- No drawing reaches the viewer, another team, or the soundboard page before
  the host shows it. A team's final result counts in the scores everyone
  sees only once its wager has been shown.
- Offline (no `--online`), finishing the last round ends the game whether or
  not its round file has a final question. This fixes the current no-op.
- The README documents the Final Jeopardy flow, the `final:` line in round
  files, and which round's final is played in a two-round game.

## Capabilities

### New Capabilities

- `final-jeopardy`: The Final Jeopardy round. It covers how the round starts
  after the last round, the four phases, the host's final page, what the
  viewer shows and when, wager bounds, judging, the reveal order, scoring,
  corrections and how the game ends.
- `player-canvas`: The shared drawing surfaces players reach through their
  team's buzzer link. It covers the name, wager and answer canvases, who may
  draw and when, how strokes are shared within a team and streamed to the
  host, size limits, and what the page may receive.

### Modified Capabilities

- `remote-buzzers`: the buzzer page shows the canvases instead of the button
  during the final round, and may also receive the final phase, the category
  and its own team's drawings.
- `game-rounds`: finishing the last round starts the final round instead of
  ending the game when online with a final question.
- `game-sound`: the host's final page also controls the waiting music, and
  the host can see whether its file is installed.

## Impact

- **Backend**: `ceopardy/api/routes.py` (`/finish` and new final-round
  endpoints), `ceopardy/controller.py` (final state, wagers, judging, the
  public score, and the two duplicate team-score functions merged into one),
  `ceopardy/model.py` (final phase and display on `Game`, and new `drawing`,
  `final_entry` and `redaction` tables), a new `ceopardy/guest/final.py` with a
  `FinalPage` on its own `/final` namespace on the guest server, a host-only
  `/final-host` namespace on the main server for live drawings, and
  `start_guest_server` in `ceopardy/__init__.py`. Drawing validation and the
  phase and display rules go in Flask- and Socket.IO-free modules so they can
  be unit tested.
- **Frontend**: the buzzer page (`frontend/src/buzzer/`) gains a canvas mode,
  the host gains a `/host/final` page, and the viewer gains category, clue,
  per-team answer and wager screens. Stroke rendering is shared by the buzzer
  page, the host page and the viewer.
- **Protocol**: a new `/final` namespace on the guest port (players), a new
  `/final-host` namespace on the main port (host page only), and new events on
  `/game` (host and viewer). Strokes are sent in small segments, so the guest
  server's 1 KiB message cap stays as is. `/buzz` and `/soundboard` are
  unchanged.
- **Database**: changes to schema v2, which has not been released, so the
  version stays 2. Development databases made before this change must be
  deleted once.
- **Docs**: the README's round-file, two-round, online and sound sections, and
  `ceopardy/static/sounds/README.adoc`.
- **No new dependencies.**
