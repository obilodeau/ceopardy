# Spec Delta

## ADDED Requirements

### Requirement: Messages are rendered from limited markdown
Every message shown on the crowd screen, preset or custom, SHALL be rendered from limited markdown: a newline SHALL be a line break, a blank line SHALL start a new paragraph, and bold, italic, inline code and bulleted or numbered lists SHALL be rendered. HTML in a message MUST be shown as typed, never interpreted. Other markdown, such as headings, links and images, SHALL be shown as plain text.

#### Scenario: Several lines
- **WHEN** the host submits `Break!` and `Back in five` on two lines
- **THEN** the crowd screen shows them on two lines

#### Scenario: Emphasis and lists
- **WHEN** the host submits `**Team 1** leads` followed by the lines `- hydrate` and `- stretch`
- **THEN** the crowd screen shows `Team 1` in bold and a two-item list

#### Scenario: HTML is shown as typed
- **WHEN** the host submits `<b>hi</b>`
- **THEN** the crowd screen shows the text `<b>hi</b>`, not bold text

#### Scenario: Preset with HTML
- **WHEN** an operator's preset message text holds `<i>Break</i>` and the host shows it
- **THEN** the crowd screen shows the text `<i>Break</i>`

### Requirement: Ctrl+Enter or the submit button shows the custom message
The custom box SHALL have a submit button, and pressing Ctrl+Enter (Cmd+Enter on macOS) in the box SHALL do the same. Pressing Enter SHALL insert a line break and MUST NOT submit. Submitting SHALL show the box's text, with surrounding whitespace trimmed, as the custom message on the crowd screen. Submit MUST always show and never hide: when the custom message is already up, submitting SHALL replace its text in place without hiding it first.

#### Scenario: Submit with the custom message off
- **WHEN** the host types text and clicks submit
- **THEN** the crowd screen shows that text

#### Scenario: Update a live custom message
- **WHEN** the custom message is on screen and the host edits the text and clicks submit
- **THEN** the crowd screen text updates in place, without the board showing in between

#### Scenario: Ctrl+Enter submits
- **WHEN** the host presses Ctrl+Enter, or Cmd+Enter on macOS, in the box
- **THEN** the result is the same as clicking submit

#### Scenario: Enter adds a line
- **WHEN** the host presses Enter in the box
- **THEN** a line break is added to the text and nothing is submitted

#### Scenario: Show the custom message from its row
- **WHEN** the custom message is not on screen, the box holds text, and the host activates the custom row's show control
- **THEN** the crowd screen shows the box's text

## MODIFIED Requirements

### Requirement: Custom message box
When the configuration has a message flagged `custom: true`, its row SHALL offer an edit control that opens and closes a multiline text box for the custom message, whatever the message's title. When several messages are flagged, only the first SHALL be the custom message. Opening the box SHALL place the keyboard focus in it. When no message is flagged, no box SHALL be offered.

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

## REMOVED Requirements

### Requirement: Submit shows the custom message
**Reason**: Enter now adds a line in the multiline box, so it no longer submits. "Ctrl+Enter or the submit button shows the custom message" replaces this requirement and keeps the rest of its behavior.
**Migration**: Hosts press Ctrl+Enter (Cmd+Enter on macOS) or click the submit button instead of Enter.
