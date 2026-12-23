---
title: Fitness functions
summary: Architecture rules that a pipeline can check, so that a design stays true after the meeting.
tags: [automation, governance, testing]
related: [frameworks/quality-attributes, frameworks/decision-records, templates/architecture-review]
---
A diagram on a wall starts to be wrong the week after it is drawn. A fitness function is a test for the architecture: a check that says yes or no about one property you care about. The term is from *Building Evolutionary Architectures* by Neal Ford, Rebecca Parsons and Patrick Kua.

## Kinds

| Property | A check that runs |
| --- | --- |
| Structure | The web app never talks to the database |
| Coupling | No cycles between components |
| Truth | The model matches the code |
| Performance | 95% of responses in 400 ms at 200 requests a second |
| Security | No secret in a model, no plaintext across a zone |
| Cost | The plan stays under a monthly amount |

## In a pipeline

```bash
archstudio check models/shop.arch.yml --strict
archstudio drift models/shop.arch.yml .
archstudio generate models/shop.arch.yml svg -o docs/diagrams --check
```

The first fails on a broken rule, the second when code and design disagree, the third when a committed diagram is out of date.

## Writing your own rule

On the Decisions page, **Rules** states what may not connect to what: *the first may never connect to the second*, chosen by role, zone, tag or place. Write the reason as the rule's sentence, because the person who breaks it will read exactly that.

## Keep them few

A check that people learn to ignore is worse than none. Accept a finding with a reason, or fix it, or delete the rule.
