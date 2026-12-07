# Spec Delta

## MODIFIED Requirements

### Requirement: The buzzer page sees only its own team
The buzzer page SHALL receive only: its team's name (on connect and on rename), buzzers opening with a race number, buzzers closing with whether its team won, its team's place and margin in a race it entered, being excluded as a locked-out team, latency pings, link revocation, and, for the final round, the final phase, the final category and its own team's drawings. It SHALL NOT receive scores, other teams' names, reactions or drawings, questions, answers, the final clue, wager amounts typed by the host, judgments, the board or game broadcasts.

#### Scenario: Rename
- **WHEN** the host renames team 1
- **THEN** team 1's buzzer pages show the new name and no other page receives it

#### Scenario: Question selected
- **WHEN** the host selects a question
- **THEN** the buzzer page learns only that buzzers are open, not the question text

#### Scenario: Race decided
- **WHEN** team 2 beats team 1 by 8 ms
- **THEN** team 1's pages learn they were second by 8 ms, but not team 2's name or reaction

#### Scenario: Final clue revealed
- **WHEN** the host reveals the final clue
- **THEN** the buzzer page learns only that the phase is now the answer phase, not the clue text

### Requirement: Buzzer page shows the game's buzzer state
Outside the final round, the buzzer page SHALL show the team name and one large button, with distinct states for connecting, waiting, open, buzzed, won, another team faster, too early, team already answered, invalid link, team full, revoked link and reconnecting. Pressing (pointer down, Space or Enter) while open SHALL buzz. During the final round the page SHALL show the team's canvases instead of the button.

#### Scenario: Open
- **WHEN** the host selects a question
- **THEN** the button lights up and a press buzzes for the team

#### Scenario: Team already answered
- **WHEN** buzzers re-open after the player's team was marked wrong
- **THEN** the page reads that the team already answered and the button stays inactive

#### Scenario: Lost the race
- **WHEN** another team wins the race
- **THEN** the page says another team was faster

#### Scenario: Host closes
- **WHEN** the host locks the buzzers without a winner
- **THEN** the page returns to waiting

#### Scenario: Final round
- **WHEN** the host starts the final round
- **THEN** the page shows the final category and the team's name and wager canvases in place of the button, without a reload
