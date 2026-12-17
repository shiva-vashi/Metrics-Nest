---
title: Documentation index
last_updated: 2026-12-17
---

# Metrics-Nest documentation

Metrics-Nest holds the Elasticsearch, Kibana, and Filebeat setup that every app on this host shares.

## Guides

| Page | What it covers |
|---|---|
| [Setup](guides/setup.md) | Start the stack, load the template and dashboards, check events arrive |
| [Migration](guides/migration.md) | Move RUDRA from its old stack: run side by side, replay, compare, cut over |
| [Onboarding an app](guides/onboarding.md) | Make a new app's events fit the schema, ship them, and give it dashboards |
| [Security](guides/security.md) | The local stack's security, changing the `elastic` password, and API keys |
| [Development](guides/development.md) | Change dashboards or the template, rebuild, and test |

## Reference

| Page | What it covers |
|---|---|
| [Event schema](reference/event-schema.md) | Every field an app may write, and the rules for using them |
| [Configuration](reference/configuration.md) | Index, policy, and data view names; environment variables; `setup.ps1` switches |
| [Dashboards](reference/dashboards.md) | Each app's dashboards and saved searches |
| [ActionHub tasks](reference/actionhub.md) | The tasks ActionHub can run, `task-manifest.json`, and their progress events |

## Operations

| Page | What it covers |
|---|---|
| [Runbook](operations/runbook.md) | Daily checks, common problems, and maintenance |
| [Changes for app repos](operations/app-repo-changes.md) | Follow-ups in RUDRA's repo |

## Architecture

| Page | What it covers |
|---|---|
| [Overview](architecture/overview.md) | Context, deployment, data flow, and decisions |
