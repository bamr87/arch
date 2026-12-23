---
title: Multi-tenancy
summary: Serving many customers from one system, and choosing how much they share.
tags: [data, security, saas]
related: [patterns/zero-trust, frameworks/stride]
---
## Problem

Each customer expects a system of their own. Running one for each does not pay.

## Three ways to share

| Model | Isolation | Cost for each tenant | Restoring one tenant |
| --- | --- | --- | --- |
| Own database | Strong | High | Easy |
| Own schema | Medium | Medium | Possible |
| Shared tables with a tenant id | By rule only | Low | Hard |

A mix is common: small customers share, large ones get their own.

## With shared tables

One forgotten `WHERE tenant_id = …` shows a customer somebody else's data. Do not depend on memory:

- let the database enforce it, for example with row-level security in PostgreSQL
- take the tenant from the verified token and never from the request
- run a test that signs in as one tenant and asks for another's records, for every operation

## What else is shared

Caches, queues, search indexes, file names, logs and exports. Each needs the tenant in its key. Set limits for each tenant, or one import slows down everybody.

## In a model

Mark the store `restricted` and its data class honestly. Put the choice in a decision record, because changing it later is a migration of every row.
