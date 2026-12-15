---
title: Architecture overview
last_updated: 2026-12-15
---

[Docs](../INDEX.md) › Architecture › Overview

# Architecture overview

## Context

Every app writes its own events. Metrics-Nest owns everything after that: shipping, storage, retention, and
dashboards.

```mermaid
flowchart LR
    subgraph Host["This host"]
        R["RUDRA<br/>events.jsonl, api-events.jsonl"]
        P["Phonetic Validator<br/>phonetic-validator-events.jsonl,<br/>phonetic-validator-lookup-&lt;pid&gt;-events.jsonl"]
        T["Trinetra<br/>events.jsonl, worker-/api-/web-events.jsonl,<br/>&lt;run_id&gt;-events.jsonl"]
        X["Pdf-Extractor<br/>events.jsonl"]
        N["Next app<br/>&lt;name&gt;-events.jsonl"]
        FB["Filebeat<br/>one input: the logs root"]
        ES[("Elasticsearch<br/>logs-apps-default")]
        KB["Kibana<br/>one dashboard set per app"]
    end
    R --> FB
    P -.-> FB
    T --> FB
    X --> FB
    N -.-> FB
    FB -->|"bulk create"| ES
    KB -->|"queries filtered by service.name"| ES
    User(["You"]) --> KB
```

## What lives where

| Piece | Owned by | Location |
|---|---|---|
| Writing events in the ECS schema | Each app | The app's repo (for example its `core/events.py`) |
| Writing to `<APP_LOGS_ROOT>\<RepoName>\Logs`, and file rotation | Each app | The app's config (`log_dir`) |
| Filebeat inputs | Metrics-Nest | `filebeat/filebeat.yml`, `stack/filebeat.docker.yml` |
| Index template, ILM policy | Metrics-Nest | `elasticsearch/` |
| Data view, visualizations, dashboards | Metrics-Nest | `kibana/` |
| Docker stack | Metrics-Nest | `stack/` |

## Deployment

All three services run on one host. The Docker stack binds Elasticsearch to `127.0.0.1:9201` and Kibana to
`127.0.0.1:5602`, with security on (user and password, no TLS; see ADR-007), so it ran beside RUDRA's old stack (9200 / 5601) until the migration. A Filebeat installed as a Windows service can be used instead of the
container, against any Elasticsearch, with an API key.

```mermaid
flowchart TB
    subgraph Docker["docker compose (stack/)"]
        ESC["mn-elasticsearch :9201"]
        KBC["mn-kibana :5602"]
        FBC["mn-filebeat (profile shipper)"]
    end
    V1[("volume esdata")] --- ESC
    V2[("volume filebeatdata")] --- FBC
    L["D:\\Work\\Meta data<br/>Project-Rudra\\Logs, ..."] -->|"read-only /applogs"| FBC
    O["YouTube content\\logs<br/>(migration only)"] -.->|"read-only /legacy/rudra"| FBC
```

## Decisions

### ADR-001: One data stream for every app

- **Status:** Accepted
- **Context:** RUDRA writes an ECS schema that suits other apps too, and more apps will follow (Phonetic
  Validator first).
- **Decision:** All apps write to `logs-apps-default`. Each event's `service.name` names its app.
- **Consequences:** There is one template, one policy, and one data view, so a query can cover several apps.
  Every app's panels must filter on `service.name`. `kibana.common.App` does this for every query, and a test
  checks it. A field one app needs is added to the shared template.

### ADR-002: Generic names, and a side-by-side migration that replays RUDRA's history

