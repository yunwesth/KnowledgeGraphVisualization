# Learning Commons Knowledge Graph → Neo4j Dashboard (MVP Plan)

Goal: visualize the Learning Commons Knowledge Graph in Neo4j with a quick MVP dashboard.
Status of this plan: based on public docs only; no data downloaded yet. Track work in `PROGRESS.md`.

## What the data is
- **Format:** JSONL (UTF-8), one file of entities and one of relationships. Rows join on UUIDs. Versions <= v1.2.0 were CSV; docs list v1.11.0 as current.
- **Content:** academic standards (1EdTech CASE), learning components, learning progressions, curriculum, instructional guidance.
- **License:** CC BY-4.0 — attribute on the dashboard.
- **Neo4j:** no official loader found. The GitHub repo reportedly has import scripts/sample queries for other targets, so we write our own Neo4j import.
- **Access:** some docs pages are gated. Verify download links work first (support@learningcommons.org for access).

## Stack
- **Database:** Neo4j 5 Community in Docker (Neo4j Browser included).
- **Loader:** Python script, JSONL → Neo4j in batches via `UNWIND`.
- **Dashboard:** Streamlit + `neo4j` driver + `pyvis` or `streamlit-agraph`. Move to React later if the MVP sticks.

## POCs (each is a go/no-go gate)
1. **Data access** — download entities + relationships files; count rows by entity and relationship type. Pass: files download and schema matches docs.
2. **Neo4j up** — `docker run neo4j:5`, connect from Python. Pass: trivial query works.
3. **Import** — load one subset first (e.g. one state's standards + linked learning components). Uniqueness constraints on `id`; entity type → node label; relationship type → edge type; batch load. Pass: node/edge counts match the files.
4. **Query** — three Cypher queries: standards under a grade/domain; learning components behind a standard; prerequisite/progression path. Pass: sensible results in ~1–2 s.
5. **Visualize** — render a 50–200 node neighborhood around a chosen standard in Streamlit, colored by entity type. Pass: readable and responsive. Main risk: full graph won't render, so every view is a filtered neighborhood.
6. **Dashboard shell** — counts by type, search box that jumps to a node, filter by framework/grade, detail panel for selected node.

## MVP scope
In: overview counts by type; search → neighborhood graph; progression/prerequisite path viewer; attribution footer.
Out (for now): curriculum data, auth, full-graph render, REST/MCP APIs.

## Open questions
- Which slice first: state standards, learning components, or progressions?
- Is Docker available? (Else Neo4j Desktop or Aura free.)
- Dashboard = exploration tool, or summary stats?

## Sources
- https://docs.learningcommons.org/knowledge-graph/
- https://docs.learningcommons.org/knowledge-graph/getting-started/download-the-data
- https://docs.learningcommons.org/knowledge-graph/using-knowledge-graph/local-files.md
- https://github.com/learning-commons-org/knowledge-graph
- https://docs.learningcommons.org/knowledge-graph/entity-and-relationship-reference/academic-standards
- https://edsurge.com/news/learning-commons-launches-open-ai-platform-for-k-12-edtech
