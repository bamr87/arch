---
title: STRIDE threat modelling
summary: Six questions asked at every trust boundary, before somebody else asks them.
tags: [security, threats, trust]
related: [templates/threat-model, patterns/zero-trust, frameworks/quality-attributes]
---
STRIDE is a checklist of what can go wrong where data crosses from one level of trust to another. It came out of Microsoft in 1999 and still works, because it makes you look at every boundary and not only at the one you are proud of.

| Letter | Threat | Broken property | Usual answer |
| --- | --- | --- | --- |
| S | Spoofing: pretending to be somebody | Authentication | Sign-in, mutual TLS, signed tokens |
| T | Tampering: changing data on the way | Integrity | TLS, signatures, checksums |
| R | Repudiation: denying it happened | Accountability | Audit log that the actor cannot edit |
| I | Information disclosure | Confidentiality | Encryption, least privilege, redaction |
| D | Denial of service | Availability | Rate limits, quotas, isolation |
| E | Elevation of privilege | Authorization | Checks on the server, deny by default |

## How the studio does it

Give elements a **trust zone** (`public`, `dmz`, `private`, `restricted`) and a **data class**, and say on each relation whether it is encrypted and authenticated. The Threats tab then lists the questions for every relation that crosses a zone.

A threat is `mitigated` when the model says so, `open` when the model says the protection is missing, and `unknown` when it says nothing. Unknown is the useful one: it is the list of questions for your next conversation.

## What it cannot do

The studio knows what the model says and not what the code does. A relation marked as encrypted is a promise that somebody has to test. STRIDE also misses business abuse, such as a valid user ordering a thousand items to cancel them.
