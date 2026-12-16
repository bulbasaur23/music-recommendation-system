---
tags: [hub]
---
# Concept Map

> Every concept in the project and how they connect. Related: [[Home]] · [[Task Log]] (what happened in each task) · [[MENTOR]] (learning order) · [[STATUS]] · [[PROJECT_IDEA]] · [[How the system works]]
> **53 concepts · 50 written ✅ · 3 planned 📌** (planned notes already have a summary and links; they get written in depth when their task lands)

## How to explore it
- **Diagram below:** the big picture. Click a box to open its note.
- **Obsidian Graph view** (`Ctrl+G`, or the graph icon in the left ribbon): every `[[link]]` is an edge, coloured by track (see legend). The **local graph** of a single note (`Ctrl+P` → "Open local graph") shows just its neighbours, the best way to study one topic.
- Every concept note ends with **"Connects to"**: those links *are* the graph's edges.

## Legend (graph colours)
| Colour | Track | Tag |
|---|---|---|
| 🟣 purple | Start here / hubs | `#track/foundations`, `#hub` |
| 🔵 blue | Audio & signal processing | `#track/audio` |
| 🟢 green | Deep learning & embeddings | `#track/deep-learning` |
| 🟡 yellow | Similarity search & evaluation | `#track/similarity` |
| 🟠 orange | Backend engineering | `#track/backend` |
| 🔴 red | Databases | `#track/database` |
| 🩵 teal | Shipping | `#track/shipping` |
| 🩷 pink | Task notes ([[Task Log]]) | `#task` |

## The big picture: how concepts build on each other
Arrows read "is needed for / feeds into".

```mermaid
flowchart LR
  subgraph AUDIO["🔵 Audio & signal (Task 4)"]
    DAB[Digital Audio Basics] --> STFT[Fourier Transform and STFT]
    DAB --> WIN[Audio Windowing and Aggregation]
    STFT --> MEL[Mel Scale and Mel Spectrogram]
    MEL --> MFCC[MFCC]
    STFT --> SPEC[Spectral Features]
    STFT --> ONS[Tempo and Onsets]
    ONS --> TGM[Tempogram]
    STFT --> CHR[Chroma]
    CHR --> KEY[Key Estimation]
    KEY --> TON[Tonnetz]
    CHR --> TON
    DAB --> RMS[RMS Energy]
  end

  subgraph DL["🟢 Deep learning (Task 5)"]
    EMB[Embeddings] --> CL[Contrastive Learning]
    CL --> CLAP[CLAP]
    TR[Transformers and HTSAT] --> CLAP
    CLAP --> ZS[Zero-shot Classification]
  end

  subgraph SIM["🟡 Similarity & evaluation (Tasks 8, 12)"]
    NORM[Feature Normalisation] --> COS[Cosine Similarity]
    COS --> KNN[kNN]
    KNN --> ANN[Exact vs Approximate Nearest Neighbour Search]
    KNN --> FUS[Late Fusion of Feature Groups]
    FUS --> EVAL[Evaluating Recommenders]
  end

  subgraph BE["🟠 Backend (Tasks 1, 3, 6, 7, 8b, 9)"]
    HTTP[HTTP and REST] --> RL[Rate Limiting]
    HTTP --> IDEM[Idempotency]
    HTTP --> SSRF[Safe Downloads and SSRF]
    FAPI[FastAPI Internals]
    CFG[Configuration and Secrets]
    LOG[Structured Logging]
    MOCK[Testing with Mocks]
    BG[Background Jobs and Schedulers]
    ING[Ingestion Pipelines and Failure Handling]
    THR[Threads, the GIL and Parallel IO]
    INC[Incremental Crawling]
    FAPI --> BP[Backpressure and Load Shedding]
    RL --> BP
    BP --> CACHE["Caching (TTL and LRU)"]
  end

  subgraph DB["🔴 Databases (Tasks 2, 6, 7, 8b, 8c)"]
    REL[Relational Modelling] --> ORM[SQLAlchemy ORM]
    REL --> ALE[Alembic Migrations]
    REL --> IDX[Indexes and Query Plans]
    IDX --> TRGM[Fuzzy Search with pg_trgm]
    PGV[pgvector] --> FPP[Floating-Point Precision]
    REL --> UPS[Upserts and ON CONFLICT]
    ORM --> TXD[Transaction Design]
    TXD --> ADV[Advisory Locks]
    TXD --> EVP["Eviction Policies (LRU)"]
  end

  subgraph SHIP["🩵 Shipping (Tasks 1, 11)"]
    DCK[Docker Compose for Local Dev] --> MSB[Docker and Multi-stage Builds]
    MSB --> HF[Deploying on Hugging Face Spaces]
    CI[CI with GitHub Actions]
  end

  %% cross-track connections: the interesting part
  MEL --> TR
  MFCC & SPEC & ONS & TGM & CHR & KEY & TON & RMS --> NORM
  WIN --> CLAP
  CLAP --> COS
  ZS --> FUS
  EMB --> PGV
  PGV --> KNN
  REL --> IDEM
  RL & IDEM & SSRF --> BG
  BG --> CI
  CFG --> HF
  FAPI --> HF
  ORM --> FAPI
  MOCK --> CI
  ALE --> CI
  LOG --> BG
  UPS & TXD & IDEM & SSRF --> ING
  ING --> BG
  THR & ADV --> BG
  RL & IDEM --> INC
  INC --> BG
  INC --> EVP
  EVP --> NORM

  class DAB,STFT,WIN,MEL,MFCC,SPEC,ONS,TGM,CHR,KEY,TON,RMS,EMB,CL,CLAP,TR,ZS,NORM,COS,KNN,ANN,FUS,EVAL,HTTP,RL,IDEM,SSRF,FAPI,CFG,LOG,MOCK,BG,ING,THR,INC,REL,ORM,ALE,IDX,TRGM,PGV,UPS,TXD,ADV,EVP,FPP,BP,CACHE,DCK,MSB,HF,CI internal-link;
```

