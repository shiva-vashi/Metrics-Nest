---
title: Runbook
last_updated: 2026-12-15
---

[Docs](../INDEX.md) › Operations › Runbook

# Runbook

## Daily check

```powershell
docker ps --filter "name=mn-" --format "{{.Names}}  {{.Status}}"
.\setup.ps1 -ElasticUrl http://localhost:9201 -User elastic -Password changeme -Verify
```

Every app that ran in the last 24 hours should be listed.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `-Verify` lists no events | Filebeat isn't running, or `APP_LOGS_ROOT` is wrong | `docker logs mn-filebeat --tail 50`; check `<root>\<RepoName>\Logs` holds `*events.jsonl` |
| One app is missing from `-Verify` | It writes somewhere else, its folder isn't named `Logs`, or it hasn't run | Set its `log_dir` to `D:\Work\Meta data\<RepoName>\Logs` |
| Port 9201 or 5602 already in use | Another service holds it | Set `ES_PORT` / `KIBANA_PORT` in `stack/.env` |
| Elasticsearch keeps restarting | `vm.max_map_count [65530] is too low` in `docker logs mn-elasticsearch --tail 50` | [Raise the WSL memory-map limit](../guides/setup.md#raise-the-wsl-memory-map-limit) |
| Elasticsearch exits with code 137 or `OutOfMemoryError` | Not enough memory | Give Docker Desktop more memory (**Settings → Resources**), or set `ES_HEAP=512m` in `stack/.env` |
| Kibana says "Kibana server is not ready yet" | It's still starting, or Elasticsearch isn't healthy | Wait 1–2 minutes; then `docker logs mn-kibana --tail 50` and `docker ps` for `mn-elasticsearch (healthy)` |
| No events in Discover | Time range too narrow, wrong data view, or nothing shipped | Widen to **Last 30 days**, pick **All apps events**; `docker exec mn-filebeat ls /applogs` should list each `<RepoName>` folder |
| Every field shows as unknown | Filebeat sent events before `setup.ps1` loaded the template, so the stream got default mappings | Stop Filebeat, delete `_data_stream/logs-apps-default`, rerun `setup.ps1`, remove volume `metrics-nest_filebeatdata` so Filebeat resends, start Filebeat. This deletes every app's stored events; they are re-read from the files still on disk |
| `401 Unauthorized` from `setup.ps1`, `curl.exe`, or Filebeat | Missing or wrong password | Pass `-User elastic -Password changeme` (or `-u elastic:changeme`); Filebeat reads `ELASTIC_PASSWORD` from `stack/.env` |
| Kibana: "Unable to retrieve version information" or stays not ready | `kibana_system`'s password wasn't set | `docker logs mn-passwords`; rerun it with `docker compose -f stack\docker-compose.yml up -d passwords` |
| Kibana shows a login page, or "Continue as Guest" | `stack/kibana.yml` isn't mounted, or has a second provider | `docker compose -f stack\docker-compose.yml up -d kibana`; keep only `anonymous.anonymous1` in `kibana.yml` |
| `setup.ps1` fails with 409 on the data view | It already exists | Nothing to fix |
| `compare.ps1` reports differences | See [Migration › Reading the comparison](../guides/migration.md#reading-the-comparison) | |
| A field shows as unknown in Kibana | It isn't in the template (`dynamic: false`) | Add it to `elasticsearch/index-template.json`, load it, and roll over ([Development](../guides/development.md)) |
| `mapper_parsing_exception` in the Filebeat log | A value doesn't fit its mapped type | Fix it in the app; the template's types are the contract |
| An app's panels show another app's data | A query was built without `APP.visualization` | Use the `App` methods; `test_every_query_is_scoped_to_the_apps_service` catches this |
| Kibana import fails with errors | A malformed object, or an unreachable Kibana | Run the tests; the warnings name the failing object |
| Events appear twice | Already-shipped files were copied into an app's `Logs` folder, or the old folder is still mounted after the files were copied | Don't copy old `*events.jsonl*` files there; delete the duplicates by `app.run_id` if needed |

## Maintenance

| Task | When | How |
|---|---|---|
| Old events deleted | Automatic, at 90 days | ILM policy `apps-events-90d` |
| Remove the old stack's volumes | Done 2026-12-07 | [Migration › Clean up](../guides/migration.md#5-clean-up) |
| Upgrade the Elastic Stack | As needed | Change `ELASTIC_VERSION`, then `docker compose pull` and `docker compose up -d`; rerun `setup.ps1` |
| Check disk use | Monthly | `curl.exe -s -u elastic:changeme "http://localhost:9201/_cat/indices/.ds-logs-*?v&h=index,docs.count,store.size"` |
