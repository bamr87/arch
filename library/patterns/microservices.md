---
title: Microservices
summary: Separately deployed services with their own data. Buys independence, paid for in operations.
tags: [structure, boundaries, distributed]
related: [patterns/modular-monolith, patterns/saga, patterns/api-gateway, frameworks/team-topologies]
---
## Problem

Several teams change one system and spend their time waiting for each other.

## Shape

Each service owns one business capability, its data and its release. Others reach the data through the service.

```mermaid
flowchart LR
  gw[Gateway] --> orders[Orders] & catalog[Catalog]
  orders --> odb[(Orders data)]
  catalog --> cdb[(Catalog data)]
  orders -. order placed .-> bus{{Events}} -.-> shipping[Shipping]
```

## Use it when

- there are more teams than one deployable can carry
- the boundaries have been stable in a modular monolith
- deployment, tracing and on-call already work for one service

## Avoid it when

- the reason is technology fashion or a clean start
- one team would own all of them

## What it costs

A function call becomes a network call that can be slow, fail or happen twice. A join becomes an API. Every service needs a pipeline, alerts, a runbook and somebody awake.

## In a model

A `container` for each service and store. Watch three checks: **shared-database** (you have a distributed monolith), **sync-chain** (one slow service stops four) and **no-owner**.
