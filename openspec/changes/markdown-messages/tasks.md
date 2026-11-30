# Tasks

## 1. Server

- [ ] 1.1 Add `markdown-it-py` to `pyproject.toml` and `requirements.txt`.
- [ ] 1.2 Add `message_to_html(text: str) -> str` to `ceopardy/utils.py`, rendering with the `zero` preset plus emphasis, backticks, list, newline and escape, `breaks` on, wrapped in `<div class="crowd-message">`. Add tests in `tests/test_utils.py` for plain text, line breaks, paragraphs, inline markdown, lists, escaped HTML, headings/links/images left as text, backslash escapes and empty text. `make test` passes.
- [ ] 1.3 Use it in `/message/show` and for the opening message in `/init`.

## 2. Host UI and crowd screen

- [ ] 2.1 In `HostFooterDrawer.vue`, replace the input with a textarea; Enter adds a line as usual; Ctrl+Enter or Cmd+Enter (outside IME composition) submits. Add a one-line hint under it naming the key and the markdown syntax. Give the submit button's tooltip the shortcut too.
- [ ] 2.2 In `frontend/src/styles/main.css`, style the textarea and hint, and `.crowd-message` so paragraphs and lists stack and stay centered. `make frontend-lint` and `make frontend-type-check` pass.

## 3. Docs and verification

- [ ] 3.1 Remove the item from `docs/todo-next-major.md` and mention the markdown in `README.md` where the bottom drawer is described.
- [ ] 3.2 Verify with headless Chromium: a multiline message with bold, italic, a list, code and HTML typed with Enter and sent with Ctrl+Enter renders as such on the viewer with the HTML shown as typed; a host reload refills the box with the newlines; a preset still shows its own text.
