"""Phonetic Validator (service.name Phonetic-Validator, its repo name): 4 dashboards, built the same way as
RUDRA's (kibana/apps/rudra.py).

Its events are catalogued in Phonetic-Validator's docs/operations/monitoring.md (Events). Two kinds of process
write them:

    a command      python main.py ...      run.start, steps, item.result per word, batch.validate, run.finish
                                           -> phonetic-validator-events.jsonl
    a library      lookup() in another     session.start, lookup.result per word, session.finish
    session        app (RUDRA)             -> phonetic-validator-lookup-<pid>-events.jsonl; app.channel is
                                              the calling app

Slots: run.finish and session.finish put their counts first and errors, exit_code last, so exit_code's slot
depends on the command (10 for a validate run, 3 for --learn, 4 or more for a session). Panels never read it by
slot: they match the message ("... finished with exit code N") or event.outcome instead.
"""
from __future__ import annotations

from kibana.common import (P95, App, count, dashboard, filters, metric, per_day, percentiles, terms)

APP = App("Phonetic-Validator", "Phonetic")
NDJSON = "phonetic-validator.ndjson"
LOG_FOLDER = "Phonetic-Validator"   # its logs: <APP_LOGS_ROOT>/Phonetic-Validator/Logs
saved_search = APP.saved_search

# item.result (validate run) and lookup.result (library) share their 10 slots (ops/pipeline.py word_metadata):
# status, confidence, respelling, iast, sources, candidates, picked_by, changed, origin, llm_reason.
WORD_STATUS = "app.metadataKey1Value"       # generated, manual, confirmed, skipped
CONFIDENCE = "app.metadataKey2Value"        # high, medium, low (empty unless generated)
RESPELLING = "app.metadataKey3Value"
IAST = "app.metadataKey4Value"
SOURCES = "app.metadataKey5Value"           # the agreeing sources joined with +, e.g. known+mw
CANDIDATES = "app.metadataKey6Value.num"
PICKED_BY = "app.metadataKey7Value"         # llm when the LLM picker chose
CHANGED = "app.metadataKey8Value"           # true when the respelling differs from the input's
ORIGIN = "app.metadataKey9Value"            # english / other when the LLM source skipped the word
# batch.validate: total, manual, confirmed, generated, skipped, pending, review, llm_source, llm_picked.
BATCH_TOTAL = "app.metadataKey1Value.num"
BATCH_GENERATED = "app.metadataKey4Value.num"
BATCH_REVIEW = "app.metadataKey7Value.num"
BATCH_LLM_SOURCE = "app.metadataKey8Value.num"
BATCH_LLM_PICKED = "app.metadataKey9Value.num"
# step.<name>: ran first; then step.llm_source: result (answered / not_sanskrit / no_answer), or reason when it
# didn't run; step.pick: choices, picked.
STEP_RAN = "app.metadataKey1Value"
LLM_SOURCE_RESULT = "app.metadataKey2Value"
SKIP_REASON = "app.metadataKey2Value"       # a step that didn't run (ran false): its reason
# ollama.chat: prompt_chars, answered / candidates, response_chars, reasoning_chars, load_ms, think, prompt_version.
LLM_LOAD_MS = "app.metadataKey5Value.num"
PROMPT_VERSION = "app.metadataKey7Value"
HEADWORDS = "app.metadataKey1Value.num"     # dictionary.build: headwords
CLIENT = "app.channel"                      # a library session's calling app (lookup.result, session.*)
BATCH_FILE = "app.channel"                  # a validate run's input file (batch.*, step.*, item.result)
BATCH_ID = "app.batch_id"                   # bat-validate-<run>-<hash>: one per input file

WORDS = 'event.action : "item.result"'
LOOKUPS = 'event.action : "lookup.result"'
ANY_WORD = 'event.action : ("item.result" or "lookup.result")'
RUN_FINISH = 'event.action : "run.finish"'
VALIDATE_FINISH = f'{RUN_FINISH} and app.metadataKey1Name : "total"'   # a validate run's (not --learn's)
SESSIONS = 'event.action : "session.finish"'
BATCHES = 'event.action : "batch.validate"'
STEPS_RAN = f'event.action : step.* and {STEP_RAN} : "true"'
# Only the step.* events: an LLM call inside a step has the word's trace.id too, and summing it would count it twice.
WORD_STEPS = f'event.action : step.* and trace.id : * and {STEP_RAN} : "true"'
STEPS_SKIPPED =f'event.action : step.* and {STEP_RAN} : "false"'
LLM = 'event.dataset : "llm"'
FAILURE = 'event.outcome : "failure"'
BUSY = 'event.action : "task.busy"'
CHANGED_WORDS = f'{WORDS} and {CHANGED} : "true"'
EXIT_CODES = {f"{code} {name}": f'message : "exit code {code}"' for code, name in
              ((0, "OK"), (1, "errors logged"), (2, "crashed"), (3, "skipped, busy"))}


