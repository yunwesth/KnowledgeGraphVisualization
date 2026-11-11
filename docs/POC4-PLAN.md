# POC 4 Plan — Three core Cypher queries

Parent plan: `PLAN.md`. Prior: `POC3-PLAN.md` (full graph loaded and verified). Log results in `PROGRESS.md`.

## Goal
Prove the graph answers the three questions the dashboard needs, **correctly** and **fast**, before any UI exists:

1. **Standards by framework / grade / domain** — browse and filter standards.
2. **Learning components behind a standard** — what skills support it.
3. **Progression / prerequisite path** — what a standard builds on and builds toward.

**Pass criteria (all must hold):**
1. Each query has a parameterized version in `pocs/poc4/queries.cypher`, run by `pocs/poc4/run_queries.py`.
2. Every query passes its **known-answer tests** (below), including at least one cross-checked against the raw JSONL (not just "looks plausible").
3. Warm latency: median < 500 ms and worst < 2 s over 10 runs per query, on the test inputs.
4. No query does an unbounded all-nodes scan or enumerates unbounded paths (checked with `PROFILE`).
5. Every query has a hard cap (`LIMIT` / depth) so a UI can never request an unrenderable result.

## What the data looks like (checked 2026-11-11)
- **Hierarchy:** `StandardsFramework -hasChild-> ... -hasChild-> StandardsFrameworkItem`, depth 1–8 (most leaves at depth 4–5). Typical chain: Framework → Grade Level → Strand → Cluster → Standard. Grouping nodes often have **no `name`/`statementCode`**; label them from `description` / `statementType`.
- **Item types:** `normalizedStatementType` is `Standard` (≈162k with the "Standard" label at the leaf) or `Standard Grouping` (Cluster, Grade Level, Strand, ...). `statementType` is the state's own word (Standard, Component, Performance Expectation, ...).
- **Frameworks:** 266, across Social Studies 69, ELA 66, Math 61, Science 60, small others. Largest: Arkansas Science (5,542 items), Georgia ELA (4,831).
- **Grades:** `gradeLevel` is a list (`['2']`, `['9','10','11','12']`), includes `PK` and `K`.
- **Codes are not unique:** SL.2.3 exists 31 times across 26 jurisdictions → always filter by jurisdiction or framework.
- **Supporting components:** only ~15% of standards (29,531 of 191,696) have a `supports` edge. "No components" is a normal, expected answer.
- **Progression data is narrow and special:**
  - `buildsTowards` (757 edges) exists **only between "Multi-State" (Common Core) math items**.
  - `hasStandardAlignment` (28,271 edges) links **state items → Multi-State items** (48 jurisdictions, 26,615 items → 704 Common Core items).
  - So a state standard reaches the progression in two hops: `state -hasStandardAlignment-> CCSS -buildsTowards*-> CCSS`. 15,223 state items reach it that way; example: Mississippi 8.F.4 → 8.F.B.4 → HSS-ID.C.7.
  - Paths multiply fast (757 one-hop → 18,850 six-hop, chains up to length 12), so we return the **subgraph** (distinct nodes/edges) with a depth cap, never enumerated paths.

## Query designs
**Q1 — Browse standards.** Inputs: `jurisdiction`, `subject`, optional `grade`, optional ancestor text (domain/strand), `limit`.
- Anchor on `StandardsFramework` by `jurisdiction` + `academicSubject`, traverse `hasChild*` to leaves with `normalizedStatementType = 'Standard'`, filter `$grade IN s.gradeLevel`, return code, description, grade, and the ancestor chain (domain/strand/cluster labels).
- Add range indexes on `StandardsFramework(jurisdiction, academicSubject)` and `StandardsFrameworkItem(jurisdiction)` (list-membership on `gradeLevel` can't be indexed, so grade is filtered after anchoring).

**Q2 — Components behind a standard.** Input: standard `identifier` (UI picks the exact one, since codes repeat).
- `(lc:LearningComponent)-[:supports]->(s)` plus each component's `hasMasteryThreshold` and any `Misconception`/`Construct` link if present. Also the reverse (a component → every standard it supports, across jurisdictions).
- Return counts with the rows so the UI can say "30 components" vs "none".

**Q3 — Progression path.** Input: standard `identifier` and depth (default 3, max 6).
- Resolve to anchor(s): itself if Multi-State, else its `hasStandardAlignment` targets.
- Expand `buildsTowards` **backward** (prerequisites) and **forward** (builds toward) to the depth cap using `apoc.path.subgraphAll` (distinct nodes + edges, relationship filter `buildsTowards>` / `<buildsTowards`, `maxLevel`, `limit`).
- Also `shortestPath` between two chosen standards.
- If a standard has no route into the progression, return an explicit "no progression data" result (expected for non-math and most non-aligned items).

## Known-answer tests
| Query | Input | Expected |
|---|---|---|
| Q2 | Wyoming `SL.2.3` (the copy with components) | 30 supporting LearningComponents (seen in POC 3) |
| Q2 | a standard with no supports edge | 0 rows, no error |
| Q3 | Mississippi `8.F.4` | anchors to `8.F.B.4`; forward set includes `HSS-ID.C.7` |
| Q3 | Wyoming `8.F.F.4.B` | same anchor `8.F.B.4` and same forward target `HSS-ID.C.7` |
| Q3 | any ELA standard | explicit "no progression" (buildsTowards is math-only) |
| Q3 | depth 12 on a Multi-State item | stays within the node cap, returns in < 2 s |
| Q1 | Wyoming, ELA, grade `2` | result count **equals an independent count from `nodes.jsonl`** (items with that jurisdiction/subject whose `gradeLevel` contains `2` and normalized type `Standard`) |

## Steps
1. Add the indexes; record time and `SHOW INDEXES` state (all `ONLINE`).
2. Write `pocs/poc4/queries.cypher` (Q1–Q3, parameterized) and `pocs/poc4/run_queries.py` (executes the test table, asserts the expected values, times 10 runs each, prints `PROFILE` db-hit totals).
3. Write the independent JSONL cross-check for Q1 inside `run_queries.py` (same pass/fail output).
4. Run; fix queries that miss a test or the latency budget. Save output to `pocs/poc4/results.txt`.
5. Re-run `PROFILE` on anything slow; adjust indexes or anchoring.
6. Record findings and the final queries' shapes in `PROGRESS.md`; tick POC 4; commit.

## Risks and fallbacks
- **Variable-length hierarchy traversal is slow** for large frameworks (Arkansas Science, 5.5k items). Fallback: anchor on a precomputed ancestor property or store `frameworkId` on each item during import (cheap to add to the loader).
- **Path explosion in Q3.** Mitigation: subgraph (distinct) semantics, depth cap, node cap; never `RETURN p` over `*` paths.
- **Grouping nodes have no readable name.** Fallback: label from `statementType` + truncated `description`; confirm with a sample before building the UI.
- **Many standards have no components / no progression.** Not a bug; the UI needs good empty states. Report these coverage numbers in the findings.
- **`apoc.path.subgraphAll` availability / behavior.** APOC 5.26 is installed (POC 2). Fallback: plain Cypher `buildsTowards*1..N` with `DISTINCT`.
- **Ambiguous codes** (same code in many states) → always select by `identifier`, never by code alone, outside of tests.

## Out of scope
UI, caching, authentication, and any change to the import (unless the hierarchy-anchor fallback is needed).

## Time estimate
1–2 hours.
