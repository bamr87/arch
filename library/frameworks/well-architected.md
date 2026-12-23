---
title: Well-Architected reviews
summary: The review questions that the large clouds agree on, without the product names.
tags: [cloud, review, operations]
related: [templates/architecture-review, frameworks/twelve-factor, frameworks/quality-attributes]
---
AWS, Google Cloud and Azure each publish a review framework. They differ in products and agree on the questions. AWS has six pillars, Azure five; sustainability is a pillar at AWS and Google and spread over the others at Azure.

| Pillar | The question that finds the most |
| --- | --- |
| Operational excellence | Who notices first when this breaks: you or a customer? |
| Security | What can one stolen credential reach? |
| Reliability | When did you last restore a backup? |
| Performance efficiency | Which resource runs out first, and at what load? |
| Cost | Which part of the bill has no owner? |
| Sustainability | What runs while nobody uses it? |

## Run it in an hour

Take one workload and one question per pillar. Write the answer, the evidence, and either "fine" or one action with an owner. A review with sixty answers and no actions was a meeting.

## What the studio already answers

- **Single instance in front of users**, **exposed store**, **zone skip**, **plaintext** and **literal secret** are checks.
- **No owner** finds the cost and operations gaps.
- The OpenTofu generator writes the same variables for all three clouds, so the comparison is about the design and not about the console you know best.

Sources: [AWS](https://docs.aws.amazon.com/wellarchitected/latest/framework/welcome.html), [Google Cloud](https://cloud.google.com/architecture/framework), [Azure](https://learn.microsoft.com/azure/well-architected/).
