# Progress

Running log for the Learning Commons KG → Neo4j dashboard. Plan: `PLAN.md`. Newest entries first.

## Current state
POCs 1–4 PASSED (queries in `pocs/poc4/queries.cypher`, all ≤ 20 ms). Neo4j 5.26.33 + APOC runs in Docker (`kg-neo4j`) holding the **full v1.17.0 graph** (315,434 nodes, 551,058 relationships, 549 MB), verified against the source files. Loader: `pocs/poc3/import_kg.py`; verifier: `pocs/poc3/verify_counts.py`.

## POC checklist
- [x] 1. Data access (download JSONL, count by type) — passed 2026-11-11
- [x] 2. Neo4j up (Docker, Python connect) — passed 2026-11-11
- [x] 3. Import (full graph, counts match) — passed 2026-11-11
- [x] 4. Query (3 Cypher queries) — passed 2026-11-11 (46/46)
- [x] 5. Visualize (neighborhood graph in Streamlit)
- [ ] 6. Dashboard shell (counts, search, filter, detail panel)

## Next steps
- [ ] Write `docs/POC6-PLAN.md`, then build POC 6 (dashboard shell: counts, kg_search, filters, detail panel, progression viewer, attribution footer)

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
### 2026-11-11 — POC 5 build + results
- Built `pocs/poc5/` (app.py, graph_queries.py, graph_render.py). Tests: 49/49 queries, 22/22 app (AppTest). Browser screenshots in `pocs/poc5/screenshots/`.
- Warm render ~0.6 s; cold first load ~6.8 s. Readable by type at 33 and 57 neighbors; at ~100 labels are small but shapes/colors distinguish types.
- Bake-off: agraph renders (shapes/colors OK) but labels overlap, no fit/freeze control (screenshot 09); click-to-recenter NOT verified in a real browser (cross-origin iframe). Decision per plan rule: **pyvis default + selectbox/Re-center navigation**; agraph kept as an optional renderer.
- Not reviewed: 200-neighbor hub screenshots (06-08); dark-theme white canvas accepted.

### 2026-11-11 — POC 5 planning
- Wrote `docs/POC5-PLAN.md`: neighborhood graph in Streamlit; honest per-type caps (shown + hidden == true count), color+shape by entity type, pyvis vs streamlit-agraph bake-off with a decision rule (agraph if it works and gives click events, else pyvis + selectbox).
- Checked: `streamlit` 1.67.0, `pyvis` 0.3.2, `streamlit-agraph` 0.0.45 resolve on Python 3.15 (`pip install --dry-run`); not installed/imported yet.
- Not started: waiting for go-ahead to install and build.

### 2026-11-11 — POC 4: queries (PASSED, 46/46 checks)
- Wrote `pocs/poc4/queries.cypher` (Q1 browse/count, Q2 count/components/reverse + `Find_standard` helper, Q3 anchors/progression/shortest) and `pocs/poc4/run_queries.py` (known-answer tests, independent JSONL cross-checks, 10-run latency, PROFILE). Output: `pocs/poc4/results.txt`. Run: `set -a; . ./.env; set +a; .venv/bin/python pocs/poc4/run_queries.py`.
- Created 3 range indexes: `idx_framework_jur_subj` (StandardsFramework: jurisdiction, academicSubject), `idx_item_jurisdiction`, `idx_item_code` — all ONLINE. (Only needed for lookups; Q1 anchors on frameworks.)
- Correctness: Wyoming SL.2.3 → 30 components (rows == count); Mississippi 8.F.4 and Wyoming 8.F.F.4.B both anchor to CCSS 8.F.B.4 and reach HSS-ID.C.7; ELA standard → anchors but none in progression; Q1 Wyoming ELA grade 2 = **103**, equal to the independent count from `nodes.jsonl`; Q3 subgraphs and shortest-path hops equal an independent BFS over `relationships.jsonl`.
- **Bug found by the cross-check:** `apoc.path.subgraphAll` returns *every* relationship between the collected nodes (e.g. `relatesTo`: 8 extra edges), not just the traversed type. Fixed by filtering edges to `type(r) = 'buildsTowards'` in Q3.
- Latency (median / max, warm): all queries ≤ 20 ms median; worst case Q1 on the largest framework (Arkansas Science, 5,542 items, no grade filter) 19.6 / 20.7 ms; no `AllNodesScan` anywhere. Node cap verified: depth 12 with `node_cap=50` returns exactly 50.
- Findings for the UI:
  - From CCSS 8.F.B.4 the progression only goes forward 1 hop but **backward 10 hops (90 nodes ≥3 hops)** — long chains are mostly prerequisites. Show both directions; default depth 3.
  - A component can support standards across many jurisdictions (one example: 13 standards in 13 jurisdictions).
  - Wyoming math has 2 frameworks (Adopted 366 standards vs 1,198 incl. a retired 2018 one) → default the UI to `status = 'Adopted'`.
  - Q1 excludes 2,299 items with no `normalizedStatementType`.
  - Two-step Q3 (anchors, then progression) lets the UI say "no progression data" for ELA/science/social studies.

