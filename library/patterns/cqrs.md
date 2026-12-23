---
title: Command query responsibility segregation
summary: Separate models for changing data and for reading it, when one model serves both badly.
tags: [data, performance]
related: [patterns/event-driven, patterns/cache-aside, patterns/outbox]
---
## Problem

The tables that keep orders correct make the overview screen join nine of them, and every index for the screen slows down the orders.

## Shape

Writes go through a model that guards the rules. A projection turns the changes into read models shaped like the screens.

```mermaid
flowchart LR
  ui[App] -->|commands| w[Write side] --> wdb[(Normal tables)]
  wdb -. changes .-> p[Projector] --> rdb[(Read model)]
  ui -->|queries| r[Read side] --> rdb
```

## Use it when

- reads outnumber writes many times over and look nothing like them
- several views of the same facts are needed

## Avoid it when

- a view, an index or a cached query is enough. It usually is.

## What it costs

A user saves and does not see the change at once. You need a way to rebuild the read model from the start, and you will use it. CQRS does not require event sourcing, which is a far bigger commitment.

## In a model

Two `service` or `component` elements, two stores, and a `worker` as the projector. Put the acceptable delay in a quality scenario, with a number.
