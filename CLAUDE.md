# LearningCommonsVisualization

Project directory (currently empty — no source files yet). Hand-written guidance (architecture, commands, gotchas) goes here, above the progress markers.

<!-- PROGRESS:START -->
## Progress log

### Current state
Goal: Neo4j + Streamlit MVP dashboard for the Learning Commons Knowledge Graph. Plan in `docs/PLAN.md`, detailed log in `docs/PROGRESS.md` (user asked for that file). POC 1 (data access) passed: v1.17.0 JSONL in `data/v1.17.0/` (315k nodes, 551k rels). Next: POC 2 (Neo4j in Docker). ECC is installed project-scope only (`.claude/settings.json`; marketplace source is the local `ECC/` clone, so don't delete `ECC/`). Global ECC install was removed. Run `/reload-plugins` or restart to activate; 2 ECC userConfig options still unset (`/plugin configure ecc@ecc`).

### Next steps
- [ ] POC 2: Neo4j up, then POC 3 import (see `docs/PLAN.md`)

### Gotchas / blockers
- Import on node `identifier`; relationship `*EntityKey` hints vary but endpoints all resolve (see `docs/PROGRESS.md`).
- ECC hooks (GateGuard) may still fire in-session until plugins reload.

### Session history (newest first)
#### 2026-11-11 — Planning + POC 1
- Wrote `docs/PLAN.md`, `docs/PROGRESS.md`; downloaded data; `pocs/poc1/count_types.py` run, results in `pocs/poc1/results.txt`.
- Removed ECC plugin/marketplace; cloned ECC repo into `ECC/`.

#### 2026-11-11 20:30 — Plugin marketplace setup (session "manage-plugins")
- Ran `/plugin` with a combined add+install string → clone error (bad URL path).
- Re-ran `/plugin marketplace add https://github.com/affaan-m/ECC` → "Successfully added marketplace: ecc".
- `/reload-plugins` → 1 plugin · 412 skills · 78 agents · 27 hooks · 1 plugin MCP server.
- No project files were changed.
<!-- PROGRESS:END -->
