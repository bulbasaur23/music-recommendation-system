---
tags: [concept, track/shipping]
track: shipping
task: 11
status: planned
---
# Docker and Multi-stage Builds

> Track 6: Shipping · Back to [[MENTOR]] · [[Concept Map]] · 📌 **Planned: written in depth in Task 11**
> 📌 Planned for: [[Task 11 - Containerise and deploy]]

## In one paragraph
A **Dockerfile** describes an image layer by layer; unchanged layers are cached. A **multi-stage build** uses one stage to build (Node builds the React app) and copies only the output into a slim final stage (Python + FastAPI serving the static files). The result is a smaller image with no build tools inside: faster deploys, smaller attack surface.

## Why it matters in this project
Our deployable artefact for Hugging Face Spaces: one image serving the API and the UI.

## Exercise
_Added when this note is written in depth in [[Task 11 - Containerise and deploy]]._

## Connects to
- [[Docker Compose for Local Dev]]
- [[Deploying on Hugging Face Spaces]]
- [[CI with GitHub Actions]]
