---
title: Quality scenarios
summary: How good it must be, in sentences that a test can answer.
tags: [quality, requirements, nfr]
related: [frameworks/quality-attributes, frameworks/fitness-functions]
---
# Quality scenarios: system name

## Order of importance

When two conflict, the higher one wins.

1. Security
2. Reliability
3. Cost

## Scenarios

Each has somebody or something that acts, a situation, a response, and a number.

| Attribute | Scenario | Measure | Checked by | Today |
| --- | --- | --- | --- | --- |
| Performance | A customer checks out during a sale | 95% within 400 ms at 200 requests a second | Load test, weekly |  |
| Reliability | One zone of the cloud region fails | Orders accepted again within 2 minutes | Exercise, twice a year |  |
| Reliability | Somebody deletes the production database | At most 5 minutes of data lost, back in 1 hour | Restore, monthly |  |
| Security | A service credential leaks | Replaced everywhere within 1 hour | Exercise |  |
| Maintainability | A new developer changes a form | Live on their third day | Ask them |  |
| Interaction | A person uses only the keyboard | Every task can be finished | Accessibility tests |  |
| Cost | Traffic doubles | The bill grows by less than 60% | Monthly review |  |

## Not promised

What people might assume and should not, for example: *No support outside office hours.*
