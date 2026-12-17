"""ActionHub task contract: task-manifest.json is valid and current, every task's command line parses, and
build-kibana's progress events follow the contract (only when ACTIONHUB_EVENTS_FILE is set).

Needs jsonschema and rfc3339-validator, which the contract's validate.py uses:

    uv run --no-project --with jsonschema --with rfc3339-validator python -m pytest tests/test_actionhub_contract.py
"""
import contextlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kibana import build
from tools import actionhub, tasks

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "task-manifest.json"
PV_EVENTS = ROOT / "tests" / "data" / "phonetic-validator-events.jsonl"
REWRITE = "python -m tools.tasks --write-task-manifest"


def load_validate():
    """contract/actionhub/validate.py, the repository's copy of the contract checks."""
    spec = importlib.util.spec_from_file_location("actionhub_validate", ROOT / "contract" / "actionhub" / "validate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


validate = load_validate()


def sample_value(spec: dict):
    """A value of the input's type, inside its enum when it has one."""
    if "enum" in spec:
        return spec["enum"][-1]
    return {"string": "sample", "integer": 3, "number": 1.5, "boolean": True,
            "array": ["first events.jsonl", "D:\\Work\\Meta data\\Logs"]}[spec["type"]]


def sample_inputs(task: dict) -> list[dict]:
    """Every required input, then each optional input set once on top of them."""
    props = task["inputs"]["properties"]
    required = {name: sample_value(props[name]) for name in task["inputs"].get("required", [])}
    optional = [name for name in props if name not in required]
    return [required] + [{**required, name: sample_value(props[name])} for name in optional]


def run_build_kibana(env: dict, folder: Path) -> int:
    """build-kibana through the task command line, writing the .ndjson files into `folder`."""
    real = build.build_app
    with mock.patch.dict(os.environ, env, clear=False), \
            mock.patch.object(build, "build_app", lambda app: real(app, folder)), \
            contextlib.redirect_stdout(io.StringIO()):
        return tasks.main(["build-kibana"])


class ManifestTests(unittest.TestCase):
    def test_committed_manifest_follows_the_contract(self):
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))

        self.assertEqual(validate.manifest_problems(manifest), [])

    def test_committed_manifest_matches_the_generator(self):
        committed = MANIFEST.read_text(encoding="utf-8")

        expected = json.dumps(tasks.task_manifest(), indent=2, ensure_ascii=False) + "\n"

        self.assertEqual(committed, expected, f"task-manifest.json is out of date: run `{REWRITE}`")

    def test_manifest_lists_every_task_once(self):
        names = [t["name"] for t in tasks.task_manifest()["tasks"]]

        self.assertEqual(names, [t.name for t in tasks.TASKS])

    def test_app_enum_follows_the_registered_apps(self):
        validate_task = next(t for t in tasks.task_manifest()["tasks"] if t["name"] == "validate-events")

        self.assertEqual(validate_task["inputs"]["properties"]["app"]["enum"], list(build.APPS))


class CommandLineTests(unittest.TestCase):
    def test_every_task_command_line_parses_with_every_input(self):
        manifest = tasks.task_manifest()
        command = manifest["invoke"]["command"]
        for task in manifest["tasks"]:
            for inputs in sample_inputs(task):
                with self.subTest(task=task["name"], inputs=sorted(inputs)):
                    argv = validate.build_argv(manifest, task["name"], inputs)
                    self.assertEqual(argv[:len(command)], command)

                    args = tasks.parser().parse_args(argv[len(command):])

                    self.assertEqual(args.task, task["name"])
                    for name, value in inputs.items():
                        self.assertEqual(getattr(args, name), value)

    def test_validate_events_without_paths_is_invalid_input(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
            tasks.main(["validate-events"])

        self.assertEqual(tasks.OUTCOMES[raised.exception.code], "invalid_input")

    def test_no_task_is_invalid_input(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
            tasks.main([])

        self.assertEqual(raised.exception.code, 2)

    def test_validate_events_passes_real_events(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = tasks.main(["validate-events", "--paths", str(PV_EVENTS), "--app", "phonetic-validator"])

        self.assertEqual(code, 0, out.getvalue())


class ProgressEventTests(unittest.TestCase):
    def test_build_kibana_writes_valid_events_from_start_to_finish(self):
        with tempfile.TemporaryDirectory() as tmp:
            events_file = Path(tmp) / "events.jsonl"
            env = {actionhub.EVENTS_FILE_VAR: str(events_file), actionhub.RUN_ID_VAR: "ah-test-run"}

            code = run_build_kibana(env, Path(tmp) / "objects")

            lines = events_file.read_text(encoding="utf-8").splitlines()
        events = [json.loads(line) for line in lines]
        self.assertEqual(code, 0)
        self.assertEqual(validate.event_problems(lines), [])
        self.assertEqual(events[0]["event"], "run.started")
        self.assertEqual(events[-1]["event"], "run.finished")
        self.assertEqual(events[-1]["outcome"], "succeeded")
        self.assertEqual({e["run_id"] for e in events}, {"ah-test-run"})
        finished = [e for e in events if e["event"] == "item.finished"]
        self.assertEqual([e["item"]["id"] for e in finished], list(build.APPS))
        self.assertEqual(events[-1]["progress"], {"done": len(build.APPS), "total": len(build.APPS)})

    def test_build_kibana_writes_no_events_without_the_variable(self):
        opened = []
        real_open = Path.open

        def spy_open(path, *args, **kwargs):
            opened.append(Path(path).name)
            return real_open(path, *args, **kwargs)

        with tempfile.TemporaryDirectory() as tmp:
            env = {k: v for k, v in os.environ.items() if k != actionhub.EVENTS_FILE_VAR}
            with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(Path, "open", spy_open):
                code = run_build_kibana({actionhub.RUN_ID_VAR: "ah-test-run"}, Path(tmp) / "objects")
            built = sorted(p.name for p in (Path(tmp) / "objects").iterdir())

            self.assertEqual(code, 0)
            self.assertEqual(built, sorted(app.NDJSON for app in build.APPS.values()))
            self.assertEqual(sorted(p.name for p in Path(tmp).iterdir()), ["objects"])
        # Path.open also writes the .ndjson files (through write_text); anything else would be an events file.
        self.assertEqual([name for name in opened if not name.endswith(".ndjson")], [])

    def test_failed_app_ends_the_run_failed(self):
        with tempfile.TemporaryDirectory() as tmp:
            events_file = Path(tmp) / "events.jsonl"
            env = {actionhub.EVENTS_FILE_VAR: str(events_file), actionhub.RUN_ID_VAR: "ah-test-run"}
            with mock.patch.dict(os.environ, env), \
                    mock.patch.object(build, "build_app", side_effect=OSError("disk full")), \
                    self.assertRaises(OSError):
                tasks.main(["build-kibana"])

            lines = events_file.read_text(encoding="utf-8").splitlines()
        events = [json.loads(line) for line in lines]
        self.assertEqual(validate.event_problems(lines), [])
        self.assertEqual(events[1]["event"], "item.started")
        self.assertEqual(events[2]["item"]["status"], "failed")
        self.assertEqual(events[2]["error"]["message"], "disk full")
        self.assertEqual(events[-1]["outcome"], "failed")


if __name__ == "__main__":
    unittest.main()
