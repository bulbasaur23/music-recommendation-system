---
tags: [hub]
---
# Home

> The entry point of the vault. Start with [[STATUS]] if you want to know *where the project is*, and with [[How the system works]] if you want to know *what it is*.

## Hubs
| Note | Answers |
|---|---|
| [[STATUS]] | Where are we? What's next? Every decision, dated. How to run. |
| [[Task Log]] | What happened in each task: built, concepts, decision logic, errors and fixes |
| [[Concept Map]] | Every concept, how they connect, index with status |
| [[MENTOR]] | In what order to learn the concepts; external resources |
| [[PROJECT_IDEA]] | The idea, goals and scope |
| [[ENGINEERING_GUIDE]] | The standards the code follows, and why |
| [[specs/2026-12-10-music-recsys-design\|Design spec]] | The approved design |

## Folder layout
```
obsidian-vault/
├─ Home.md · STATUS.md · Task Log.md · Concept Map.md · MENTOR.md · PROJECT_IDEA.md · ENGINEERING_GUIDE.md   ← hubs (#hub)
├─ tasks/          Task 00 … Task 12: one note per task (#task)
├─ concepts/       one note per concept (#concept), grouped by learning track
│  ├─ 00 Start here      ├─ 01 Audio          ├─ 02 Deep learning   ├─ 03 Similarity
│  ├─ 04 Backend         ├─ 05 Databases      └─ 06 Shipping
├─ specs/          design documents
└─ templates/      Task Template · Concept Template (not part of the graph)
```

## Note types and their structure
| Type | Frontmatter | Sections (in order) |
|---|---|---|
| **Hub** | `tags: [hub]` | free-form, links outward |
| **Task** | `tags: [task]`, `task`, `status`, `date`, `commits`, `tests` | Goal · What was built · Concepts · Decisions and their logic · Errors and problems faced · Verification · Connects to |
| **Concept** | `tags: [concept, track/<track>]`, `track`, `task`, `status` | header line (track, hubs, task note) · explanation (intuition → maths → our code → pitfalls) · Exercise · Connects to (always last) |

## Navigating the graph
- **Graph view** (`Ctrl+G`): colours follow tracks; task notes have their own colour. Each concept is linked from the task that introduced it.
- **Local graph** (`Ctrl+P` → "Open local graph"): a note's neighbourhood. On a task note it shows every concept that task used.
- **Backlinks pane:** on a concept note it shows every task that relied on it.

## Connects to
- [[STATUS]]
- [[Task Log]]
- [[Concept Map]]
- [[MENTOR]]
- [[PROJECT_IDEA]]
- [[ENGINEERING_GUIDE]]
- [[How the system works]]
