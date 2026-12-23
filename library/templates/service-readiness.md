---
title: Service readiness
summary: What must be true before real people depend on a service.
tags: [operations, deployment, review]
related: [frameworks/twelve-factor, frameworks/well-architected, templates/architecture-review]
---
# Ready for production: service name

- **Owner:**
- **Date:**

## It can be operated

- [ ] `/healthz` says the process lives, `/readyz` says it can work
- [ ] Logs are structured, carry a request id and hold no secret or personal data
- [ ] A dashboard shows traffic, errors, latency and saturation
- [ ] Alerts are about what users notice, and each has a runbook
- [ ] `/version` names the exact build

## It can be changed

- [ ] A pipeline builds, tests and deploys it. No step needs one particular laptop.
- [ ] The last version can be restored in minutes, and somebody has done it
- [ ] Schema changes work with the old and the new code at once

## It can fail

- [ ] Every outgoing call has a timeout
- [ ] There are limits for each caller
- [ ] A backup has been **restored**, and the time it took is written here:

## It is safe

- [ ] Secrets come from a secret store and can be rotated without a release
- [ ] It runs without root, with only the permissions it needs
- [ ] Dependencies and images are scanned, and somebody reads the result

## It is known

- [ ] It is in the model, with an owner, and `drift` is empty
- [ ] Its cost has an expected amount and an alert above it
