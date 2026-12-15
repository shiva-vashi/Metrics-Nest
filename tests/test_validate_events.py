"""tools/validate_events.py: real Phonetic Validator events pass, and each rule catches what it's for."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from kibana import build
from kibana.apps import pdf_extractor as pdfx
from kibana.apps import phonetic_validator as pv
from kibana.apps import trinetra as tn
from tools import validate_events as ve

DATA = Path(__file__).resolve().parent / "data"
# One or two events of every action a Phonetic Validator validate run, --learn, and library session wrote
# (refactor/logging-and-tasks), with the paths rewritten.
PV_EVENTS = DATA / "phonetic-validator-events.jsonl"
# Real events of Trinetra's first ingest run under Metrics-Nest (its stage branch), host name rewritten: the
# queueing, two steps, and library log lines. Its other actions come from its source (kibana/apps/trinetra.py).
TN_EVENTS = DATA / "trinetra-events.jsonl"
# Real events of Pdf-Extractor (its refactor branch), host name and paths rewritten: one of each action a 3-page
# sample book wrote (2 text-layer pages, 1 blank that OCR couldn't read), plus a book.progress with its OCR estimate
# from a real book. Its other actions come from its source (kibana/apps/pdf_extractor.py).
PDFX_EVENTS = DATA / "pdf-extractor-events.jsonl"
FIELDS = ve.mapped_fields()
SERVICES = {app.APP.service for app in build.APPS.values()}


def pv_events() -> list[dict]:
    return [json.loads(line) for line in PV_EVENTS.read_text(encoding="utf-8").splitlines()]


def first(action: str) -> dict:
    return copy.deepcopy(next(e for e in pv_events() if e["event"]["action"] == action))


def errors_of(doc: dict, folder_service: str = "") -> list[str]:
    return ve.check_event(doc, FIELDS, SERVICES, folder_service)[0]


class RealEventsTests(unittest.TestCase):
    def test_every_real_phonetic_event_fits_the_schema(self):
        report = ve.validate([PV_EVENTS])
        self.assertEqual(report.errors, [])
        self.assertEqual(report.lines, len(pv_events()))

    def test_the_fixture_covers_runs_words_lookups_steps_and_sessions(self):
        actions = {e["event"]["action"] for e in pv_events()}
        self.assertLessEqual({"run.start", "run.finish", "item.result", "lookup.result", "batch.validate",
                              "session.start", "session.finish", "step.sources", "step.llm_source", "step.pick"},
                             actions)
        self.assertEqual({e["service"]["name"] for e in pv_events()}, {"Phonetic-Validator"})

    def test_the_dashboards_only_miss_actions_the_sample_runs_couldnt_write(self):
        # --build-dicts downloads the dictionaries; task.busy needs two validate runs at once.
        report = ve.validate([PV_EVENTS])
        self.assertEqual(ve.missing_actions(report, build.APPS), {"phonetic-validator": {"dictionary.build", "task.busy"}})

    def test_the_cli_exits_0_on_good_files_and_1_on_bad(self):
        with tempfile.TemporaryDirectory() as tmp:
            logs = Path(tmp) / "Phonetic-Validator" / "Logs"
            logs.mkdir(parents=True)
            (logs / "phonetic-validator-events.jsonl").write_text(PV_EVENTS.read_text(encoding="utf-8"),
                                                                    encoding="utf-8")
            with _quiet():
                self.assertEqual(ve.main([str(Path(tmp))]), 0)
                self.assertEqual(ve.main([str(Path(tmp)), "--app", "phonetic-validator"]), 0)
            (logs / "other-events.jsonl").write_text("not json\n", encoding="utf-8")
            with _quiet():
                self.assertEqual(ve.main([str(Path(tmp))]), 1)


class RuleTests(unittest.TestCase):
    def test_a_missing_required_field_is_an_error(self):
        doc = first("item.result")
        del doc["event"]["action"]
        self.assertIn("missing event.action", errors_of(doc))

    def test_an_unmapped_field_is_an_error(self):
        doc = first("item.result")
        doc["app"]["word_status"] = "generated"
        self.assertIn("app.word_status isn't mapped in the template", errors_of(doc))

    def test_null_and_empty_values_are_errors(self):
        doc = first("item.result")
        doc["trace"]["id"] = None
        doc["app"]["topic"] = ""
        problems = errors_of(doc)
        self.assertIn("trace.id is empty (leave it out instead)", problems)
        self.assertIn("app.topic is empty (leave it out instead)", problems)

    def test_level_outcome_duration_and_dates_must_be_what_the_template_expects(self):
        doc = first("lookup.result")
        doc["log"]["level"] = "WARN"
        doc["event"]["outcome"] = "ok"
        doc["event"]["duration"] = 12.5
        doc["event"]["start"] = "yesterday"
        problems = " | ".join(errors_of(doc))
        for text in ("log.level 'WARN'", "event.outcome 'ok'", "event.duration 12.5", "event.start 'yesterday'"):
            self.assertIn(text, problems)

    def test_metadata_slots_past_10_with_gaps_or_without_a_name_are_errors(self):
        doc = first("item.result")
        doc["app"]["metadataKey11Name"], doc["app"]["metadataKey11Value"] = "x", "1"
        self.assertIn("metadata slot 11: only 10 are mapped", errors_of(doc))
        doc = first("run.start")
        del doc["app"]["metadataKey2Name"], doc["app"]["metadataKey2Value"]
        self.assertTrue(any("have a gap" in p for p in errors_of(doc)))
        doc = first("run.start")
        del doc["app"]["metadataKey3Name"]
        self.assertIn("metadata slot 3 has a value but no name", errors_of(doc))

    def test_a_slot_name_without_a_value_is_an_empty_value_and_fine(self):
        doc = first("item.result")
        doc["app"].pop("metadataKey7Value", None)
        self.assertEqual(errors_of(doc), [])

    def test_service_name_must_be_a_registered_app_and_its_logs_folder(self):
        doc = first("run.start")
        self.assertEqual(errors_of(doc, folder_service="Phonetic-Validator"), [])
        self.assertTrue(any("doesn't match its Logs folder" in p for p in errors_of(doc, "Project-Rudra")))
        doc["service"]["name"] = "phonetic-validator"   # the old, lower-case name
        self.assertTrue(any("isn't a registered app" in p for p in errors_of(doc)))

    def test_an_unknown_error_code_or_long_message_is_only_a_warning(self):
        doc = first("run.start")
        doc["error"] = {"type": "X", "code": "dictionary_corrupt", "message": "m"}
        doc["message"] = "x" * 3000
        errors, warnings = ve.check_event(doc, FIELDS, SERVICES)
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 2)

    def test_the_folder_of_a_logs_file_names_its_repo(self):
        self.assertEqual(ve.folder_service_of(Path("D:/Work/Meta data/Phonetic-Validator/Logs/a-events.jsonl")),
                         "Phonetic-Validator")
        self.assertEqual(ve.folder_service_of(Path("logs/a-events.jsonl")), "")


class PhoneticSlotTests(unittest.TestCase):
    """The slot constants in kibana/apps/phonetic_validator.py read the values the app really writes there."""

    def slot_name(self, action: str, field: str) -> str:
        number = field.split("metadataKey")[1].split("Value")[0]
        return first(action)["app"][f"metadataKey{number}Name"]

    def test_word_slots(self):
        for action in ("item.result", "lookup.result"):
            with self.subTest(action=action):
                self.assertEqual([self.slot_name(action, f) for f in (
                    pv.WORD_STATUS, pv.CONFIDENCE, pv.RESPELLING, pv.IAST, pv.SOURCES, pv.CANDIDATES, pv.PICKED_BY,
                    pv.CHANGED, pv.ORIGIN)],
                    ["status", "confidence", "respelling", "iast", "sources", "candidates", "picked_by", "changed",
                     "origin"])

    def test_batch_and_step_slots(self):
        self.assertEqual([self.slot_name("batch.validate", f) for f in (
            pv.BATCH_TOTAL, pv.BATCH_GENERATED, pv.BATCH_REVIEW, pv.BATCH_LLM_SOURCE, pv.BATCH_LLM_PICKED)],
            ["total", "generated", "review", "llm_source", "llm_picked"])
        for action in ("step.sources", "step.llm_source", "step.pick", "step.score"):
            self.assertEqual(self.slot_name(action, pv.STEP_RAN), "ran", action)

    def test_exit_codes_are_matched_by_message_because_their_slot_moves(self):
        finishes = [e for e in pv_events() if e["event"]["action"] in ("run.finish", "session.finish")]
        slots = {next(k for k, v in e["app"].items() if v == "exit_code") for e in finishes}
        self.assertGreater(len(slots), 1)   # why no panel reads exit_code by slot
        run = first("run.finish")
        self.assertIn("exit code 0", run["message"])
        self.assertEqual(run["app"]["metadataKey1Name"], "total")   # VALIDATE_FINISH tells validate from --learn


class TrinetraTests(unittest.TestCase):
    """Trinetra's real events fit the schema, and the slot constants read what it writes there."""

    def events(self) -> list[dict]:
        return [json.loads(line) for line in TN_EVENTS.read_text(encoding="utf-8").splitlines()]

    def slot_name(self, action: str, field: str) -> str:
        number = field.split("metadataKey")[1].split("Value")[0]
        event = next(e for e in self.events() if e["event"]["action"] == action)
        return event["app"][f"metadataKey{number}Name"]

    def test_every_real_trinetra_event_fits_the_schema(self):
        report = ve.validate([TN_EVENTS])
        self.assertEqual(report.errors, [])
        self.assertEqual({e["service"]["name"] for e in self.events()}, {"Trinetra"})

    def test_queue_and_discover_slots(self):
        self.assertEqual(self.slot_name("task.queued", tn.QUEUED_SOURCE), "source")
        self.assertEqual([self.slot_name("step.discover", f) for f in (tn.DISCOVER_FILES, tn.DISCOVER_SKIPPED)],
                         ["files", "skipped"])

    def test_task_and_step_grouping(self):
        step = next(e for e in self.events() if e["event"]["action"] == "step.discover")
        self.assertEqual((step["app"]["playlist"], step["app"]["topic"], step["event"]["dataset"]),
                         ("ingest", "discover", "step"))


