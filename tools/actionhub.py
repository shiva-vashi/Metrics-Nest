"""Progress events for ActionHub, the shared task portal (task contract v1, a copy in contract/actionhub/).

ActionHub starts `python -m tools.tasks` with two environment variables: ACTIONHUB_RUN_ID, the run's ID, and
ACTIONHUB_EVENTS_FILE, the file to append progress events to, one JSON object per line. When the events file isn't
set, Events writes nothing: a run started by hand behaves as it always did.

Events are best effort: a failed write is reported on stderr and doesn't stop the run. The exit code still decides
how ActionHub sees the run (the manifest's invoke.exit_codes, tools.tasks.OUTCOMES).
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

EVENTS_FILE_VAR = "ACTIONHUB_EVENTS_FILE"
RUN_ID_VAR = "ACTIONHUB_RUN_ID"
SCHEMA_VERSION = "1"
LOCAL_RUN_ID = "local"   # the run ID when only the events file is set
MAX_MESSAGE = 2000


class Events:
    """Appends one run's progress events to `path`; does nothing when `path` is None."""

    def __init__(self, path: Path | None, run_id: str = LOCAL_RUN_ID) -> None:
        self.path = path
        self.run_id = run_id or LOCAL_RUN_ID
        self.done = 0
        self.total: int | None = None

    @classmethod
    def from_environment(cls) -> Events:
        path = os.environ.get(EVENTS_FILE_VAR, "").strip()
        return cls(Path(path) if path else None, os.environ.get(RUN_ID_VAR, "").strip())

    def run_started(self, total: int | None = None) -> None:
        self.total = total
        self._write("run.started", progress=self._progress())

    def item_started(self, item_id: str, name: str) -> None:
        self._write("item.started", item={"id": item_id, "name": name})

    def item_finished(self, item_id: str, name: str, status: str, error: str = "") -> None:
        self.done += 1
        fields: dict[str, Any] = {"item": {"id": item_id, "name": name, "status": status},
                                  "progress": self._progress()}
        if error:
            fields["error"] = {"message": _message(error)}
        self._write("item.finished", **fields)
        self._write("run.progress", progress=self._progress())

    def log(self, level: str, message: str) -> None:
        self._write("log", level=level, message=_message(message))

    def run_finished(self, outcome: str) -> None:
        self._write("run.finished", outcome=outcome, progress=self._progress())

    def _progress(self) -> dict[str, Any]:
        return {"done": self.done, "total": self.total}

    def _write(self, name: str, **fields: Any) -> None:
        if self.path is None:
            return
        event = {"schema_version": SCHEMA_VERSION, "time": datetime.now().astimezone().isoformat(timespec="seconds"),
                 "run_id": self.run_id, "event": name, **fields}
        try:
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(event, ensure_ascii=False) + "\n")
        except OSError as e:
            print(f"ActionHub events: can't write {self.path}: {e}", file=sys.stderr)


def _message(text: str) -> str:
    return (text.splitlines()[0] if text else "")[:MAX_MESSAGE]
