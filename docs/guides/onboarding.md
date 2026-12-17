---
title: Onboarding an app
last_updated: 2026-12-17
---

[Docs](../INDEX.md) › Guides › Onboarding an app

# Onboarding an app

> **In progress:** Phonetic Validator is the first app through this guide. Its events are on its branch
> `refactor/logging-and-tasks` (library `lookup()` calls included), and its 3 dashboards are built here
> (`kibana/apps/phonetic_validator.py`). Left: merge that branch, set its `log_dir`, run `setup.ps1 -App
> phonetic-validator`, then `-Verify`.
>
> **Trinetra** is onboarded (2026-12-15): it writes `D:\Work\Meta data\Trinetra\Logs` (its `stage` branch), its
> real events pass `tools.validate_events`, its 3 dashboards (`kibana/apps/trinetra.py`) are loaded, and
> `-Verify` lists it.
>
> **Pdf-Extractor** is onboarded (2026-12-15): its `refactor` branch writes the shared schema to
> `D:\Work\Meta data\Pdf-Extractor\Logs`, its real events pass `tools.validate_events`, its 3 dashboards
> (`kibana/apps/pdf_extractor.py`) are loaded, and Filebeat no longer skips its folder: its events arrive.
> Left: merge that branch.

Onboarding a new app has three parts: its events, its Filebeat input, and its dashboards. In this guide the
example app is called `my-app`.

## 1. Make the app write the events

This part happens in the app's own repo.

1. **Write ECS events, one JSON document per line.** The simplest way is to copy RUDRA's `core/events.py` and
   `ops/run/run_log.py`. Set `SERVICE_NAME` to the repo name, for example `"My-App"`.
2. **Name the file `<something>events.jsonl`.** Filebeat reads `*events.jsonl*`, which includes rotated copies.
   Rotate at midnight. Give each process its own file, because two processes rotating one file conflict on Windows.
3. **Only use mapped fields.** See [Event schema](../reference/event-schema.md). Put app-specific values in the
   ten `app.metadataKey<N>` slots rather than inventing new fields. If you really need a new typed field, add
   it to `elasticsearch/index-template.json` here first.
4. **Add a test in the app** that compares every field it writes to a copy of this repo's
   `elasticsearch/index-template.json`. RUDRA has one in `tests/test_logging.py`.

Check the app's output against the schema, then save a few real lines as this repo's test data
(`tests/data/<app>-events.jsonl`, paths rewritten) so the slot constants in its dashboard module are tested
against what it really writes (see `tests/test_validate_events.py`):

```powershell
python -m tools.validate_events "D:\Work\Meta data\My-App\Logs"
```

Or look at one line:

```powershell
Get-Content "D:\Work\Meta data\My-App\Logs\my-app-events.jsonl" -Tail 1 | ConvertFrom-Json | Select-Object '@timestamp', message, @{n='service';e={$_.service.name}}
```

## 2. Ship its events

Point the app's `log_dir` at **`D:\Work\Meta data\<AppName>\Logs`**, for example `D:\Work\Meta data\My-App\Logs`.
That's all: Filebeat's one input reads `<APP_LOGS_ROOT>/*/Logs/*events.jsonl*`, so the new folder is picked up
within 10 seconds, with no config change and no restart.

- The last folder must be named exactly `Logs`. Inside the container, folder names are case-sensitive.
- `<AppName>` is **the app's repo name**, exactly as on GitHub (for example `Project-Rudra`), so any folder
  traces back to its repo.
- Record it as `LOG_FOLDER` in the app's dashboard module (step 3).

## 3. Give it dashboards

1. Create `kibana/apps/my_app.py`, using `kibana/apps/rudra.py` as the model, or
   `kibana/apps/phonetic_validator.py` for a smaller one. The shape:

   ```python
   from kibana.common import App, count, dashboard, per_day, terms

   APP = App("My-App", "My App")     # service.name (the repo name), and the title prefix
   NDJSON = "my-app.ndjson"
   LOG_FOLDER = "My-App"             # its logs: <APP_LOGS_ROOT>/My-App/Logs

   def visualizations():
       v = APP.visualization          # every query is limited to service.name : "my-app"
       return [v("myapp-runs-per-day", "My App · Runs per day by outcome", "histogram",
                 [count(), per_day(), terms("event.outcome")], 'event.action : "run.finish"')]

   def saved_searches():
       return []

   def dashboards():
       return [dashboard("myapp-dashboard", "My App · Overview", "How the runs went",
                         [("visualization", "myapp-runs-per-day", 48, 14)])]

   def saved_objects():
       return [*visualizations(), *saved_searches(), *dashboards()]
   ```

   Give every object ID a prefix of the app's own. A test fails if two apps share an ID.

2. Register it in `kibana/build.py`'s `APPS`: `"my-app": my_app`.
3. Build, test, and load it:

   ```powershell
   python -m kibana.build
   uv run --no-project --with jsonschema --with rfc3339-validator python -m unittest discover -s tests -t .
   .\setup.ps1 -KibanaUrl http://localhost:5602 -User elastic -Password changeme -App my-app
   ```

4. Run the app, then check with `-Verify`.
5. Add the app to the table in `README.md` and `docs/reference/dashboards.md`, and add a `CHANGELOG.md` entry.

## Checklist

- [ ] The app writes `*events.jsonl` with its own `service.name`
- [ ] The app's test checks its fields against the template, and `tools.validate_events` passes on its real logs
- [ ] The app writes to `D:\Work\Meta data\<AppName>\Logs`
- [ ] `kibana/apps/<app>.py` written and registered in `APPS`
- [ ] `python -m kibana.build` run, and tests pass
- [ ] `setup.ps1 -App <app>` run, and `-Verify` lists the app
- [ ] README, dashboards reference, and CHANGELOG updated
