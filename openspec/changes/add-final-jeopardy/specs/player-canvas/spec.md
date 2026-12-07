# Spec Delta

## Purpose

Gives each team shared, hand-drawn sheets on the page behind its secret
buzzer link (a team name, a wager and an answer), so remote teams can play
Final Jeopardy without exposing anything else on the internet-facing port.

## ADDED Requirements

### Requirement: Canvas uses the team's buzzer link on the guest port
The canvas SHALL be reached only through a team's buzzer link, on the guest
port, under the rules of the `guest-port` capability. It SHALL accept only a
team's buzzer secret and apply the same per-team player limit as the buzzer.
No new URL or port is exposed to players.

#### Scenario: Valid link during the final round
- **WHEN** a player opens their team's buzzer link while the game is in the final round
- **THEN** the page shows the team's name, the final category and its canvases

#### Scenario: Invalid link
- **WHEN** a player opens the buzzer page with a token that matches no team
- **THEN** the connection is refused and no canvas or drawing is shown

#### Scenario: Soundboard secret
- **WHEN** a client tries to connect to the canvas with the soundboard secret
- **THEN** the connection is refused

#### Scenario: Revoked link
- **WHEN** the host replaces a team's link during the final round
- **THEN** players on the old link are disconnected and can no longer draw

### Requirement: Page follows the game between buzzer and canvas
The page SHALL show the buzzer outside the final round and the canvases
during it. A page already open SHALL switch when the round starts, without a
reload.

#### Scenario: Final round starts
- **WHEN** a player's page shows the buzzer and the host starts the final round
- **THEN** the page shows the category, the team name canvas and the wager canvas

#### Scenario: Joining mid-round
- **WHEN** a player opens the link while the phase is `clue`
- **THEN** the page shows the answer canvas, with the name and wager canvases small and read-only above it

### Requirement: Each team has a name, a wager and an answer canvas
Each team SHALL have three canvases: a team name canvas, smaller than the
others and shown at the same time as the wager canvas, a wager canvas, and an
answer canvas. The name and wager canvases SHALL accept strokes only in the
`category` phase, and the answer canvas only in the `clue` phase. The server
SHALL drop any stroke, undo or clear for a canvas that is not open, and the
page SHALL show closed canvases as read-only, with a line saying what happens
next.

#### Scenario: Name and wager together
- **WHEN** the phase is `category`
- **THEN** the page shows the name canvas above the wager canvas, and both accept strokes

#### Scenario: Wagers lock
- **WHEN** the host locks the wagers
- **THEN** the name and wager canvases stop accepting strokes and the page says to watch the screen for the clue

#### Scenario: Wagers reopened
- **WHEN** the host reopens the wagers
- **THEN** the name and wager canvases accept strokes again with the team's earlier strokes in place

#### Scenario: Late stroke after lock
- **WHEN** a player's stroke for the answer canvas reaches the server after the host locked the answers
- **THEN** the stroke is not stored and is not shown to anyone

### Requirement: Teammates share one live canvas
Every stroke a player draws SHALL appear on the screens of the other players
connected with the same team link while it is drawn. Strokes SHALL NOT reach
players of other teams.

#### Scenario: Two teammates
- **WHEN** two players are on Team 1's link and one draws on the answer canvas
- **THEN** the other player sees the stroke appear on their canvas

#### Scenario: Other teams see nothing
- **WHEN** a player on Team 1 draws
- **THEN** no player on Team 2 or Team 3 receives that stroke

### Requirement: Strokes stream live to the host only
Every accepted stroke, undo and clear SHALL reach the host's final page while
it happens, along with each team's number of connected players. They SHALL
NOT reach the viewer, the soundboard page or other teams.

#### Scenario: Host watches a stroke
- **WHEN** a Team 1 player draws on the wager canvas
- **THEN** the host's final page shows the stroke on Team 1's tile as it is drawn

#### Scenario: Host opens the page mid-phase
- **WHEN** the host opens the final page while teams have been drawing for a minute
- **THEN** it shows every stroke drawn so far on every team's canvases

### Requirement: Joining or reconnecting restores the drawing
A player who connects or reconnects during the final round SHALL receive
their team's current name, wager and answer drawings.

#### Scenario: Reconnect after a dropped connection
- **WHEN** a player's connection drops and comes back while the phase is `clue`
- **THEN** their canvases show every stroke the team has drawn so far

### Requirement: Canvases are white ink on blue
Every canvas SHALL be drawn in white ink on the blue of the board's clue
boxes, on the players' page, the host's final page and the viewer alike, so a
drawing shown on the viewer blends into the box around it. Players SHALL
choose only the pen width, from a small fixed set.

#### Scenario: Same look everywhere
- **WHEN** a team's answer is shown on the viewer
- **THEN** it appears as white strokes on the same blue as the box it sits in, with no visible canvas edge

