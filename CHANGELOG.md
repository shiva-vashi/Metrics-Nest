# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- **ActionHub onboarding:** `python -m tools.tasks` runs the repo's tasks for ActionHub, the shared task portal:
  `build-kibana` (rewrites `kibana/objects/*.ndjson`, one progress item per app) and `validate-events` (prints
  `tools/validate_events.py`'s report). `task-manifest.json` is generated from the task registry in `tools/tasks.py`
  (`python -m tools.tasks --write-task-manifest`). Runs write ActionHub progress events (`tools/actionhub.py`)
  only when `ACTIONHUB_EVENTS_FILE` is set. The contract is copied into `contract/actionhub/`, and
  `tests/test_actionhub_contract.py` checks the manifest, every task's command line, and the events. CI installs
  `jsonschema` and `rfc3339-validator` for those tests. `kibana/build.py` gains `build_app()`, which writes one app's
  file; `build()` is unchanged. See [ActionHub tasks](docs/reference/actionhub.md).

- **Pdf-Extractor onboarded:** 3 dashboards (`kibana/apps/pdf_extractor.py`, `kibana/objects/pdf-extractor.ndjson`):
  Runs and books, Extraction and OCR, and Errors; 25 visualizations and 3 saved searches, IDs `pdfx-*`. Built from
  the events of its `refactor` branch, which writes to `D:\Work\Meta data\Pdf-Extractor\Logs`. Real events in
  `tests/data/pdf-extractor-events.jsonl` check its slots. Loaded with `setup.ps1 -App pdf-extractor`; its events arrive.
- **Trinetra onboarded:** 3 dashboards (`kibana/apps/trinetra.py`, `kibana/objects/trinetra.ndjson`): Tasks and
  ingest, API and web, and Graph and errors; 24 visualizations and 4 saved searches, IDs `tn-*`. Built from the
  events of its `stage` branch, which writes to `D:\Work\Meta data\Trinetra\Logs`. Real events in
  `tests/data/trinetra-events.jsonl` check its slots. Loaded with `setup.ps1 -App trinetra`; `-Verify` lists it.
- **Community files:** a pull request template, `SECURITY.md` (how to report a vulnerability privately) and `CODE_OF_CONDUCT.md` (Contributor Covenant 2.1); `CONTRIBUTING.md` links them.
- GitHub Actions (adapted from Project-Rudra's, for a main-only repo): `build-and-test.yml` rebuilds the Kibana
  objects and fails if the committed NDJSON is stale, runs the tests with a results check and PR comment, and
  checks `setup.ps1` / `compare.ps1` with PSScriptAnalyzer (errors only); `release.yml` tags `main` from a
  Semantic Version, uses the CHANGELOG section as notes, and attaches `kibana/objects/*.ndjson`;
  `dependabot.yml` updates the actions every two months.
- Issue forms in `.github/ISSUE_TEMPLATE/` (Bug report with the part of the stack, Feature request; blank issues
  off, docs linked) and a `CONTRIBUTING.md` with setup, reporting issues, `good first issue` tasks and the
  pull request steps.

- Phonetic · Word journeys and batch files dashboard (`pv-dashboard-journeys`): each input file's batch
  (time, words, review, stages, word results) and each word end to end by `trace.id` (slowest words, time by
  step). 9 visualizations and the saved search One batch file.
- Phonetic Validator's 3 dashboards (`kibana/apps/phonetic_validator.py`, `kibana/objects/phonetic-validator.ndjson`):
  Runs and words, Library lookups, and LLM, dictionaries, and errors; 30 visualizations and 5 saved searches,
  IDs `pv-*`. Built from the events of its branch `refactor/logging-and-tasks`. Load them with
  `setup.ps1 -App phonetic-validator`.
- `tools/validate_events.py`: checks an app's real `*events.jsonl` files against the template and the event
  schema (required fields, mapped fields, levels, durations, dates, metadata slots, `service.name` and its
  Logs folder), and lists dashboard actions the files never contain.
- Tests: the validator's rules, a sample of real Phonetic Validator events (`tests/data/`), its slot constants
  against those events, and every visualization being on a dashboard.

### Changed

- **Filebeat ships `Pdf-Extractor` again:** the `prospector.scanner.exclude_files` line is gone from both Filebeat
  configs, now that its events follow the shared schema.
- **The logs root moved to `D:\Work\Meta data`** (was `D:\Work\App Logs`): `APP_LOGS_ROOT` in `stack/.env.example`
  and the `docker-compose.yml` default, and the paths in the docs. Each app still writes to `<root>\<RepoName>\Logs`;
  RUDRA's and Phonetic Validator's folders moved there with their history. Set `APP_LOGS_ROOT` in your `stack/.env`.
- **Filebeat skips `Pdf-Extractor`**, which writes under the new root but isn't onboarded yet
  (`prospector.scanner.exclude_files` in both Filebeat configs).
- **Each event's `_id` is a hash of its content** (`fingerprint` processor), so Elasticsearch refuses a line read
  again after a folder move instead of indexing it twice. It catches repeats within one weekly backing index.

- The docker stack now has security on, over plain HTTP: sign in as `elastic` / `changeme`
  (`ELASTIC_PASSWORD` in `stack/.env`). Kibana connects as `kibana_system` (`KIBANA_PASSWORD`), whose
  password a new one-shot `passwords` service sets. Filebeat signs in as `elastic`. Every `setup.ps1` and
  `curl.exe` command in the docs passes the credentials, and `compare.ps1` takes `-User` and `-Password`
  (ADR-007). Stored events are kept.
- Kibana opens without a login page: `stack/kibana.yml` signs in as `elastic` through Kibana's anonymous
  provider. Elasticsearch on 9201 still needs the password.

### Fixed

- Trinetra dashboards: "Run time by task" and the "Task runs" saved search now count all 20 tasks Trinetra
  registers in `src/trinetra/tasks.py`. `TASKS` in `kibana/apps/trinetra.py` listed only the first 7; it now
  also has `purge-tenant`, `delete-collection`, `init-graph`, `init-registry`, `maintain-registry`,
  `edit-document`, the tag tasks (`create-tag`, `update-tag`, `delete-tag`, `tag-document`),
  `cancel-session`, `terminate-session` and `evaluate`.
- `setup.ps1`: the Filebeat and `-Verify` messages named `<APP>_LOG_DIR`; they now name `APP_LOGS_ROOT` and
  `<RepoName>\Logs`. Its examples now show the docker stack's ports (9201 / 5602), a secured cluster, and a
  full update. Port comments no longer say RUDRA's old stack is running.

### Docs

- README brought up to date: the apps table drops its Status column (every app is live), Phonetic Validator
  has 4 dashboards (Word journeys added), RUDRA's
  dashboard names match the built ones, the quick start drops the old-stack and compare steps and covers
  sign-in, `APP_LOGS_ROOT` and `-App`; the layout lists `stack/kibana.yml`, `tests/data/` and `.github/`; the
  docs table adds the index, Security, Changelog and Contributing; Tests notes the CI staleness check.
- Ported the generic parts of RUDRA's ELK docs: the WSL memory-map limit, seeing events, opening
  dashboards, a first Lens panel, and everyday commands in Setup; six troubleshooting rows in the Runbook;
  a new Security guide (local stack security, the `elastic` password, API keys); and cross-app KQL in
  Dashboards.

### Migration

- RUDRA's old stack volumes (`youtube-automation-elastic_esdata`, `_filebeatdata`) deleted on 2026-12-07.
- RUDRA cut over on 2026-12-07. The replay matched the 18,794 lines of its event files exactly; the old
  cluster held 1,250 duplicate events (Nov 21 and 22). RUDRA's `log_dir` is now
  `D:\Work\App Logs\Project-Rudra\Logs`, the old stack is stopped with its volumes kept, and the new
  Filebeat no longer reads the old folder. A dry run (`--backup-state --dry-run`) was indexed end to end.
- The migration guide names RUDRA's `config.local.json`, not `config.json`, for `log_dir`.

### Added

- `service.name` is the app's repo name. Both Filebeat configs rename RUDRA's `youtube-automation` to
  `Project-Rudra` at ingest, until RUDRA writes it itself.
- `compare.ps1`: compares one app's events in the old and new clusters (per day and action, dashboard
  numbers, step-time percentiles, mapped fields, and a random sample). Read-only; exit code 0, 1, or 2.
- The migration guide (`docs/guides/migration.md`): run side by side, replay RUDRA's log files, compare,
  cut over, clean up.

### Changed

- RUDRA's dashboards filter on `service.name : "Project-Rudra"`, and their IDs start with `rudra-` (were `yta-`).
- `compare.ps1` maps the old `service.name` to the new one (`-OldService`, `-Service`), and compares sampled
  events with sorted keys and without Filebeat's `agent` field.
- The stack now runs beside RUDRA's old one instead of taking it over: ports 9201 / 5602 (`ES_PORT`,
  `KIBANA_PORT`), its own `metrics-nest_*` volumes, and a migration-only Filebeat input (`rudra-legacy`) that
  replays RUDRA's current log folder (`RUDRA_LEGACY_LOG_DIR`) from its first file.