## The data pipeline, mapped to concepts
```mermaid
flowchart LR
  A[iTunes RSS / search] -->|HTTP and REST · Rate Limiting| B[Preview download]
  B -->|Safe Downloads and SSRF| C[Temp audio file]
  C -->|Digital Audio Basics · Audio Windowing and Aggregation| D[librosa features]
  C -->|CLAP · Zero-shot Classification| E[CLAP embedding + genre]
  D & E -->|Ingestion Pipelines and Failure Handling · Upserts and ON CONFLICT · Transaction Design · pgvector| F[(Postgres)]
  F -->|Feature Normalisation| G[In-memory matrix]
  G -->|Cosine Similarity · kNN · Late Fusion of Feature Groups| H[Recommendations]
  H -->|FastAPI Internals| I[API → React UI]
```

## All concepts (index)
| Concept | Track | Task note | Status | Links out |
|---|---|---|---|---|
| [[How the system works]] | Start here | [[Task 00 - Docs and repo bootstrap\|0]] | ✅ written | 10 |
| [[Audio Windowing and Aggregation]] | Audio & signal | [[Task 04 - librosa feature extraction\|4]] | ✅ written | 4 |
| [[Chroma]] | Audio & signal | [[Task 04 - librosa feature extraction\|4]] | ✅ written | 4 |
| [[Digital Audio Basics]] | Audio & signal | [[Task 04 - librosa feature extraction\|4]] | ✅ written | 4 |
| [[Fourier Transform and STFT]] | Audio & signal | [[Task 04 - librosa feature extraction\|4]] | ✅ written | 5 |
| [[Key Estimation]] | Audio & signal | [[Task 04 - librosa feature extraction\|4]] | ✅ written | 3 |
| [[MFCC]] | Audio & signal | [[Task 04 - librosa feature extraction\|4]] | ✅ written | 4 |
| [[Mel Scale and Mel Spectrogram]] | Audio & signal | [[Task 04 - librosa feature extraction\|4]] | ✅ written | 5 |
| [[RMS Energy]] | Audio & signal | [[Task 04 - librosa feature extraction\|4]] | ✅ written | 2 |
| [[Spectral Features]] | Audio & signal | [[Task 04 - librosa feature extraction\|4]] | ✅ written | 3 |
| [[Tempo and Onsets]] | Audio & signal | [[Task 04 - librosa feature extraction\|4]] | ✅ written | 4 |
| [[Tempogram]] | Audio & signal | [[Task 04 - librosa feature extraction\|4]] | ✅ written | 2 |
| [[Tonnetz]] | Audio & signal | [[Task 04 - librosa feature extraction\|4]] | ✅ written | 3 |
| [[CLAP]] | Deep learning | [[Task 05 - CLAP embeddings and zero-shot genre\|5]] | ✅ written | 6 |
| [[Contrastive Learning]] | Deep learning | [[Task 05 - CLAP embeddings and zero-shot genre\|5]] | ✅ written | 5 |
| [[Embeddings]] | Deep learning | [[Task 05 - CLAP embeddings and zero-shot genre\|5]] | ✅ written | 6 |
| [[Transformers and HTSAT]] | Deep learning | [[Task 05 - CLAP embeddings and zero-shot genre\|5]] | ✅ written | 5 |
| [[Zero-shot Classification]] | Deep learning | [[Task 05 - CLAP embeddings and zero-shot genre\|5]] | ✅ written | 6 |
| [[Cosine Similarity]] | Similarity & eval | [[Task 08 - Similarity engine\|8]] | ✅ written | 6 |
| [[Feature Normalisation]] | Similarity & eval | [[Task 08 - Similarity engine\|8]] | ✅ written | 6 |
| [[Late Fusion of Feature Groups]] | Similarity & eval | [[Task 08 - Similarity engine\|8]] | ✅ written | 7 |
| [[kNN]] | Similarity & eval | [[Task 08 - Similarity engine\|8]] | ✅ written | 7 |
| [[Exact vs Approximate Nearest Neighbour Search]] | Similarity & eval | [[Task 08 - Similarity engine\|8]] | ✅ written | 8 |
| [[Evaluating Recommenders]] | Similarity & eval | [[Task 12 - Evaluation and README\|12]] | 📌 planned | 3 |
| [[Configuration and Secrets]] | Backend | [[Task 01 - Backend skeleton\|1]] | ✅ written | 5 |
| [[FastAPI Internals]] | Backend | [[Task 01 - Backend skeleton\|1]] | ✅ written | 6 |
| [[Structured Logging]] | Backend | [[Task 01 - Backend skeleton\|1]] | ✅ written | 4 |
| [[HTTP and REST]] | Backend | [[Task 03 - iTunes client\|3]] | ✅ written | 5 |
| [[Idempotency]] | Backend | [[Task 03 - iTunes client\|3]] | ✅ written | 8 |
| [[Rate Limiting]] | Backend | [[Task 03 - iTunes client\|3]] | ✅ written | 5 |
| [[Safe Downloads and SSRF]] | Backend | [[Task 03 - iTunes client\|3]] | ✅ written | 4 |
| [[Testing with Mocks]] | Backend | [[Task 03 - iTunes client\|3]] | ✅ written | 4 |
| [[Ingestion Pipelines and Failure Handling]] | Backend | [[Task 06 - Ingestion pipeline\|6]] | ✅ written | 8 |
| [[Background Jobs and Schedulers]] | Backend | [[Task 07 - Worker and cron\|7]] | ✅ written | 6 |
| [[Threads, the GIL and Parallel IO]] | Backend | [[Task 07 - Worker and cron\|7]] | ✅ written | 6 |
| [[Incremental Crawling]] | Backend | [[Task 08b - Catalog growth and retention\|8b]] | ✅ written | 6 |
| [[Backpressure and Load Shedding]] | Backend | [[Task 09 - API endpoints\|9]] | ✅ written | 5 |
| [[Caching (TTL and LRU)]] | Backend | [[Task 09 - API endpoints\|9]] | ✅ written | 5 |
| [[Alembic Migrations]] | Databases | [[Task 02 - Database schema\|2]] | ✅ written | 5 |
| [[Fuzzy Search with pg_trgm]] | Databases | [[Task 02 - Database schema\|2]] | ✅ written | 3 |
| [[Indexes and Query Plans]] | Databases | [[Task 02 - Database schema\|2]] | ✅ written | 5 |
| [[Relational Modelling]] | Databases | [[Task 02 - Database schema\|2]] | ✅ written | 7 |
| [[SQLAlchemy ORM]] | Databases | [[Task 02 - Database schema\|2]] | ✅ written | 6 |
| [[pgvector]] | Databases | [[Task 02 - Database schema\|2]] | ✅ written | 6 |
| [[Transaction Design]] | Databases | [[Task 06 - Ingestion pipeline\|6]] | ✅ written | 6 |
| [[Upserts and ON CONFLICT]] | Databases | [[Task 06 - Ingestion pipeline\|6]] | ✅ written | 6 |
| [[Advisory Locks]] | Databases | [[Task 07 - Worker and cron\|7]] | ✅ written | 5 |
| [[Eviction Policies (LRU)]] | Databases | [[Task 08b - Catalog growth and retention\|8b]] | ✅ written | 6 |
| [[Floating-Point Precision]] | Databases | [[Task 08c - Half-precision CLAP storage\|8c]] | ✅ written | 5 |
| [[CI with GitHub Actions]] | Shipping | [[Task 01 - Backend skeleton\|1]] | ✅ written | 5 |
| [[Docker Compose for Local Dev]] | Shipping | [[Task 01 - Backend skeleton\|1]] | ✅ written | 3 |
| [[Deploying on Hugging Face Spaces]] | Shipping | [[Task 11 - Containerise and deploy\|11]] | 📌 planned | 4 |
| [[Docker and Multi-stage Builds]] | Shipping | [[Task 11 - Containerise and deploy\|11]] | 📌 planned | 3 |

## Keeping this map current
When a task lands: flip the note's frontmatter `status: planned` → `written`, write it in depth, change its header line from `📌 Planned for:` to `📒 Learned in:`, and update the counts above. New concepts start from `templates/Concept Template.md`, go in the track's folder under `concepts/` (`00 Start here` … `06 Shipping`), and get frontmatter (`tags`, `track`, `task`, `status`), an **Exercise**, a **Connects to** section (always last), a row in this table and a node in the diagram. The task's own story (decisions, errors) goes in its note in `tasks/` (see [[Task Log]]).
