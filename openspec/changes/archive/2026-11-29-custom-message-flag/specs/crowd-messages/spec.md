# Spec Delta

## MODIFIED Requirements

### Requirement: Custom message box
When the configuration has a message flagged `custom: true`, its row SHALL offer an edit control that opens and closes a single-line text box for the custom message, whatever the message's title. When several messages are flagged, only the first SHALL be the custom message. Opening the box SHALL place the keyboard focus in it. When no message is flagged, no box SHALL be offered.

#### Scenario: Open the box
- **WHEN** the host activates the edit control on the custom row
- **THEN** the text box appears with keyboard focus

#### Scenario: Close the box
- **WHEN** the box is open and the host activates the edit control again
- **THEN** the box closes

#### Scenario: No custom entry configured
- **WHEN** no entry in the operator's message configuration is flagged `custom: true`
- **THEN** no row offers an edit control and no box is shown

#### Scenario: Renamed custom entry
- **WHEN** the operator's configuration has an entry titled `Message perso` flagged `custom: true`
- **THEN** that row offers the edit control

#### Scenario: Title alone is not enough
- **WHEN** the operator's configuration has an entry titled `Custom` with no `custom` flag
- **THEN** no row offers an edit control and no box is shown
