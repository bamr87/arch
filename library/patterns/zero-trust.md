---
title: Zero trust
summary: Being inside the network proves nothing. Every call says who it is and gets only what it needs.
tags: [security, identity, network]
related: [frameworks/stride, patterns/api-gateway, patterns/multi-tenancy]
---
## Problem

The firewall is strong, and behind it everything trusts everything. One stolen laptop or one vulnerable container reaches the database.

## Shape

```mermaid
flowchart LR
  user[Person] -->|signed in, checked device| gw[Access proxy]
  gw -->|token for this call| a[Service A]
  a -->|its own identity| b[Service B]
  b --> db[(Data)]
  policy[Policy] -.-> gw & a & b
```

- **Identify** people and machines. Workloads get short-lived identities and no shared passwords.
- **Authorize each request**, by who, what, and from which state.
- **Encrypt** inside too.
- **Record** decisions, and assume that something is already compromised.

## Use it when

- anything matters to an attacker. Start with administration and with the most sensitive store.

## What it costs

An identity provider that must not go down, certificates that rotate, and policies somebody maintains. Doing it halfway, with a proxy in front and trust behind it, is the old design with a new name.

## In a model

Set `zone` on elements, and `encrypted` and `authenticated` on relations. The **zone-skip** and **plaintext** checks and the Threats tab then show the distance still to go. NIST SP 800-207 is the reference text.
