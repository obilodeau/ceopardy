# Proposal

## Why

The host UI finds the custom message entry by matching its title against
`"Custom"`. An operator who renames the entry, for example to translate it,
silently loses the edit box. The title is a label for the host, not a contract.

## What Changes

- **BREAKING**: a `MESSAGES` entry is the custom message when it has
  `"custom": True`. The title no longer matters. An operator config written for
  an earlier release, with a `Custom` entry and no flag, gets no edit box until
  the flag is added.
- The default config flags its `Custom` entry.
- When several entries are flagged, the first one is the custom message.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `crowd-messages`: the custom message box is offered for the flagged entry
  instead of the entry titled `Custom`.

## Impact

- `ceopardy/config.py`, `ServerMessage` in `frontend/src/types.ts` and
  `frontend/src/components/HostFooterDrawer.vue`.
- Operator configs need `"custom": True` on their custom entry.
- Removes the item from `docs/todo-next-major.md`.
