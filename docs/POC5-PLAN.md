# POC 5 Plan — Neighborhood graph in Streamlit

Parent plan: `PLAN.md`. Prior: `POC4-PLAN.md` (queries verified). Log results in `PROGRESS.md`.

## Goal
Show a **readable, responsive** picture of the graph around a chosen node: pick a standard, see its neighbors (children, aligned standards, supporting components, aligned lessons/activities), colored by entity type, with a hard cap so it can never become unrenderable.

**Pass criteria (all must hold):**
1. A Streamlit app (`pocs/poc5/app.py`) lets the user pick a standard (jurisdiction → subject → grade → standard, via the POC 4 Q1 query) and renders its neighborhood.
2. **Cap is honest:** shown + hidden == true neighbor count for every relationship type; the UI says "showing 100 of 686" when truncated. Default cap 100 nodes, max 200.
3. **Readable:** at 50, 100 and 200 nodes, entity types are distinguishable (color **and** shape, with a legend), edges show direction and type, labels are short with full text in a hover tooltip, and the layout settles (physics stops) instead of jittering.
4. **Fast:** neighborhood query median < 300 ms; Streamlit rerun to rendered graph < 2 s at 200 nodes.
5. **Edge cases handled, not crashing:** a node with no neighbors, the highest-degree node (`HSF-IF.B.4`, degree 686), a LearningComponent (supports standards across many jurisdictions), a curriculum node (Lesson/Activity), and nodes with null names.
6. A **library decision** is recorded with evidence (pyvis vs streamlit-agraph, see bake-off).

## Starting state (checked 2026-11-11)
- `streamlit` 1.67.0, `pyvis` 0.3.2 and `streamlit-agraph` 0.0.45 all resolve for Python 3.15 in the venv (`pip install --dry-run`); not installed or imported yet.
- Degree: median 1, p99 32, max 686. So most nodes are easy; a few need the cap.
- 13 entity types, 33 relationship patterns (see `docs/PROGRESS.md`). Grouping nodes often have no `name`/`statementCode`.

## Design decisions
| Topic | Decision | Why |
|---|---|---|
| Neighborhood size | 1 hop by default; optional 2nd hop (smaller per-node cap). Default cap 100 nodes, max 200. | Keeps the picture legible; POC 4 showed most nodes have few neighbors. |
| Truncation | Cap **per relationship type and direction** (e.g. ≤ 25 each), then overall; show per-type "shown/total" counts | A single hub shouldn't hide every other relationship type; the user always knows what is missing. |
| Node lookup | UI always knows the node's label; build the query with a **validated label allowlist** (13 labels) | `MATCH (n {identifier: $id})` without a label has no index and scans all nodes. |
| Edges between shown nodes | Second query by `elementId(n) IN $ids` | So triangles (e.g. parent–child–sibling) appear, not just a star. |
| Color + shape | Fixed palette per label, plus shape per category (standards = dot, framework/grouping = square, learning component = diamond, curriculum = triangle, misconception/construct = hexagon) | Never rely on color alone; the dataviz skill's color-blind-safe guidance applies. |
| Labels | `statementCode` → `name` → first 40 chars of `description` → label name; full text in tooltip (with jurisdiction for standards) | Codes repeat across 26+ jurisdictions, so jurisdiction must be visible. |
| Layout | Force layout that **stabilizes then stops physics** for neighborhoods; hierarchical left→right for progression subgraphs (POC 4 Q3) | Avoids jitter; progression reads naturally as levels. |
| Interaction | Hover = tooltip. Click = re-center on that node (needs a click event back to Python). | Click-to-navigate is the main reason for the bake-off. |
| Code layout | `pocs/poc5/graph_queries.py` (queries, cap logic, labels/colors), `pocs/poc5/app.py` (UI), `pocs/poc5/test_graph_queries.py` (checks). | Keep logic testable outside Streamlit; POC 6 reuses `graph_queries.py`. |
| Dependencies | Add to venv and record in `requirements.txt` (pinned) | Reproducible setup. |

## Library bake-off (step 4)
Render the same 100-node neighborhood with both and compare:
| Criterion | pyvis (vis-network in an iframe via `components.html`) | streamlit-agraph |
|---|---|---|
| Click returns node id to Python | No (needs a workaround) | Yes (its main feature) |
| Styling control (shape, color, arrow, tooltip) | High | Medium |
| Works on Streamlit 1.67 / Python 3.15 | to test | to test (package is old, 0.0.45) |
| Render time at 200 nodes | measure | measure |
| Layout control (physics stop, hierarchical) | High | Medium |

**Decision rule:** if streamlit-agraph works on this stack and gives click events, prefer it. If not, use pyvis for the picture and a neighbor `selectbox` / table for navigation. (Fallback if both disappoint: a small Cytoscape.js component — out of scope for POC 5.)

## Steps
1. Install `streamlit pyvis streamlit-agraph` in `.venv`; confirm imports on Python 3.15; write `requirements.txt` (pinned).
2. `graph_queries.py`: neighborhood query (per-type cap, total cap, counts), edges-among-nodes query, label/tooltip helpers, palette/shapes. Validate labels against the allowlist.
3. `test_graph_queries.py`: known-answer tests — neighbors of Wyoming SL.2.3 (children, supporting components = 30, alignment), `shown + hidden == total` per type, the degree-686 node respects the cap, empty-neighbor node returns an empty graph, unsafe label rejected, query latency.
4. Bake-off: tiny pyvis page and tiny agraph page on the same data; record the table above.
5. `app.py`: picker (Q1) → neighborhood graph → legend → "showing N of M" per type → neighbor list; re-center on click or via selection.
6. Run headless tests with Streamlit's `AppTest` (no crash on each edge case); start the app for real and check it in the browser (screenshots if the browser tool is available; otherwise ask the user to confirm visually).
7. Measure rerun-to-render time at 50/100/200 nodes; record the layout-stabilization behavior.
8. Record the library decision and findings in `PROGRESS.md`; tick POC 5; commit.

## Risks and fallbacks
- **Hairball at 200 nodes.** Lower default cap, per-type caps, hide edge labels until hover, optional hide of low-value types.
- **Hub nodes (686 neighbors).** Per-type cap + honest counts; "expand more of this type" is a stretch goal.
- **Python 3.15 package problems at import time** (resolution passed, runtime not tested). Fallback: Python 3.13 via `brew install python@3.13` and recreate `.venv`.
- **streamlit-agraph is old/unmaintained.** Treat as a candidate, not a given; pyvis fallback in the decision rule.
- **iframe sizing / dark mode** for pyvis HTML. Set explicit height; test both themes.
- **Verification gap:** I can run tests headless, but judging "readable" is visual. Plan to capture screenshots and/or ask the user to review them.
- **Streamlit reruns re-query on every interaction.** Cache query results with `st.cache_data` keyed by node + cap.

## Out of scope
The full dashboard shell (counts, search box, filters, detail panel — POC 6), progression viewer UI polish, authentication, deployment.

## Time estimate
2–3 hours.
