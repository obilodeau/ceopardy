# Spec Delta

## MODIFIED Requirements

### Requirement: Finishing the last round ends the game
Finishing the only round of a one-round game, or round 2 of a two-round game, SHALL end the game as a one-round game ends today, unless the server runs in online mode and that round's file declares a final question. In that case it SHALL start the final round and take the host to the final page, and the game ends when the host ends the final round.

#### Scenario: End of round 2
- **WHEN** the host confirms finish during round 2 of a two-round game, offline or with no final question in round 2's file
- **THEN** the crowd screen shows the end-of-game message and the game is finished

#### Scenario: End of round 2 with a final question online
- **WHEN** the server runs with `--online`, round 2's file has a `final:` line, and the host confirms finish during round 2
- **THEN** the final round starts instead of the game ending, and the host is on the final page
