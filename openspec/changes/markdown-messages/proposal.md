# Proposal

## Why

The custom message box is a single-line input, and `/message/show` wraps the
text as `"<p>{0}</p>".format(text)`. Newlines collapse, and the text goes to
the crowd screen as raw HTML: a host can type markup on purpose, and a stray
`<` breaks the message by accident.

## What Changes

- The custom message box becomes a multiline text box. Enter adds a line,
  as in any text box; Ctrl+Enter (Cmd+Enter on macOS) submits. Hosts used to
  Enter submitting have to learn the new key.
- **BREAKING**: messages are written in limited markdown and rendered by the
  server: line breaks, paragraphs, bold, italic, inline code and lists. Raw
  HTML is escaped and shown as typed. Headings, links and images stay plain
  text. This applies to preset messages from `MESSAGES` too, so a config
  whose message texts hold HTML shows the tags.
- New dependency: `markdown-it-py`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `crowd-messages`: multiline custom box, Ctrl+Enter to submit, and markdown rendering
  of every message.

## Impact

- `ceopardy/utils.py` (`message_to_html`), `/message/show` and the opening
  message of `/init` in `ceopardy/api/routes.py`.
- `HostFooterDrawer.vue` and the overlay styles in `frontend/src/styles/main.css`.
- `pyproject.toml` and `requirements.txt`.
- Removes the item from `docs/todo-next-major.md`.
