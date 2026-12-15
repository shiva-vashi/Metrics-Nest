---
title: Setup
last_updated: 2026-12-15
---

[Docs](../INDEX.md) › Guides › Setup

# Setup

This page sets up a fresh stack. To move RUDRA from its old stack, follow [Migration](migration.md) instead.

## Prerequisites

- Docker Desktop, for the local stack. Alternatively, an Elasticsearch and Kibana 8.x you can reach, plus Filebeat.
- PowerShell 7, or Windows PowerShell 5.1 (it uses `curl.exe` for the Kibana import).
- Python 3.10 or newer, only to rebuild dashboards or run the tests.
- On Docker Desktop with WSL 2, a memory-map limit of at least 262144 for Elasticsearch (below).

### Raise the WSL memory-map limit

Elasticsearch needs `vm.max_map_count` of at least 262144. Docker Desktop's VM starts lower, and
Elasticsearch then exits on start.

```powershell
wsl -d docker-desktop -u root sysctl -w vm.max_map_count=262144
```

This resets when Docker Desktop restarts. To keep it, add these lines to `%UserProfile%\.wslconfig`, run
`wsl --shutdown`, and start Docker Desktop again:

```ini
[wsl2]
kernelCommandLine = "sysctl.vm.max_map_count=262144"
```

## Fresh install (local Docker)

1. **Configure.** Copy `stack/.env.example` to `stack/.env`. `APP_LOGS_ROOT` is `D:\Work\Meta data`, where
   every app writes to its own `<RepoName>\Logs` folder. Without an old stack to migrate, delete the
   `RUDRA_LEGACY_LOG_DIR` line.

   ```powershell
   Copy-Item stack\.env.example stack\.env
   ```

2. **Start Elasticsearch and Kibana.** They listen on 9201 and 5602 (`ES_PORT`, `KIBANA_PORT`).

   ```powershell
   docker compose -f stack\docker-compose.yml up -d
   ```

   Kibana takes a minute to start. <http://localhost:5602> answers when it's ready.

3. **Load the template, policy, data view, and dashboards.**

   ```powershell
   .\setup.ps1 -ElasticUrl http://localhost:9201 -KibanaUrl http://localhost:5602 -User elastic -Password changeme
   ```

   Load the template before Filebeat sends anything. Otherwise Elasticsearch creates the stream with default
   mappings.

4. **Start Filebeat.**

   ```powershell
   docker compose -f stack\docker-compose.yml --profile shipper up -d
   ```

5. **Check events arrive.** Run any app once, wait about 10 seconds, and then run:

   ```powershell
   .\setup.ps1 -ElasticUrl http://localhost:9201 -User elastic -Password changeme -Verify
   ```

   Each app with events in the last 24 hours is listed with its count:

   ```text
   OK  Project-Rudra            1832 event(s) in the last 24 hours
   ```

## See the events

1. Open <http://localhost:5602> (no login page; see [Security](security.md)), go to **☰ → Discover**, and choose the data view **All apps events**.
2. Set the time range to **Last 7 days**.
3. To see one app, search for `service.name : "Project-Rudra"` (its repo name).

Quick count from PowerShell:

```powershell
curl.exe -s -u elastic:changeme "http://localhost:9201/logs-apps-*/_count"
```

## Open the dashboards

Go to **☰ → Dashboards** and search for the app's label, for example **RUDRA**. A panel that says
"No results found" has no matching events yet. Each app's dashboards are listed in
[Dashboards](../reference/dashboards.md).

To import them without the script: **☰ → Stack Management → Saved objects → Import**, choose
`kibana\objects\<app>.ndjson`, and tick **Automatically overwrite conflicts**.

## Build your own panel (optional)

Panels made by hand in Kibana live only in that Kibana. To keep one, add it to the app's module in
`kibana/apps/` instead ([Development](development.md)). To try an idea first, use Lens:

1. Go to **☰ → Dashboards → Create dashboard → Create visualization**, with the data view **All apps events**.
2. Scope it to one app first, for example `service.name : "Project-Rudra" and event.action : "item.result"`.
3. Choose **Bar vertical stacked**, drag **@timestamp** onto the horizontal axis with a **1 day** interval,
   keep **Count of records** on the vertical axis, and drag **app.item_status** onto **Breakdown**.
4. **Save and return**, then save the dashboard.

To move a hand-made dashboard to another Kibana: **☰ → Stack Management → Saved objects**, select it, then
**Export**.

## Everyday use

Run these from the repo root.

| Task | Command |
|---|---|
| Start everything | `docker compose -f stack\docker-compose.yml --profile shipper up -d` |
| Stop everything (data is kept) | `docker compose -f stack\docker-compose.yml --profile shipper stop` |
| See status | `docker compose -f stack\docker-compose.yml --profile shipper ps` |
| Update the Elastic Stack | Change `ELASTIC_VERSION` in `stack\.env`, then the start command |
| Delete everything, including stored events | `docker compose -f stack\docker-compose.yml --profile shipper down -v` |

The containers use `restart: unless-stopped`, so they come back with Docker Desktop after a reboot.
Events older than 90 days are deleted on their own. For problems, see the [Runbook](../operations/runbook.md#troubleshooting).
Kibana opens without a login. Scripts and `curl.exe` sign in to Elasticsearch as `elastic` / `changeme`
(`ELASTIC_PASSWORD` in `stack\.env`); see [Security](security.md).

## Installed Filebeat (Windows service)

Use this when Filebeat runs on the host instead of in Docker, for example against a shared Elasticsearch.
It reads only the logs root (`APP_LOGS_ROOT`); the migration's replay of RUDRA's old folder uses the Docker Filebeat.

1. Set these environment variables for the Filebeat service: `APP_LOGS_ROOT`, `ES_HOSTS`, and
   `ES_API_KEY`. The key needs write access to `logs-apps-*`.
2. Install the config and restart Filebeat from an administrator PowerShell. The old config is kept as `.bak`.

   ```powershell
   .\setup.ps1 -FilebeatConfig "C:\Program Files\Filebeat\filebeat.yml" -RestartFilebeat
   ```

## Update after a change to this repo

Rerun the parts that changed. Each step is optional, and `-WhatIf` shows what would happen.

```powershell
.\setup.ps1 -ElasticUrl http://localhost:9201 -KibanaUrl http://localhost:5602 -User elastic -Password changeme -RestartFilebeat -Verify
```

A template change applies from the next backing index. To apply it now, roll the stream over:

```powershell
curl.exe -s -u elastic:changeme -X POST http://localhost:9201/logs-apps-default/_rollover
```
