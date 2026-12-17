"""The tasks ActionHub, the shared task portal, can run, and the command line that runs them.

    python -m tools.tasks build-kibana                              # rewrite kibana/objects/*.ndjson
    python -m tools.tasks validate-events --paths <file or folder>... [--app <app>]
    python -m tools.tasks --write-task-manifest                     # rewrite task-manifest.json

TASKS is the one place each task and its inputs are declared: the parser and task-manifest.json are both built from
it, and tests/test_actionhub_contract.py fails when the committed manifest is out of date. Runs write ActionHub
progress events only when ACTIONHUB_EVENTS_FILE is set (tools/actionhub.py).

Exit codes: 0 succeeded, 1 failed, 2 invalid input (argparse's usage error).
"""
from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kibana import build
from tools import validate_events
from tools.actionhub import SCHEMA_VERSION, Events

ROOT = Path(__file__).resolve().parent.parent
MANIFEST_FILE = ROOT / "task-manifest.json"
APP_NAME = "Metrics-Nest"
APP_DESCRIPTION = ("The Elasticsearch, Kibana, and Filebeat setup every app on this host shares: its dashboards "
                   "and the checks on the apps' events.")
COMMAND = ["python", "-m", "tools.tasks"]
OUTCOMES: dict[int, str] = {0: "succeeded", 1: "failed", 2: "invalid_input"}


@dataclass(frozen=True)
class TaskInput:
    """One input of a task, and the flag that carries it (kind: value, switch, or list)."""
    name: str
    type: str
    description: str
    flag: str
    kind: str = "value"
    required: bool = False
    enum: tuple[str, ...] = ()


@dataclass(frozen=True)
class Task:
    name: str
    description: str
    category: str
    run: Callable[[argparse.Namespace], int]
    inputs: tuple[TaskInput, ...] = ()
    exclusive: bool = False
    prints_only: bool = False


def run_build_kibana(args: argparse.Namespace) -> int:
    """Rebuild every app's .ndjson, one progress item per app."""
    events = Events.from_environment()
    apps = list(build.APPS.items())
    events.run_started(total=len(apps))
    for key, app in apps:
        events.item_started(key, app.NDJSON)
        try:
            path = build.build_app(app)
        except Exception as e:
            events.item_finished(key, app.NDJSON, "failed", error=str(e))
            events.log("error", f"{app.NDJSON}: {e}")
            events.run_finished("failed")
            raise
        print(f"Wrote {path}")
        events.item_finished(key, app.NDJSON, "succeeded")
    events.run_finished("succeeded")
    return 0


def run_validate_events(args: argparse.Namespace) -> int:
    return validate_events.main([*args.paths, *(["--app", args.app] if args.app else [])])


TASKS: tuple[Task, ...] = (
    Task(name="build-kibana",
         description="Rebuild kibana/objects/<app>.ndjson for every app from kibana/apps/: the saved objects "
                     "setup.ps1 loads into Kibana.",
         category="build", run=run_build_kibana, exclusive=True),
    Task(name="validate-events",
         description="Check an app's *events.jsonl files against the shared event schema, and list the dashboard "
                     "actions they never contain.",
         category="checks", run=run_validate_events, prints_only=True,
         inputs=(
             TaskInput("paths", "array", "The *events.jsonl files, or folders to search, such as "
                       "D:\\Work\\Meta data\\Phonetic-Validator\\Logs", "--paths", kind="list", required=True),
             TaskInput("app", "string", "Only accept this app's service.name; leave it out for any registered app",
                       "--app", enum=tuple(build.APPS)),
         )),
)


def parser() -> argparse.ArgumentParser:
    """The command line, built from TASKS: one subcommand per task, one option per input."""
    top = argparse.ArgumentParser(prog="python -m tools.tasks", description="Metrics-Nest tasks for ActionHub")
    top.add_argument("--write-task-manifest", action="store_true", help=f"Rewrite {MANIFEST_FILE.name} and exit")
    subs = top.add_subparsers(dest="task", metavar="TASK")
    for task in TASKS:
        sub = subs.add_parser(task.name, help=task.description, description=task.description)
        for spec in task.inputs:
            dest = spec.name
            if spec.kind == "switch":
                sub.add_argument(spec.flag, dest=dest, action="store_true", help=spec.description)
            elif spec.kind == "list":
                sub.add_argument(spec.flag, dest=dest, nargs="+", required=spec.required, help=spec.description)
            else:
                sub.add_argument(spec.flag, dest=dest, required=spec.required, choices=spec.enum or None,
                                 help=spec.description)
    return top


def task_manifest() -> dict[str, Any]:
    """task-manifest.json, as the contract's schema lays it out."""
    return {
        "schema_version": SCHEMA_VERSION,
        "app": {"name": APP_NAME, "description": APP_DESCRIPTION},
        "invoke": {"command": COMMAND, "exit_codes": {str(code): outcome for code, outcome in OUTCOMES.items()}},
        "tasks": [_task(task) for task in TASKS],
    }


def _task(task: Task) -> dict[str, Any]:
    inputs: dict[str, Any] = {"type": "object", "properties": {i.name: _input(i) for i in task.inputs}}
    required = [i.name for i in task.inputs if i.required]
    if required:
        inputs["required"] = required
    entry: dict[str, Any] = {"name": task.name, "description": task.description, "category": task.category,
                             "argv": [task.name], "inputs": inputs}
    if task.exclusive:
        entry["exclusive"] = True
    if task.prints_only:
        entry["prints_only"] = True
    return entry


def _input(spec: TaskInput) -> dict[str, Any]:
    entry: dict[str, Any] = {"type": spec.type, "description": spec.description}
    if spec.type == "array":
        entry["items"] = {"type": "string"}
        if spec.required:
            entry["minItems"] = 1
    if spec.enum:
        entry["enum"] = list(spec.enum)
    entry["x-cli"] = {"flag": spec.flag} if spec.kind == "value" else {"flag": spec.flag, "kind": spec.kind}
    return entry


def write_task_manifest(path: Path = MANIFEST_FILE) -> Path:
    """Write the manifest to `path`: 2-space indent, UTF-8, a final newline."""
    path.write_text(json.dumps(task_manifest(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return path


def main(argv: Sequence[str] | None = None) -> int:
    cli = parser()
    args = cli.parse_args(argv)
    if args.write_task_manifest:
        print(f"Wrote {write_task_manifest()}")
        return 0
    if not args.task:
        cli.error("name a task, or pass --write-task-manifest")
    return next(t for t in TASKS if t.name == args.task).run(args)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
