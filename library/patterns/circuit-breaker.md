---
title: Circuit breaker
summary: Stop calling something that is failing, and give it time to recover.
tags: [resilience, distributed]
related: [patterns/retry, patterns/queue-load-leveling, patterns/cache-aside]
---
## Problem

A neighbour slows down. Your threads wait for it, then your callers wait for you, and a small fault becomes an outage.

## Shape

```mermaid
stateDiagram-v2
  [*] --> Closed
  Closed --> Open: too many failures
  Open --> HalfOpen: after a pause
  HalfOpen --> Closed: a trial call works
  HalfOpen --> Open: it fails
```

While it is open, calls fail at once and the caller uses its **fallback**: a stored value, a smaller answer, or an honest error.

## Use it when

- a call crosses a network and you can live without the answer for a while

## Avoid it when

- the answer is essential and there is no fallback. Failing fast still helps, but design the message to the user first.

## What it costs

Thresholds to tune, and a state to show on a dashboard. A breaker around several unrelated endpoints punishes the healthy ones. A timeout comes first: without it the breaker never sees a failure.

## In a model

Put the fallback in the relation's label or in a flow of its own. The **sync-chain** check shows where one is most needed. Write the scenario down: *the payment provider is down for an hour, and orders are still accepted.*
