---
title: Changes for app repos
last_updated: 2026-12-15
---

[Docs](../INDEX.md) › Operations › Changes for app repos

# Changes for app repos

Metrics-Nest doesn't change the app repos. The apps keep working as they are: their events already fit the
shared template, and nothing they write depends on the index name.

## RUDRA (Project-Rudra)

The cutover is done ([Migration](../guides/migration.md)); the rest are repo cleanups.

| When | Change | Why |
|---|---|---|
| Done 2026-12-07 | `log_dir` → `D:\Work\App Logs\Project-Rudra\Logs` in `config.local.json` (git-ignored, so no commit); `tasks.json` copied there | Every app's logs live under one root that Filebeat reads |
| Done 2026-12-15 | `log_dir` → `D:\Work\Meta data\Project-Rudra\Logs` (the logs root moved to `D:\Work\Meta data`); the folder moved with its history | Every app's logs live under one root that Filebeat reads |
| Done 2026-12-07 | Old stack stopped (`docker compose --profile shipper down`, without `-v`) | Its volumes stay as a rollback |
| After the cleanup | Remove `deploy/elastic/` and `tests/test_kibana_objects.py` | They now live here (`kibana/`, `tests/`) |
| After the cleanup | Keep a copy of `index-template.json` for `tests/test_logging.py`, for example at `tests/data/index-template.json`, and point the test at it | The test reads the template from `deploy/elastic/` today |
| After the cleanup | Point `docs/operations/logging.md`, `docs/guides/kibana-local-setup.md`, `docs/guides/elastic-password.md`, `README.md`, and `docs/INDEX.md` at Metrics-Nest | Setup, WSL, troubleshooting, security and passwords, KQL, Filebeat, and dashboards are documented here now. RUDRA keeps its own exit codes, ID hierarchy, event catalogue, and logging-in-new-code sections |
| After the cleanup | Data stream `logs-youtube_automation-default` → `logs-apps-default`, data view "RUDRA events" → "All apps events", Kibana 5601 → 5602 (unless moved back) in the docs | Renamed here |
| Any time | `SERVICE_NAME = "Project-Rudra"` in `core/events.py`, then remove the rename from both Filebeat configs here | `service.name` is the repo name; Filebeat renames it until then |
| After the cleanup | Changelog entry | |

## Phonetic Validator

Its changes are part of its onboarding ([Onboarding](../guides/onboarding.md)).

| When | Change | Why |
|---|---|---|
| Done on its branch `refactor/logging-and-tasks` | `SERVICE_NAME = "Phonetic-Validator"`; library `lookup()` calls log `lookup.result` in their own `phonetic-validator-lookup-<pid>-events.jsonl`; `run.finish` fits 10 slots (`pending` left out); per-step DEBUG events; `tests/data/index-template.json` | What the dashboards here read |
| To do | Merge `refactor/logging-and-tasks` into `stage`, then `main` | `main` still writes `phonetic-validator` with no lookup events |
| To do | Copy `config.local.example.json` to `config.local.json` (`log_dir`: `D:/Work/Meta data/Phonetic-Validator/Logs`) | Filebeat reads only the logs root |
| Suggested | Put `errors` and `exit_code` in the first two slots of `run.finish` and `session.finish` | Their slot moves with the command, so the dashboards match the message instead; a fixed slot would allow a "last exit code" panel like RUDRA's |
| Any time | Keep `docs/operations/monitoring.md` pointing at Metrics-Nest, not YouTube Automation's Filebeat | Shipping moved here |

## Any app, when the template changes

Copy `elasticsearch/index-template.json` into the app's test data and run its logging test.
