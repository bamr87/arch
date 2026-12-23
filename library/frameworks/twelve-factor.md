---
title: Twelve-factor apps
summary: The habits that let one build run on a laptop, in a pipeline and in production.
tags: [cloud, deployment, configuration]
related: [frameworks/well-architected, templates/service-readiness, patterns/queue-load-leveling]
---
Heroku's engineers wrote the twelve factors in 2011. Most have become the default. Read them as a test for a service you are about to deploy.

| Factor | The test |
| --- | --- |
| Codebase | One repository, many deploys of it |
| Dependencies | A clean machine can build it from what is declared |
| Config | The repository could be made public today without leaking a secret |
| Backing services | Swapping the database needs a setting and no code change |
| Build, release, run | You can name the exact build that is live |
| Processes | Killing any one process loses nothing |
| Port binding | It serves by itself, without a server around it |
| Concurrency | You scale by starting another copy |
| Disposability | It starts in seconds and stops cleanly |
| Dev/prod parity | The same database engine in every environment |
| Logs | It writes events to standard output and does not manage files |
| Admin processes | Migrations run from the same build as the app |

## What a model shows

The studio's `env` holds settings, with secrets as `${NAME}`, which is factor three. `replicas` above one is a claim about factors six and eight. The compose, Kubernetes and OpenTofu generators read the same model, so parity between environments is checked by a diff.

## What it leaves out

There is nothing here about observability beyond logs, about identity, or about data that has to outlive a schema. Add those yourself.

Source: [12factor.net](https://12factor.net).
