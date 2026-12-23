---
title: Ports and adapters
summary: Business rules in the middle, technology at the edge, and dependencies that point inward.
tags: [structure, testing]
related: [patterns/modular-monolith, frameworks/domain-driven-design]
---
## Problem

The rules of the business cannot be tested without a database, a queue and somebody's sandbox account.

## Shape

The core defines **ports**, the interfaces it needs. **Adapters** at the edge implement them. The core imports no framework and no driver.

```mermaid
flowchart LR
  http[HTTP adapter] --> core[Core rules]
  cli[Command line] --> core
  core --> port([Port: save order])
  pg[PostgreSQL adapter] -. implements .-> port
  mem[In-memory adapter] -. implements .-> port
```

## Use it when

- there are real rules, with cases and exceptions
- you expect to change a provider, or to support two

## Avoid it when

- the service moves rows between a form and a table. The layers would only rename fields.

## What it costs

More files, and a mapping at every edge. The commonest mistake is a port shaped like the library behind it, which protects nothing.

## In a model

A `component` for the core and one for each adapter. The rule: *the core may never connect to an adapter*. `archstudio extract` reads the imports, so `drift` shows the day the arrow turns around.
