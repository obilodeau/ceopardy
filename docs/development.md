# Development tips and tricks

## Devcontainers

See `.devcontainer/`

## Easy testing

In devcontainer:

    CEOPARDY_ONLINE=1 CEOPARDY_GUEST_URL=http://localhost:5173/buzzer.html make run

Then open up http://127.0.0.1:5173/host

On your host:

    python3 helpers/open-windows.py    # on the browser's machine, after starting a game at http://localhost:5173/host
