"""Pdf-Extractor (service.name Pdf-Extractor, its repo name): 3 dashboards, built the same way as RUDRA's
(kibana/apps/rudra.py).

Its events are written by Pdf-Extractor's src/pdf_extractor/core/events.py (its refactor branch) to
<APP_LOGS_ROOT>/Pdf-Extractor/Logs/events.jsonl, one file per machine, rotated at midnight.

Grouping: app.run_id is one invocation, trace.id one book (its book ID, the same on every run). There is no
app.playlist or app.topic: the kind of work is event.dataset (run, item for book.*, method for page.*, extract.*,
ocr.*, combine.*, docx.*, html.*, and llm).

Slots are filled in the order each call site passes its metadata, so they're fixed per action. Events about one
page always carry `page` in slot 1, ahead of their own details:

    book.done        pages, text_layer_pages, no_text_layer_pages, ocr_pages, no_text_pages, failed_pages,
                     failed_extractors, llm_choices, llm_fallbacks
    book.progress    done, pages, percent, elapsed_seconds, eta_seconds (eta only while OCR runs)
    extract.pages    extractor, pages, chars
    ocr.start        engine, languages, pages      (pages without a text layer, sent to OCR)
    ocr.pages        engine, languages, pages      (pages OCR read)
    page.decided     page, page_method, winner, score, conflict   (text-layer pages only; page_method score or llm)
    combine.gaps     missing, unreadable           (page ranges such as "1-3, 7")
    docx.done        output, pages, text_pages, size_mb, font_size, smaller_text_pages   (html.done likewise)
    book.no_text     pages                         (page ranges)
    extract.fail     extractor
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

APP = App("Pdf-Extractor", "Pdf-Extractor")
NDJSON = "pdf-extractor.ndjson"
LOG_FOLDER = "Pdf-Extractor"   # its logs: <APP_LOGS_ROOT>/Pdf-Extractor/Logs
saved_search = APP.saved_search

BOOK = "trace.id"
BOOK_PAGES = "app.metadataKey1Value.num"             # book.done
BOOK_TEXT_LAYER = "app.metadataKey2Value.num"
BOOK_OCR = "app.metadataKey4Value.num"
BOOK_NO_TEXT = "app.metadataKey5Value.num"
BOOK_FAILED_PAGES = "app.metadataKey6Value.num"
PROGRESS_DONE = "app.metadataKey1Value.num"          # book.progress
PROGRESS_PAGES = "app.metadataKey2Value.num"
PROGRESS_PERCENT = "app.metadataKey3Value.num"
PROGRESS_ETA = "app.metadataKey5Value"
EXTRACTOR = "app.metadataKey1Value"                  # extract.pages, extract.fail
EXTRACT_CHARS = "app.metadataKey3Value.num"          # extract.pages
OCR_PAGES = "app.metadataKey3Value.num"              # ocr.start, ocr.pages
PAGE_METHOD = "app.metadataKey2Value"                # page.decided
PAGE_WINNER = "app.metadataKey3Value"
PAGE_SCORE = "app.metadataKey4Value.num"
PAGE_CONFLICT = "app.metadataKey5Value"
GAPS_MISSING = "app.metadataKey1Value"               # combine.gaps
GAPS_UNREADABLE = "app.metadataKey2Value"
OUTPUT_SIZE_MB = "app.metadataKey4Value.num"         # docx.done, html.done
NO_TEXT_PAGES = "app.metadataKey1Value"              # book.no_text

BOOK_DONE = 'event.action : "book.done"'
BOOK_FAILED = 'event.action : ("book.fail" or "book.crash") or (event.action : "book.done" and event.outcome : "failure")'
RUN_FAILED = 'event.action : ("run.usage" or "run.crash")'
PROGRESS = 'event.action : "book.progress"'
EXTRACT = 'event.action : "extract.pages"'
DECIDED = 'event.action : "page.decided"'
OCR_DONE = 'event.action : "ocr.pages"'
LLM = 'event.action : ("llm.choose" or "llm.fallback" or "llm.disabled")'
OUTPUTS = 'event.action : ("docx.done" or "html.done")'
FAILURE = 'event.outcome : "failure"'
RUN_EVENTS = ('event.action : ("run.start" or "run.finish" or "run.usage" or "run.crash" or "book.start" '
              'or "book.done" or "book.fail" or "book.crash")')


def visualizations() -> list[dict]:
    v = APP.visualization
    return [
        # Runs and books
        v("pdfx-failed-books", "Pdf-Extractor · Failed books", "metric", [count(label="Failed books")], BOOK_FAILED,
          "book.fail or book.crash (the book couldn't be read), or book.done with failed pages"),
        v("pdfx-failed-runs", "Pdf-Extractor · Failed runs", "metric", [count(label="Failed runs")], RUN_FAILED,
          "run.usage (bad arguments or config) or run.crash"),
        v("pdfx-books-per-day", "Pdf-Extractor · Books per day by outcome", "histogram",
          [count(), per_day(), filters({
              "done": f'{BOOK_DONE} and event.outcome : "success"',
              "done, pages failed": f'{BOOK_DONE} and event.outcome : "failure"',
              "failed": 'event.action : ("book.fail" or "book.crash")'})],
          'event.action : ("book.done" or "book.fail" or "book.crash")', y_title="Books"),
        v("pdfx-book-time", "Pdf-Extractor · Time per book (median, p95)", "line",
          [percentiles("event.duration"), per_day()], BOOK_DONE,
          "book.done: extraction, OCR and page files, not the combined text, Word or HTML", y_title="Duration"),
        v("pdfx-pages-per-day", "Pdf-Extractor · Pages per day: text layer, OCR, no text, failed", "histogram",
          [metric("sum", BOOK_TEXT_LAYER), metric("sum", BOOK_OCR, "3"), metric("sum", BOOK_NO_TEXT, "4"),
           metric("sum", BOOK_FAILED_PAGES, "5"), per_day()], BOOK_DONE,
          "book.done: pages read from the text layer (1), by OCR (3), left without text (4), failed (5)",
          y_title="Pages"),
        v("pdfx-book-pages", "Pdf-Extractor · Pages by book", "table",
          [metric("max", BOOK_PAGES), metric("max", BOOK_TEXT_LAYER, "3"), metric("max", BOOK_OCR, "4"),
           metric("max", BOOK_NO_TEXT, "5"), metric("max", BOOK_FAILED_PAGES, "6"),
           terms(BOOK, "2", "bucket", 30, missing=False)], BOOK_DONE,
          "The largest of each count over the book's runs: pages, text layer, OCR, no text, failed"),
        v("pdfx-progress", "Pdf-Extractor · Book progress by run", "table",
          [metric("max", PROGRESS_PERCENT), metric("max", PROGRESS_DONE, "4"), metric("max", PROGRESS_PAGES, "5"),
           last_value(PROGRESS_ETA, "6"), terms(BOOK, "2", "bucket", 20, missing=False),
           terms("app.run_id", "3", "bucket", 5, missing=False)], PROGRESS,
          "The latest book.progress of each book and run: percent, pages written, pages, seconds left (while OCR runs)"),
        # Extraction
        v("pdfx-extractor-time", "Pdf-Extractor · Time per extractor (median, p95)", "histogram",
          [percentiles("event.duration"), terms(EXTRACTOR, "2", "segment", 10, order_by=P95, missing=False)], EXTRACT,
          "extract.pages: one extractor reading a book's text layer", stacked=False, y_title="Duration"),
        v("pdfx-extractor-chars", "Pdf-Extractor · Characters read by extractor", "table",
          [metric("sum", EXTRACT_CHARS), count("3"), terms(EXTRACTOR, "2", "bucket", 10, missing=False)], EXTRACT,
          "extract.pages: characters of text layer (0 for a scanned book) and books read"),
        v("pdfx-page-method", "Pdf-Extractor · How text-layer pages were decided", "pie",
          [count(), terms(PAGE_METHOD, "2", "segment", 5, missing=False)], DECIDED,
          "page.decided: score (the top score won) or llm (the LLM chose). OCR pages aren't decided"),
        v("pdfx-page-winner", "Pdf-Extractor · Winning extractor", "table",
          [count(), metric("avg", PAGE_SCORE, "5"), terms(PAGE_WINNER, "2", "bucket", 10, missing=False),
           terms(PAGE_METHOD, "3", "bucket", 5, missing=False), terms(PAGE_CONFLICT, "4", "bucket", 2, missing=False)],
          DECIDED, "page.decided: winner, method, whether the extractors disagreed, and the average winning score"),
        v("pdfx-ocr-pages", "Pdf-Extractor · OCR pages per day: sent and read", "histogram",
          [metric("sum", OCR_PAGES), per_day(), filters({"sent": 'event.action : "ocr.start"', "read": OCR_DONE})],
          'event.action : ("ocr.start" or "ocr.pages")',
          "Pages without a text layer sent to OCR (ocr.start) and read by it (ocr.pages)", stacked=False,
          y_title="Pages"),
        v("pdfx-ocr-time", "Pdf-Extractor · OCR time per book (median, p95)", "line",
          [percentiles("event.duration"), per_day()], OCR_DONE, y_title="Duration"),
        v("pdfx-llm-per-day", "Pdf-Extractor · LLM choices per day", "histogram",
          [count(), per_day(), filters({"chosen": 'event.action : "llm.choose"',
                                        "fell back": 'event.action : "llm.fallback"',
                                        "off": 'event.action : "llm.disabled"'})], LLM,
          "llm.choose, llm.fallback (the top score was kept), and runs with the LLM off", y_title="Events"),
        v("pdfx-llm-time", "Pdf-Extractor · LLM time per choice (median, p95)", "line",
          [percentiles("event.duration"), per_day()], 'event.action : "llm.choose"', y_title="Duration"),
        v("pdfx-output-time", "Pdf-Extractor · Word and HTML time (median, p95)", "histogram",
          [percentiles("event.duration"), terms("event.action", "2", "segment", 2, order_by=P95)], OUTPUTS,
          stacked=False, y_title="Duration"),
        v("pdfx-output-size", "Pdf-Extractor · Word and HTML size by book (MB)", "table",
          [metric("max", OUTPUT_SIZE_MB), terms(BOOK, "2", "bucket", 30, missing=False),
           terms("event.action", "3", "bucket", 2)], OUTPUTS),
        v("pdfx-gaps", "Pdf-Extractor · Gaps in the combined text", "table",
          [count(), last_value(GAPS_MISSING, "3"), last_value(GAPS_UNREADABLE, "4"),
           terms(BOOK, "2", "bucket", 20, missing=False)], 'event.action : "combine.gaps"',
          "combine.gaps: pages without a page file (missing) or with an unreadable one, as of the latest run"),
        # Errors
        v("pdfx-errors-per-day", "Pdf-Extractor · Failures per day by error code", "histogram",
          [count(), per_day(), terms("error.code")], FAILURE, y_title="Failures"),
        v("pdfx-top-errors", "Pdf-Extractor · Top failures", "table",
          [count(), terms("event.action", "2", "bucket", 20), terms("error.code", "3", "bucket", 10)], FAILURE),
        v("pdfx-retryable", "Pdf-Extractor · Failures that may pass on the next run", "pie",
          [count(), terms("app.retryable", "2", "segment", 2)], FAILURE,
          "app.retryable: a timeout or a file open in another program may pass without a change"),
        v("pdfx-warnings", "Pdf-Extractor · Warnings and errors per day by logger", "histogram",
          [count(), per_day(), terms("log.logger", "3", "group", 10)], 'log.level : ("warning" or "error")',
          y_title="Events"),
        v("pdfx-extract-failures", "Pdf-Extractor · Extractors that failed", "table",
          [count(), terms(EXTRACTOR, "2", "bucket", 10, missing=False), terms("error.code", "3", "bucket", 10)],
          'event.action : "extract.fail"'),
        v("pdfx-ocr-failures", "Pdf-Extractor · OCR failures", "table",
          [count(), terms(BOOK, "2", "bucket", 20, missing=False), terms("error.code", "3", "bucket", 10)],
          'event.action : "ocr.fail"', "ocr.fail: pages already read keep their text; the rest stay without text"),
        v("pdfx-no-text", "Pdf-Extractor · Pages without text by book", "table",
          [count(), last_value(NO_TEXT_PAGES, "3"), terms(BOOK, "2", "bucket", 20, missing=False)],
          'event.action : "book.no_text"', "book.no_text: the pages left blank even after OCR, as of the latest run"),
    ]


def saved_searches() -> list[dict]:
    return [
        saved_search("pdfx-search-runs", "Pdf-Extractor · Runs and books", RUN_EVENTS,
                     ["event.action", BOOK, "event.outcome", "app.run_id", "message"]),
        saved_search("pdfx-search-book", "Pdf-Extractor · One book (edit the trace.id)",
                     'trace.id : "paste-a-book-id-here"',
                     ["event.action", "app.run_id", "event.outcome", "event.duration", "message"],
                     "Replace the trace.id with a book ID from the pages table: every run of that book"),
        saved_search("pdfx-search-errors", "Pdf-Extractor · Errors and warnings",
                     f'{FAILURE} or log.level : ("warning" or "error")',
                     ["log.level", "event.action", BOOK, "error.code", "error.message"]),
    ]


def dashboards() -> list[dict]:
    viz, search = "visualization", "search"
    return [
        dashboard("pdfx-dashboard-books", "Pdf-Extractor · Runs and books",
                  "Did the books come out, how long they took, and how their pages were read", [
            (viz, "pdfx-failed-books", 12, 8), (viz, "pdfx-failed-runs", 12, 8), (viz, "pdfx-book-time", 24, 8),
            (viz, "pdfx-books-per-day", 24, 14), (viz, "pdfx-pages-per-day", 24, 14),
            (viz, "pdfx-book-pages", 24, 14), (viz, "pdfx-progress", 24, 14),
            (search, "pdfx-search-runs", 48, 15),
            (search, "pdfx-search-book", 48, 15),
        ]),
        dashboard("pdfx-dashboard-extraction", "Pdf-Extractor · Extraction and OCR",
                  "How each extractor, OCR and the LLM did, and what was written", [
            (viz, "pdfx-extractor-time", 24, 14), (viz, "pdfx-extractor-chars", 24, 14),
            (viz, "pdfx-page-method", 16, 14), (viz, "pdfx-page-winner", 32, 14),
            (viz, "pdfx-ocr-pages", 24, 14), (viz, "pdfx-ocr-time", 24, 14),
            (viz, "pdfx-llm-per-day", 24, 12), (viz, "pdfx-llm-time", 24, 12),
            (viz, "pdfx-output-time", 24, 12), (viz, "pdfx-output-size", 24, 12),
            (viz, "pdfx-gaps", 48, 10),
        ]),
        dashboard("pdfx-dashboard-errors", "Pdf-Extractor · Errors", "What failed, and whether it may pass next time", [
            (viz, "pdfx-errors-per-day", 32, 14), (viz, "pdfx-retryable", 16, 14),
            (viz, "pdfx-top-errors", 24, 14), (viz, "pdfx-warnings", 24, 14),
            (viz, "pdfx-extract-failures", 16, 12), (viz, "pdfx-ocr-failures", 16, 12), (viz, "pdfx-no-text", 16, 12),
            (search, "pdfx-search-errors", 48, 15),
        ]),
    ]


def saved_objects() -> list[dict]:
    """Every object of the app, each one after the objects it references (the data view comes first)."""
    return [*visualizations(), *saved_searches(), *dashboards()]
