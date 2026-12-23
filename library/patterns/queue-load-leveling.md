---
title: Queue-based load levelling
summary: Accept work quickly, do it at your own pace.
tags: [messaging, performance, resilience]
related: [patterns/event-driven, patterns/retry, patterns/circuit-breaker, reference/web-app]
---
## Problem

Traffic comes in peaks. The slow part of the work, such as charging a card or making a PDF, holds the request open and sets the size of the whole system.

## Shape

```mermaid
flowchart LR
  u[User] -->|request| api[API]
  api -->|202, with an id| u
  api --> q{{Queue}} --> w1[Worker] & w2[Worker]
  u -. asks for the status .-> api
```

## Use it when

- the work can finish after the answer
- peaks are much higher than the average

## Avoid it when

- the user needs the result to go on

## What it costs

A status to store and to show. Workers may see a message twice. A message that always fails blocks the others unless it moves to a **dead-letter queue**, and somebody has to look into that queue.

## What to watch

The age of the oldest message, and not the length of the queue. Length says how much there is. Age says whether you are keeping up.

## In a model

A `queue` and a `worker` with more than one replica. The reference design **Order shop** is built this way.
