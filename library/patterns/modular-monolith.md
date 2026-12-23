---
title: Modular monolith
summary: One deployable with walls inside. The right first shape for most products.
tags: [structure, boundaries]
related: [patterns/microservices, patterns/ports-and-adapters, frameworks/domain-driven-design, reference/web-app]
---
## Problem

The team is small, the boundaries are still moving, and splitting into services now would freeze the wrong ones.

## Shape

One process and one database, divided into modules that own their tables and speak through functions they publish.

```mermaid
flowchart LR
  subgraph app[One deployable]
    orders[Orders] -->|published functions| catalog[Catalog]
    orders --> customers[Customers]
  end
  app --> db[(One database, one schema per module)]
```

## Use it when

- one team, or a few that release together
- you cannot yet draw the boundaries without arguing
- a transaction across two modules saves you from a saga

## Avoid it when

- parts need very different scaling, hardware or uptime
- teams block each other's releases every week

## What it costs

Discipline. Nothing stops a hurried import across a wall except a check. One bad query slows everybody, and everything is deployed together.

## In a model

One `container`, with a `component` for each module and `depends` relations between them. The **dependency-cycle** check finds the first wall that falls. Add a rule for each wall you care about.
