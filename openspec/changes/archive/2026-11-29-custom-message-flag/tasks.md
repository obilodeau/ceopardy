# Tasks

## 1. Flag the custom entry

- [x] 1.1 In `ceopardy/config.py`, add `"custom": True` to the `Custom` entry of `MESSAGES`.
- [x] 1.2 Add `custom?: boolean` to `ServerMessage` in `frontend/src/types.ts`, and have `HostFooterDrawer.vue` pick the first message with `custom` set instead of matching the title. `make frontend-lint` and `make frontend-type-check` pass.
- [x] 1.3 Remove the item from `docs/todo-next-major.md`.
- [x] 1.4 Verify with `make run`: the `Custom` row has the pencil; with the entry renamed it still has it; with the flag removed no row has it.
