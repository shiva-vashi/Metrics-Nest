"""Checks an app's real event files against the shared schema before (or after) Filebeat ships them.

    python -m tools.validate_events "D:\\Work\\Meta data\\Phonetic-Validator\\Logs"
    python -m tools.validate_events path\\to\\some-events.jsonl --app phonetic-validator

Every line must be one JSON document that Elasticsearch can index and the dashboards can read
(docs/reference/event-schema.md):

    errors     not JSON; a required field missing; a field the template doesn't map (dynamic: false keeps it
               but nothing can search or chart it); null or empty values; a log.level, event.outcome,
               event.duration, or date the template would reject or misread; more than 10 metadata slots, or
               a slot with a value and no name; a service.name that isn't a registered app, or isn't the repo
               name its Logs folder says
    warnings   an error.code outside the shared list (allowed, but list it in the app's docs); a message over
               2 KB (it will be truncated by the app's own cap, so this means the cap is missing)

It also lists the event.action values each app's dashboards query that none of the files contain, so a
renamed event shows up here rather than as an empty panel. Exit code 1 when there are errors.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from types import ModuleType

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "elasticsearch" / "index-template.json"

REQUIRED = ("@timestamp", "message", "log.level", "service.name", "event.dataset", "event.action")
LEVELS = {"debug", "info", "warning", "error", "critical"}
OUTCOMES = {"success", "failure", "unknown"}
DATES = ("@timestamp", "event.start", "event.end")
SLOTS = 10
MAX_MESSAGE = 2048
ERROR_CODES = {"quota_exceeded", "upload_limit", "auth", "http_4xx", "http_5xx", "timeout", "connection",
               "llm_unreachable", "cuda_oom", "tts_failed", "no_visuals", "validation", "topic_unavailable",
               "not_found", "config", "dependency_missing", "interrupted", "unknown"}
SLOT_KEY = re.compile(r"^app\.metadataKey(\d+)(Name|Value)$")
ACTION_LITERAL = re.compile(r'event\.action : (?:"([^"]+)"|\(([^)]*)\))')


def mapped_fields(template_path: Path = TEMPLATE) -> set[str]:
    """Every leaf field the template maps (without multi-fields: documents never write those)."""
    template = json.loads(template_path.read_text(encoding="utf-8"))
    found: set[str] = set()

    def walk(props: dict, prefix: str = "") -> None:
        for name, spec in props.items():
            if "properties" in spec:
                walk(spec["properties"], f"{prefix}{name}.")
            else:
                found.add(prefix + name)

    walk(template["template"]["mappings"]["properties"])
    return found


def leaves(doc: dict, prefix: str = ""):
    """(dotted field, value) for every leaf of a document; a list's items share their field."""
    for key, value in doc.items():
        name = prefix + key
        if isinstance(value, dict):
            if not value:
                yield name, value
            yield from leaves(value, name + ".")
        else:
            yield name, value


def parse_date(text) -> bool:
    if not isinstance(text, str):
        return False
    try:
        datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return False
    return True


def check_event(doc: dict, fields: set[str], services: set[str], folder_service: str = "") -> tuple[list[str], list[str]]:
    """(errors, warnings) for one event document."""
    errors: list[str] = []
    warnings: list[str] = []
    flat = dict(leaves(doc))

    for name in REQUIRED:
        if flat.get(name) in (None, ""):
            errors.append(f"missing {name}")
    for name, value in flat.items():
        if value is None or value == "" or value == {} or value == []:
            errors.append(f"{name} is empty (leave it out instead)")
        if name not in fields:
            errors.append(f"{name} isn't mapped in the template")

    service = flat.get("service.name")
    if service and services and service not in services:
        errors.append(f"service.name {service!r} isn't a registered app ({', '.join(sorted(services))})")
    if service and folder_service and service != folder_service:
        errors.append(f"service.name {service!r} doesn't match its Logs folder's repo name {folder_service!r}")

    level = flat.get("log.level")
    if level and level not in LEVELS:
        errors.append(f"log.level {level!r} isn't one of {sorted(LEVELS)}")
    outcome = flat.get("event.outcome")
    if outcome is not None and outcome not in OUTCOMES:
        errors.append(f"event.outcome {outcome!r} isn't one of {sorted(OUTCOMES)}")
    duration = flat.get("event.duration")
    if duration is not None and (isinstance(duration, bool) or not isinstance(duration, int) or duration < 0):
        errors.append(f"event.duration {duration!r} must be whole nanoseconds (a non-negative integer)")
    for name in DATES:
        if name in flat and not parse_date(flat[name]):
            errors.append(f"{name} {flat[name]!r} isn't an ISO 8601 date")
    if "app.schema" in flat and flat["app.schema"] != 1:
        errors.append(f"app.schema {flat['app.schema']!r}: the template is schema 1")

    slots: dict[int, set[str]] = defaultdict(set)
    for name in flat:
        m = SLOT_KEY.match(name)
        if m:
            slots[int(m.group(1))].add(m.group(2))
    if slots:
        numbers = sorted(slots)
        if numbers[-1] > SLOTS:
            errors.append(f"metadata slot {numbers[-1]}: only {SLOTS} are mapped")
        if numbers != list(range(1, len(numbers) + 1)):
            errors.append(f"metadata slots {numbers} have a gap: dashboards read values by slot number")
        for number, parts in slots.items():
            # A name alone is an empty value the app left out, as the schema asks; a value alone is unreadable.
            if "Name" not in parts:
                errors.append(f"metadata slot {number} has a value but no name")
    if flat.get("app.metadataDropped"):
        warnings.append(f"{flat['app.metadataDropped']} metadata value(s) dropped past slot {SLOTS}")

    code = flat.get("error.code")
    if code and code not in ERROR_CODES:
        warnings.append(f"error.code {code!r} isn't in the shared list (document it in the app's repo)")
    message = flat.get("message")
    if isinstance(message, str) and len(message) > MAX_MESSAGE:
        warnings.append(f"message is {len(message)} characters (over {MAX_MESSAGE})")
    return errors, warnings