def visualizations() -> list[dict]:
    v = APP.visualization
    return [
        # Runs and words
        v("pv-runs-per-day", "Phonetic · Runs per day by exit code", "histogram",
          [count(), per_day(), filters(EXIT_CODES)], RUN_FINISH,
          "0 OK, 1 an error was logged, 2 crashed or interrupted, 3 skipped (another validate run was going)",
          y_title="Runs"),
        v("pv-runs-by-command", "Phonetic · Runs by command and outcome", "table",
          [count(), terms("event.outcome", "2", "bucket", 3),
           filters({"validate": 'app.metadataKey1Name : "total"', "--learn": 'app.metadataKey1Name : "learned"',
                    "--build-dicts or other": 'not app.metadataKey1Name : ("total" or "learned")'}, "3", "bucket")],
          RUN_FINISH),
        v("pv-last-failed-runs", "Phonetic · Failed runs", "metric", [count(label="Failed runs")],
          f"{RUN_FINISH} and {FAILURE}", "run.finish with an exit code other than 0, in the time range"),
        v("pv-run-duration", "Phonetic · Longest validate run per day", "line",
          [metric("max", "event.duration"), per_day()], VALIDATE_FINISH, y_title="Duration"),
        v("pv-words-per-day", "Phonetic · Words per day by status", "histogram",
          [count(), per_day(), terms(WORD_STATUS)], WORDS,
          "Each word of a validate run (item.result): generated, manual, confirmed, or skipped (English/other)",
          y_title="Words"),
        v("pv-confidence", "Phonetic · Generated words by confidence", "pie",
          [count(), terms(CONFIDENCE, "2", "segment", 5, missing=False)], f'{ANY_WORD} and {WORD_STATUS} : "generated"',
          "Validate runs and library lookups. low and medium go to the review list"),
        v("pv-confidence-per-day", "Phonetic · Confidence per day", "histogram",
          [count(), per_day(), terms(CONFIDENCE, "3", "group", 5, missing=False)],
          f'{WORDS} and {WORD_STATUS} : "generated"', y_title="Words"),
        v("pv-batch-counts", "Phonetic · Words per validate run: generated, for review, LLM", "histogram",
          [metric("sum", BATCH_GENERATED), metric("sum", BATCH_REVIEW, "3"), metric("sum", BATCH_LLM_SOURCE, "4"),
           metric("sum", BATCH_LLM_PICKED, "5"), per_day()], BATCHES,
          "From batch.validate: generated (1), flagged for review (3), LLM source answers (4), LLM picks (5)",
          stacked=False, y_title="Words"),
        v("pv-sources", "Phonetic · Which sources agreed on the chosen respelling", "table",
          [count(), terms(SOURCES, "2", "bucket", 20, missing=False), terms(CONFIDENCE, "3", "bucket", 3)],
          f'{ANY_WORD} and {WORD_STATUS} : "generated"', "known, learned, mw (Monier-Williams), apte, llm, rule, ..."),
        v("pv-changed-words", "Phonetic · Words whose respelling changed", "table",
          [count(), terms("app.topic", "2", "bucket", 30, missing=False), terms(RESPELLING, "3", "bucket", 3),
           terms(CONFIDENCE, "4", "bucket", 3)], CHANGED_WORDS,
          "The new respelling differs from the input's (written to pronunciations.json only at high confidence)"),
        v("pv-candidates", "Phonetic · Candidates per generated word (average per day)", "line",
          [metric("avg", CANDIDATES), per_day()], f'{ANY_WORD} and {WORD_STATUS} : "generated"',
          "More than 1 means the sources disagreed", y_title="Candidates"),
        # Library lookups
        v("pv-lookups-per-day", "Phonetic · Library lookups per day by calling app", "histogram",
          [count(), per_day(), terms(CLIENT, "3", "group", 10)], LOOKUPS, y_title="Lookups"),
        v("pv-lookup-time", "Phonetic · Lookup time per day (median, p95)", "line",
          [percentiles("event.duration"), per_day()], LOOKUPS,
          "Includes the LLM steps when they ran; a cached answer is fast", y_title="Duration"),
        v("pv-lookup-status", "Phonetic · Lookups by status", "pie",
          [count(), terms(WORD_STATUS, "2", "segment", 5)], LOOKUPS),
        v("pv-lookup-clients", "Phonetic · Library sessions by calling app", "table",
          [count(), metric("max", "event.duration", "4"), terms(CLIENT, "2", "bucket", 20),
           terms("event.outcome", "3", "bucket", 3)], SESSIONS,
          "One row per app and outcome; a session is one process that called lookup(), until it exits"),
        v("pv-lookup-words", "Phonetic · Most looked-up words", "table",
          [count(), terms("app.topic", "2", "bucket", 30, missing=False), terms(RESPELLING, "3", "bucket", 3),
           terms(CONFIDENCE, "4", "bucket", 3)], LOOKUPS),
        # Steps, LLM, dictionaries
        v("pv-step-time", "Phonetic · Time per word step (median, p95)", "histogram",
          [percentiles("event.duration"), terms("event.action", "2", "segment", 10, order_by=P95)], STEPS_RAN,
          "step.sources, step.llm_source, step.pick, ... (only steps that ran). Written at DEBUG", stacked=False,
          y_title="Duration"),
        v("pv-step-skips", "Phonetic · Why steps didn't run", "table",
          [count(), terms("event.action", "2", "bucket", 10), terms(SKIP_REASON, "3", "bucket", 10)], STEPS_SKIPPED,
          "LLM source off, sources already high, candidates agree, ..."),
        v("pv-llm-source-results", "Phonetic · LLM source answers", "pie",
          [count(), terms(LLM_SOURCE_RESULT, "2", "segment", 5, missing=False)],
          f'event.action : "step.llm_source" and {STEP_RAN} : "true"',
          "answered (an IAST spelling), not_sanskrit (English/other: the word is left alone), no_answer"),
        v("pv-llm-latency", "Phonetic · LLM latency by purpose (median, p95)", "histogram",
          [percentiles("event.duration"), terms("app.llm.purpose", "2", "segment", 5, order_by=P95)], LLM,
          "iast_source (step 5) and iast_pick (step 7)", stacked=False, y_title="Duration"),
        v("pv-llm-calls", "Phonetic · LLM calls per day by outcome", "histogram",
          [count(), per_day(), terms("event.outcome")], LLM, y_title="Calls"),
        v("pv-llm-tokens", "Phonetic · LLM tokens per day", "histogram",
          [metric("sum", "app.llm.completion_tokens"), metric("sum", "app.llm.prompt_tokens", "4"), per_day()], LLM,
          stacked=False, y_title="Tokens"),
        v("pv-llm-speed", "Phonetic · LLM tokens per second", "line",
          [metric("avg", "app.llm.tokens_per_sec"), per_day(), terms("app.llm.model", "3", "group", 5)], LLM,
          y_title="Tokens/s"),
        v("pv-llm-load", "Phonetic · Ollama model load time (max per day)", "line",
          [metric("max", LLM_LOAD_MS), per_day()], f'{LLM} and event.outcome : "success"',
          "load_ms: high when the model wasn't in memory yet", y_title="ms"),
        v("pv-llm-prompts", "Phonetic · LLM calls by prompt version", "table",
          [count(), percentiles("event.duration", "4", percents=(50,)), terms(PROMPT_VERSION, "2", "bucket", 10,
                                                                             missing=False),
           terms("event.outcome", "3", "bucket", 3)], LLM,
          "<purpose>@<prompt fingerprint>: compare a prompt change in data/prompts/ with the one before it"),
        v("pv-dictionaries", "Phonetic · Dictionary builds", "table",
          [metric("max", HEADWORDS), metric("max", "event.duration", "4"), terms("app.provider", "2", "bucket", 10),
           terms("event.outcome", "3", "bucket", 3)], 'event.action : "dictionary.build"',
          "--build-dicts: headwords indexed and time, per dictionary"),
        # Errors
        v("pv-errors-per-day", "Phonetic · Failures per day by error code", "histogram",
          [count(), per_day(), terms("error.code")], FAILURE, y_title="Failures"),
        v("pv-top-errors", "Phonetic · Top failures", "table",
          [count(), terms("event.action", "2", "bucket", 20), terms("error.code", "3", "bucket", 10)], FAILURE),
        v("pv-warnings", "Phonetic · Warnings per day by logger", "histogram",
          [count(), per_day(), terms("log.logger", "3", "group", 10)], 'log.level : "warning"',
          "Failed LLM calls (retried or skipped), missing dictionaries, task tracking problems, ...",
          y_title="Warnings"),
        v("pv-busy", "Phonetic · Runs skipped because another was going", "histogram",
          [count(), per_day()], BUSY, "task.busy: exit code 3", y_title="Runs"),
        # Word journeys (trace.id) and batch files (app.batch_id, app.channel)
        v("pv-batches", "Phonetic · Batch files processed", "metric", [count(label="Batch files")], BATCHES,
          "batch.validate: one per input file a validate run finished"),
        v("pv-batch-table", "Phonetic · Batch files: words, review, time", "table",
          [metric("max", "event.duration"), metric("sum", BATCH_TOTAL, "4"), metric("sum", BATCH_REVIEW, "5"),
           terms(BATCH_FILE, "2", "bucket", 20, missing=False), terms(BATCH_ID, "3", "bucket", 20, missing=False)],
          BATCHES, "One row per batch, slowest first: time, words, and words flagged for review"),
        v("pv-batch-duration", "Phonetic · Batch time per day by file (max)", "line",
          [metric("max", "event.duration"), per_day(), terms(BATCH_FILE, "3", "group", 10, missing=False)], BATCHES,
          y_title="Duration"),
        v("pv-batch-words", "Phonetic · Words per day by batch file", "histogram",
          [metric("sum", BATCH_TOTAL), per_day(), terms(BATCH_FILE, "3", "group", 10, missing=False)], BATCHES,
          y_title="Words"),
        v("pv-batch-stages", "Phonetic · Time per batch stage (median, p95)", "histogram",
          [percentiles("event.duration"), terms("event.action", "2", "segment", 10, order_by=P95)],
          f"{BATCH_ID} : * and not trace.id : * and not {BATCHES}",
          "Reading the file, writing outputs, ... (the per-word steps are in the panels below)", stacked=False,
          y_title="Duration"),
        v("pv-batch-status", "Phonetic · Word results by batch file", "table",
          [count(), terms(BATCH_FILE, "2", "bucket", 20, missing=False), terms(WORD_STATUS, "3", "bucket", 5),
           terms(CONFIDENCE, "4", "bucket", 3)], WORDS),
        v("pv-word-e2e", "Phonetic · Slowest words end to end", "table",
          [metric("sum", "event.duration"), count("4", "Steps"), terms("trace.id", "2", "bucket", 25, missing=False),
           terms("app.topic", "3", "bucket", 1, missing=False), terms("app.run_id", "5", "bucket", 5, missing=False)],
          WORD_STEPS,
          "Time of a word's steps (trace.id) in each run. Paste the trace.id into the saved search below to follow it"),
        v("pv-word-e2e-steps", "Phonetic · Word time per day by step", "histogram",
          [metric("sum", "event.duration"), per_day(), terms("event.action", "3", "group", 10)], WORD_STEPS,
          "Where the words' end-to-end time goes. Steps are written at DEBUG", y_title="Duration"),
        v("pv-word-e2e-avg", "Phonetic · Average step time per word, by step", "histogram",
          [metric("avg", "event.duration"), terms("event.action", "2", "segment", 10)], WORD_STEPS,
          stacked=False, y_title="Duration"),
    ]


