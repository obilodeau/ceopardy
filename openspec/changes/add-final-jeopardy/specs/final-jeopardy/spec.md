# Spec Delta

## Purpose

Plays the last round's final question as a Final Jeopardy round in online
games: teams write their name, wager and answer by hand, the host watches and
runs the round from a page of their own, reveals the teams from the lowest
score up, judges them, then ends the game.

## ADDED Requirements

### Requirement: Host finishes the last round to enter the final round
When the host finishes the last round in online mode and that round's file
declares a final question, the system SHALL enter the Final Jeopardy round in
its "final category revealed" phase instead of ending the game, and the host
SHALL be taken to the final page. The last round is the only round of a
one-round game, or round 2 of a two-round game.

#### Scenario: One-round online game with a final question
- **WHEN** the server runs with `--online`, the round file has a `final: [Category] clue` line, and the host finishes the game
- **THEN** the game state becomes `in_final`, the phase becomes `category`, the host is on the final page, and the viewer shows "Final Jeopardy" with the category, without the clue

#### Scenario: Host confirmation names the final round
- **WHEN** the server runs with `--online`, the last round's file has a final question, and the host clicks finish
- **THEN** the confirmation says the final round comes next

#### Scenario: Round 2 of a two-round game
- **WHEN** the server runs with `--online`, round 2's file has a `final:` line, and the host finishes round 2
- **THEN** the final round starts with round 2's final category

#### Scenario: Round 1 of a two-round game
- **WHEN** the server runs with `--online`, round 1's file has a `final:` line, and the host finishes round 1
- **THEN** only the round ends, the game is between rounds, and round 1's final question is never played

#### Scenario: Any open clue is cleared
- **WHEN** the final round starts while a clue, Daily Double, or open buzzers are active
- **THEN** the clue and Daily Double are cleared and the buzzers are closed

### Requirement: Finishing without a final round ends the game
When the game is not in online mode, or the last round's file has no final
question, finishing the last round SHALL end the game immediately.

#### Scenario: Offline game with a final question
- **WHEN** the server runs without `--online`, the last round's file has a final question, and the host finishes the last round
- **THEN** the game state becomes `finished` and the viewer shows the end-of-game message

#### Scenario: Online game without a final question
- **WHEN** the server runs with `--online`, the last round's file has no final question, and the host finishes the last round
- **THEN** the game state becomes `finished`

### Requirement: The final question is not on the board
The final question SHALL NOT appear as a clue on the host's or the viewer's
board, and SHALL NOT be sent to either before its phase.

#### Scenario: Board of a round with a final question
- **WHEN** the host or the viewer loads the game state during a round whose file has a `final:` line
- **THEN** the board lists only that round's regular clues, and the state contains neither the final category nor its clue

### Requirement: The final round has four phases
The final round SHALL move through these phases, in this order:

1. `category` (final category revealed): teams write their team name and
   wager.
2. `wagers` (wagers locked in): the name and wager canvases are closed and the
   clue is not yet shown.
3. `clue` (clue revealed and answered): teams write their answer.
4. `reveal` (reveals and scoring): the answer canvases are closed and the host
   shows and scores each team.

The game SHALL end only from `reveal`. Moves happen only when the host asks.

#### Scenario: Lock the wagers
- **WHEN** the phase is `category` and the host locks the wagers
- **THEN** the phase becomes `wagers` and the teams' name and wager canvases stop accepting strokes

#### Scenario: Reveal the clue
- **WHEN** the phase is `wagers` and the host reveals the clue
- **THEN** the phase becomes `clue`, the viewer shows the clue, and the answer canvases start accepting strokes

#### Scenario: Lock the answers
- **WHEN** the phase is `clue` and the host locks the answers
- **THEN** the phase becomes `reveal` and the answer canvases stop accepting strokes

#### Scenario: Skipping a phase is rejected
- **WHEN** the phase is `category` and the host asks to reveal the clue
- **THEN** the request fails with an error and the phase stays `category`

#### Scenario: Ending early is rejected
- **WHEN** the phase is `clue` and the host asks to end the game
- **THEN** the request fails with an error and the game stays in the final round

### Requirement: Host can reopen a phase while it is still fair
The host SHALL be able to reopen the wagers from `wagers` back to `category`,
and reopen the answers from `reveal` back to `clue` as long as no team's
answer has been shown on the viewer. Every other backward move SHALL be
rejected.

#### Scenario: Wagers locked too early
- **WHEN** the phase is `wagers` and the host reopens the wagers
- **THEN** the phase becomes `category` and the teams' name and wager canvases accept strokes again, with their earlier strokes kept

