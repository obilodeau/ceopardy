# Tasks

## 1. Pure rules

- [ ] 1.1 Add `next_final_phase(current, requested) -> bool` and `final_wager_max(score) -> int` to `ceopardy/utils.py`, with type hints. Verify with new cases in `tests/test_utils.py`: every allowed transition, skipping and going backwards rejected, and the bound for positive, zero and negative scores. `make test` passes.
- [ ] 1.2 Create `ceopardy/canvas.py` with `CanvasBoard`: per `(tid, canvas)` stroke lists with an owner player id, `open(canvas)` and `close_all()`, `add_segment`, `undo`, `clear`, `strokes`, `load` and `snapshot`, a player-id validator, and the `/final` payload helpers (`team_payload`, `final_payload`, `drawing_payload`, `stroke_payload`, `canvas_full_payload`, `revoked_payload`). It holds the shared palette and width lists and the caps (32 points per segment, 20,000 points and 2,000 strokes per canvas, a 1200 × 800 surface). Verify that the module imports no Flask or Socket.IO.
- [ ] 1.3 Add `tests/test_canvas.py` covering: valid segments appended to the right stroke, segments to a closed canvas dropped, out-of-range, non-integer, boolean and NaN coordinates dropped, unknown color or width dropped, odd-length point lists dropped, the point and stroke caps reported as full, undo removing only the sender's last stroke by player id (including after the same player id reconnects with a new sid), clear emptying the canvas, teams isolated from each other, malformed player ids refused, and `snapshot`/`load` round-tripping. `make test` passes.

## 2. Data and controller

- [ ] 2.1 In `ceopardy/model.py`, keeping `SCHEMA_VERSION` at 2 (unreleased), add a `FinalPhase` enum, and add `final_phase` (nullable) and `final_team_id` (nullable foreign key to `Team`) to `Game`. Add a `Canvas` enum and a `Drawing(team_id, canvas, strokes)` model (strokes as JSON `Text`, unique on `(team_id, canvas)`). In `_load_round`, store the final question with null `row` and `col`. Verify that a fresh database has the new columns and the `drawing` table (`sqlite3 ceopardy.db .schema`), and that a v1 database is still moved aside.
- [ ] 2.2 In `ceopardy/controller.py`, merge `get_teams_score` and `get_teams_score_by_tid` into one `get_teams_score(include_final: bool = True) -> dict[str, int]` keyed by tid, and move its callers in the controller and `ceopardy/api/routes.py` onto it, mapping to names with `get_teams_for_form` where they need names.
- [ ] 2.3 Add `get_final_question`, `start_final`, `set_final_phase`, `reveal_final_team`, `answer_final(tid, response, wager)` (bounded by `final_wager_max` on `get_teams_score(include_final=False)`, replacing an earlier judgment), `get_final_judgments`, `save_drawings` and `load_drawings`. `resume_game` clears `final_phase` and `final_team_id`. Verify by exercising them through the API in 3.4.
- [ ] 2.4 Filter `Question.final == False` in `_get_questions_status`. Verify that `GET /api/v1/state` on a round with a `final:` line has no `c0q0` key in `questions` and does not contain the final category or clue.

## 3. Host API

- [ ] 3.1 Rework `POST /finish` in `ceopardy/api/routes.py`. It keeps ending round 1 of a two-round game. On the last round it starts the final round when `app.guest` is set and `is_final_question()` is true, and ends the game otherwise. During the final round it ends the game from `locked`, and returns 400 in any other phase. Starting closes the buzzers with `locked_out=[]`, clears the clue and Daily Double, emits `final` on `/game` and calls `app.guest.final.set_final`.
- [ ] 3.2 Add `POST /final/phase`, `POST /final/reveal`, `POST /final/judge` and `GET /final/drawings`. Add `final/drawings` to the CORS exclusion in `ceopardy/__init__.py` next to `buzzers/links` and `soundboard/link`. The clue reveal saves the wager canvases, and the lock saves the answer canvases. A reveal emits `final-reveal` with only that team's drawings, and a judgment emits a board update. `POST /buzzers/links/<tid>` also calls `app.guest.final.revoke(tid)`, and a team rename also calls `app.guest.final.rename`.
- [ ] 3.3 Add the `final` object to `_full_state_payload`, containing the phase, category, the clue only from `clue` on, the revealed tid with only that team's drawings, and the judgments. Make `_set_buzzers` refuse to open while `in_final`, so `/buzzers` with `open` returns a failure.
- [ ] 3.4 Verify 2.2–3.3 end to end with `curl` against `CEOPARDY_ONLINE=1 make run`, with a two-round game whose round 1 and round 2 files both have a `final:` line. Check that finishing round 1 only ends the round, finishing round 2 starts the final with round 2's category, phase skips return 400, a wager above the score summed over both rounds is rejected, re-judging replaces the score, `/api/v1/state` holds no unrevealed team's strokes, a restart in `locked` restores the phase and revealed team, and offline `/finish` on the last round ends the game.

## 4. Guest server

