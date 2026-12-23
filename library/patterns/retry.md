---
title: Retry with backoff
summary: Try again, later and less often, and only when repeating is safe.
tags: [resilience, distributed]
related: [patterns/circuit-breaker, patterns/outbox, patterns/queue-load-leveling]
---
## Problem

A packet is lost or a server restarts. The next attempt would work, but immediate retries from every client keep the server on its knees.

## Shape

Wait, then wait longer, with a random part so that clients do not return together, and give up at a limit.

```text
delay = random(0, min(limit, base * 2 ** attempt))
```

## The rules

1. **Retry only what may succeed.** A timeout, a 429 or a 503, yes. A 400 or a 403 will be the same tomorrow.
2. **Respect `Retry-After`.** The server knows more than your formula.
3. **Retry in one layer.** Three layers with three attempts each make 27 calls.
4. **Set a deadline** for the whole operation, not only for each attempt.
5. **Make the operation idempotent.** Send a key the server remembers, so a payment that succeeded but whose answer was lost is not made twice.

## What it costs

Slower failure and more load at the worst moment. Combine it with a circuit breaker, so that retries stop when they are pointless.

## In a model

Mark the operation's idempotency in its summary. In a flow, draw the lost answer and the second attempt once: it is the drawing that shows whether the design holds.
