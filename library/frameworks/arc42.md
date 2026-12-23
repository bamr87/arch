---
title: arc42
summary: A twelve-section outline for an architecture document, free to use and easy to skip parts of.
tags: [documentation, template]
related: [frameworks/c4-model, frameworks/decision-records, frameworks/quality-attributes]
---
arc42 is a table of contents for the document a new colleague wishes existed. It tells you where each kind of fact goes, so two systems described with it can be compared.

| Section | What goes there | Where the studio takes it from |
| --- | --- | --- |
| 1. Introduction and goals | Purpose, top quality goals, stakeholders | Model description, qualities, people |
| 2. Constraints | What was never open for discussion | Rules |
| 3. Context and scope | Neighbours and interfaces | The context view |
| 4. Solution strategy | The few choices everything follows from | Accepted decisions |
| 5. Building block view | Static structure | Container and component views |
| 6. Runtime view | How the blocks work together | Flows |
| 7. Deployment view | Where it runs | The deployment view |
| 8. Crosscutting concepts | Rules that apply everywhere | Trust zones, data classes |
| 9. Architecture decisions | Why | Decisions |
| 10. Quality requirements | How good, in numbers | Qualities |
| 11. Risks and technical debt | What worries you | Findings, open threats |
| 12. Glossary | Words with a meaning here | Entities and elements |

## How to use it

Generate the document with the **arc42 document** generator, or `archstudio generate model.arch.yml arc42 -o docs`. It is a projection of the model: change the model and generate again, and never edit the result by hand.

An empty section is information. "No measured quality goals" is worth reading in a review.

## When it is too much

For a small tool, a README with a context diagram and two decision records says the same in a page. Reach for all twelve sections when more than one team depends on the system.

Source: [arc42.org](https://arc42.org).
