---
title: Quality attributes
summary: Turning "fast" and "secure" into scenarios with a number, using the ISO/IEC 25010 vocabulary.
tags: [quality, requirements, nfr]
related: [templates/quality-scenarios, frameworks/fitness-functions, frameworks/trade-off-analysis]
---
Two designs can do the same thing and only one of them survives. The difference is in the qualities, and they are usually written down as adjectives nobody can test. ISO/IEC 25010:2023 gives a shared list of nine to choose from.

| Characteristic | In the studio | Ask |
| --- | --- | --- |
| Functional suitability | operations and flows | Does it do the right thing? |
| Performance efficiency | `performance` | How fast, at which load, with how much? |
| Compatibility | `compatibility` | What must it live with? |
| Interaction capability | `interaction` | Can everybody use it? |
| Reliability | `reliability` | What happens when a part fails? |
| Security | `security` | Who can do what they should not? |
| Maintainability | `maintainability` | How long does a change take? |
| Flexibility | `flexibility` | Can it scale, move and be installed elsewhere? |
| Safety | `safety` | Can it hurt somebody? |

The studio adds `cost`, which the standard leaves out and which decides many designs.

## A scenario instead of an adjective

A scenario has a source, a stimulus, an environment, a response and a **measure**. "The checkout is fast" becomes: *A customer checks out while a sale is on, and 95% of responses arrive within 400 ms.* Now a load test can answer it.

## Pick three

Every quality costs another one. Encryption costs latency, a second region costs money and consistency, a plug-in system costs simplicity. Agree on the three that win when they conflict, and write them in order.
