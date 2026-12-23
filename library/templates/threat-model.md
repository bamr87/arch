---
title: Threat model
summary: What is worth protecting, where trust changes, and what is still open.
tags: [security, threats]
related: [frameworks/stride, patterns/zero-trust]
---
# Threat model: system name

- **Date and people:** who was in the room
- **Model:** `models/name.arch.yml`, revision
- **Look again when:** a new data class, a new outside connection, or in a year

## What we protect

| Asset | Why it matters | Data class | Where it lives |
| --- | --- | --- | --- |
|  |  |  |  |

## Who might attack

| Who | Wants | Can already do |
| --- | --- | --- |
| Anybody on the internet |  | Send requests |
| A signed-in user |  | Everything a user can |
| Somebody with a stolen credential |  |  |
| Somebody on the inside |  |  |

## Boundaries

The container view, coloured by trust zone. For each line that crosses: what passes, is it encrypted, who proves who they are?

## Threats

Start from the studio's Threats tab, or `archstudio threats model.arch.yml`, and add what a generated list cannot know: abuse by valid users, fraud, mistakes.

| Threat | Where | Likelihood | Damage | Answer | Owner |
| --- | --- | --- | --- | --- | --- |
|  |  |  |  | fix, reduce, accept or avoid |  |

## Accepted

What we decided to live with, why, and who decided.