def saved_searches() -> list[dict]:
    return [
        saved_search("pv-search-runs", "Phonetic · Runs", 'event.action : ("run.start" or "run.finish")',
                     ["event.action", "event.outcome", "app.run_id", "message"]),
        saved_search("pv-search-review", "Phonetic · Words for review (low and medium)",
                     f'{WORDS} and {CONFIDENCE} : ("low" or "medium")',
                     ["app.topic", "app.playlist", RESPELLING, IAST, CONFIDENCE, SOURCES],
                     "The same words as output/pronunciations.review.json, by run"),
        saved_search("pv-search-lookups", "Phonetic · Library lookups", LOOKUPS,
                     [CLIENT, "app.topic", RESPELLING, CONFIDENCE, SOURCES, "event.duration"]),
        saved_search("pv-search-word-journey", "Phonetic · One word's journey (edit the trace.id)",
                     'trace.id : "paste-a-tracking-id-here"',
                     ["event.action", "event.outcome", "app.run_id", "message"],
                     "Replace the trace.id with a word's trk-… ID: its steps, LLM calls, and result, in every run"),
        saved_search("pv-search-errors", "Phonetic · Errors and warnings",
                     f'{FAILURE} or log.level : ("warning" or "error")',
                     ["log.level", "event.action", "error.code", "error.message", "app.topic"]),
        saved_search("pv-search-batch", "Phonetic · One batch file (edit the app.batch_id)",
                     f'{BATCH_ID} : "paste-a-bat-id-here"',
                     ["event.action", "app.topic", "trace.id", "event.duration", "message"],
                     "Replace the app.batch_id with one from the batch table: the file's read, every word, the writes"),
    ]


