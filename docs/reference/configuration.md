---
title: Configuration
last_updated: 2026-12-15
---

[Docs](../INDEX.md) › Reference › Configuration

# Configuration

## Names

| Thing | Name | Defined in |
|---|---|---|
| Data stream | `logs-apps-default` | Both Filebeat configs (`output.elasticsearch.index`) |
| Index template | `apps-events`, for `logs-apps-*`, priority 250 | `elasticsearch/index-template.json`, `setup.ps1` |
| ILM policy | `apps-events-90d`: roll over at 7 days or 10 GB per primary shard, delete at 90 days | `elasticsearch/ilm-policy.json`, `setup.ps1` |
| Data view | `apps-events`, "All apps events", over `logs-apps-*` | `kibana/common.py` |
| Docker containers | `mn-elasticsearch`, `mn-kibana`, `mn-filebeat` | `stack/docker-compose.yml` |
| Docker volumes | `metrics-nest_esdata`, `metrics-nest_filebeatdata` (its own; RUDRA's old stack keeps `youtube-automation-elastic_*`) | `stack/docker-compose.yml` |
| Filebeat inputs | `app-logs` (the logs root, `APP_LOGS_ROOT`); `rudra-legacy` (RUDRA's old folder, migration only, Docker only) | `stack/filebeat.docker.yml` |
| Filebeat exclusions | `app-logs` skips `Pdf-Extractor` (writes under the root, not onboarded yet); remove the line when it's onboarded | `filebeat/filebeat.yml`, `stack/filebeat.docker.yml` |
| Event `_id` | A `fingerprint` of `@timestamp`, `service.name`, `app.run_id`, `event.action`, `log.logger`, `message`, so a line read twice (a moved folder) is refused as a duplicate within the same weekly backing index | `filebeat/filebeat.yml`, `stack/filebeat.docker.yml` |

## `stack/.env`

| Variable | Default | Meaning |
|---|---|---|
| `ELASTIC_VERSION` | `8.15.3` | Version of all three containers |
| `ES_HEAP` | `1g` | Elasticsearch heap |
| `ELASTIC_PASSWORD` | `changeme` | The `elastic` user's password: scripts, Filebeat, and Kibana's no-login access (`stack/kibana.yml`). Set on the first start only ([Security](../guides/security.md)) |
| `KIBANA_PASSWORD` | `changeme` | `kibana_system`'s password, Kibana's own connection; set by the one-shot `passwords` service |
| `ES_PORT` | `9201` | Elasticsearch's host port (9200 was RUDRA's old stack; now free) |
| `KIBANA_PORT` | `5602` | Kibana's host port (5601 was RUDRA's old stack; now free) |
| `APP_LOGS_ROOT` | `D:\Work\Meta data` | The root of every app's logs, mounted read-only at `/applogs` |
| `RUDRA_LEGACY_LOG_DIR` | unset: `stack/legacy-empty` | Migration only: RUDRA's old log folder, mounted at `/legacy/rudra` and replayed ([Migration](../guides/migration.md)) |

The `.env` file is git-ignored.

## Log folders

Every app writes to `<APP_LOGS_ROOT>\<RepoName>\Logs`: the folder is the app's repo name, so it's easy to
trace. Filebeat's one input reads `*/Logs/*events.jsonl*` under the root.

| App | Folder |
|---|---|
| RUDRA | `D:\Work\Meta data\Project-Rudra\Logs` |
| Phonetic Validator | `D:\Work\Meta data\Phonetic-Validator\Logs` (`log_dir` in its `config.local.json`) |
| Trinetra | `D:\Work\Meta data\Trinetra\Logs` |

## Installed Filebeat environment

| Variable | Example |
|---|---|
| `APP_LOGS_ROOT` | `D:\Work\Meta data` |
| `ES_HOSTS` | `http://localhost:9201` |
| `ES_API_KEY` | `id:key`, with write access to `logs-apps-*` |

## `setup.ps1` switches

| Switch | Does |
|---|---|
| `-ElasticUrl <url>` | Loads the ILM policy and the index template |
| `-KibanaUrl <url>` | Imports every app's `kibana/objects/<app>.ndjson`, overwriting objects with the same ID |
| `-App <name>[,<name>]` | Imports only these apps' objects (`rudra`, `phonetic-validator`, `trinetra`) |
| `-SkipKibanaObjects` | Skips the import |
| `-ApiKey <key>` | API key (default `$env:ES_API_KEY`) |
| `-User`, `-Password` | Basic auth instead of an API key |
| `-SkipCertificateCheck` | For self-signed certificates |
| `-FilebeatConfig <path>` | Replaces an installed Filebeat's config with `filebeat/filebeat.yml`, keeping the old one as `<path>.bak` |
| `-RestartFilebeat` | Restarts the Windows service `filebeat`, or else the container `mn-filebeat` |
| `-Verify` | Counts each app's events in the last 24 hours, by `service.name` (needs `-ElasticUrl`) |
| `-WhatIf` | Shows what would change, without changing it |

## `compare.ps1` switches

Read-only: it only searches both clusters. Exit code 0 when everything matches, 1 on differences, 2 when a
cluster can't be read.

| Switch | Default | Meaning |
|---|---|---|
| `-OldUrl`, `-OldIndex` | `http://localhost:9200`, `logs-youtube_automation-*` | The old cluster |
| `-User`, `-Password` | none | Basic auth for both clusters; the docker stack needs `elastic` / `changeme` |
| `-NewUrl`, `-NewIndex` | `http://localhost:9201`, `logs-apps-*` | The new cluster |
| `-OldService` | `youtube-automation` | The app's `service.name` in the old cluster |
| `-Service` | `Project-Rudra` | The app's `service.name` in the new cluster (renamed at ingest) |
| `-Days`, `-LagMinutes` | `90`, `15` | The window: from `-Days` ago to `-LagMinutes` ago |
| `-Samples` | `100` | Random old events looked up in the new cluster |
| `-DurationTolerance` | `0.01` | Allowed relative difference in step-time percentiles |
| `-ShowAll` | off | List matching rows too, not only differences |
| `-SkipCertificateCheck` | off | For self-signed certificates |