- **Status:** Accepted (replaces the earlier plan to reuse the old stack's volumes)
- **Context:** RUDRA's names (`youtube-automation`, `logs-youtube_automation-*`) don't fit a shared setup. Its
  stack holds up to 90 days of events, and it must not be disturbed before the new stack is proven.
- **Decision:** New names are generic: `logs-apps-*`, `apps-events`, `apps-events-90d`, `mn-*` containers, and
  `metrics-nest_*` volumes. The new stack runs on 9201 / 5602 beside the old one. Its Filebeat replays RUDRA's
  log folder from the first file (option A), rather than copying indexed data from the old cluster.
  `compare.ps1` checks both clusters before the cutover ([Migration](../guides/migration.md)).
- **Consequences:** The old stack is untouched until the cutover and stays a rollback until its volumes are
  deleted. The replay tests the whole new pipeline, not only a copy. Events the old cluster holds but whose
  files are gone (the edge of the 90 days) aren't replayed; the comparison shows them.

### ADR-005: One logs root, one folder per app

- **Status:** Accepted
- **Context:** Each app kept its logs in its own place (RUDRA in `YouTube content\logs`), so every new app
  needed its own Filebeat input, mount, and variable.
- **Decision:** Every app writes to `D:\Work\Meta data\<RepoName>\Logs`, named after its repo. Filebeat has one input,
  `<root>/*/Logs/*events.jsonl*`, and the stack mounts the root once.
- **Consequences:** Onboarding needs no Filebeat or compose change. `service.name`, not the folder, says which
  app an event is from. Folder names are matched case-sensitively inside the container, so the folder must be
  `Logs`.

### ADR-006: The repo name is the app's name

- **Status:** Accepted
- **Context:** RUDRA writes `service.name: youtube-automation`, its name before it was renamed, while its repo
  and logs folder are `Project-Rudra`. RUDRA's repo isn't changed for now.
- **Decision:** An app's `service.name` and logs folder are both its repo name. Filebeat renames
  `youtube-automation` to `Project-Rudra` at ingest; dashboard IDs use `rudra-*`.
- **Consequences:** Kibana shows only repo names. `compare.ps1` maps the old name to the new one. Once RUDRA
  writes `Project-Rudra` itself, the rename does nothing and can be removed. A test checks each app's
  `service.name` equals its logs folder.

### ADR-003: Dashboards built from Python, committed as NDJSON

- **Status:** Accepted (kept from RUDRA)
- **Context:** Hand-edited saved objects drift and are hard to review.
- **Decision:** `kibana/apps/<app>.py` describes each app's objects in Kibana 7.17's format, which 8.x upgrades
  on import. `python -m kibana.build` writes `kibana/objects/<app>.ndjson`. IDs are fixed, and imports overwrite.
- **Consequences:** Tests check the built files against the builder and every field against the template.
  RUDRA's objects keep the IDs they had in its old setup.

### ADR-004: No secrets in the repo

- **Status:** Accepted
- **Decision:** `stack/.env` is git-ignored, and only `.env.example` is committed. `setup.ps1` reads
  `ES_API_KEY` from the environment.

### ADR-007: Security on locally, with a known password and no TLS

- **Status:** Accepted (2026-12-07)
- **Context:** The local stack ran with security off, like RUDRA's old one. Any program on the PC could read
  or delete the events.
- **Decision:** Turn security on with the `elastic` user and `ELASTIC_PASSWORD` (default `changeme`), and a
  one-shot `passwords` service that sets `kibana_system`'s password for Kibana. Keep plain HTTP: the ports
  are bound to `127.0.0.1`, so nothing leaves the PC.
- **Consequences:** Every script call and `curl.exe` command passes `-User elastic -Password changeme`.
  `changeme` is a documented default, not a secret, which ADR-004 allows only because the stack is
  unreachable from other machines. Set a real password in `stack/.env`, and add TLS, before binding to
  anything but `127.0.0.1`.
- **Amended (2026-12-07):** Kibana skips its login page. `stack/kibana.yml` has one provider, anonymous,
  which signs in as `elastic`; Elasticsearch still needs the password.

## Risks

| Risk | Effect | Mitigation |
|---|---|---|
| An app writes a field the template doesn't map | The field isn't searchable (`dynamic: false` drops it from the mappings, but the document is still stored) | Each app's own logging test compares its fields to a copy of `index-template.json` ([app repo changes](../operations/app-repo-changes.md)) |
| Metadata slot order changes in an app | Panels read the wrong value | Slots are named in each app module; RUDRA's own tests pinned them before the move |
| The replay misses events at the edge of the 90 days | The new cluster starts with slightly less history | `compare.ps1` shows it; accepted |
