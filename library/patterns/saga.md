---
title: Saga
summary: A long business transaction as steps, each with a way back.
tags: [consistency, distributed, messaging]
related: [patterns/outbox, patterns/event-driven, patterns/microservices]
---
## Problem

Booking a trip touches flights, hotels and payments. Each has its own data, and no transaction covers all three.

## Shape

Do the steps one after another. When one fails, run the **compensations** of those already done, in reverse.

```mermaid
sequenceDiagram
  participant O as Orchestrator
  participant F as Flights
  participant H as Hotels
  O->>F: reserve
  F-->>O: reserved
  O->>H: reserve
  H-->>O: full
  O->>F: cancel the reservation
```

**Orchestration** puts the steps in one place that can be read and queried. **Choreography** lets each service react to events, which is fine for two or three steps and hard to follow after that.

## Use it when

- the steps really belong to different owners
- the business already has a word for undoing each one

## Avoid it when

- the parts could share a database. Then use a transaction.

## What it costs

Others see the half-finished state. Compensation is not rollback: a mail cannot be unsent, only followed by another. Each step and each compensation must be safe to repeat.

## In a model

Draw the happy flow and the most expensive failure as two flows. If you cannot name the compensation of a step, you have found the risk.
