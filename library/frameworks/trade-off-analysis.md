---
title: Trade-off analysis
summary: Comparing designs against scenarios instead of against taste. A small version of ATAM.
tags: [decisions, review, quality]
related: [frameworks/quality-attributes, frameworks/decision-records, templates/architecture-review]
---
The Architecture Tradeoff Analysis Method from the Software Engineering Institute takes days and a dozen people. This version keeps its core and fits in ninety minutes.

## Steps

1. **State the goal** in one sentence, from the person who pays for it.
2. **Write three to six scenarios**, each with a measure. Rank them.
3. **Draw two or three designs.** One of them is "change nothing". Copy the model file for each, so all are drawn at the same depth.
4. **Walk every scenario through every design.** Use a flow, and mark each step as fine, risky or unknown.
5. **Name the points that matter:**
   - *Sensitivity point*: one choice that decides one quality, such as the size of a connection pool.
   - *Trade-off point*: one choice that moves two qualities in opposite directions. These are the real decisions.
   - *Risk*: a choice whose effect nobody could explain.
6. **Decide, and write it down**, with the trade-off points as the consequences.

## A scoring table is a conversation

| Scenario | Weight | One service | Service per domain |
| --- | --- | --- | --- |
| Checkout under load | 3 | fine | fine |
| New developer ships in a week | 3 | fine | risky |
| Domains released separately | 1 | risky | fine |

Do not multiply and add. The number hides the disagreement, and the disagreement is what you came for.

## Stop when

the remaining unknowns are cheaper to try than to discuss. Build that part small and measure it.