#### Scenario: Answers locked too early
- **WHEN** the phase is `reveal`, no team's answer has been shown, and the host reopens the answers
- **THEN** the phase becomes `clue` and the answer canvases accept strokes again

#### Scenario: Reopening the answers after a reveal
- **WHEN** the phase is `reveal`, Team 1's answer has been shown, and the host asks to reopen the answers
- **THEN** the request fails and the phase stays `reveal`

#### Scenario: Reopening the wagers after the clue
- **WHEN** the phase is `clue` and the host asks to go back to `category` or `wagers`
- **THEN** the request fails and the phase stays `clue`

### Requirement: Host runs the round from a final page
During the final round the host SHALL have a page of its own, separate from
the board, that shows the current phase with the controls to move it, the
waiting music control, what the viewer shows now with the controls to change
it, and one tile per team. The page SHALL use the colors of the host's
board. A host reload or a second host tab during the final round SHALL land
on that page in its current state.

#### Scenario: Host reloads mid-round
- **WHEN** the phase is `clue` and the host reloads `/host`
- **THEN** the host is on the final page, in the `clue` phase, with every team's canvases and typed wagers

#### Scenario: Final page outside the final round
- **WHEN** the game is in a regular round and the host opens the final page
- **THEN** the host is sent to the board

### Requirement: Host sees every team's canvases live
From the `category` phase on, the host's final page SHALL show every team's
name, wager and answer canvases as the players draw them, how many players
each team has connected, and which teams have said they are done, with a
count of done teams next to the lock control, so the host can tell when every
team is ready. The live drawings SHALL reach only the host's final page.

#### Scenario: Watching wagers being written
- **WHEN** the phase is `category` and a Team 2 player draws on the wager canvas
- **THEN** the stroke appears on Team 2's tile on the host's final page while it is drawn

#### Scenario: Viewer does not receive live drawings
- **WHEN** teams are drawing in the `category` or `clue` phase
- **THEN** no state or event the viewer receives contains any team's strokes

#### Scenario: Reading a messy wager
- **WHEN** the host clicks a team's wager canvas on the final page
- **THEN** the canvas is shown enlarged

### Requirement: Host tiles put the wager and answer first
On each team's tile on the host's final page, the wager and answer canvases
SHALL be the largest elements. The team's typed name and its name canvas
SHALL be small, beside the tile's badges.

#### Scenario: Wager and answer stand out
- **WHEN** the host looks at a team's tile
- **THEN** the wager and answer canvases take most of the tile, and the team's name is a small label

### Requirement: Host types each team's wager
The host's final page SHALL have a wager input for each team. The host SHALL
be able to enter, change and clear a team's wager amount from the `category`
phase until the game ends. The system SHALL NOT try to read the handwriting.

#### Scenario: Typing a wager while teams write
- **WHEN** the phase is `category` and the host types 800 for Team 1
- **THEN** Team 1's wager is saved as 800 and nothing about it is sent to the viewer or the players

#### Scenario: Correcting a wager
- **WHEN** Team 1's wager is 800 and the host changes it to 600 during `reveal`
- **THEN** Team 1's wager becomes 600, and if its wager was already shown, its score on the viewer is recomputed

### Requirement: Wager amount is bounded like a Daily Double
A team's wager MUST be an integer from 0 up to the team's score before the
final round, counting every round played, or the board's top clue value,
whichever is higher. Teams with zero or a negative score SHALL play the final
round.

#### Scenario: Wager within the score
- **WHEN** Team 1 has 1200 points before the final and the host enters a wager of 1200
- **THEN** the wager is accepted

#### Scenario: Wager above the bound
- **WHEN** Team 1 has 1200 points before the final, the top clue value is 1000, and the host enters 1500
- **THEN** the wager is rejected, the host page shows the error next to the input, and the previous wager stays

#### Scenario: Two-round game
- **WHEN** Team 2 ended round 1 with 800 and earned 400 in round 2, and the top clue value is 1000
- **THEN** the host can enter a wager of up to 1200 for Team 2

#### Scenario: Team with a negative score
- **WHEN** Team 3 has -200 points before the final and the top clue value is 1000
- **THEN** Team 3 plays the final and the host can enter a wager from 0 to 1000

### Requirement: Host judges each team's answer
From the `reveal` phase on, the host SHALL judge each team's answer as right,
wrong or not attempted, and SHALL be able to change a judgment until the game
ends. Once both the wager and the judgment are set, a right answer adds the
wager to the team's score, a wrong one subtracts it, and not attempted leaves
it unchanged. The host's page SHALL show each team's projected score.

