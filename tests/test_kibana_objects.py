import json
import re
import tempfile
import unittest
from pathlib import Path

from kibana import build, common

ROOT = Path(__file__).resolve().parent.parent


def mapped_fields() -> set[str]:
    """Every field Kibana can query: the template's fields plus their multi-fields (app.topic.text, ….num)."""
    template = json.loads((ROOT / "elasticsearch" / "index-template.json").read_text(encoding="utf-8"))
    found = set()

    def walk(props, prefix=""):
        for name, spec in props.items():
            if "properties" in spec:
                walk(spec["properties"], f"{prefix}{name}.")
                continue
            found.add(prefix + name)
            found.update(f"{prefix}{name}.{sub}" for sub in spec.get("fields", {}))

    walk(template["template"]["mappings"]["properties"])
    return found


FIELDS = mapped_fields()
KQL_FIELD = re.compile(r"([@A-Za-z_][\w.@]*)\s*:")


def kql_fields(query: str) -> set[str]:
    return set(KQL_FIELD.findall(re.sub(r'"[^"]*"', '""', query)))


def sortable_metrics(aggs: list[dict]) -> set[str]:
    """What a terms bucket may sort by: its key ("_key"), a single-value metric's id, or one percentile of a
    percentiles metric ("1.95"). Elasticsearch refuses a percentiles metric's bare id ("a metric name must be
    specified") and any last value (top_hits: "Invalid aggregation order path")."""
    names = {"_key"}
    for agg in (a for a in aggs if a["schema"] == "metric"):
        if agg["type"] == "top_hits":
            continue
        if agg["type"] == "percentiles":
            names |= {f"{agg['id']}.{p:g}" for p in agg["params"]["percents"]}
        else:
            names.add(agg["id"])
    return names


