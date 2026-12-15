"""The Elasticsearch, Filebeat, and stack files agree on names, and every app has a Filebeat input."""
import json
import re
import unittest
from pathlib import Path

from kibana import build

ROOT = Path(__file__).resolve().parent.parent
STREAM = "logs-apps-default"


def text(*parts: str) -> str:
    return ROOT.joinpath(*parts).read_text(encoding="utf-8")


def input_paths(filebeat_yml: str) -> list[str]:
    return re.findall(r"^\s+- (\S*events\.jsonl\*)", filebeat_yml, re.MULTILINE)


class ConfigTests(unittest.TestCase):
    def test_the_template_matches_the_stream_and_uses_the_ilm_policy_setup_loads(self):
        template = json.loads(text("elasticsearch", "index-template.json"))
        self.assertEqual(template["index_patterns"], ["logs-apps-*"])
        self.assertIn("data_stream", template)
        policy = template["template"]["settings"]["index.lifecycle.name"]
        self.assertIn(f"_ilm/policy/{policy}", text("setup.ps1"))
        self.assertIn("_index_template/apps-events", text("setup.ps1"))
        self.assertEqual(template["template"]["mappings"]["dynamic"], False)
        json.loads(text("elasticsearch", "ilm-policy.json"))

    def test_both_filebeat_configs_write_to_the_shared_stream(self):
        for path in (("filebeat", "filebeat.yml"), ("stack", "filebeat.docker.yml")):
            self.assertIn(f'index: "{STREAM}"', text(*path), path)

    def test_one_input_reads_every_apps_logs_folder_under_the_logs_root(self):
        # Every app writes to <APP_LOGS_ROOT>\<RepoName>\Logs, so a new app needs no Filebeat change. The Docker
        # Filebeat also reads RUDRA's old folder during the migration.
        self.assertEqual(input_paths(text("filebeat", "filebeat.yml")), ["${APP_LOGS_ROOT}/*/Logs/*events.jsonl*"])
        self.assertEqual(input_paths(text("stack", "filebeat.docker.yml")),
                         ["/applogs/*/Logs/*events.jsonl*", "/legacy/rudra/*events.jsonl*"])
        self.assertIn(":/applogs:ro", text("stack", "docker-compose.yml"))
        self.assertIn("APP_LOGS_ROOT=D:\\Work\\Meta data", text("stack", ".env.example"))

    def test_pdf_extractor_is_left_out_until_it_is_onboarded(self):
        # It writes under the logs root, but has no dashboards and doesn't follow the event schema yet.
        for path in (("filebeat", "filebeat.yml"), ("stack", "filebeat.docker.yml")):
            line = re.search(r"prospector\.scanner\.exclude_files: \['(.+?)'\]", text(*path))
            self.assertIsNotNone(line, path)
            pattern = line.group(1)   # YAML single quotes pass the regex through as written
            self.assertTrue(re.search(pattern, "/applogs/Pdf-Extractor/Logs/events.jsonl"), path)
            self.assertTrue(re.search(pattern, "D:\\Work\\Meta data\\Pdf-Extractor\\Logs\\events.jsonl"), path)
            self.assertFalse(re.search(pattern, "/applogs/Project-Rudra/Logs/events.jsonl"), path)

    def test_events_get_a_content_hash_id_so_a_line_read_twice_isnt_indexed_twice(self):
        # Moving a log folder gives its files new paths; the hash _id makes Elasticsearch refuse the repeats.
        for path in (("filebeat", "filebeat.yml"), ("stack", "filebeat.docker.yml")):
            config = text(*path)
            self.assertIn("- fingerprint:", config, path)
            self.assertIn('target_field: "@metadata._id"', config, path)

    def test_the_stack_has_security_on_with_passwords_from_env(self):
        compose = text("stack", "docker-compose.yml")
        self.assertIn("xpack.security.enabled=true", compose)
        self.assertIn("ELASTIC_PASSWORD=${ELASTIC_PASSWORD:-changeme}", compose)
        self.assertIn("ELASTICSEARCH_USERNAME=kibana_system", compose)
        self.assertIn('password: "${ELASTIC_PASSWORD}"', text("stack", "filebeat.docker.yml"))
        self.assertIn("ELASTIC_PASSWORD=", text("stack", ".env.example"))

    def test_kibana_opens_without_a_login_page(self):
        compose = text("stack", "docker-compose.yml")
        self.assertIn("./kibana.yml:/usr/share/kibana/config/kibana.yml:ro", compose)
        kibana = text("stack", "kibana.yml")
        self.assertIn("anonymous.anonymous1:", kibana)
        self.assertIn('password: "${ELASTIC_PASSWORD}"', kibana)
        self.assertNotIn("basic.", kibana)   # a second provider brings back a chooser page

    def test_the_stack_runs_beside_the_old_one_without_touching_it(self):
        compose = text("stack", "docker-compose.yml")
        self.assertIn('"127.0.0.1:${ES_PORT:-9201}:9200"', compose)
        self.assertIn('"127.0.0.1:${KIBANA_PORT:-5602}:5601"', compose)
        self.assertNotIn("youtube-automation-elastic", compose)   # never the old stack's volumes
        self.assertEqual(re.findall(r"container_name: (\S+)", compose),   # nor its container names (yta-*)
                         ["mn-elasticsearch", "mn-passwords", "mn-kibana", "mn-filebeat"])
        self.assertIn('"${RUDRA_LEGACY_LOG_DIR:-./legacy-empty}:/legacy/rudra:ro"', compose)
        self.assertEqual([p.name for p in (ROOT / "stack" / "legacy-empty").iterdir()], ["README.txt"])

    def test_filebeat_input_ids_are_unique(self):
        for path in (("filebeat", "filebeat.yml"), ("stack", "filebeat.docker.yml")):
            ids = re.findall(r"^\s+id: (\S+)", text(*path), re.MULTILINE)
            self.assertEqual(len(ids), len(set(ids)), path)

    def test_service_name_is_the_repo_name_and_matches_the_logs_folder(self):
        for name, app in build.APPS.items():
            self.assertEqual(app.APP.service, app.LOG_FOLDER, name)

    def test_both_filebeat_configs_rename_rudras_old_service_name_to_its_repo_name(self):
        for path in (("filebeat", "filebeat.yml"), ("stack", "filebeat.docker.yml")):
            config = text(*path)
            rename = config[config.index("\nprocessors:"):config.index("\noutput.")]
            self.assertIn('service.name: "youtube-automation"', rename, path)
            self.assertIn('name: "Project-Rudra"', rename, path)

    def test_every_app_names_its_logs_folder(self):
        folders = [app.LOG_FOLDER for app in build.APPS.values()]
        self.assertEqual(len(folders), len(set(folders)))
        for folder in folders:
            self.assertRegex(folder, r"^[A-Za-z0-9][\w.-]*$")   # a plain folder name, no path separators

    def test_setup_imports_every_apps_objects(self):
        setup = text("setup.ps1")
        for app in build.APPS.values():
            self.assertTrue((build.OBJECTS / app.NDJSON).exists(), app.NDJSON)
        self.assertIn("kibana\\objects", setup)


if __name__ == "__main__":
    unittest.main()
