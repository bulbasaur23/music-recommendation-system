---
tags: [concept, track/database]
track: database
task: 2
status: written
---
# Fuzzy Search with pg_trgm

> Track 5: Databases · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 2 (index `ix_tracks_search_trgm`); used by search in Task 9
> 📒 Learned in: [[Task 02 - Database schema]]

## Problem
A user types `blinding lihgts weekend`. `WHERE title = …` and even `ILIKE '%…%'` find nothing, because of the typos and the extra words.

## Trigrams
Split text into overlapping 3-character chunks (padded with spaces):
```
"light" → {"  l", " li", "lig", "igh", "ght", "ht "}
"lihgt" → {"  l", " li", "lih", "ihg", "hgt", "gt "}
```
**Similarity** = |shared trigrams| / |all distinct trigrams in both| (the Jaccard index). A typo only breaks the few trigrams around it, so most survive and the similarity stays high.

```sql
SELECT similarity('blinding lights the weeknd', 'blinding lihgts weekend');  -- 0.500 (measured)
SELECT similarity('bohemian rhapsody queen',    'blinding lihgts weekend');  -- 0.021 (a different song)
SELECT * FROM tracks
ORDER BY similarity(lower(title || ' ' || artist), 'blinding lihgts weekend') DESC
LIMIT 5;
```

## The GIN index
**GIN** (Generalized Inverted Index) works like a book's index: *trigram → rows that contain it*. With `gin_trgm_ops`, Postgres can use it for `%` (similarity above a threshold), `ILIKE` and `~` queries, without scanning every row.

Our index is an **expression index** on `lower(title || ' ' || artist)`. A query must use *the same expression* for the index to apply. (Sorting by `similarity()` alone still scans every row; at our catalog size that's fine, and Task 9 can add a `%` filter to use the index.)

## Why not a search engine (Elasticsearch, Meilisearch)?
One more service to run and pay for. pg_trgm is built into Postgres and Supabase, and it's good enough for title/artist lookup. *Choose boring technology until it hurts.*

## Exercise
`SELECT show_trgm('lights');` shows the trigram set. Then compare `similarity('queen bohemian', 'bohemian rhapsody queen')` with `word_similarity(...)`. Which is better for partial queries?

## Connects to
- [[Indexes and Query Plans]]
- [[Relational Modelling]]
- [[HTTP and REST]]