def folder_service_of(path: Path) -> str:
    """The repo name a file's folder implies: <APP_LOGS_ROOT>/<RepoName>/Logs/<file>, else ""."""
    parent = path.parent
    return parent.parent.name if parent.name == "Logs" else ""


def event_files(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for path in paths:
        if path.is_dir():
            files += sorted(p for p in path.rglob("*") if p.is_file() and "events.jsonl" in p.name)
        else:
            files.append(path)
    return files


def dashboard_actions(app: ModuleType) -> set[str]:
    """The event.action values an app's visualizations and saved searches query by name (not by wildcard)."""
    actions: set[str] = set()
    for obj in app.saved_objects():
        meta = obj["attributes"].get("kibanaSavedObjectMeta", {})
        if obj["type"] not in ("visualization", "search"):
            continue
        query = json.loads(meta["searchSourceJSON"])["query"]["query"]
        for single, group in ACTION_LITERAL.findall(query):
            actions |= {single} if single else set(re.findall(r'"([^"]+)"', group))
    return actions


@dataclass
class Report:
    lines: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    actions: Counter = field(default_factory=Counter)   # (service, action) -> events

    @property
    def ok(self) -> bool:
        return not self.errors


def validate(paths: list[Path], apps: dict[str, ModuleType] | None = None, template: Path = TEMPLATE,
             max_listed: int = 50) -> Report:
    if apps is None:
        from kibana import build
        apps = build.APPS
    fields = mapped_fields(template)
    services = {app.APP.service for app in apps.values()}
    report = Report()
    seen_errors: Counter = Counter()
    for path in event_files(paths):
        folder_service = folder_service_of(path)
        with path.open(encoding="utf-8") as lines:
            for number, line in enumerate(lines, 1):
                if not line.strip():
                    continue
                report.lines += 1
                where = f"{path.name}:{number}"
                try:
                    doc = json.loads(line)
                except json.JSONDecodeError as e:
                    report.errors.append(f"{where}: not JSON ({e.msg})")
                    continue
                if not isinstance(doc, dict):
                    report.errors.append(f"{where}: not a JSON object")
                    continue
                errors, warnings = check_event(doc, fields, services, folder_service)
                action = doc.get("event", {}).get("action", "?") if isinstance(doc.get("event"), dict) else "?"
                service = doc.get("service", {}).get("name", "?") if isinstance(doc.get("service"), dict) else "?"
                report.actions[(service, action)] += 1
                for problem in errors:
                    seen_errors[problem] += 1
                    if seen_errors[problem] <= 3 and len(report.errors) < max_listed:   # the same problem, a few times
                        report.errors.append(f"{where} ({action}): {problem}")
                report.warnings += [f"{where} ({action}): {w}" for w in warnings][:max(0, max_listed - len(report.warnings))]
    report.repeated = {p: n for p, n in seen_errors.items() if n > 3}
    return report


def missing_actions(report: Report, apps: dict[str, ModuleType]) -> dict[str, set[str]]:
    """Per app whose events were read: the actions its dashboards query that no file contained."""
    out = {}
    for name, app in apps.items():
        found = {action for (service, action) in report.actions if service == app.APP.service}
        if found:
            out[name] = dashboard_actions(app) - found
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check event files against the shared schema")
    parser.add_argument("paths", nargs="+", type=Path, help="*events.jsonl files, or folders to search")
    parser.add_argument("--app", help="Only accept this app's service.name (a key of kibana.build.APPS)")
    args = parser.parse_args(argv)

    from kibana import build
    apps = build.APPS
    if args.app:
        if args.app not in apps:
            parser.error(f"unknown app {args.app!r}; apps: {', '.join(apps)}")
        apps = {args.app: apps[args.app]}
    files = event_files(args.paths)
    if not files:
        print("No *events.jsonl* files found", file=sys.stderr)
        return 1

    report = validate(args.paths, apps)
    print(f"Read {report.lines} events from {len(files)} file(s)")
    for (service, action), n in sorted(report.actions.items()):
        print(f"  {service:<20} {action:<28} {n}")
    for warning in report.warnings:
        print(f"WARN  {warning}")
    for error in report.errors:
        print(f"ERROR {error}")
    for problem, n in getattr(report, "repeated", {}).items():
        print(f"ERROR ... {problem}: {n} events in all")
    for name, missing in missing_actions(report, apps).items():
        if missing:
            print(f"INFO  {name}: dashboards query actions these files don't have (fine if those commands "
                  f"didn't run): {', '.join(sorted(missing))}")
    print("OK: every event fits the schema" if report.ok else f"FAILED: {len(report.errors)}+ problems")
    return 0 if report.ok else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
