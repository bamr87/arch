---
title: Team Topologies
summary: Four kinds of team and three ways to work together, so that the org chart helps the design.
tags: [teams, ownership, platform]
related: [frameworks/domain-driven-design, patterns/microservices]
---
Conway observed in 1968 that systems come to look like the communication of the people who build them. Matthew Skelton and Manuel Pais turn that around: arrange the teams the way you want the system to look.

## Four kinds of team

| Team | Exists to | Sign of trouble |
| --- | --- | --- |
| Stream-aligned | Deliver one flow of value, end to end | Waits on others for every release |
| Platform | Make the others faster with self-service | Work arrives as tickets |
| Enabling | Teach a skill, then leave | Is still there after a year |
| Complicated subsystem | Own what needs rare expertise | Everything becomes "complicated" |

## Three ways to work together

**Collaboration** for discovering something, for a limited time. **X-as-a-service** for something that is settled. **Facilitating** for learning. Name which one is meant, because a team that expects a service and gets a collaboration feels let down.

## Cognitive load is the limit

A team can own as much as it can keep in its heads. When it cannot explain its services on a whiteboard, it has too many, whatever the headcount says.

## In the studio

Set `owner` on every element and colour the canvas by **Owner**. Lines between colours are conversations. If one feature needs four colours, change the boundary before you add a meeting. For one person with forty repositories, the owner is the person and the colours are attention.