def dashboards() -> list[dict]:
    viz, search = "visualization", "search"
    return [
        dashboard("pv-dashboard-runs", "Phonetic · Runs and words", "Did the runs succeed, and what came out of them?", [
            (viz, "pv-last-failed-runs", 12, 8), (viz, "pv-runs-by-command", 16, 8), (viz, "pv-confidence", 20, 8),
            (viz, "pv-runs-per-day", 24, 14), (viz, "pv-words-per-day", 24, 14),
            (viz, "pv-batch-counts", 24, 14), (viz, "pv-confidence-per-day", 24, 14),
            (viz, "pv-run-duration", 24, 12), (viz, "pv-candidates", 24, 12),
            (viz, "pv-sources", 24, 15), (viz, "pv-changed-words", 24, 15),
            (search, "pv-search-review", 48, 15),
        ]),
        dashboard("pv-dashboard-lookups", "Phonetic · Library lookups", "Which apps call lookup(), and how fast", [
            (viz, "pv-lookups-per-day", 32, 14), (viz, "pv-lookup-status", 16, 14),
            (viz, "pv-lookup-time", 24, 12), (viz, "pv-lookup-clients", 24, 12),
            (viz, "pv-lookup-words", 48, 15),
            (search, "pv-search-lookups", 48, 15),
        ]),
        dashboard("pv-dashboard-llm-errors", "Phonetic · LLM, dictionaries, and errors",
                  "Where the time goes, how the local LLM behaves, and what failed", [
            (viz, "pv-step-time", 24, 14), (viz, "pv-step-skips", 24, 14),
            (viz, "pv-llm-latency", 24, 14), (viz, "pv-llm-source-results", 24, 14),
            (viz, "pv-llm-calls", 16, 12), (viz, "pv-llm-tokens", 16, 12), (viz, "pv-llm-speed", 16, 12),
            (viz, "pv-llm-load", 24, 12), (viz, "pv-llm-prompts", 24, 12),
            (viz, "pv-dictionaries", 48, 10),
            (viz, "pv-errors-per-day", 24, 14), (viz, "pv-top-errors", 24, 14),
            (viz, "pv-warnings", 32, 12), (viz, "pv-busy", 16, 12),
            (search, "pv-search-errors", 48, 15),
            (search, "pv-search-word-journey", 48, 15),
        ]),
        dashboard("pv-dashboard-journeys", "Phonetic · Word journeys and batch files",
                  "Each input file's batch, and each word end to end", [
            (viz, "pv-batches", 12, 8), (viz, "pv-batch-table", 36, 16),
            (viz, "pv-batch-duration", 24, 12), (viz, "pv-batch-words", 24, 12),
            (viz, "pv-batch-stages", 24, 12), (viz, "pv-batch-status", 24, 12),
            (viz, "pv-word-e2e", 24, 16), (viz, "pv-word-e2e-steps", 24, 16),
            (viz, "pv-word-e2e-avg", 48, 12),
            (search, "pv-search-batch", 48, 15),
            (search, "pv-search-word-journey", 48, 15),
        ]),
    ]


def saved_objects() -> list[dict]:
    """Every object of the app, each one after the objects it references (the data view comes first)."""
    return [*visualizations(), *saved_searches(), *dashboards()]
