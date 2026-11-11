# POC 2 Plan — Neo4j up and reachable from Python

Parent plan: `PLAN.md`. Log results in `PROGRESS.md`.

## Goal
A local Neo4j 5 instance, running in Docker, with data that survives restarts, reachable from Python. This is the base that POC 3 (import) loads into.

**Pass criteria (all must hold):**
1. Neo4j container is running and Neo4j Browser opens at http://localhost:7474.
2. A Python script connects over Bolt (`bolt://localhost:7687`) and runs `RETURN 1`.
3. APOC is available (used for faster/easier import and later queries).
4. A node written, then the container restarted, is still there (volume persists).

## Starting state (checked 2026-11-11)
- Docker CLI 29.5.2 installed; **daemon is NOT running** (Docker Desktop not started).
- Python 3.15.2; `neo4j` driver **not installed**.
- Ports 7474 / 7687 free. Java present (not needed for the Docker route).

## Decisions
| Choice | Pick | Why |
|---|---|---|
| Image | `neo4j:5-community` | Free, enough for 315k nodes / 551k rels. Pin the major version, not `latest`. |
| Plugins | `NEO4J_PLUGINS='["apoc"]'` | Auto-installs APOC at first start. |
| Persistence | bind mount `./neo4j/data` | Survives container removal; easy to wipe and reimport. |
| Memory | heap 1G initial / 2G max, page cache 1G | Comfortable for this size on a laptop; raise for POC 3 if import is slow. |
| Auth | local password in `.env` (git-ignored), never committed | Neo4j requires one; keep it out of docs and logs. |
| Python env | `venv` in `.venv/`, install `neo4j` | Keeps the system Python clean. |
| Run method | `docker compose` (`docker-compose.yml` at repo root) | One-command up/down, config in a file. |

## Steps
1. **Start Docker Desktop** (`open -a Docker`), wait until `docker info` succeeds. *(Needs the user's OK: launches an app.)*
2. **Create files:** `docker-compose.yml`, `.env` (password; not printed in chat), `.gitignore` (`.env`, `neo4j/`, `data/`, `.venv/`).
3. **Pull and start:** `docker compose up -d`; watch `docker compose logs` until "Started".
4. **Browser check:** open http://localhost:7474, log in as `neo4j`.
5. **Python env:** `python3 -m venv .venv`, `.venv/bin/pip install neo4j`.
6. **Connect script:** `pocs/poc2/connect_test.py` reads the password from the environment, runs `RETURN 1`, `CALL apoc.version()`, writes a `:Poc2Check` node and reads it back.
7. **Persistence test:** `docker compose restart`, rerun the script's read, confirm the node is still there; then delete the check node.
8. **Record** results and any gotchas in `PROGRESS.md`; tick POC 2.

## Risks and fallbacks
- **Docker daemon won't start / Docker Desktop missing:** fall back to Neo4j Desktop or a free Aura instance (Aura free has node/rel limits, 200k nodes / 400k rels, so it is too small for the full graph; fine only for a subset).
- **Apple Silicon image issues:** `neo4j:5-community` is multi-arch; if pulls misbehave, check `docker info` for the architecture.
- **APOC doesn't load:** check logs for plugin download errors (needs internet on first start); fallback is to mount the APOC jar manually or skip APOC and use plain Cypher + Python batching.
- **Port clash:** change host ports in the compose file and the script's URI.
- **Python 3.15 driver compatibility:** 3.15 is very new. If `neo4j` fails to install or import, use Python 3.12/3.13 via `brew install python@3.13`.

## Out of scope
Importing data, constraints/indexes, the dashboard. Those start in POC 3.

## Time estimate
10–20 minutes if Docker starts cleanly.
