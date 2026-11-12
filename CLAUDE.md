# LearningCommonsVisualization

Project directory (currently empty — no source files yet). Hand-written guidance (architecture, commands, gotchas) goes here, above the progress markers.

<!-- PROGRESS:START -->
## Progress log

### Current state
Goal: Neo4j + Streamlit MVP dashboard for the Learning Commons Knowledge Graph. Plan in `docs/PLAN.md`, detailed log in `docs/PROGRESS.md` (user asked for that file). POC 1 (data access) passed: v1.17.0 JSONL in `data/v1.17.0/` (315k nodes, 551k rels). POC 2 passed: Neo4j 5.26 + APOC running via `docker compose up -d` (password in git-ignored `.env`; `set -a; . ./.env; set +a` before Python scripts; `.venv` has the `neo4j` driver). POC 3 passed: full graph loaded (315,434 nodes / 551,058 rels) and verified; `python pocs/poc3/import_kg.py [--wipe]` reloads, `verify_counts.py` checks. POC 4 passed (46/46): the three dashboard queries live in `pocs/poc4/queries.cypher`, tested by `pocs/poc4/run_queries.py`; gotcha: `apoc.path.subgraphAll` returns all relationship types between nodes, filter edges by type. POC 5 built (Streamlit neighborhood graph, `pocs/poc5/`: `app.py`, `graph_queries.py`, `graph_render.py`; tests `test_graph_queries.py` 49/49 and `test_app.py` 22/22, results in `test_*results.txt`, browser screenshots in `pocs/poc5/screenshots/`). App features: "Most connected" entity sort, edge names default off, "links between neighbors" checkbox, URL deep-links `cap`/`per` for reproducible captures. POC 5 done and committed; bake-off decision: pyvis default + selectbox navigation (agraph optional, click unverified). ECC is installed project-scope only (`.claude/settings.json`; marketplace source is the local `ECC/` clone, so don't delete `ECC/`). Global ECC install was removed. Run `/reload-plugins` or restart to activate; 2 ECC userConfig options still unset (`/plugin configure ecc@ecc`).

### Next steps
- [ ] Write `docs/POC6-PLAN.md`, then build POC 6 (dashboard shell)
- [ ] (optional) review 200-neighbor hub screenshots `06-08_hub_cap200*.png`

### Gotchas / blockers
- Import on node `identifier`; relationship `*EntityKey` hints vary but endpoints all resolve (see `docs/PROGRESS.md`).
- ECC hooks (GateGuard) may still fire in-session until plugins reload.

- Parallel batched Edits timed out in the safety classifier; apply edits one at a time.
- Visual verification (real browser screenshots) is part of "done" for UI work.
- Sanitization: `</script>` in node text is covered by an explicit test.

### Session history (newest first)
#### 2026-11-11 — POC 5 bake-off + commit
- agraph vs pyvis compared; chose pyvis. Marked POC 5 done in docs/PROGRESS.md; committed POC 5.

#### 2026-11-11 — POC 5 Streamlit neighborhood graph
- Built/tuned POC 5 app in `pocs/poc5/`; fixed `</script>` sanitization test; added cached degree lookup, `st.iframe`, "Most connected" sort, edge labels off by default, neighbor-link checkbox, `cap`/`per` URL params.
- Compared neighbor caps on Multi-State hub (686 rels); 57-neighbor layout clean. Tests: 49/49 queries, 22/22 app.
- Not done: 200-cap review, PROGRESS.md update, commit.

#### 2026-11-11 — Planning + POC 1
- Wrote `docs/PLAN.md`, `docs/PROGRESS.md`; downloaded data; `pocs/poc1/count_types.py` run, results in `pocs/poc1/results.txt`.
- Removed ECC plugin/marketplace; cloned ECC repo into `ECC/`.

#### 2026-11-11 20:30 — Plugin marketplace setup (session "manage-plugins")
- Ran `/plugin` with a combined add+install string → clone error (bad URL path).
- Re-ran `/plugin marketplace add https://github.com/affaan-m/ECC` → "Successfully added marketplace: ecc".
- `/reload-plugins` → 1 plugin · 412 skills · 78 agents · 27 hooks · 1 plugin MCP server.
- No project files were changed.
<!-- PROGRESS:END -->