- The data view covers only `logs-apps-*`: RUDRA's history is replayed into it.
- Phonetic Validator is out of the first release. It's planned as the first app through onboarding; its draft
  dashboards are on the branch `onboarding/phonetic-validator`.
- Each app's log folder is named after its repo: RUDRA's is `Project-Rudra` (it was `Rudra`).
- Every app now writes its logs to `D:\Work\App Logs\<AppName>\Logs` (`APP_LOGS_ROOT` in `stack/.env`). One
  Filebeat input, `*/Logs/*events.jsonl*`, replaces the input, variable, and mount each app had, so a new app
  only needs its folder. Apps record their folder as `LOG_FOLDER` (`Project-Rudra`, `Phonetic-Validator`).
- The migration guide moves each app's `log_dir` under the new root, and says not to copy already-shipped
  event files.

## [0.1.0] - 2026-12-07

### Added

- The shared data stream `logs-apps-default`, with index template `apps-events` and ILM policy
  `apps-events-90d` (roll over weekly, delete after 90 days). The mappings are RUDRA's schema 1, unchanged.
- The data view "All apps events" (`apps-events`). It covers `logs-apps-*` and RUDRA's old
  `logs-youtube_automation-*`, so older events stay searchable.
- A Docker stack (`stack/`) whose volumes are those of RUDRA's old stack, so its indexed events carry over.
- Filebeat configs for Docker and for an installed Filebeat, with one input per app.
- A dashboard builder (`kibana/`) with one module per app. Every query is filtered by the app's `service.name`.
- RUDRA's 7 dashboards, 61 visualizations, and 9 saved searches, moved from its `deploy/elastic`. They keep their
  IDs, so importing them updates the old ones in place. They now ignore other apps' events, which fixes RUDRA's
  run panels counting Phonetic Validator runs.
- Phonetic Validator's 2 new dashboards: runs and words, and LLM, dictionaries, and errors.
- `setup.ps1`: loads the template, policy, and each app's objects (`-App` picks apps), installs the
  Filebeat config, restarts Filebeat, and counts each app's recent events (`-Verify`).
- Tests that check config names, the Filebeat inputs of every app, and every dashboard field against the template.
- Docs: setup and migration, onboarding an app, development, event schema, configuration, dashboards,
  runbook, architecture, and the follow-ups for the app repos.
