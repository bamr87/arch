---
title: Backend for frontend
summary: A small server for each kind of client, owned by the people who build that client.
tags: [integration, frontend, edge]
related: [patterns/api-gateway, patterns/modular-monolith]
---
## Problem

The mobile screen needs six calls and a tenth of the fields. The web app needs something else. The shared API pleases nobody and changes for everybody.

## Shape

```mermaid
flowchart LR
  web[Web app] --> wb[Web backend]
  mob[Mobile app] --> mb[Mobile backend]
  wb & mb --> o[Orders] & c[Catalog]
```

It gathers, trims and shapes. It also holds the session, so tokens stay out of the browser.

## Use it when

- clients differ in screen, network or release rhythm
- the client's team can own a server

## Avoid it when

- there is one client, or the clients want the same data

## What it costs

One more thing to deploy for each client, and some duplication, which is acceptable. When two of them grow the same rule, the rule belongs in a service.

## In a model

A `service` in the `dmz` for each client, with the same `owner` as the client. If the owners differ, it is an API gateway by another name.
