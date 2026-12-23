---
title: API gateway
summary: One front door for sign-in, limits and routing, with no business rules behind it.
tags: [integration, security, edge]
related: [patterns/backend-for-frontend, patterns/zero-trust, patterns/microservices]
---
## Problem

Every service handles certificates, tokens, rate limits and CORS, each a little differently, and clients know the address of all of them.

## Shape

```mermaid
flowchart LR
  web[Web] & app[Mobile] & partner[Partner] --> gw[Gateway: TLS, tokens, limits, routes]
  gw --> a[Orders] & b[Catalog] & c[Search]
```

## Use it when

- more than two services face the outside
- you need one place to switch off a client

## Avoid it when

- there is one service. A reverse proxy is enough.

## What it costs

Everything passes through it, so it needs to be the most reliable part and there is a queue of people who want to change it. Business logic creeps in as "just a small transformation". Keep it out.

## In a model

A `gateway` in the `dmz` zone with `replicas` of two or more; the **single-instance** check looks for that. Services stay in `private`. They still check who is calling, because a gateway that is bypassed protects nothing.
