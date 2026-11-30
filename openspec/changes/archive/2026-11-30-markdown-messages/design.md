# Design

## Escape host input

The todo item left open whether host input is escaped. Markdown answers it:
everything the host needs on a crowd screen (emphasis, line breaks, lists) has
a markdown form, so raw HTML is escaped rather than passed through. A typo
like `a <b` can no longer swallow the rest of the message, and the viewer's
`v-html` only ever receives markup the server produced.

## Render on the server with markdown-it-py

`message_to_html` renders with `markdown-it-py`'s `zero` preset (every rule
off, `html` off), enabling only emphasis, backticks, lists, newline and
backslash escapes, with `breaks` on so a single newline is a line break as the
host expects. A real parser handles cases a regex would not (`2*3*4`, nested
emphasis, escapes). Rendering on the server keeps `overlay-big` the one HTML
string both the viewer and a reloading client read, as today.

Headings are left off: the overlay text is already as large as the screen
allows. Links and images are left off: nobody clicks on the crowd screen, and
media belongs in clues.

## Enter adds a line, Ctrl+Enter submits

In a multiline box, Enter adding a line is what a host types without
thinking, especially in lists. Submitting puts the text in front of the crowd,
so it takes the deliberate chord, Ctrl+Enter (Cmd+Enter on macOS), as in most
multiline forms. The submit button still works with the mouse.

## Layout

The overlay box is a flex row and its paragraphs are table cells, so several
paragraphs would sit side by side. The rendered HTML is wrapped in
`<div class="crowd-message">`, which stacks paragraphs and centers lists as a
left-aligned block.
