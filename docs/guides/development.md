---
title: Development
last_updated: 2026-12-17
---

[Docs](../INDEX.md) › Guides › Development

# Development

## Change a dashboard

1. Edit the app's module in `kibana/apps/`. Shared helpers, such as `count`, `terms`, `percentiles`, `per_day`,
   `filters`, `last_value`, and `dashboard`, are in `kibana/common.py`.
2. Rebuild the NDJSON files and run the tests:

   ```powershell
   python -m kibana.build
   uv run --no-project --with jsonschema --with rfc3339-validator python -m unittest discover -s tests -t .
   ```

3. Load only that app:

   ```powershell
   .\setup.ps1 -KibanaUrl http://localhost:5602 -User elastic -Password changeme -App rudra
   ```

Rules the tests enforce:

- Every visualization and saved search query begins with the app's `service.name` filter. Always go through
  `APP.visualization` and `APP.saved_search`.
- Every field and every KQL field is mapped in `elasticsearch/index-template.json`.
- A terms bucket sorts by `_key`, a single-value metric, or one percentile (`P95`), never a last value.
- Line and bar charts have one series per metric.
- Dashboard panels fit the 48-column grid without overlapping.
- IDs are unique across apps, and each object comes after the objects it references.
- The committed `kibana/objects/*.ndjson` files match the builder.

## Change the template

1. Edit `elasticsearch/index-template.json`. Add fields; don't change a field's type, because existing
   backing indices keep the old type.
2. Run the tests, then load and roll over:

   ```powershell
   .\setup.ps1 -ElasticUrl http://localhost:9201 -User elastic -Password changeme
   curl.exe -s -u elastic:changeme -X POST http://localhost:9201/logs-apps-default/_rollover
   ```

3. Copy the new template into each app's repo for its logging test.

To check a template edit against a running Elasticsearch without saving it, simulate it:

```powershell
curl.exe -s -u elastic:changeme -X POST http://localhost:9201/_index_template/_simulate `
    -H "Content-Type: application/json" --data-binary "@elasticsearch\index-template.json"
```

## Tests

| File | Checks |
|---|---|
| `tests/test_kibana_objects.py` | Every app's objects: scope, mapped fields, chart layout, grid, references, built files |
| `tests/test_validate_events.py` | `tools/validate_events.py`'s rules, real Phonetic Validator events (`tests/data/`) pass, and its dashboard slot constants match what it writes |
| `tests/test_config.py` | Template, policy, and stream names agree; every app has a variable, mount, and both Filebeat inputs |
| `tests/test_actionhub_contract.py` | `task-manifest.json` follows the ActionHub contract and matches `tools/tasks.py`, every task's command line parses, and `build-kibana`'s progress events are valid ([ActionHub tasks](../reference/actionhub.md)) |

The builder and the tests need only the standard library, except the ActionHub contract tests, which need
`jsonschema` and `rfc3339-validator` (CI installs them; locally `uv run --with` adds them, as above).

## CI and releases

| Workflow | Runs on | Does |
|---|---|---|
| `.github/workflows/build-and-test.yml` | Push and PR to `main`, manual | Rebuilds `kibana/objects/` and fails if it differs from the commit, runs the tests (results as a check and a PR comment), and runs PSScriptAnalyzer on the `.ps1` files (errors only) |
| `.github/workflows/release.yml` | Manual (Actions > Create Release) | Checks the version (`1.2.3`, or `1.2.3-rc.1` with pre-release ticked) and that its tag is new, runs Build and Test, then tags `main` as `v<version>` with the CHANGELOG section as notes and the NDJSON files attached |
| `.github/dependabot.yml` | Every two months | One PR updating the GitHub Actions |

Before a release, rename `## [Unreleased]` in `CHANGELOG.md` to `## [<version>] - <date>`; otherwise the
Unreleased section is used as the notes.