#### Scenario: Judging changes the projected score
- **WHEN** Team 1 has 1200 points and a wager of 1000, and the host judges it right
- **THEN** the host page shows a projected score of 2200 for Team 1

#### Scenario: Re-judging corrects a mistake
- **WHEN** Team 1 was judged right with 1000, and the host then judges it wrong
- **THEN** Team 1's projected score becomes 200

#### Scenario: Judging before the answers are locked
- **WHEN** the phase is `clue` and the host tries to judge a team
- **THEN** the request fails

### Requirement: Host chooses what the viewer shows
During the final round the host SHALL choose what the viewer shows: the
category, the clue, a team's answer, a team's wager, or the scores. Entering
the round SHALL show the category, and revealing the clue SHALL show the clue.
The system SHALL reject any choice not yet allowed:

- the clue only from the `clue` phase on;
- a team's answer only in `reveal`;
- a team's wager only in `reveal`, after that team's answer has been shown,
  and once its wager and judgment are entered.

#### Scenario: Back to the category
- **WHEN** the phase is `clue` and the host shows the category
- **THEN** the viewer shows the category without the clue

#### Scenario: Show a team's answer
- **WHEN** the phase is `reveal` and the host shows Team 2's answer
- **THEN** the viewer shows Team 2's handwritten name and its answer drawing as drawn, without its wager

#### Scenario: Show a team's wager
- **WHEN** Team 2's answer has been shown, its wager and judgment are entered, and the host shows Team 2's wager
- **THEN** the viewer shows Team 2's name, answer and wager drawings, and Team 2's score changes on the viewer by its result

#### Scenario: Wager before the answer
- **WHEN** Team 2's answer has not been shown and the host asks to show Team 2's wager
- **THEN** the request fails and the viewer does not change

#### Scenario: Wager not yet typed
- **WHEN** Team 2's answer has been shown but the host has not entered its wager
- **THEN** the host cannot show Team 2's wager, and the host page says the wager is missing

#### Scenario: Empty name canvas
- **WHEN** Team 3 left its name canvas empty and the host shows Team 3's answer
- **THEN** the viewer shows Team 3's typed name in place of the drawing

### Requirement: Final round screens cover the board
What the viewer shows during the final round SHALL cover the whole board,
the categories row included, and leave the team scores in view.

#### Scenario: Board hidden during the final round
- **WHEN** the final round starts
- **THEN** the viewer shows the category over the whole board, categories row included, with the team scores still in view below

### Requirement: Host is guided through the reveal order
The host's final page SHALL list the teams from the lowest score before the
final round to the highest, ties in team order, and SHALL offer one Next
button that names and performs the next step: show the next team's answer,
then that team's wager once it is judged and has a wager, then the next team,
then the scores, then the end of the game. The host SHALL still be able to
show any team out of order.

#### Scenario: Order of the reveals
- **WHEN** before the final Team 1 has 1200, Team 2 has -200 and Team 3 has 800
- **THEN** the final page lists Team 2, Team 3, Team 1, and Next first reads "Show Team 2's answer"

#### Scenario: Next waits for the judgment
- **WHEN** Team 2's answer is shown and Team 2 is not judged yet
- **THEN** Next says Team 2 needs a judgment and stays disabled until the host judges it

#### Scenario: After the last team
- **WHEN** every team's wager has been shown
- **THEN** Next reads "Show scores", and after that "End game"

### Requirement: A team's result goes public only when its wager is shown
The scores shown on the viewer and the team panels SHALL include a team's
final result only once that team's wager has been shown. Corrections to a
shown team's wager or judgment SHALL update those scores at once.

#### Scenario: Judged but not shown
- **WHEN** Team 1 is judged right with a wager of 1000 and its wager has not been shown
- **THEN** the viewer still shows Team 1's score from before the final

#### Scenario: Correction after the wager is shown
- **WHEN** Team 1's wager of 1000 was shown with a right judgment, and the host changes the judgment to wrong
- **THEN** Team 1's score on the viewer drops by 2000

### Requirement: Host can pixelate parts of a drawing
At any time during the final round, the host SHALL be able to cover any area
of any team's name, wager or answer canvas with a rectangle, remove a
rectangle, or cover a whole canvas in one action. Wherever the viewer shows
that canvas, each covered area SHALL be heavily pixelated, with blocks large
enough that no writing in it can be read. The host's page SHALL show the
rectangles pixelated the same way and let the host peek at the original.
Players SHALL NOT see the rectangles.

#### Scenario: Covering before the reveal
- **WHEN** Team 3 drew something offensive on its answer canvas, the host covers it with a rectangle, and then shows Team 3's answer
- **THEN** the viewer shows Team 3's answer with that area pixelated

