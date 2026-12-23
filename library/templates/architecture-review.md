---
title: Architecture review
summary: The questions to ask of a design, in the order that finds problems soonest.
tags: [review, governance]
related: [frameworks/well-architected, frameworks/trade-off-analysis, templates/design-doc]
---
# Architecture review: system name

- **Date, author, reviewers:**
- **Decision needed:** what the author wants to leave with

## Before the meeting

- [ ] `archstudio check` passes, or each accepted finding has a reason
- [ ] `archstudio drift` is empty, if code exists
- [ ] Three quality scenarios have a number

## Purpose

- [ ] Can the reviewer say in one sentence who this is for and what gets better?
- [ ] What happens if we do not build it?

## Shape

- [ ] Does each box have one reason to exist, and an owner?
- [ ] Which box could be removed?
- [ ] Which relation would hurt most if it broke, and what happens then?
- [ ] Where is the only copy of each kind of data?

## Failure

- [ ] What does a user see while each neighbour is down?
- [ ] Which operation is dangerous when repeated?
- [ ] How do we go back after a bad release, the data included?

## Security

- [ ] What can one stolen credential reach?
- [ ] Which threats are open or unknown?

## Running it

- [ ] Who is woken up, and what do they look at first?
- [ ] What does it cost in a month, and what makes that grow?

## Outcome

Go, go with changes, or come back. Each change with a name and a date.
