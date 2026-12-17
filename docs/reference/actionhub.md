---
title: ActionHub tasks
last_updated: 2026-12-17
---

[Docs](../INDEX.md) › Reference › ActionHub tasks

# ActionHub tasks

ActionHub, the shared task portal (`D:\Work\Orgs\shiva-vashi\Project-ActionHub`), runs Metrics-Nest's tasks through
`python -m tools.tasks`. It reads them from `task-manifest.json` at the repository root, which follows ActionHub's
task contract v1 (a copy is in `contract/actionhub/`).

## Tasks

| Task | Command | Inputs | Notes |
|---|---|---|---|
| `build-kibana` | `python -m tools.tasks build-kibana` | None | Rewrites `kibana/objects/<app>.ndjson` for every app, like `python -m kibana.build`. Exclusive: ActionHub doesn't start another exclusive Metrics-Nest task beside it. One progress item per app. |
| `validate-events` | `python -m tools.tasks validate-events --paths <path>... [--app <app>]` | `paths` (required): `*events.jsonl` files or folders to search. `app` (optional): `rudra`, `phonetic-validator`, `trinetra` or `pdf-extractor`; left out, any registered app | Runs `tools/validate_events.py` and prints its report. Prints only, so it writes no progress events. |

The PowerShell scripts (`setup.ps1`, `compare.ps1`) aren't ActionHub tasks: they take cluster passwords, and the
contract has no way to keep an input secret.

| Exit code | ActionHub outcome |
|---|---|
| `0` | succeeded |
| `1` | failed (for `validate-events`, the files break the schema) |
| `2` | invalid_input (a missing or unknown option) |

## The manifest

`tools/tasks.py` declares each task and its inputs once, in `TASKS`. The command line and the manifest are both
built from it. After changing a task, rewrite the manifest:

```powershell
python -m tools.tasks --write-task-manifest
```

`tests/test_actionhub_contract.py` fails when the committed `task-manifest.json` differs from what this writes. To
add a task, add a `Task` to `TASKS` with its `TaskInput`s and a `run` function, rewrite the manifest, and run the
contract tests.

## Progress events

ActionHub starts each run with `ACTIONHUB_RUN_ID` and `ACTIONHUB_EVENTS_FILE`. `tools/actionhub.py` appends one JSON
event per line to that file. For `build-kibana` it writes:

| Event | When |
|---|---|
| `run.started` | Before the first app, with `progress.total` set to the number of apps |
| `item.started` | Before each app's file: its `APPS` key as the ID, its `.ndjson` name as the name |
| `item.finished`, then `run.progress` | After each app's file, `succeeded`, or `failed` with the error |
| `log` | An app's file failed |
| `run.finished` | After the last app, `succeeded`, or `failed` when an app failed |

Without `ACTIONHUB_EVENTS_FILE` nothing is written, so a run started by hand behaves as it always did. Writing
events is best effort: a failed write is reported on standard error and doesn't stop the run.

## Contract tests

The contract tests need `jsonschema` and `rfc3339-validator`:

```powershell
uv run --no-project --with pytest --with jsonschema --with rfc3339-validator python -m pytest tests/test_actionhub_contract.py
```

They check that:

- the manifest follows the contract and is current
- every task's command line, built by the contract's `build_argv`, parses to the right task and values
- `build-kibana`'s events are valid, start with `run.started` and end with `run.finished`
- nothing is written when the variable is unset

The files in `contract/actionhub/` are copies. Don't edit them here; the `actionhub-sync` skill updates them from
Project-ActionHub.
