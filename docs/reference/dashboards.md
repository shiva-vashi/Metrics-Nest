---
title: Dashboards
last_updated: 2026-12-20
---

[Docs](../INDEX.md) › Reference › Dashboards

# Dashboards

Find them in Kibana under **☰ › Dashboards**: search for the app's name. All of them use the data view **All
apps events**, and every panel only sees its own app's `service.name`.

## RUDRA (`Project-Rudra`)

Moved from RUDRA's `deploy/elastic`. Changes: every panel filters on `service.name : "Project-Rudra"`, and the
object IDs start with `rudra-` instead of `yta-`. RUDRA's
`docs/operations/logging.md` describes the panels and the metadata slots they read.

| Dashboard | Time range | Shows |
|---|---|---|
| RUDRA · Daily operations | 30 days | Last exit code, pending uploads, videos by status, runs, errors per run, failed videos |
| RUDRA · Pipeline performance | 30 days | Time per step, slowest topics, visual sources, cache hits, last step per topic |
| RUDRA · LLM, TTS, and images | 30 days | LLM latency, tokens and speed, TTS real-time factor, SDXL time |
| RUDRA · External APIs and errors | 30 days | Failures by code, API status and latency, quota hits, API server starts |
| RUDRA · Backlog and uploads | 90 days | Queue depth, pending uploads, uploads per day |
| RUDRA · Uploads and overwrites | 30 days | Uploads, replaced and kept old videos, failed deletes |
| RUDRA · Validation | 30 days | Rule and gate results, script drafts and length, concept reviews, audio checks |

Saved searches: Failed videos, Errors, Runs, Uploads, Replaced videos, Overwrite problems, One video's journey,
Script reviews and validation failures, and Validation rule warnings and failures.

## Phonetic Validator (`Phonetic-Validator`)

Built from the events of Phonetic-Validator's `refactor/logging-and-tasks` branch (its
`docs/operations/monitoring.md` lists them). Object IDs start with `pv-`. Two kinds of process write events:
its commands (`python main.py ...`) and library sessions, where another app calls `lookup()`; a session's
`app.channel` is the calling app.

| Dashboard | Time range | Shows |
|---|---|---|
| Phonetic · Runs and words | 30 days | Failed runs, runs by command and exit code, words by status and confidence, generated / review / LLM counts per run, agreeing sources, changed words, words for review |
| Phonetic · Library lookups | 30 days | Lookups per day by calling app, lookup time, status, sessions per app, most looked-up words |
| Phonetic · LLM, dictionaries, and errors | 30 days | Time per word step, why steps were skipped, LLM source answers, LLM latency, tokens, speed, load time and prompt versions, dictionary builds, failures, warnings, busy skips, one word's journey |
| Phonetic · Word journeys and batch files | 30 days | Batch files processed; per batch (`app.batch_id`, input file in `app.channel`): time, words, words for review; batch time and words per day by file; time per batch stage; word results by file; slowest words end to end (a word's `step.*` times summed per `trace.id` and run); word time per day by step; average step time |

Saved searches: Runs, Words for review, Library lookups, Errors and warnings, One word's journey, and One batch file (paste an `app.batch_id`).

Exit codes are matched on the `run.finish` message (`... exit code N`), not read from a metadata slot: the
slot `exit_code` lands in depends on the command (10 for a validate run, 3 for `--learn`). The step panels
need DEBUG events, which validate runs and library sessions write to the events file.

## Trinetra (`Trinetra`)

Built from Trinetra's `src/trinetra/core/logging` (its `stage` branch); its module docstring,
`kibana/apps/trinetra.py`, lists the slots each action writes. Object IDs start with `tn-`. Every process writes
its own file: `events.jsonl` (a console command), `worker-`, `api-` and `web-events.jsonl`, and
`<run_id>-events.jsonl` for one task run. `app.playlist` is the task (ingest, init-graph, build-graph, reindex, ...),
`app.topic` the step, and `app.run_id` one task run.

| Dashboard | Time range | Shows |
|---|---|---|
| Trinetra · Tasks and ingest | 30 days | Failed runs; how each attempt ended (succeeded, failed, cancelled, timed out, abandoned, retried) per day and per task; run time per task; tasks queued by source; time per step; failed steps; files indexed and failed per day; files found and skipped at discovery; latest ingest progress per run; files that failed |
| Trinetra · API and web | 30 days | 5xx responses, requests per day by status class, latency by path and per day, requests by path and status |
| Trinetra · Graph and errors | 30 days | Entities and relations extracted per day, chunks read and unreadable, graph time per document, documents without a graph, failures by error code, top failures, warnings by logger (including third-party `library.log`), worker starts, stops and housekeeping |

Saved searches: Task runs, One run (paste an `app.run_id`), Files and graphs that failed, and Errors and warnings.

Files skipped because they're already indexed aren't logged one by one; the discovery and progress panels count
them. Trinetra logs no event per query, so retrieval only shows up as `api.request` latency.

## Pdf-Extractor (`Pdf-Extractor`)

Built from Pdf-Extractor's `src/pdf_extractor/core/events.py` (its `refactor` branch); its module docstring,
`kibana/apps/pdf_extractor.py`, lists the slots each action writes. Object IDs start with `pdfx-`. It writes one
`events.jsonl`. `app.run_id` is one run and `trace.id` one book (its book ID, the same on every run); events about
one page carry `page` in metadata slot 1.

| Dashboard | Time range | Shows |
|---|---|---|
| Pdf-Extractor · Runs and books | 30 days | Failed books and runs; books per day by outcome; time per book; pages per day read from the text layer, by OCR, left without text, and failed; pages by book; latest progress per book and run, with the time left while OCR runs |
| Pdf-Extractor · Extraction and OCR | 30 days | Time and characters per extractor; how text-layer pages were decided (score or LLM) and which extractor won; OCR pages sent and read per day; OCR time per book; LLM choices, fallbacks and time; Word and HTML time and size; gaps in the combined text |
| Pdf-Extractor · Errors | 30 days | Failures per day by error code; top failures; failures that may pass on the next run (`app.retryable`); warnings by logger; extractors and OCR that failed; pages without text by book |

Saved searches: Runs and books, One book (paste a `trace.id`), and Errors and warnings.

Only pages read from the text layer log `page.decided`; OCR pages are counted in `book.done` and `ocr.pages`.
`page.write` and `page.no_text` are DEBUG, one per page, and no panel charts them.

## Useful KQL

Start every query with the app's `service.name`, or it matches every app's events.

```text
service.name : "Project-Rudra"                                       # one app
service.name : "Project-Rudra" and event.outcome : "failure"         # its failures
event.outcome : "failure" and error.code : *                         # failures in every app, by code
event.action : "run.finish" and not event.outcome : "success"        # runs that didn't succeed
trace.id : "<tracking id>"                                           # one item's journey, across runs
app.run_id : "<run id>"                                              # everything one run logged
```

App-specific queries belong with the app's dashboards above.

## Across apps

The data view covers every app. In **Discover**, choose **All apps events** and leave out the `service.name`
filter to see everything:

```text
event.outcome : "failure"                                   # failures in every app
event.action : "run.finish" and event.outcome : "failure"    # failed runs, any app
event.dataset : "llm"                                        # every LLM call, any app
```
