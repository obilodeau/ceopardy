# Spec Delta

## MODIFIED Requirements

### Requirement: Waiting music loops until stopped
The waiting music SHALL loop continuously from the moment it is started until the host stops it. The host's music control on the board, and the music control on the host's final page, SHALL each toggle it between playing and stopped, and SHALL show the same state.

#### Scenario: Long break
- **WHEN** the host starts the waiting music and leaves it on longer than the track
- **THEN** the music keeps playing from the start of the track again

#### Scenario: Toggle off
- **WHEN** the waiting music is playing and the host uses the music control
- **THEN** the music stops on every client that was playing it

#### Scenario: Toggle from the final page
- **WHEN** the game is in the final round and the host uses the music control on the final page
- **THEN** the waiting music starts or stops as it does from the board

## ADDED Requirements

### Requirement: Host sees whether the waiting music is installed
The waiting music file cannot ship with Ceopardy. The host's final page SHALL say when the file is missing, with the file name and where to put it, instead of offering a control that plays nothing.

#### Scenario: Fresh install without the music file
- **WHEN** `thinking-music.wav` is absent and the host opens the final page
- **THEN** the music control is marked unavailable and names the missing file

#### Scenario: Music file installed
- **WHEN** `thinking-music.wav` is present and the host opens the final page
- **THEN** the music control can start and stop the waiting music
