# FiscalLens roadmap tracker

Open **FiscalLens Roadmap** on the Windows desktop. This is a local Python application, independent of the public site. No account, network connection, API key or Python package installation is needed on this PC. The shortcut uses the installed Python 3.15 windowed executable.

## Day-to-day use

- **Search** with Ctrl+F. Try an ID such as B01, a bill such as SB9, or words such as wage calculator. Esc resets search, filters and order.
- **Category** shows completed and total tasks for each area. **Show** offers all, open, ready and complete. Ready means open with all listed prerequisite tasks checked. It cannot determine whether a reviewer, official source or device is available.
- **Sort by** priority, difficulty in either direction, estimated token use in either direction, or ID. A lower priority number is earlier. D1 is easiest and D5 hardest. Estimates cover one implementation pass and testing. See [the scale and assumptions](FISCALLENS-ROADMAP.md#reading-the-estimates).
- Select a row to read its scope and verification criteria. Select a prerequisite link to find that task. Click the left checkbox, press Space on the selected row, or use **Mark complete**. A green checkmark means done. Toggle again to reopen. The total is global even when filters hide some rows.
- **Checklist** and **Research** open the [task list](FISCALLENS-ROADMAP.md) and [peer review](FISCALLENS-RESEARCH.md) in the default desktop application for Markdown.

## How completion works

The checklist in `docs/FISCALLENS-ROADMAP.md` is the saved state. Each update changes a Markdown checkbox. The window checks the file about once a second and also reads it on launch. It does not infer task completion from Git commits or website changes. The repository’s [agent guidance](../AGENTS.md) tells future coding sessions to record completed, verified tasks. Human sign-off remains manual.

The app works offline. Changes are local Git changes until deliberately committed or shared. Keep the checklist with the project when moving or backing it up. Save editor changes before toggling a checkbox to avoid overwriting progress from an older editor buffer. The app does not push, stage or deploy changes.

## Launch or update from the repository root

On this PC the regular `python` command points to a Windows Store alias. Use the working executable below.

```powershell
python3.15 scripts/roadmap.py
python3.15 scripts/roadmap.py --status
```

For an individual task, replace ID with the actual identifier after verifying the result.

```powershell
python3.15 scripts/roadmap.py --done ID
python3.15 scripts/roadmap.py --reopen ID
```

If the folder moves, update the shortcut’s quoted script path and working folder or run the first command from the new location. On another PC use Python 3.11+ with Tkinter for the window. The command-line options do not import Tkinter.

## Editing the list

Copy an existing entry under its category and preserve the Markdown formatting, including the middle dots and en dash in the token range. Give the task a unique ID using the category letter and digits, a unique rank, a description, a verification line and optional prerequisite IDs separated by a comma and space. Prerequisites must have earlier ranks. Update any written totals after changing the list. Check the file with `python3.15 scripts/roadmap.py --status`. The tests use disposable copies.

```powershell
python3.15 -m unittest discover -s tests
```
