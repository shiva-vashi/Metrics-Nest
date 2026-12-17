# Metrics-Nest

One Elasticsearch, Kibana, and Filebeat setup for every app on this host. Each app writes Elastic Common
Schema (ECS) events to its own `*events.jsonl` files. Filebeat ships them all to one data stream,
`logs-apps-default`, and Kibana shows each app's dashboards, which are filtered by `service.name`.

Every app is named by its **repo name**: its logs go to **`D:\Work\Meta data\<RepoName>\Logs`**, and its events'
`service.name` is `<RepoName>`. One Filebeat input reads every folder, so a new app only needs its own folder
there. RUDRA still writes its old name, `youtube-automation`; Filebeat renames it to `Project-Rudra` at ingest.

| App | `service.name` | Logs folder | Dashboards |
|---|---|---|---|
| RUDRA | `Project-Rudra` | `Meta data\Project-Rudra\Logs` | 7: daily operations, pipeline performance, LLM/TTS/images, external APIs and errors, backlog and uploads, uploads and overwrites, validation |
| Phonetic Validator | `Phonetic-Validator` | `Meta data\Phonetic-Validator\Logs` | 4: runs and words, library lookups, LLM/dictionaries/errors, word journeys and batch files |
| Trinetra | `Trinetra` | `Meta data\Trinetra\Logs` | 3: tasks and ingest, API and web, graph and errors |
| Pdf-Extractor | `Pdf-Extractor` | `Meta data\Pdf-Extractor\Logs` | 3: runs and books, extraction and OCR, errors |

## Quick start (local Docker)

The stack runs on ports **9201** (Elasticsearch) and **5602** (Kibana), over plain HTTP with security on.
Elasticsearch needs the `elastic` user and `ELASTIC_PASSWORD` from `stack\.env` (default `changeme`); Kibana
opens without a login page. Set `APP_LOGS_ROOT` in `stack\.env` if your logs root isn't `D:\Work\Meta data`.

```powershell
Copy-Item stack\.env.example stack\.env
docker compose -f stack\docker-compose.yml up -d
.\setup.ps1 -ElasticUrl http://localhost:9201 -KibanaUrl http://localhost:5602 -User elastic -Password changeme
docker compose -f stack\docker-compose.yml --profile shipper up -d
.\setup.ps1 -ElasticUrl http://localhost:9201 -User elastic -Password changeme -Verify
```

Then open <http://localhost:5602>, go to **Dashboards**, and search for an app's name. Run `setup.ps1` again
after every update of this repo; it updates everything in place. To load only some apps' dashboards, add
`-App <app>` (for example `-App trinetra`). [Setup](docs/guides/setup.md) covers the other switches.

## Repository layout

```text
stack/            docker-compose.yml, .env.example, filebeat.docker.yml,   the local Docker stack
                  kibana.yml, legacy-empty/
filebeat/         filebeat.yml                                             Filebeat installed on the host
elasticsearch/    index-template.json, ilm-policy.json                     the shared schema and retention
kibana/           common.py, apps/<app>.py, build.py                       the dashboard builder
kibana/objects/   <app>.ndjson                                             built saved objects (committed)
setup.ps1                                                                  loads all of it, checks events arrive
compare.ps1                                                                compares two clusters (read-only)
tools/validate_events.py                                                   checks an app's real event files against the schema
tests/            test_*.py, data/<app>-events.jsonl                       config, dashboard, and validator checks
docs/                                                                      guides and reference
.github/          workflows/, ISSUE_TEMPLATE/, dependabot.yml              CI, releases, issue forms
```

## Documentation

Start at the [documentation index](docs/INDEX.md).

| Doc | For |
|---|---|
| [Setup](docs/guides/setup.md) | Running the stack and loading everything |
| [Onboarding an app](docs/guides/onboarding.md) | Adding a new app: its events, its logs folder, and dashboards |
| [Migration](docs/guides/migration.md) | How RUDRA moved from its old stack (done 2026-12-07) |
| [Security](docs/guides/security.md) | The local stack's security, the `elastic` password, and API keys |
| [Development](docs/guides/development.md) | Changing dashboards or the template, and running the tests |
| [Event schema](docs/reference/event-schema.md) | The fields every app writes |
| [Configuration](docs/reference/configuration.md) | Names, ports, environment variables, and script switches |
| [Dashboards](docs/reference/dashboards.md) | What each app's dashboards show |
| [Runbook](docs/operations/runbook.md) | Day-to-day checks and troubleshooting |
| [Architecture](docs/architecture/overview.md) | How the pieces fit, and the decisions behind them |
| [Changes for app repos](docs/operations/app-repo-changes.md) | Follow-ups in the app repos that this repo doesn't make |
| [Changelog](CHANGELOG.md) | What changed, release by release |
| [Contributing](CONTRIBUTING.md) | Reporting issues and opening pull requests |

## Tests

```powershell
uv run --no-project --with jsonschema --with rfc3339-validator python -m unittest discover -s tests -t .
```

CI (`.github/workflows/build-and-test.yml`) also rebuilds `kibana/objects/*.ndjson` and fails if the committed
files are stale, so run `python -m kibana.build` after changing a dashboard.

To check an app's real log files before or after Filebeat ships them:

```powershell
python -m tools.validate_events "D:\Work\Meta data\Phonetic-Validator\Logs"
```
