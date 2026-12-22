# LearningCommonsVisualization

Project directory (currently empty — no source files yet). Hand-written guidance (architecture, commands, gotchas) goes here, above the progress markers.

<!-- PROGRESS:START -->
## Progress log

### Current state
Goal: Neo4j + Streamlit MVP dashboard for the Learning Commons Knowledge Graph. Plan in `docs/PLAN.md`, detailed log in `docs/PROGRESS.md` (user asked for that file). POC 1 (data access) passed: v1.17.0 JSONL in `data/v1.17.0/` (315k nodes, 551k rels). POC 2 passed: Neo4j 5.26 + APOC running via `docker compose up -d` (password in git-ignored `.env`; `set -a; . ./.env; set +a` before Python scripts; `.venv` has the `neo4j` driver). POC 3 passed: full graph loaded (315,434 nodes / 551,058 rels) and verified; `python pocs/poc3/import_kg.py [--wipe]` reloads, `verify_counts.py` checks. POC 4 passed (46/46): the three dashboard queries live in `pocs/poc4/queries.cypher`, tested by `pocs/poc4/run_queries.py`; gotcha: `apoc.path.subgraphAll` returns all relationship types between nodes, filter edges by type. POC 5 built (Streamlit neighborhood graph, `pocs/poc5/`: `app.py`, `graph_queries.py`, `graph_render.py`; tests `test_graph_queries.py` 49/49 and `test_app.py` 22/22, results in `test_*results.txt`, browser screenshots in `pocs/poc5/screenshots/`). App features: "Most connected" entity sort, edge names default off, "links between neighbors" checkbox, URL deep-links `cap`/`per` for reproducible captures. README.md committed (82396fa). POC 5 done and committed; bake-off decision: pyvis default + selectbox navigation (agraph optional, click unverified). ECC is installed project-scope only (`.claude/settings.json`; marketplace source is the local `ECC/` clone, so don't delete `ECC/`). Global ECC install was removed. Run `/reload-plugins` or restart to activate; 2 ECC userConfig options still unset (`/plugin configure ecc@ecc`).

### Next steps
- [ ] Restart Streamlit on :8501 (`.venv/bin/streamlit run pocs/poc5/app.py`), try click-to-recenter + Depth 2, then decide whether to commit (Depth 2 + `kg_click/` + screenshots 10/11 + `docker-compose.yml` auth change + `AGENTS.md` are all UNCOMMITTED)
- [ ] Review the 2-hop "Depth" option in the browser and decide on defaults (2nd-hop per neighbor = 3, total cap 150)
- [ ] Write `docs/POC6-PLAN.md`, then build POC 6 (dashboard shell)
- [ ] (optional) review 200-neighbor hub screenshots `06-08_hub_cap200*.png`

### Gotchas / blockers
- Import on node `identifier`; relationship `*EntityKey` hints vary but endpoints all resolve (see `docs/PROGRESS.md`).
- ECC hooks (GateGuard) may still fire in-session until plugins reload.
- Neo4j auth was disabled via `docker-compose.yml` (uncommitted, 2026-11-12) after a rate-limit lockout; don't expose port 7474/7687 beyond localhost. Commit or revert that change deliberately.

- Parallel batched Edits timed out in the safety classifier; apply edits one at a time.
- Visual verification (real browser screenshots) is part of "done" for UI work.
- Sanitization: `</script>` in node text is covered by an explicit test.

### Session history (newest first)
#### 2026-12-22 — Descriptive node labels
- `graph_queries.py`: `TYPE_NAMES`, `type_name()`, `summary()`, multi-line `node_label()` (type + code, name/description, state); `compact` label used for 2nd-hop or >40 nodes. `app.py`: readable heading + full description, `HEIGHT` 760. `graph_render.py`: more spacing. Tests 62/62, 22/22; `screenshots/12_descriptive_labels.png`. Committed with click-to-recenter, Depth 2 and compose change on branch `graph-explorer-ux`, pushed; not yet merged to `main`. `AGENTS.md` left untracked. Minor overlap remains on busy graphs.
#### 2026-11-12 — Click a node to re-center (pyvis)
- Goal: clicking a node in the graph opens that node. `st.iframe` can't talk to Python and its sandbox blocks `top.location` navigation (tried: SecurityError), so added a bidirectional Streamlit component `pocs/poc5/kg_click/index.html` (no build step; hand-rolled component protocol; embeds the pyvis HTML in an inner iframe via srcdoc).
- `graph_render.to_pyvis_html(..., navigate=True)` injects `window.KG_NAV` (eid -> [label, identifier], center excluded, `<` escaped) and a vis `click` handler that `postMessage`s `{kgNav}` to the component. `app.py` calls `kg_click(html=..., height=..., key="kg_click")`; the returned `{label, identifier, nonce}` is checked against the `LABELS` allowlist and a `last_click` nonce, then `go()` + `st.rerun()`. ← Back works.
- Also: sliders/depth now use session-state keys (`w_cap`, `w_per`, `w_depth`, `w_sec`) seeded once from the URL, and the URL is rewritten with `cap/per/depth/sec`. (First attempt used URL-derived slider defaults and made sliders snap back; test_app caught it.)
- Verified in a real browser (scripted canvas click, then Back): `screenshots/11_click_to_recenter.png`. Tests: `test_graph_queries.py` 62/62, `test_app.py` 22/22.
- Gotcha: the long-running Streamlit on :8501 served stale `graph_render` code after edits; restart it (`.venv/bin/streamlit run pocs/poc5/app.py`) rather than trusting hot reload. agraph renderer is unchanged (still its own click-to-recenter).

#### 2026-11-12 — 2-hop "Depth" option (parent / child / grandchild)
- User asked for a view beyond 1 hop. Added `depth=1|2` to `graph_queries.neighborhood()` (also `second_per_parent`, `second_node_cap`): per shown neighbor it pulls up to N more nodes via `CALL (a) { ... LIMIT $per_parent }`, excluding the center and other hop-1 nodes. Nodes now carry `hop` (0/1/2), hop-2 edges carry `hop: 2`, result has `second_count`; hop-1 groups/caps are unchanged.
- `graph_render.py`: hop-2 nodes are smaller with dotted borders, lighter edges, extra legend line. `app.py`: sidebar "Depth" radio + "Max 2nd-hop nodes per neighbor" slider, 4th metric, URL params `depth` / `sec`.
- Note: the graph is undirected 1-hop, so "2 hops" means neighbors-of-neighbors (the parent's other children appear as hop 2), not strict hasChild-only descent. A directed parent/child/grandchild mode was not built.
- Tests: `test_graph_queries.py` 58/58 (9 new Depth checks), `test_app.py` 22/22. Screenshot `pocs/poc5/screenshots/10_depth2_hub_cap50.png` (shows a New Jersey standard; my stray keypress changed the sidebar, not the intended hub).
- Gotcha: GateGuard hook blocks the first Edit/Bash per file; give the requested facts and retry. In a parallel batch only the blocked edit fails, so check which edits applied.

#### 2026-11-12 — Run Docker, disable Neo4j auth, view dashboard
- User asked to run docker; after the user updated the password, Neo4j returned `AuthenticationRateLimit` (too many bad logins). User then asked to drop authentication, so `docker-compose.yml` was edited (uncommitted; presumably `NEO4J_AUTH=none`, diff not re-verified). Then asked to view the dashboard (Streamlit app in `pocs/poc5/`).
- Consequence: `.env` password / `NEO4J_PASSWORD` is likely no longer needed locally; Neo4j must be recreated (`docker compose up -d --force-recreate`) for the auth change to apply. Python scripts that pass auth may need to tolerate none.
- Transcript was too large to read in full; outcome of launching the dashboard not confirmed.

#### 2026-11-11 — README + run instructions
- Added `README.md` (project overview, how to run; explained what is/isn't containerized: only Neo4j runs in Docker, Streamlit app runs from `.venv`), committed as 82396fa. User also had the Neo4j password reset and the app run.
- A later `/plugin` session (c9e6950b) was an empty command; no changes.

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
