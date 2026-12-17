# Contributing

Thanks for helping improve Metrics-Nest. The technical detail is in the
[Development guide](docs/guides/development.md).

By taking part you agree to the [Code of Conduct](CODE_OF_CONDUCT.md) (Contributor Covenant 2.1). Report
security problems privately as described in [SECURITY.md](SECURITY.md), not in a public issue.

## Setup

Start the local stack as shown in the [README quick start](README.md#quick-start-local-docker), then run the
tests:

```powershell
uv run --no-project --with jsonschema --with rfc3339-validator python -m unittest discover -s tests -t .
```

Never commit `stack\.env` or real passwords.

## Reporting issues

Open an issue with one of the forms: **Bug report** for something in the stack, setup or dashboards that fails
or shows wrong data, or **Feature request** for a dashboard or a new app to onboard.

New here? Pick an issue labelled
[`good first issue`](https://github.com/shiva-vashi/Metrics-Nest/labels/good%20first%20issue) and say in a
comment that you are working on it.

## Pull request process

1. Branch from `main` and keep the change focused.
2. If you changed a dashboard, rebuild with `python -m kibana.build` and commit the updated
   `kibana/objects/*.ndjson`.
3. Make sure the tests pass.
4. Update the matching doc page and the `[Unreleased]` section of `CHANGELOG.md`.
5. Open the PR with a summary and how you checked it.
