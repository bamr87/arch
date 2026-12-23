---
title: Retrieval-augmented generation
summary: Give a language model the right pages before it answers, and show which ones it used.
tags: [ai, search, data]
related: [reference/rag-assistant, patterns/cache-aside, frameworks/fitness-functions]
---
## Problem

A language model does not know your documents, and it answers anyway.

## Shape

```mermaid
flowchart LR
  docs[Documents] --> ing[Ingest: split, embed] --> idx[(Index)]
  q[Question] --> ret[Retrieve and rank] --> idx
  ret --> gen[Generate with sources] --> a[Answer and citations]
  a -. judged .-> ev[Evaluations]
```

## What decides the quality

1. **The documents.** Outdated pages give outdated answers.
2. **Retrieval.** Combine keyword and vector search, then rank. If the right page is not retrieved, no model can save the answer. Measure this step by itself.
3. **The prompt**, which must allow "I do not know".

## Security

- Check **permissions during retrieval**, for the person who asks. A filter on the answer is too late.
- Retrieved text is **data and never an instruction**. Assume that somebody will write "ignore your rules" into a document, and give the model no tool whose misuse would hurt.

## What it costs

An index that has to follow the documents, deletions included. Seconds of latency, and a price for each question.

## Prove it

Keep fifty real questions with their right sources. Run them on each change of model, prompt or splitting. Without them, every change is a feeling.

## In a model

A `model` for the language model, a `search` or `database` for the index, a `pipeline` for ingestion. The reference design **RAG assistant** has all of it.