#### Scenario: Covering while on screen
- **WHEN** Team 3's answer is on the viewer and the host covers part of it
- **THEN** the area becomes pixelated on the viewer at once

#### Scenario: Removing a rectangle
- **WHEN** the host removes a rectangle from Team 3's answer canvas
- **THEN** the area shows unpixelated on the viewer and the host's page

#### Scenario: Cover all
- **WHEN** the host uses Cover all on Team 2's name canvas
- **THEN** the whole name canvas is pixelated wherever it is shown

#### Scenario: Peek
- **WHEN** the host holds Peek on a covered canvas
- **THEN** the host's page shows the original drawing, and the viewer stays pixelated

#### Scenario: Invalid rectangle
- **WHEN** the host sends a rectangle outside the canvas, smaller than the minimum size, or past the per-canvas limit
- **THEN** the request fails and nothing changes

### Requirement: Host can take back a reveal shown by mistake
The host SHALL be able to take back a team's reveal. The team's answer and
wager then count as not shown: its drawings leave the viewer, its final
result leaves the public score, and the viewer shows the category if it was
showing that team.

#### Scenario: Wrong team shown
- **WHEN** the host showed Team 3's answer by mistake and takes it back
- **THEN** the viewer shows the category, Team 3's drawings are no longer in the viewer's state, and Team 3 is next in line again

### Requirement: Unshown drawings stay off the viewer and the soundboard
Before the host shows a team, its drawings and its wager amount SHALL NOT be
sent to the viewer. The soundboard page SHALL never receive any drawing,
phase, category, clue, wager or judgment.

#### Scenario: Only shown teams on the viewer
- **WHEN** the phase is `reveal` and only Team 1's answer has been shown
- **THEN** no state or event the viewer receives contains Team 1's wager drawing or amount, or any of Team 2's or Team 3's drawings

#### Scenario: Soundboard during the final round
- **WHEN** a soundboard page is connected through the whole final round, including reveals
- **THEN** the messages it receives contain only the sound list and the soundboard volume

### Requirement: Host controls the waiting music throughout
The host's final page SHALL have a control that starts and stops the waiting
music in every phase. Phase changes SHALL NOT start or stop it: the host runs
it by hand.

#### Scenario: Music while teams write their wagers
- **WHEN** the phase is `category` and the host starts the music from the final page
- **THEN** the waiting music plays on the viewer until the host stops it

#### Scenario: Music across a phase change
- **WHEN** the music is playing and the host reveals the clue
- **THEN** the music keeps playing

### Requirement: Buzzers stay closed during the final round
The buzzers SHALL stay closed for the whole final round. A request to open
them, and any buzz, SHALL be ignored.

#### Scenario: Host tries to open the buzzers
- **WHEN** the game is `in_final` and the host asks to open the buzzers
- **THEN** the request fails and the buzzers stay closed

#### Scenario: Last race ends with the board
- **WHEN** a race was just decided on the last clue and the host starts the final round
- **THEN** no later buzz gives any team a standing, and no team card shows a close margin

### Requirement: Host ends the game after the reveals
In the `reveal` phase the host SHALL be able to end the game, after a
confirmation, whether or not every team has been shown or judged. The game
state then becomes `finished` and the viewer shows the final scores, counting
only the results whose wager was shown.

#### Scenario: End after every reveal
- **WHEN** every team's wager is shown and the host ends the game
- **THEN** the game state becomes `finished` and the viewer shows each team's final score

### Requirement: A finished final can be resumed to fix mistakes
Resuming a game that ended after a final round SHALL bring it back to the
`reveal` phase with every wager, judgment, reveal and drawing kept.

#### Scenario: Wrong judgment found after the end
- **WHEN** the game ended after the final round and the host resumes it
- **THEN** the host is on the final page in `reveal`, and can change a judgment and end the game again

### Requirement: Final round survives a reload or restart
The host and viewer SHALL restore the phase, the category, the clue once
revealed, the current display, the shown teams, the wagers and the judgments
when they reload during the final round, or after a server restart.

#### Scenario: Viewer reloads mid-reveal
- **WHEN** Team 2's answer is on the viewer and the viewer page reloads
- **THEN** the viewer shows Team 2's answer again

#### Scenario: Viewer reloads before the clue
- **WHEN** the phase is `wagers` and the viewer page reloads
- **THEN** the viewer shows the category and not the clue

#### Scenario: Server restart mid-reveal
- **WHEN** the phase is `reveal`, Team 2's wager is shown, and the server restarts
- **THEN** the host and viewer come back in `reveal` with Team 2 shown, and the host page has every wager and judgment
