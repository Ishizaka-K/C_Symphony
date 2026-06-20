# Claude Symphony Qt

Claude Symphony is a PySide6 desktop app that connects kanban-style project items to Claude CLI skill sessions.

## Requirements

- Python 3.9.6 compatible runtime
- PySide6
- `claude` CLI available on `PATH`

The app starts Claude with stream JSON input/output and sends skill slash commands through stdin. The real CLI is required for normal use.

## Run

```bash
python -m app.main
```

For test environments, `tests/fake_claude.py` implements the expected `--input-format stream-json` echo behavior and exits with code 0 on stdin EOF. Point `CLAUDE_CLI` at it when launching the app:

```bash
CLAUDE_CLI="$PWD/tests/fake_claude.py" python -m app.main
```

## Project Data

`StateManager` stores project state under the configured Claude Symphony home directory and creates each project vault under the configured vault root. Create or select a project from the toolbar, add items to the board, then start a skill from a card or the detail panel.
# C_Symphony
