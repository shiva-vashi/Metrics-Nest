"""Trinetra (service.name Trinetra, its repo name): 3 dashboards, built the same way as RUDRA's (kibana/apps/rudra.py).

Its events are written by Trinetra's src/trinetra/core/logging (events.py builds the ECS document). Every process
writes its own file under <APP_LOGS_ROOT>/Trinetra/Logs:

    a console command     events.jsonl
    the worker, api, web  worker-events.jsonl, api-events.jsonl, web-events.jsonl
    one task run          <run_id>-events.jsonl

Grouping: app.playlist is the task (ingest, build-graph, reindex, ...), app.topic the step (discover, prepare,
documents, finish, ...), app.channel the scope, app.run_id one task run, trace.id one request end to end.

Task lifecycle: task.queued (source), task.started, then the task's own span task.<name> (event.dataset run, with
event.duration; attempt, dry_run), its steps step.<name> (event.dataset step, with event.duration), and one of
task.succeeded, task.failed, task.cancelled, task.retry, task.timeout or task.abandoned.

Slots are filled in the order each call site passes its metadata, so they're fixed per action:

    task.queued      source
    task.<name>      attempt, dry_run
    step.discover    files, skipped                (ingest)
    ingest.progress  done, total, percent, processed, skipped, failed
    graph.document   chunks, entities, relations, failed_chunks
    api.request      method, path, status          (web.request likewise)
"""
from __future__ import annotations

from kibana.common import (
    P95,
    App,
    count,
    dashboard,
    filters,
    last_value,
    metric,
    per_day,
    percentiles,
    terms,
)

APP = App("Trinetra", "Trinetra")
NDJSON = "trinetra.ndjson"
LOG_FOLDER = "Trinetra"   # its logs: <APP_LOGS_ROOT>/Trinetra/Logs
saved_search = APP.saved_search

# The tasks Trinetra registers (src/trinetra/tasks.py, in its order); each run writes a task.<name> span.
TASKS = ("init-collection", "ingest", "set-access", "delete-document", "reindex", "set-alias", "build-graph",
         "purge-tenant", "delete-collection", "init-graph", "init-registry", "maintain-registry", "edit-document",
         "create-tag", "update-tag", "delete-tag", "tag-document", "cancel-session", "terminate-session", "evaluate")
TASK = "app.playlist"
STEP = "app.topic"
QUEUED_SOURCE = "app.metadataKey1Value"              # task.queued: console, api, schedule, ...
DISCOVER_FILES = "app.metadataKey1Value.num"         # step.discover: files found
DISCOVER_SKIPPED = "app.metadataKey2Value.num"       # step.discover: files skipped at discovery
PROGRESS_DONE = "app.metadataKey1Value.num"          # ingest.progress
PROGRESS_TOTAL = "app.metadataKey2Value.num"
PROGRESS_PERCENT = "app.metadataKey3Value.num"
PROGRESS_FAILED = "app.metadataKey6Value.num"
GRAPH_CHUNKS = "app.metadataKey1Value.num"           # graph.document
GRAPH_ENTITIES = "app.metadataKey2Value.num"
GRAPH_RELATIONS = "app.metadataKey3Value.num"
GRAPH_FAILED_CHUNKS = "app.metadataKey4Value.num"
HTTP_PATH = "app.metadataKey2Value"                  # api.request / web.request
HTTP_STATUS = "app.metadataKey3Value.num"

TASK_RUNS = "event.action : (" + " or ".join(f'"task.{t}"' for t in TASKS) + ")"
STEPS = 'event.dataset : "step"'
ENDING_ACTIONS = {"succeeded": "task.succeeded", "failed": "task.failed", "cancelled": "task.cancelled",
                  "timed out": "task.timeout", "abandoned": "task.abandoned", "retried": "task.retry"}
ENDINGS = {label: f'event.action : "{action}"' for label, action in ENDING_ACTIONS.items()}
ENDED = "event.action : (" + " or ".join(f'"{a}"' for a in ENDING_ACTIONS.values()) + ")"
QUEUED = 'event.action : "task.queued"'
FILES_OK = 'event.action : "ingest.file"'
FILES_FAILED = 'event.action : "ingest.file_failed"'
PROGRESS = 'event.action : "ingest.progress"'
DISCOVER = 'event.action : "step.discover"'
GRAPH = 'event.action : "graph.document"'
GRAPH_FAILED = 'event.action : "ingest.graph_failed"'
REQUESTS = 'event.action : ("api.request" or "web.request")'
SERVER_ERRORS = f"{REQUESTS} and {HTTP_STATUS} >= 500"
FAILURE = 'event.outcome : "failure"'
WORKER = 'event.action : ("worker.start" or "worker.stop" or "worker.housekeeping")'
STATUS_CLASSES = {f"{n}xx": f"{HTTP_STATUS} >= {n}00 and {HTTP_STATUS} < {n + 1}00" for n in (2, 3, 4, 5)}


