# Learning Commons Knowledge Graph Visualization

A quick MVP for exploring the open [Learning Commons Knowledge Graph](https://learningcommons.org) (v1.17.0) in Neo4j. It has a Streamlit app that draws the neighborhood of any academic standard: its parents, children, supporting learning components, cross-state alignments and learning progressions.

The graph has about 315k nodes and 551k relationships across 13 node types. It covers standards frameworks, learning components, curriculum, misconceptions and more. The data is open and needs no login or API key.

Status: POCs 1–5 are done (data access, Neo4j, import, queries, neighborhood graph). POC 6, a dashboard shell with counts, search and filters, is next. Plans and the progress log are in `docs/`.

## What runs where

| Piece | Where it runs |
|---|---|
| Neo4j 5 + APOC | Docker (`docker compose`) |
| Import scripts and the Streamlit app | Your machine, in a Python virtualenv (not containerized) |
| Data (about 1 GB of JSONL) | Local `data/` folder (git-ignored) |

Only the database is containerized. The app and scripts run on the host and connect to Neo4j on `localhost:7687`.

## Requirements

- Docker (with Compose)
- Python 3.10+
- About 1 GB of disk for the downloads, plus more for the Neo4j volume
- About 3 GB of free RAM for Neo4j (the heap and page cache are set in `docker-compose.yml`)

## Setup

```bash
# 1. Python environment
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 2. Database password (the .env file is git-ignored)
echo "NEO4J_PASSWORD=choose-a-password" > .env

# 3. Download the open data (no login)
mkdir -p data/v1.17.0
curl -L -o data/v1.17.0/nodes.jsonl \
  https://cdn.learningcommons.org/knowledge-graph/v1.17.0/exports/nodes.jsonl
curl -L -o data/v1.17.0/relationships.jsonl \
  https://cdn.learningcommons.org/knowledge-graph/v1.17.0/exports/relationships.jsonl

# 4. Start Neo4j
docker compose up -d        # Browser: http://localhost:7474 (user: neo4j)

# 5. Load the graph (idempotent; add --wipe to start over)
set -a; . ./.env; set +a
.venv/bin/python pocs/poc3/import_kg.py
.venv/bin/python pocs/poc3/verify_counts.py   # expects 315,434 nodes / 551,058 relationships
```

## Run the app

```bash
set -a; . ./.env; set +a
.venv/bin/streamlit run pocs/poc5/app.py
```

Open http://localhost:8501.

1. Pick a jurisdiction, subject and grade in the sidebar. Sort by "Most connected" to find interesting standards.
2. The graph shows the 1-hop neighborhood. Color and shape encode the node type. The bold outline marks the focus node.
3. If a node has more links than the caps allow, the app tells you how many were hidden. Raise the caps in the sidebar, or re-center on a neighbor.
4. Use "Jump to a neighbor" to navigate and "Back" to return.
5. Pages are shareable by URL: `?label=StandardsFrameworkItem&id=<identifier>&cap=50&per=10`.

## Tests

With Neo4j up and `.env` loaded:

```bash
.venv/bin/python pocs/poc4/run_queries.py
.venv/bin/python pocs/poc5/test_graph_queries.py
.venv/bin/python pocs/poc5/test_app.py
```

## Layout

```
docs/      PLAN.md, POC*-PLAN.md, PROGRESS.md
pocs/poc1  count node/relationship types from the raw export
pocs/poc2  Neo4j connection check
pocs/poc3  import_kg.py (loader), verify_counts.py
pocs/poc4  queries.cypher (browse, supporting components, progression) + tests
pocs/poc5  Streamlit neighborhood graph (app.py, graph_queries.py, graph_render.py)
data/      downloaded JSONL (git-ignored)
neo4j/     database volume (git-ignored)
```

## Notes

- Progression edges (`buildsTowards`) exist only between Multi-State (Common Core) math standards. State standards reach them through `hasStandardAlignment`.
- Standard codes repeat across jurisdictions, so the app selects by `identifier`, not by code.
- `ECC/` and `.claude/` are Claude Code tooling and are not needed to run the project.
- Data is from Learning Commons. Check their license and attribution terms before redistributing.
