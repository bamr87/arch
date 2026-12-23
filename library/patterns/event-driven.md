---
title: Event-driven architecture
summary: Say what happened and let others react, without knowing who they are.
tags: [messaging, integration, distributed]
related: [patterns/outbox, patterns/saga, patterns/queue-load-leveling, reference/event-driven]
---
## Problem

Each new feature needs another call added to the same place, and that place now fails whenever any of them does.

## Shape

The producer publishes a fact in the past tense, such as `order.placed`. Consumers subscribe and keep what they need.

```mermaid
flowchart LR
  orders[Orders] -- order.placed --> bus{{Event broker}}
  bus --> mail[Mail]
  bus --> stock[Stock]
  bus --> stats[Reporting]
```

## Use it when

- several parts react to the same fact
- the producer must not wait for them, or fail with them

## Avoid it when

- the caller needs the answer to continue. Ask directly.
- there is one consumer and always will be. A queue is simpler.

## What it costs

Nobody can read the whole process in one file. Data is behind by milliseconds or, on a bad day, by hours. Events arrive twice and out of order, so consumers must be **idempotent**. The shape of an event is a public contract.

## In a model

A `queue` element with `publishes` and `subscribes` relations. Draw one flow for each process that crosses the broker, because the diagram of boxes no longer tells the story.
