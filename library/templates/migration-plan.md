---
title: Migration plan
summary: Getting from one design to another in steps that can each be undone.
tags: [migration, planning]
related: [patterns/strangler-fig, templates/adr, templates/quality-scenarios]
---
# Migration: from X to Y

- **Owner:**
- **Why now:**
- **The old part is switched off on:** date

## Today and the goal

Two views of one model: what is `live` now, and what is `planned`. List what moves, what stays and what disappears.

## Rules for every step

1. Users can work the whole time, or the pause is announced here.
2. The step can be undone, and we have tried undoing it.
3. We know within an hour whether it worked.

## Steps

| Step | What changes | How we check | How we go back | Done |
| --- | --- | --- | --- | --- |
| 1 | Write to both, read from the old | Compare counts and samples |  |  |
| 2 | Copy history | Checksums |  |  |
| 3 | Read from the new for 1%, then 50%, then all | Error rate, differences |  |  |
| 4 | Stop writing to the old | Nothing reads it for two weeks |  |  |
| 5 | Delete the old | Backup kept until: |  | cannot be undone |

## Data

How much, how long the copy takes, what happens to changes during the copy, and which records will not fit.

## People

Who has to know, change something or be trained, and by when.

## Stop if

The numbers that make us pause and think again.