class HelperTests(unittest.TestCase):
    def test_a_percentiles_metric_is_sorted_by_one_of_its_percentiles_not_its_bare_id(self):
        aggs = [common.percentiles("event.duration"), common.terms("event.action", "2", "segment")]

        self.assertEqual(sortable_metrics(aggs), {"_key", "1.50", "1.95"})
        self.assertNotIn(aggs[1]["params"]["orderBy"], sortable_metrics(aggs))

    def test_a_last_value_metric_cant_be_sorted_on(self):
        aggs = [common.last_value("app.metadataKey1Value.num"), common.terms("app.channel", "2", "bucket")]

        self.assertEqual(sortable_metrics(aggs), {"_key"})
        self.assertNotIn(aggs[1]["params"]["orderBy"], sortable_metrics(aggs))

    def test_an_app_scopes_every_query_to_its_service(self):
        app = common.App("svc", "Svc")

        self.assertEqual(app.scope('event.action : "a" or event.action : "b"'),
                         'service.name : "svc" and (event.action : "a" or event.action : "b")')
        self.assertEqual(app.scope(""), 'service.name : "svc"')

    def test_build_writes_one_file_per_app(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = build.build(Path(tmp) / "out")
            self.assertEqual(sorted(p.name for p in paths), sorted(a.NDJSON for a in build.APPS.values()))
            for path, app in zip(paths, build.APPS.values()):
                self.assertEqual(len(path.read_text(encoding="utf-8").splitlines()), len(build.saved_objects(app)))

    def test_object_ids_are_unique_across_apps(self):
        # Every app's file has the shared data view; apart from it, one app's import must never overwrite another's.
        ids = [o["id"] for app in build.APPS.values() for o in app.saved_objects()]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertNotIn(common.DATA_VIEW_ID, ids)

    def test_the_data_view_covers_the_shared_stream_and_shows_durations_in_milliseconds(self):
        view = common.data_view()
        self.assertEqual(view["attributes"]["title"], "logs-apps-*")
        self.assertEqual(json.loads(view["attributes"]["fieldFormatMap"])["event.duration"]["params"]["outputFormat"],
                         "asMilliseconds")


class AppObjectTests(unittest.TestCase):
    """The checks every app's objects must pass, run for each app in build.APPS."""

    def each_app(self):
        for name, app in build.APPS.items():
            with self.subTest(app=name):
                objects = build.saved_objects(app)
                yield app, objects, {o["id"]: o for o in objects}

    def test_the_committed_ndjson_matches_the_builder(self):
        for app, objects, _ in self.each_app():
            committed = (build.OBJECTS / app.NDJSON).read_text(encoding="utf-8")
            self.assertEqual(committed, build.to_ndjson(objects), "Run: python -m kibana.build")

    def test_ids_are_unique_and_every_reference_comes_earlier_in_the_file(self):
        for _, objects, by_id in self.each_app():
            self.assertEqual(len(by_id), len(objects))
            seen = set()
            for obj in objects:
                for ref in obj["references"]:
                    self.assertIn(ref["id"], seen, f"{obj['id']} -> {ref['id']}")
                    self.assertEqual(by_id[ref["id"]]["type"], ref["type"])
                seen.add(obj["id"])
                self.assertEqual(obj["migrationVersion"], {obj["type"]: common.VERSIONS[obj["type"]]})

    def test_every_query_is_scoped_to_the_apps_service(self):
        for app, objects, _ in self.each_app():
            prefix = f'service.name : "{app.APP.service}"'
            for obj in (o for o in objects if o["type"] in ("visualization", "search")):
                query = json.loads(obj["attributes"]["kibanaSavedObjectMeta"]["searchSourceJSON"])["query"]["query"]
                self.assertTrue(query.startswith(prefix), obj["id"])

    def test_every_field_and_query_uses_a_mapped_field(self):
        for _, objects, _ in self.each_app():
            for obj in objects:
                attrs = obj["attributes"]
                meta = attrs.get("kibanaSavedObjectMeta")
                if obj["type"] in ("visualization", "search"):
                    source = json.loads(meta["searchSourceJSON"])
                    self.assertEqual(source["indexRefName"], common.INDEX_REF)
                    self.assertEqual(source["query"]["language"], "kuery")
                    self.assertLessEqual(kql_fields(source["query"]["query"]), FIELDS, obj["id"])
                if obj["type"] == "visualization":
                    vis = json.loads(attrs["visState"])
                    self.assertEqual(vis["title"], attrs["title"])
                    for agg in vis["aggs"]:
                        for key in ("field", "sortField"):
                            if key in agg["params"]:
                                self.assertIn(agg["params"][key], FIELDS, f"{obj['id']}: {agg}")
                        if agg["type"] == "terms":
                            self.assertIn(agg["params"]["orderBy"], sortable_metrics(vis["aggs"]), obj["id"])
                        for bucket in agg["params"].get("filters", []):
                            self.assertEqual(bucket["input"]["language"], "kuery")
                            self.assertLessEqual(kql_fields(bucket["input"]["query"]), FIELDS, obj["id"])
                if obj["type"] == "search":
                    self.assertLessEqual(set(attrs["columns"]), FIELDS, obj["id"])

    def test_charts_have_a_series_for_each_metric_and_a_bucket_layout_kibana_accepts(self):
        allowed = {"histogram": {"metric", "segment", "group"}, "line": {"metric", "segment", "group"},
                   "table": {"metric", "bucket"}, "pie": {"metric", "segment"}, "metric": {"metric"}}
        for _, objects, _ in self.each_app():
            for obj in (o for o in objects if o["type"] == "visualization"):
                vis = json.loads(obj["attributes"]["visState"])
                schemas = {a["schema"] for a in vis["aggs"]}
                self.assertLessEqual(schemas, allowed[vis["type"]], obj["id"])
                self.assertIn("metric", schemas)
                self.assertEqual(len({a["id"] for a in vis["aggs"]}), len(vis["aggs"]), obj["id"])
                if vis["type"] in ("histogram", "line"):
                    series = [s["data"]["id"] for s in vis["params"]["seriesParams"]]
                    self.assertEqual(series, [a["id"] for a in vis["aggs"] if a["schema"] == "metric"], obj["id"])

    def test_dashboard_panels_fit_the_grid_without_overlapping_and_match_their_references(self):
        for _, objects, _ in self.each_app():
            for obj in (o for o in objects if o["type"] == "dashboard"):
                panels = json.loads(obj["attributes"]["panelsJSON"])
                refs = {r["name"]: r for r in obj["references"]}
                cells = set()
                for panel in panels:
                    grid = panel["gridData"]
                    self.assertLessEqual(grid["x"] + grid["w"], 48, obj["id"])
                    self.assertEqual(refs[panel["panelRefName"]]["type"], panel["type"])
                    area = {(x, y) for x in range(grid["x"], grid["x"] + grid["w"])
                            for y in range(grid["y"], grid["y"] + grid["h"])}
                    self.assertFalse(cells & area, f"{obj['id']} panel {panel['panelIndex']} overlaps")
                    cells |= area
                self.assertEqual(len(panels), len(refs))
                self.assertTrue(obj["attributes"]["timeRestore"])

    def test_rudra_keeps_its_object_counts(self):
        counts = {kind: sum(o["type"] == kind for o in build.saved_objects(build.APPS["rudra"]))
                  for kind in ("index-pattern", "visualization", "search", "dashboard")}
        self.assertEqual(counts, {"index-pattern": 1, "visualization": 61, "search": 9, "dashboard": 7})

    def test_phonetic_validator_has_its_four_dashboards(self):
        objects = build.saved_objects(build.APPS["phonetic-validator"])
        counts = {kind: sum(o["type"] == kind for o in objects)
                  for kind in ("index-pattern", "visualization", "search", "dashboard")}
        self.assertEqual(counts, {"index-pattern": 1, "visualization": 39, "search": 6, "dashboard": 4})
        self.assertEqual(sorted(o["attributes"]["title"] for o in objects if o["type"] == "dashboard"),
                         ["Phonetic · LLM, dictionaries, and errors", "Phonetic · Library lookups",
                          "Phonetic · Runs and words", "Phonetic · Word journeys and batch files"])

    def test_trinetra_has_its_three_dashboards(self):
        objects = build.saved_objects(build.APPS["trinetra"])
        counts = {kind: sum(o["type"] == kind for o in objects)
                  for kind in ("index-pattern", "visualization", "search", "dashboard")}
        self.assertEqual(counts, {"index-pattern": 1, "visualization": 24, "search": 4, "dashboard": 3})
        self.assertEqual(sorted(o["attributes"]["title"] for o in objects if o["type"] == "dashboard"),
                         ["Trinetra · API and web", "Trinetra · Graph and errors", "Trinetra · Tasks and ingest"])

    def test_pdf_extractor_has_its_three_dashboards(self):
        objects = build.saved_objects(build.APPS["pdf-extractor"])
        counts = {kind: sum(o["type"] == kind for o in objects)
                  for kind in ("index-pattern", "visualization", "search", "dashboard")}
        self.assertEqual(counts, {"index-pattern": 1, "visualization": 25, "search": 3, "dashboard": 3})
        self.assertEqual(sorted(o["attributes"]["title"] for o in objects if o["type"] == "dashboard"),
                         ["Pdf-Extractor · Errors", "Pdf-Extractor · Extraction and OCR",
                          "Pdf-Extractor · Runs and books"])

    def test_every_visualization_is_on_a_dashboard(self):
        # Saved searches may stand alone in Discover (RUDRA · Runs); a visualization no dashboard shows is dead code.
        for _, objects, _ in self.each_app():
            placed = {r["id"] for o in objects if o["type"] == "dashboard" for r in o["references"]}
            for obj in (o for o in objects if o["type"] == "visualization"):
                self.assertIn(obj["id"], placed)


if __name__ == "__main__":
    unittest.main()
