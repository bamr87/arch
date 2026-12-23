---
title: TOGAF and ArchiMate
summary: What the enterprise frameworks are for, and what is worth borrowing without the ceremony.
tags: [enterprise, notation, governance]
related: [frameworks/c4-model, frameworks/team-topologies, frameworks/decision-records]
---
Both come from The Open Group and answer questions that appear when an organization has hundreds of systems. A single system does not need either.

## TOGAF

TOGAF is a method for running an architecture practice. Its centre is the Architecture Development Method, a cycle that goes from vision through business, data, application and technology architecture to migration and governance.

Worth borrowing:

- **Baseline and target.** Describe today, describe the goal, and plan the gap. In the studio, use `status: planned` and `status: deprecated` on one model.
- **Building blocks.** A named, reusable piece with a contract. The reference designs in this library are that.
- **Principles with a rationale and an implication.** Close to a decision record that applies everywhere.

## ArchiMate

ArchiMate is a notation with layers for business, application and technology, plus motivation and strategy. It can show that a server supports an application that supports a business process, in one picture with defined meanings.

Use it when the readers know it, such as in a company that keeps an architecture repository. To everybody else its symbols need a legend, and C4 with good labels says enough.

## The honest test

Ask what decision a model will support, and who makes it. If there is no name, do not draw it.