def visualizations() -> list[dict]:
    v = APP.visualization
    return [
        # Tasks
        v("tn-failed-runs", "Trinetra · Failed task runs", "metric", [count(label="Failed runs")],
          'event.action : ("task.failed" or "task.abandoned")',
          "task.failed (no attempts left) or task.abandoned (its process died), in the time range"),
        v("tn-runs-per-day", "Trinetra · Task endings per day", "histogram",
          [count(), per_day(), filters(ENDINGS)], ENDED,
          "How each attempt ended: retried attempts and timeouts are counted as well as the final outcome",
          y_title="Runs"),
        v("tn-runs-by-task", "Trinetra · Task endings by task", "table",
          [count(), terms(TASK, "2", "bucket", 10, missing=False), terms("event.action", "3", "bucket", 10)], ENDED),
        v("tn-run-time", "Trinetra · Run time by task (median, p95)", "histogram",
          [percentiles("event.duration"), terms(TASK, "2", "segment", 10, order_by=P95, missing=False)], TASK_RUNS,
          "The task.<name> span: one attempt from start to end", stacked=False, y_title="Duration"),
        v("tn-queued", "Trinetra · Tasks queued per day by source", "histogram",
          [count(), per_day(), terms(QUEUED_SOURCE, "3", "group", 10, missing=False)], QUEUED,
          "console, api, ...", y_title="Tasks"),
        v("tn-step-time", "Trinetra · Time per step (median, p95)", "histogram",
          [percentiles("event.duration"), terms("event.action", "2", "segment", 15, order_by=P95)], STEPS,
          "step.discover, step.prepare, step.documents, step.finish, ... for every task", stacked=False,
          y_title="Duration"),
        v("tn-step-failures", "Trinetra · Failed steps", "table",
          [count(), terms(TASK, "2", "bucket", 10, missing=False), terms("event.action", "3", "bucket", 10),
           terms("error.code", "4", "bucket", 10)], f"{STEPS} and {FAILURE}"),
        # Ingest
        v("tn-files-per-day", "Trinetra · Files ingested per day", "histogram",
          [count(), per_day(), filters({"indexed": FILES_OK, "failed": FILES_FAILED})],
          'event.action : ("ingest.file" or "ingest.file_failed")',
          "Files skipped as already indexed aren't logged one by one: see the discover and progress panels",
          y_title="Files"),
        v("tn-discovered", "Trinetra · Files found and skipped at discovery", "histogram",
          [metric("sum", DISCOVER_FILES), metric("sum", DISCOVER_SKIPPED, "3"), per_day()], DISCOVER,
          "step.discover: candidates (1) and files skipped by type or size (3)", stacked=False, y_title="Files"),
        v("tn-progress", "Trinetra · Ingest progress by run", "table",
          [metric("max", PROGRESS_PERCENT), metric("max", PROGRESS_DONE, "4"), metric("max", PROGRESS_TOTAL, "5"),
           metric("max", PROGRESS_FAILED, "6"), terms("app.run_id", "2", "bucket", 20, missing=False)], PROGRESS,
          "The latest ingest.progress of each run: percent, files done, total, failed"),
        v("tn-failed-files", "Trinetra · Files that failed to ingest", "table",
          [count(), terms("error.code", "2", "bucket", 10), terms("error.type", "3", "bucket", 10)], FILES_FAILED),
        # Graph
        v("tn-graph-counts", "Trinetra · Graph built per day: entities and relations", "histogram",
          [metric("sum", GRAPH_ENTITIES), metric("sum", GRAPH_RELATIONS, "3"), per_day()], GRAPH,
          "graph.document: entities (1) and relations (3) the LLM extracted", stacked=False, y_title="Count"),
        v("tn-graph-chunks", "Trinetra · Graph chunks per day: read and unreadable", "histogram",
          [metric("sum", GRAPH_CHUNKS), metric("sum", GRAPH_FAILED_CHUNKS, "3"), per_day()], GRAPH,
          "Chunks sent to the LLM (1), and chunks whose answer couldn't be read (3)", stacked=False,
          y_title="Chunks"),
        v("tn-graph-time", "Trinetra · Graph time per document (median, p95)", "line",
          [percentiles("event.duration"), per_day()], GRAPH, y_title="Duration"),
        v("tn-graph-failures", "Trinetra · Documents without a graph", "table",
          [count(), terms("error.code", "2", "bucket", 10), terms("error.type", "3", "bucket", 10)], GRAPH_FAILED,
          "ingest.graph_failed: the document is searchable; run build-graph for it once Neo4j and the LLM answer"),
        # API and web
        v("tn-requests-per-day", "Trinetra · Requests per day by status", "histogram",
          [count(), per_day(), filters(STATUS_CLASSES)], REQUESTS, y_title="Requests"),
        v("tn-request-latency", "Trinetra · Request latency by path (median, p95)", "histogram",
          [percentiles("event.duration"), terms(HTTP_PATH, "2", "segment", 15, order_by=P95, missing=False)],
          REQUESTS, stacked=False, y_title="Duration"),
        v("tn-request-latency-day", "Trinetra · Request latency per day (median, p95)", "line",
          [percentiles("event.duration"), per_day(), terms("event.action", "3", "group", 2, order_by=P95)], REQUESTS,
          "api.request and web.request", y_title="Duration"),
        v("tn-requests-by-path", "Trinetra · Requests by path and status", "table",
          [count(), metric("max", "event.duration", "5"), terms(HTTP_PATH, "2", "bucket", 30, missing=False),
           terms(HTTP_STATUS, "3", "bucket", 10), terms("event.action", "4", "bucket", 2)], REQUESTS),
        v("tn-server-errors", "Trinetra · Server errors (5xx)", "metric", [count(label="5xx responses")],
          SERVER_ERRORS),
        # Errors
        v("tn-errors-per-day", "Trinetra · Failures per day by error code", "histogram",
          [count(), per_day(), terms("error.code")], FAILURE, y_title="Failures"),
        v("tn-top-errors", "Trinetra · Top failures", "table",
          [count(), terms("event.action", "2", "bucket", 20), terms("error.code", "3", "bucket", 10)], FAILURE),
        v("tn-warnings", "Trinetra · Warnings and errors per day by logger", "histogram",
          [count(), per_day(), terms("log.logger", "3", "group", 10)], 'log.level : ("warning" or "error")',
          "Includes third-party libraries (library.log)", y_title="Events"),
        v("tn-worker", "Trinetra · Worker events", "table",
          [count(), last_value("message", "4"), terms("event.action", "2", "bucket", 5),
           terms("host.name", "3", "bucket", 5)], WORKER, "worker.start, worker.stop and housekeeping"),
    ]


