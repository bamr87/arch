---
title: Transactional outbox
summary: Store the event in the same transaction as the change, and publish it afterwards.
tags: [messaging, consistency]
related: [patterns/event-driven, patterns/saga, patterns/retry]
---
## Problem

The order is saved and the process dies before it publishes the event. Or the event goes out and the transaction rolls back. A database and a broker share no transaction.

## Shape

```mermaid
sequenceDiagram
  participant S as Service
  participant D as Database
  participant R as Relay
  participant B as Broker
  S->>D: save order and outbox row, one transaction
  R->>D: read rows not yet sent
  R->>B: publish
  R->>D: mark as sent
```

The relay polls the table, or follows the database's change log.

## Use it when

- losing an event means wrong data somewhere else
- the store has transactions

## Avoid it when

- a lost event is harmless, such as a page view

## What it costs

A table, a relay to run and watch, and cleaning up old rows. The relay can crash between publishing and marking, so delivery is **at least once**: consumers have to ignore an id they have seen.

## In a model

Add a `component` or `worker` for the relay, with `reads` to the store and `publishes` to the queue. If a service both writes to a store and publishes, and there is no relay, ask how the two stay together.