### Requirement: Canvas page fits the screen
The canvas page SHALL fit a tablet screen, in portrait or landscape, without
scrolling, with the pen sizes and We're done always in view. Once the clue is
revealed, the team's name and wager canvases SHALL shrink to a read-only
strip at the top, leaving the rest of the screen to the answer canvas.

#### Scenario: Writing the wager on a tablet
- **WHEN** the phase is `category` on a 1024 × 768 tablet
- **THEN** the name and wager canvases, their Undo and Clear buttons, the pen sizes and We're done all fit on the screen without scrolling

#### Scenario: Writing the answer
- **WHEN** the phase is `clue`
- **THEN** the team's name and wager show small and read-only at the top, and the answer canvas fills the rest of the screen

### Requirement: Players can undo and clear
On an open canvas, a player SHALL be able to undo their own strokes one at a
time, from the most recent back, with no limit on how many, and to clear the
whole canvas after confirming in a dialog. Both SHALL reach every teammate
and the host.

#### Scenario: Undo
- **WHEN** a player undoes on the answer canvas
- **THEN** their most recent stroke on that canvas disappears for the whole team and on the host's page, and teammates' strokes stay

#### Scenario: Undo repeatedly
- **WHEN** a player has drawn five strokes and presses undo five times
- **THEN** all five strokes are gone, in reverse order, and a sixth press changes nothing

#### Scenario: Clear asks first
- **WHEN** a player presses clear on the wager canvas
- **THEN** a dialog asks whether to clear the wager for the whole team, and cancelling leaves the canvas unchanged

#### Scenario: Undo after a reconnect
- **WHEN** a player draws a stroke, their connection drops and comes back in the same tab, and they undo
- **THEN** the stroke they drew before the drop disappears

#### Scenario: Clear
- **WHEN** a player clears the name canvas while it is open and confirms
- **THEN** the name canvas is empty for the whole team, and the wager canvas is unchanged

### Requirement: Teams can say they are done
While the name and wager canvases are open, and again while the answer canvas
is open, the page SHALL offer a "We're done" toggle. Any player on the team
SHALL be able to set or clear it, every teammate and the host's final page
SHALL see it, and it SHALL NOT stop anyone from drawing. Moving to the next
stage, or reopening a stage, SHALL start that stage not done.

#### Scenario: Team finishes its wager
- **WHEN** the phase is `category` and a Team 2 player presses "We're done"
- **THEN** every Team 2 player sees the team marked done, and the host's final page shows Team 2 as done

#### Scenario: Changing their mind
- **WHEN** Team 2 is marked done and a teammate presses the toggle again
- **THEN** Team 2 is no longer done for everyone and on the host's page

#### Scenario: Answer stage starts fresh
- **WHEN** Team 2 was done with its wager and the host reveals the clue
- **THEN** Team 2 starts the answer stage not done

#### Scenario: Done outside an open stage
- **WHEN** the phase is `wagers` and a client sends "done"
- **THEN** the message is dropped

### Requirement: Stroke data is validated and bounded
The server SHALL accept only well-formed strokes: a known canvas, coordinates
within that canvas, a pen width from a fixed set,
and a bounded number of points per message. Each canvas SHALL have a cap on
total points and strokes. Invalid strokes and strokes past the cap SHALL be
dropped.

#### Scenario: Malformed stroke
- **WHEN** a client sends a stroke with coordinates outside the canvas, an unknown pen width, or a non-numeric point
- **THEN** the stroke is dropped and the connection stays open

#### Scenario: Point below the name canvas
- **WHEN** a client sends a name-canvas stroke with a y coordinate that fits the wager canvas but not the smaller name canvas
- **THEN** the stroke is dropped

#### Scenario: Canvas full
- **WHEN** a team's answer canvas reaches its point cap
- **THEN** further strokes on it are dropped and the page tells the player the canvas is full

### Requirement: Page receives only its own team's data
During the final round the page SHALL receive only the phase, the category,
its own team's name, its own team's drawings and its own team's done flags.
It SHALL NOT receive the clue, scores, the wagers typed by the host,
judgments, the host's pixelation rectangles, or other teams' drawings or
flags.

#### Scenario: What the page receives
- **WHEN** the phase is `reveal`
- **THEN** the messages the page has received contain no clue text, no score, no wager amount, no judgment and no other team's strokes

### Requirement: Drawings are kept with the game
Each team's name and wager drawings SHALL be saved with the game when the
wagers are locked, and its answer drawing when the answers are locked, so the
host and viewer can still show them after a reload or a server restart.

#### Scenario: Server restart after the answers lock
- **WHEN** the phase is `reveal` and the server is restarted
- **THEN** the host still shows every team's name, wager and answer drawings
