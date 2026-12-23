---
title: Cache-aside
summary: Look in the cache, fall back to the source, and store what you found.
tags: [performance, data]
related: [patterns/cqrs, patterns/circuit-breaker]
---
## Problem

The same expensive question is asked a thousand times a minute and the answer rarely changes.

## Shape

```mermaid
sequenceDiagram
  participant S as Service
  participant C as Cache
  participant D as Database
  S->>C: get product 7
  C-->>S: nothing
  S->>D: read product 7
  S->>C: store it, valid for 5 minutes
```

## Use it when

- reads repeat, and an answer some seconds old is fine
- the source is the bottleneck, and you have measured it

## Avoid it when

- a missing index is the real problem
- wrong for a minute is wrong, as with a balance

## What it costs

Two places that can disagree. Decide how stale is acceptable and set the expiry to that. Delete the entry when you write, and do not update it. When a popular entry expires, a thousand requests go to the database at once, so let one of them refresh it while the others wait or use the old value.

## The test

Switch the cache off in a load test. If the system falls over, the cache is not an optimization any more. It is a dependency, and it needs the same care as the database.

## In a model

A `cache` element, with `data` set as strictly as the source. A copy of confidential data is confidential.
