# Editor setup (VS Code)

Any editor works with the CLI. VS Code is the recommended one because the
**OCP CAD Viewer** extension docks a live 3D viewer next to the code, and because the
debugger and viewer work together: you can stop inside a builder and look at the
half-built geometry.

## Install

```bash
brew install --cask visual-studio-code      # also links the `code` CLI
code --install-extension bernhard-42.ocp-cad-viewer \
     --install-extension ms-python.python --install-extension ms-python.vscode-pylance \
     --install-extension charliermarsh.ruff --install-extension tamasfe.even-better-toml
uv sync
code .
```

When you open the folder, VS Code offers the workspace's recommended extensions
(`.vscode/extensions.json`), so the `--install-extension` line is optional. The cask is
marked *auto-updates*: VS Code updates itself, and `brew upgrade` leaves it alone unless
you pass `--greedy`.

!!! note "Interpreter"
    The workspace points at `.venv/bin/python` (created by `uv sync`). If Pylance shows
    unresolved `build123d` imports, run **Python: Select Interpreter** and pick `.venv`.
    Dependencies are managed by uv only: if the OCP extension offers to install
    `ocp_vscode` or other packages for you, decline. They're already in the dev group.

## What's committed vs personal

| committed in `.vscode/` | yours (user settings / a Profile) |
|---|---|
| `extensions.json`: required extensions | theme, fonts, keymap |
| `settings.json`: interpreter, ruff-on-save, pytest, excludes | personal extensions (GitLens, Error Lens, …) |
| `tasks.json`: mod3l / test / lint tasks | `keybindings.json` (per-user by design) |
| `launch.json`: debug configs | |

Consider making a **Profile** for this work: **Profiles: New Profile…**, or
`code --profile CAD .`. A profile has its own extensions, settings and keybindings, so
this setup stays lean and separate from anything else you use VS Code for.

Coming from IntelliJ/PyCharm:

- **IntelliJ IDEA Keybindings** (`k--kato.intellij-idea-keybindings`) maps the familiar
  shortcuts. Double-Shift search becomes Cmd+P / Cmd+Shift+P.
- **GitLens** gets you close to IntelliJ's blame, history and compare.
- Run configurations ≈ `launch.json`; external tools / Makefile runner ≈ `tasks.json`.

## The viewer

Open the panel with **OCP CAD Viewer: Open Viewer** from the command palette. It listens
on port 3939, and anything that calls `ocp_vscode.show()` draws into it: `mod3l show`,
the tasks below, the debugger, scratch scripts. The standalone browser viewer
(`make viewer`) uses the same port, so run one or the other, not both.

## Tasks (Cmd+Shift+P → *Tasks: Run Task*)

"Current part" tasks pass the open file; `mod3l` accepts a part module's path in place
of the part name. Modules that register several parts need the name.

| task | does |
|---|---|
| **mod3l: check current part** (Cmd+Shift+B) | `mod3l check <file> --all-variants` |
| mod3l: show current part in viewer | `mod3l show <file>` |
| mod3l: show current part variant… | prompts for a variant name |
| mod3l: render current part (PNG) | six-view render, opened in an editor tab |
| mod3l: export current part | STEP + STL + 3MF → `build/exports/` |
| mod3l: check all parts | `make check` |
| test: fast / test: all | pytest (the Testing sidebar also works: click ▶ or 🐞 per test) |
| lint: fix + format | `make fmt` |
| viewer: standalone / docs: serve | background servers |

To bind tasks to keys, add entries to your **user** `keybindings.json`
(**Preferences: Open Keyboard Shortcuts (JSON)**):

```json
[
  { "key": "cmd+alt+v", "command": "workbench.action.tasks.runTask",
    "args": "mod3l: show current part in viewer" },
  { "key": "cmd+alt+r", "command": "workbench.action.tasks.runTask",
    "args": "mod3l: render current part (PNG)" },
  { "key": "cmd+alt+t", "command": "workbench.action.tasks.test" }
]
```

## Debugging geometry (F5)

With a part module open, **F5 → "mod3l: debug current part → viewer"** builds it under
the debugger and sends the result to the viewer. To see intermediate state, set a
breakpoint in the builder and run this in the Debug Console:

```python
from ocp_vscode import show

show(bp.part)  # builder mode: everything the BuildPart has so far
show(body, cutter)  # algebra mode: any intermediate shapes, side by side
```

This is the closest thing to scrubbing the Fusion timeline, and the fastest way to
diagnose a boolean that removed the wrong material or a fillet that fails
(`StdFail_NotDone`). The second config, *debug current part check*, sets
`justMyCode: false` so you can step into build123d itself.

## Scratch scripts

`scratch/` is gitignored. Use it for exploration before something becomes a part:

```python
# scratch/try.py
from ocp_vscode import show
from mod3l.core.registry import get

show(get("l-bracket").build(width=30))
```

Run it with **F5 → "Python: current file"**, or `uv run python scratch/try.py`.

## Troubleshooting the viewer

**`mod3l show` says "No OCP CAD Viewer listening".** Opening the OCP sidebar does not
start the viewer. In the sidebar's *Viewer Manager*, a `STOPPED` entry means no viewer
server is running. Start it with **OCP CAD Viewer: Open Viewer** from the command palette,
or the start (▶) action on that entry, and wait for the 3D panel to open. Then check it is
up with `lsof -nP -iTCP:3939 -sTCP:LISTEN`.

If it still won't start:

- **Interpreter:** the extension uses the Python interpreter VS Code has selected for
  the workspace. Run **Python: Select Interpreter** → `./.venv/bin/python`.
- **Logs:** View → Output, then pick *OCP CAD Viewer* in the dropdown.
- **Port clash:** only one viewer can own :3939. Stop `make viewer` if it's running, or
  point the client at another port with `mod3l show <part> --port N` or `OCP_PORT=N`.
- **Fallback:** `make viewer` and the browser tab work the same way, without the extension.

`~/.ocpvscode` is the registry of viewers the client knows about. Stale entries are
harmless, because only ports that are actually listening are used.
