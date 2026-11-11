# Progress

Running log for the Learning Commons KG → Neo4j dashboard. Plan: `PLAN.md`. Newest entries first.

## Current state
POC 1 (data access) PASSED. Data v1.17.0 is downloaded to `data/v1.17.0/` (~1 GB). Neo4j not started yet; no import code yet.

## POC checklist
- [x] 1. Data access (download JSONL, count by type) — passed 2026-11-11
- [ ] 2. Neo4j up (Docker, Python connect)
- [ ] 3. Import (one subset, counts match)
- [ ] 4. Query (3 Cypher queries)
- [ ] 5. Visualize (neighborhood graph in Streamlit)
- [ ] 6. Dashboard shell (counts, search, filter, detail panel)

## Next steps
- [ ] Check Docker is installed (`docker --version`); else Neo4j Desktop / Aura free
- [ ] POC 2: start Neo4j 5, connect from Python
- [ ] Decide first import slice (see "Findings" for sizes)

## Findings from POC 1
- Download is open, no login: `https://cdn.learningcommons.org/knowledge-graph/v1.17.0/exports/{nodes,relationships}.jsonl` (367 MB + 626 MB). Gated datasets are NOT included.
- **315,434 nodes, 551,058 relationships**; 0 duplicate ids, 0 dangling relationship endpoints. (`wc -l` shows one fewer of each: no trailing newline.)
- Export is already graph-shaped: nodes have `labels[]`, `identifier`, `properties{}`; relationships have `label`, `source_identifier`, `target_identifier`, `source_labels[]`, `target_labels[]`. A generic loader maps almost 1:1 to Neo4j.
- Node labels (count): StandardsFrameworkItem 276,818; LearningComponent 10,731; Activity 8,173; Misconception 8,117; Assessment 4,516; Lesson 2,550; Construct 2,258; MasteryThreshold 1,022; LessonGrouping 764; StandardsFramework 266; GuidanceFrameworkItem 198; Course 18; GuidanceFramework 3.
- Relationship types (count): hasChild 277,622; supports 154,124; hasEducationalAlignment 52,807; hasStandardAlignment 28,271; hinders 19,294; hasPart 15,944; hasMasteryThreshold 1,022; buildsTowards 757; hasReference 472; relatesTo 284; hasDependency 269; mutuallyExclusiveWith 192.
- **Progression/prerequisite** data lives in `(StandardsFrameworkItem)-[buildsTowards]->(StandardsFrameworkItem)` (757 edges) and `hasDependency` between LessonGrouping (269). POC 4's path query should use these.
- Properties are all strings (e.g. `gradeLevel` is a JSON-encoded string like `"[\"1\"]"`, booleans are `"false"`) — parse on import if filtering by grade.

## Gotchas / blockers
- **Join key varies**: relationships carry `sourceEntityKey`/`targetEntityKey` (`identifier` vs `caseIdentifierUUID`), but `source_identifier`/`target_identifier` all resolve to a node `identifier` (0 dangling). Import on `identifier`; ignore the key hints.
- StandardsFrameworkItem is 88% of nodes (mostly hasChild hierarchy) — a full-graph render is out; every view is a filtered neighborhood.
- No official Neo4j loader — we write our own.
- `data/` is ~1 GB; not a git repo yet, add `data/` to `.gitignore` if it becomes one.

## Session history
### 2026-11-11 — ECC installed project-scope
- `claude plugin marketplace add ./ECC --scope project` + `claude plugin install ecc@ecc --scope project`. Wrote `.claude/settings.json` (extraKnownMarketplaces → local `ECC/`, enabledPlugins ecc@ecc).
- `ECC/` must stay (it is the marketplace source). 2 userConfig options unset.

### 2026-11-11 — POC 2 planning
- Wrote `docs/POC2-PLAN.md`. Checked env: Docker CLI 29.5.2 installed but daemon not running; Python 3.15.2 with no `neo4j` driver; ports 7474/7687 free.
- Not started yet: waiting on user OK to launch Docker Desktop.

### 2026-11-11 — POC 1: data access
- Found download URLs in docs (local-files page). Downloaded v1.17.0 to `data/v1.17.0/`.
- Wrote `pocs/poc1/count_types.py` (run: `python3 -I pocs/poc1/count_types.py data/v1.17.0`); output saved in `pocs/poc1/results.txt`.
- Result: schema matches docs, integrity clean. POC 1 passed.

### 2026-11-11 — Setup and planning
- Cloned ECC into `ECC/` (download only, not installed); removed the global ECC plugin/marketplace.
- Researched KG docs (JSONL entities + relationships, CC BY-4.0).
- Wrote `docs/PLAN.md` and this file.
