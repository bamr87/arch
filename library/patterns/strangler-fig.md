---
title: Strangler fig
summary: Replace an old system piece by piece while it keeps working.
tags: [migration, legacy]
related: [templates/migration-plan, patterns/api-gateway]
---
## Problem

The old system earns the money. A rewrite would take two years, deliver nothing until the end, and chase a moving target.

## Shape

Put a router in front. Build one capability anew, send its traffic there, and remove the old code. Repeat.

```mermaid
flowchart LR
  users[Users] --> r[Router]
  r -->|orders, moved| new[New service]
  r -->|the rest| old[Old system]
  new -. sync while both live .- old
```

Martin Fowler named it after a tree that grows around its host.

## Use it when

- requests can be told apart at the edge, by path or by tenant
- the old system will live for more than a few months

## Avoid it when

- it is small enough to replace in one weekend
- the data cannot be split. Solve that first.

## What it costs

Two systems to run, and data kept in step between them. The real danger is stopping at 80%, so put a date on the removal of the old part and not on the arrival of the new one.

## In a model

One model with both. Mark the new parts `status: planned` until they are live and the old ones `deprecated`. Colour by **Status** and you have the migration map. The **deprecated-in-use** check lists what still depends on the old side.