### 2026-11-11 — POC 4 planning
- Wrote `docs/POC4-PLAN.md`. Explored the loaded graph to ground it:
  - `buildsTowards` (757 edges) exists only between **Multi-State (Common Core) math** items; paths multiply fast (757 → 18,850 at depth 6, chains up to 12) → return subgraphs with depth/node caps, not paths.
  - `hasStandardAlignment` (28,271) links state items (48 jurisdictions, 26,615 items) → 704 Multi-State items. So state standard → CCSS → progression is a 2-hop route; 15,223 state items reach it (e.g. Mississippi 8.F.4 → 8.F.B.4 → HSS-ID.C.7).
  - Only ~15% of standards (29,531 / 191,696) have supporting LearningComponents.
  - Hierarchy depth 1–8; grouping nodes often have no `name`/`statementCode`.
- Not started: waiting for go-ahead to write `queries.cypher` + `run_queries.py`.

### 2026-11-11 — POC 3 planning
- Committed POC 2 as `3c3607f`. Wrote `docs/POC3-PLAN.md` (full-graph import; constraints first, per-pattern relationship loads, slim relationship properties, idempotent MERGE).
- Checked property names; all values are strings (5.5M checked), so no nested-value problems.
- Wrote `pocs/poc3/import_kg.py` (idempotent loader: constraints → nodes by label → relationships by pattern → full-text index `kg_search`; flags `--limit --batch --wipe --keep-rel-props --no-fulltext`) and `pocs/poc3/verify_counts.py` (diffs Neo4j vs files per label and per rel pattern; exits non-zero on mismatch). Both compile; NOT run against Neo4j yet.
- Dry run 1 (`--limit 10000`): nodes OK (constraints, `gradeLevel` → list `['1']`, booleans stay strings, full-text index created) but **0 relationships** — the first 10k nodes are all Activity/Assessment and their targets weren't loaded. Not a real test of relationships.
- Added `--sample-stride N` (every Nth relationship + first 3 per pattern, plus the nodes they touch). Dry run 2 (`--wipe --sample-stride 100`): **10,217 nodes, 5,605 relationships, all 33 patterns present**, 6.6 s total; relationship props slimmed to `identifier/dateCreated/dateModified/author`; spot check `LearningComponent -[supports]-> SL.2.3` returns correctly.
- Fixed: POC 1 shows 33 relationship patterns, not 36 (corrected in `POC3-PLAN.md`); wipe query updated to `CALL (n) {…}` (deprecation warning).
- (Retracted: an earlier note about a 1,299-child "supernode" was wrong — that came from grouping by a null `statementCode`. See full-graph degree stats below.)

### 2026-11-11 — POC 3: full import (PASSED)
- `import_kg.py --wipe` on the full v1.17.0 data: **315,434 nodes in 22 s, 551,058 relationships in 20 s, total 42 s** (log: `pocs/poc3/import_log.txt`).
- `verify_counts.py`: **PASS** — every label and all 33 relationship patterns match the files (`pocs/poc3/verify_result.txt`).
- Idempotency: re-ran the loader without `--wipe` (29 s) → counts unchanged, PASS again (`verify_result_rerun.txt`).
- Spot checks (`pocs/poc3/spot_checks.txt`): `kg_search` full-text index ONLINE 100%; 13 constraints; search "fractions" returns Activities; `buildsTowards` returns cross-grade pairs (e.g. 8.F.B.4 → HSS-ID.C.7); Wyoming SL.2.3 has 30 supporting LearningComponents.
- Degree stats: median 1, p99 32, **max 686** (`HSF-IF.B.4`) — no extreme supernodes; top nodes are high-school math standards. Neighborhood views should still cap at ~50–100 neighbors.
- Finding: the same `statementCode` appears in many jurisdictions (SL.2.3: 31 copies, 26 jurisdictions) — search/UI must show jurisdiction to disambiguate.
- Database size on disk: 549 MB. Re-running the loader is safe; `--wipe` for a clean reload.

### 2026-11-11 — POC 2: Neo4j up (PASSED)
- Launched Docker Desktop (29.9.2, aarch64). Created `docker-compose.yml` (neo4j:5-community, APOC, heap 1G/2G, pagecache 1G, data in `./neo4j/data`), `.env` (random `NEO4J_PASSWORD`, git-ignored, chmod 600), `.venv` with `neo4j` driver 6.4.1 (works on Python 3.15).
- `pocs/poc2/connect_test.py write|read|clean` — Bolt connect OK, `RETURN 1`, Neo4j 5.26.33, APOC 5.26.33, wrote a `:Poc2Check` node.
- `docker compose restart neo4j` → node still present (persistence OK); check node deleted.
- Browser endpoint http://localhost:7474 returns HTTP 200 (checked with curl, not opened visually).
- Run it: `docker compose up -d`; `set -a; . ./.env; set +a` before using the Python scripts. Stop: `docker compose down` (data stays in `neo4j/data`).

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