def saved_searches() -> list[dict]:
    return [
        saved_search("tn-search-runs", "Trinetra · Task runs", f"{QUEUED} or {ENDED} or {TASK_RUNS}",
                     ["event.action", TASK, "event.outcome", "app.run_id", "message"]),
        saved_search("tn-search-run", "Trinetra · One run (edit the app.run_id)",
                     'app.run_id : "paste-a-run-id-here"',
                     ["event.action", STEP, "event.outcome", "event.duration", "message"],
                     "Replace the app.run_id with one from the progress table: its queueing, steps, files and ending"),
        saved_search("tn-search-ingest-failures", "Trinetra · Files and graphs that failed",
                     f"{FILES_FAILED} or {GRAPH_FAILED}",
                     ["event.action", "app.run_id", "error.code", "error.message"]),
        saved_search("tn-search-errors", "Trinetra · Errors and warnings",
                     f'{FAILURE} or log.level : ("warning" or "error")',
                     ["log.level", "event.action", "log.logger", "error.code", "error.message"]),
    ]


def dashboards() -> list[dict]:
    viz, search = "visualization", "search"
    return [
        dashboard("tn-dashboard-tasks", "Trinetra · Tasks and ingest",
                  "Did the tasks succeed, how long they took, and what was ingested", [
            (viz, "tn-failed-runs", 12, 8), (viz, "tn-runs-by-task", 36, 8),
            (viz, "tn-runs-per-day", 24, 14), (viz, "tn-queued", 24, 14),
            (viz, "tn-run-time", 24, 14), (viz, "tn-step-time", 24, 14),
            (viz, "tn-files-per-day", 24, 12), (viz, "tn-discovered", 24, 12),
            (viz, "tn-progress", 24, 14), (viz, "tn-failed-files", 24, 14),
            (viz, "tn-step-failures", 48, 10),
            (search, "tn-search-runs", 48, 15),
            (search, "tn-search-run", 48, 15),
        ]),
        dashboard("tn-dashboard-api", "Trinetra · API and web", "How the API and web UI answer, and how fast", [
            (viz, "tn-server-errors", 12, 8), (viz, "tn-requests-per-day", 36, 14),
            (viz, "tn-request-latency", 24, 14), (viz, "tn-request-latency-day", 24, 14),
            (viz, "tn-requests-by-path", 48, 15),
        ]),
        dashboard("tn-dashboard-graph-errors", "Trinetra · Graph and errors",
                  "What the entity graph gained, and what failed", [
            (viz, "tn-graph-counts", 24, 14), (viz, "tn-graph-chunks", 24, 14),
            (viz, "tn-graph-time", 24, 12), (viz, "tn-graph-failures", 24, 12),
            (viz, "tn-errors-per-day", 24, 14), (viz, "tn-top-errors", 24, 14),
            (viz, "tn-warnings", 32, 12), (viz, "tn-worker", 16, 12),
            (search, "tn-search-ingest-failures", 48, 15),
            (search, "tn-search-errors", 48, 15),
        ]),
    ]


def saved_objects() -> list[dict]:
    """Every object of the app, each one after the objects it references (the data view comes first)."""
    return [*visualizations(), *saved_searches(), *dashboards()]