class PdfExtractorTests(unittest.TestCase):
    """Pdf-Extractor's real events fit the schema, and the slot constants read what it writes there."""

    def events(self) -> list[dict]:
        return [json.loads(line) for line in PDFX_EVENTS.read_text(encoding="utf-8").splitlines()]

    def event(self, action: str) -> dict:
        return next(e for e in self.events() if e["event"]["action"] == action)

    def slot_name(self, action: str, field: str) -> str:
        number = field.split("metadataKey")[1].split("Value")[0]
        return self.event(action)["app"][f"metadataKey{number}Name"]

    def test_every_real_pdf_extractor_event_fits_the_schema(self):
        report = ve.validate([PDFX_EVENTS])
        self.assertEqual(report.errors, [])
        self.assertEqual({e["service"]["name"] for e in self.events()}, {"Pdf-Extractor"})

    def test_book_done_slots(self):
        self.assertEqual([self.slot_name("book.done", f) for f in (
            pdfx.BOOK_PAGES, pdfx.BOOK_TEXT_LAYER, pdfx.BOOK_OCR, pdfx.BOOK_NO_TEXT, pdfx.BOOK_FAILED_PAGES)],
            ["pages", "text_layer_pages", "ocr_pages", "no_text_pages", "failed_pages"])

    def test_progress_slots_including_the_ocr_estimate(self):
        progress = [e for e in self.events() if e["event"]["action"] == "book.progress"]
        with_eta = next(e for e in progress if "metadataKey5Name" in e["app"])
        self.assertEqual([with_eta["app"][f"metadataKey{n}Name"] for n in (1, 2, 3, 5)],
                         ["done", "pages", "percent", "eta_seconds"])
        self.assertEqual([pdfx.PROGRESS_DONE, pdfx.PROGRESS_PAGES, pdfx.PROGRESS_PERCENT, pdfx.PROGRESS_ETA],
                         ["app.metadataKey1Value.num", "app.metadataKey2Value.num", "app.metadataKey3Value.num",
                          "app.metadataKey5Value"])

    def test_extraction_page_ocr_and_output_slots(self):
        self.assertEqual([self.slot_name("extract.pages", f) for f in (pdfx.EXTRACTOR, pdfx.EXTRACT_CHARS)],
                         ["extractor", "chars"])
        self.assertEqual([self.slot_name("page.decided", f) for f in (
            pdfx.PAGE_METHOD, pdfx.PAGE_WINNER, pdfx.PAGE_SCORE, pdfx.PAGE_CONFLICT)],
            ["page_method", "winner", "score", "conflict"])
        self.assertEqual(self.slot_name("ocr.start", pdfx.OCR_PAGES), "pages")
        self.assertEqual([self.slot_name(a, pdfx.OUTPUT_SIZE_MB) for a in ("docx.done", "html.done")],
                         ["size_mb", "size_mb"])
        self.assertEqual(self.slot_name("book.no_text", pdfx.NO_TEXT_PAGES), "pages")

    def test_the_book_is_the_trace_and_a_failure_carries_its_error_code(self):
        self.assertEqual(self.event("book.done")["trace"]["id"], "sample-book")
        failure = self.event("ocr.fail")
        self.assertEqual((failure["event"]["outcome"], failure["error"]["code"]), ("failure", "pdf"))


class _quiet:
    """Silence the CLI's printing."""

    def __enter__(self):
        import contextlib
        import io
        self._ctx = contextlib.redirect_stdout(io.StringIO())
        self._err = contextlib.redirect_stderr(io.StringIO())
        self._ctx.__enter__()
        self._err.__enter__()

    def __exit__(self, *exc):
        self._err.__exit__(*exc)
        return self._ctx.__exit__(*exc)


if __name__ == "__main__":
    unittest.main()
