# POC 3 Plan — Import the Knowledge Graph into Neo4j

Parent plan: `PLAN.md`. Prior: `POC2-PLAN.md` (Neo4j running). Log results in `PROGRESS.md`.

## Goal
Load the **full open graph** (v1.17.0: 315,434 nodes, 551,058 relationships) into the running Neo4j, with counts that match the source files exactly.

**Pass criteria (all must hold):**
1. Node count per label in Neo4j == `pocs/poc1/results.txt`.
2. Relationship count per type == `results.txt`; per (source label, type, target label) pattern also matches.
3. Re-running the loader does not duplicate anything (idempotent).
4. Spot checks: a known standard, its children, and the learning components that `supports` it come back correctly in Cypher.
5. Total load time recorded (expect minutes, not hours).

## Facts the design relies on (from POC 1)
- Every node has exactly one label and a globally unique `identifier` (0 duplicates).
- Relationship endpoints `source_identifier` / `target_identifier` always match a node `identifier` (0 dangling). Ignore the `sourceEntityKey` / `targetEntityKey` hints.
- Every property value is a string (5.5M values checked).
- 13 labels, 12 relationship types, 33 (source, type, target) patterns.
- Relationships carry bulky repeated properties (`description`, `attributionStatement`, `license`, ...) on all 551k edges.

## Design decisions
| Topic | Decision | Why |
|---|---|---|
| Wipe vs merge | `MERGE` on `identifier` for nodes; relationships created per pattern after a `MATCH`-based dedupe (`MERGE` on rel `identifier`) | Idempotent re-runs without wiping. |
| Constraints | `CREATE CONSTRAINT ... FOR (n:Label) REQUIRE n.identifier IS UNIQUE` for all 13 labels, **before** loading | Gives the lookup index that makes relationship loading fast. |
| Batching | 5,000 rows per `UNWIND` transaction, streaming the JSONL (no full file in memory) | Keeps memory flat; 1 GB of files. |
| Order | constraints → nodes (grouped by label) → relationships (grouped by source label, type, target label) | Relationship types can't be query parameters, so one query per pattern (33). Label-specific `MATCH` uses the uniqueness index. |
| Node properties | Keep all properties as-is | Needed for the detail panel (POC 6) and attribution. |
| `gradeLevel` and other JSON-array strings | Parse strings that look like `["1","2"]` into real string lists | Makes grade filters simple (`'1' IN n.gradeLevel`). Everything else stays a string (booleans like `"false"` stay strings for fidelity). |
| Relationship properties | Keep `identifier`, `dateCreated`, `dateModified`, `author`; **drop** `sourceEntity`, `sourceEntityKey`, `targetEntity`, `targetEntityKey`, `relationshipType`, `provider`, `license`, `attributionStatement`, `description` | These repeat the same text on every edge, bloat the store, and are derivable from the node or relationship type. Attribution still lives on nodes. Easy to reverse (a flag in the loader). |
| Search index | Add a full-text index on `name`/`description` after the load (for POC 6 search) | Cheap to build once data is in. |
| Memory | Start with POC 2 settings (heap 1G/2G, page cache 1G); raise only if the import is slow or OOMs | Don't tune before measuring. |

## Steps
1. Make sure the container is up: `docker compose up -d`; load `.env`.
2. Write `pocs/poc3/import_kg.py`: reads the JSONL, groups and batches as above, prints progress and a timing summary. Password from the environment.
3. Dry run on the first 10,000 nodes and their relationships into a throwaway state to check mapping (then wipe with `MATCH (n) DETACH DELETE n`).
4. Full run: constraints → nodes → relationships. Record time per phase.
5. Write `pocs/poc3/verify_counts.py`: queries Neo4j for counts by label, relationship type and pattern, and diffs them against the source files. Exit non-zero on any mismatch.
6. Re-run the loader once to prove idempotency; re-run `verify_counts.py`.
7. Run the spot-check Cypher queries; save the outputs.
8. Add the full-text index; update `PROGRESS.md`, tick POC 3, commit.

## Risks and fallbacks
- **Slow relationship load (e.g. 10+ min):** confirm the constraints exist and `PROFILE` shows `NodeUniqueIndexSeek`; if not, fix the label in the `MATCH`. Raise page cache.
- **Out of memory:** lower batch size to 1,000 and/or raise heap in `docker-compose.yml`.
- **Transaction timeouts / deadlocks:** keep a single writer (no parallel threads) for this POC.
- **Count mismatch:** `verify_counts.py` prints exactly which pattern differs; most likely cause is a MATCH miss on label, not a data problem (POC 1 showed 0 dangling).
- **Bad parse of array-like strings:** only convert when `json.loads` succeeds and every item is a string; otherwise keep the original string.
- **Re-import after changing the mapping:** wipe the database (`MATCH (n) DETACH DELETE n`) or delete `neo4j/data` with the container stopped.

## Out of scope
Queries beyond spot checks (POC 4), visualization (POC 5), dashboard (POC 6), performance tuning beyond fixing a failure.

## Time estimate
1.5–3 hours including writing and debugging the loader. The load itself should take a few minutes.