- [ ] 4.1 Add `ceopardy/guest/final.py` with `FinalPage(GuestPage)` on the `/final` namespace, with empty `urls`, owning a `CanvasBoard`. On connect it matches the token against the team tokens with `utils.match_buzzer_token`, validates the player id, applies the per-team player cap, joins the team room and sends `team`, `final`, and both `drawing` payloads when a round is on. It handles `stroke` (relayed to the team room with `skip_sid`), `undo` and `clear` (full `drawing` to the room), and sends `canvas-full` to the sender only.
- [ ] 4.2 Add `set_final(phase, category)`, which opens or closes canvases and emits `final` to every player, `snapshot(canvas)` for saving, `rename(names)`, `revoke(tid)`, and `load(drawings, phase, category)`. Register the page in `GuestServer` as `final` beside `buzzers` and `soundboard`, and build it in `start_guest_server` with app-context callbacks, loading saved drawings and the current phase before the server listens.
- [ ] 4.3 Extend `tests/test_guest_server.py`, using a recorder in place of `emit`. Check that a stroke from a Team 1 sid is relayed to room `team1` only, a stroke before the round is dropped, connect during `clue` sends `final` and both drawings, the soundboard secret is refused on `/final`, and revoking Team 1 disconnects its `/final` players. Check that no `/final` or `/soundboard` payload contains clue text, scores or another team's strokes. The existing tests that host chunks and sound files return 404 still pass. `make test` passes.

## 5. Shared stroke rendering and the buzzer page

- [ ] 5.1 Add `frontend/src/canvas/strokes.ts` with the palette, widths, surface size, the `Stroke`/`StrokeSegment` types and `drawStrokes(ctx, strokes, scale)`. Verify that `make frontend-type-check` passes.
- [ ] 5.2 In `BuzzerApp.vue`, make a per-tab player id kept in `sessionStorage` beside the token, and open `io("/final", { auth: { token, player } })` beside `/buzz`. Add `frontend/src/buzzer/FinalCanvas.vue`, a letterboxed 3:2 canvas driven by pointer events that sends segments of at most 32 points every ~50 ms. It draws teammates' segments live, has palette, width, undo and clear controls, shows read-only and full states, and has no inline style or script blocked by the CSP. Show it when `final.phase` is set: the wager canvas in `category`, and the answer canvas (with the wager read-only) in `clue` and `locked`.
- [ ] 5.3 Verify the built page (`npm run build`, then the guest port at `:5001`) with two browsers on Team 1's link and one on Team 2's. Teammates see each other's strokes live, Team 2 sees none, a reload restores the drawing and still undoes the player's earlier stroke, strokes after lock are refused, the browser shows one Engine.IO connection carrying both namespaces, and the console shows no CSP violation.

## 6. Host panel

- [ ] 6.1 Add the `final` state, the `final` and `final-reveal` socket handlers and getters (`isFinal`, `finalPhase`) to `frontend/src/stores/game.ts`, add the types to `types.ts`, and add the `api.ts` calls for the endpoints in section 3.
- [ ] 6.2 Add `frontend/src/components/HostFinalPanel.vue` and show it in place of `HostBoard` in `HostView.vue` while `in_final`. It has Reveal clue, Lock answers and End game buttons enabled by phase. From `locked` on, it shows each team's drawings from `/final/drawings`, a Reveal button per team, and a judge form (right/wrong/none, and a wager input bounded to `max(pre-final score, 0)`). Keep `onFinish` on `/host` when the final round starts, and make its confirmation say the final round comes next when the last round has a final question online.
- [ ] 6.3 Verify in the browser that the host can run the whole round, a host reload in each phase restores the panel, an out-of-range wager shows the server's error, and `make frontend-lint` and `make frontend-type-check` pass.

## 7. Viewer

- [ ] 7.1 Add `frontend/src/components/FinalOverlay.vue` to `ViewerView.vue`. It shows "Final Jeopardy" with the category in `category`, the clue in `clue` and `locked`, and the revealed team's name with its wager and answer drawings after a reveal. Scores update on judgment, and the existing end-of-game message shows once finished.
- [ ] 7.2 Verify in the browser that a viewer reload in each phase restores the right screen, and that the viewer's network log (state fetch and `/game` frames) never contains an unrevealed team's strokes.

## 8. Documentation

- [ ] 8.1 Update `README.md`. Document the `final: [Category] clue` round-file line in the operator section, and in *Two-round games* say that only round 2's final is played. Add a short *Final Jeopardy* subsection after *Soundboard* covering the host's steps, that teams use the same link and write their wager by hand, and that the sound operator can play a final track from `soundboard/`. Note that offline, finishing the last round ends the game, and that strokes not yet locked are lost on a server restart. Remove the "finalize game doesn't work" line from `TODO`. Verify the documented steps match the UI.

## 9. Integration

- [ ] 9.1 Play a full online two-round game with three teams on separate browsers and a soundboard page connected, through the built wheel (`make build` and `pipx install --force dist/ceopardy-*.whl`, then `ceopardy serve --online`). Play board clues in both rounds, then the final round, judge every team, and end the game. Check the final scores against the expected sums, and that the soundboard keeps working throughout.
- [ ] 9.2 Run `make format` and `make ci`; everything passes.
