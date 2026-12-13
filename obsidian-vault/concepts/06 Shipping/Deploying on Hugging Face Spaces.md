---
tags: [concept, track/shipping]
track: shipping
task: 11
status: planned
---
# Deploying on Hugging Face Spaces

> Track 6: Shipping · Back to [[MENTOR]] · [[Concept Map]] · 📌 **Planned: written in depth in Task 11**
> 📌 Planned for: [[Task 11 - Containerise and deploy]]

## In one paragraph
HF **Docker Spaces** run your container on free CPU hardware (~2 vCPU, 16 GB RAM), exposing one port. Free Spaces **sleep** after inactivity (a cold start takes ~30–60 s) and have an **ephemeral disk**, so state lives in Supabase and secrets live in the Space's settings. Free-tier limits get re-checked before deploying.

## Why it matters in this project
Where the live demo link will point.

## Exercise
_Added when this note is written in depth in [[Task 11 - Containerise and deploy]]._

## Connects to
- [[Docker and Multi-stage Builds]]
- [[Configuration and Secrets]]
- [[pgvector]]
- [[FastAPI Internals]]
