# Metrics-Nest

[![Build and Test](https://github.com/shiva-vashi/Metrics-Nest/actions/workflows/build-and-test.yml/badge.svg)](https://github.com/shiva-vashi/Metrics-Nest/actions/workflows/build-and-test.yml)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](stack/docker-compose.yml)
[![Elastic Stack](https://img.shields.io/badge/Elastic-Elasticsearch%20%7C%20Kibana-005571?logo=elastic&logoColor=white)](https://www.elastic.co/)

One Elasticsearch, Kibana, and Filebeat setup for every app on this host. Each app writes Elastic Common
Schema (ECS) events to its own `*events.jsonl` files. Filebeat ships them all to one data stream,
`logs-apps-default`, and Kibana shows each app's dashboards, which are filtered by `service.name`.

Every app is named by its **repo name**: its logs go to **`D:\Work\Meta data\<RepoName>\Logs`**, and its events'
`service.name` is `<RepoName>`. One Filebeat input reads every folder, so a new app only needs its own folder
there. RUDRA still writes its old name, `youtube-automation`; Filebeat renames it to `Project-Rudra` at ingest.

| App | `service.name` | Logs folder | Dashboards | Status |
|---|---|---|---|---|
| RUDRA | `Project-Rudra` | `Meta data\Project-Rudra\Logs` | 7: daily operations, pipeline, models, APIs and errors, backlog, uploads, validation | Live since 2026-12-07 ([Migration](docs/guides/migration.md); old stack removed) |
| Phonetic Validator | `Phonetic-Validator` | `Meta data\Phonetic-Validator\Logs` | 3: runs and words, library lookups, LLM, dictionaries and errors | Dashboards built; goes live when its branch `refactor/logging-and-tasks` is merged and `log_dir` is moved ([Onboarding](docs/guides/onboarding.md)) |
| Trinetra | `Trinetra` | `Meta data\Trinetra\Logs` | 3: tasks and ingest, API and web, graph and errors | Live since 2026-12-15 ([Onboarding](docs/guides/onboarding.md)) |

## Quick start (local Docker)

The stack runs on ports **9201** (Elasticsearch) and **5602** (Kibana). RUDRA's old stack (9200 / 5601) is
stopped; those ports can be taken over at [cleanup](docs/guides/migration.md#5-clean-up).

```powershell
Copy-Item stack\.env.example stack\.env
docker compose -f stack\docker-compose.yml up -d
.\setup.ps1 -ElasticUrl http://localhost:9201 -KibanaUrl http://localhost:5602 -User elastic -Password changeme
docker compose -f stack\docker-compose.yml --profile shipper up -d
.\setup.ps1 -ElasticUrl http://localhost:9201 -User elastic -Password changeme -Verify
```

Then open <http://localhost:5602>, go to **Dashboards**, and search for an app's name. Before switching RUDRA
over, compare the two stacks with `.\compare.ps1` ([Migration](docs/guides/migration.md)).

## Repository layout

```text
stack/            docker-compose.yml, .env.example, filebeat.docker.yml   the local Docker stack
filebeat/         filebeat.yml                                            Filebeat installed on the host
elasticsearch/    index-template.json, ilm-policy.json                    the shared schema and retention
kibana/           common.py, apps/<app>.py, build.py                      the dashboard builder
kibana/objects/   <app>.ndjson                                            built saved objects (committed)
setup.ps1                                                                 loads all of it, checks events arrive
compare.ps1                                                               compares old and new clusters (read-only)
tools/validate_events.py                                                  checks an app's real event files against the schema
tests/                                                                    config and dashboard checks
docs/                                                                     guides and reference
```

## Documentation

| Doc | For |
|---|---|
| [Setup](docs/guides/setup.md) | Running the stack and loading everything |
| [Migration](docs/guides/migration.md) | Moving RUDRA from its old stack: side by side, replay, compare, cut over |
| [Onboarding an app](docs/guides/onboarding.md) | Adding a new app: its events, its logs folder, and dashboards |
| [Development](docs/guides/development.md) | Changing dashboards or the template, and running the tests |
| [Event schema](docs/reference/event-schema.md) | The fields every app writes |
| [Configuration](docs/reference/configuration.md) | Names, ports, environment variables, and script switches |
| [Dashboards](docs/reference/dashboards.md) | What each app's dashboards show |
| [Runbook](docs/operations/runbook.md) | Day-to-day checks and troubleshooting |
| [Architecture](docs/architecture/overview.md) | How the pieces fit, and the decisions behind them |
| [Changes for app repos](docs/operations/app-repo-changes.md) | Follow-ups in RUDRA's repo that this repo doesn't make |

## Tests

```powershell
python -m unittest discover -s tests -t .
```

To check an app's real log files before or after Filebeat ships them:

```powershell
python -m tools.validate_events "D:\Work\Meta data\Phonetic-Validator\Logs"
```
