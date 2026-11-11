"""POC 3: load the Learning Commons Knowledge Graph JSONL into Neo4j.

Idempotent: nodes MERGE on `identifier`; relationships MERGE on their own
`identifier`. Order: constraints -> nodes (by label) -> relationships (by
source label / type / target label) -> optional full-text index.

Usage (password comes from the environment, never argv):
  set -a; . ./.env; set +a
  .venv/bin/python pocs/poc3/import_kg.py --limit 10000      # dry run
  .venv/bin/python pocs/poc3/import_kg.py --wipe             # clean full load
  .venv/bin/python pocs/poc3/import_kg.py                    # (re-)run, idempotent

Options:
  --data DIR          directory with nodes.jsonl / relationships.jsonl
  --limit N           only the first N nodes, and relationships between them
  --sample-stride N   dry run covering every pattern: every Nth relationship
                      (plus the first 3 per pattern) and the nodes they touch
  --batch N           rows per transaction (default 5000)
  --keep-rel-props    keep the bulky repeated relationship properties
  --wipe              delete ALL nodes/relationships in the database first
  --no-fulltext       skip the full-text search index
"""
import argparse
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

from neo4j import GraphDatabase

NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")

# Relationship properties worth keeping; the rest repeat the same text on
# every edge (description, attributionStatement, license, *Entity*, ...).
KEEP_REL_PROPS = {"identifier", "dateCreated", "dateModified", "author"}

PROGRESS_EVERY = 50_000


def ident(name):
    """Validate a label / relationship type before putting it in Cypher."""
    if not NAME_RE.match(name):
        raise ValueError(f"unsafe or unexpected name: {name!r}")
    return f"`{name}`"


def convert_props(props):
    """Turn JSON-array strings like '["1","2"]' into real string lists."""
    out = {}
    for k, v in props.items():
        if isinstance(v, str) and v.startswith("[") and v.endswith("]"):
            try:
                parsed = json.loads(v)
            except ValueError:
                parsed = None
            if isinstance(parsed, list) and all(isinstance(x, str) for x in parsed):
                v = parsed
        out[k] = v
    return out


def run_write(session, query, rows):
    session.execute_write(lambda tx: tx.run(query, rows=rows).consume())


def wipe(driver):
    print("wiping database ...", flush=True)
    t = time.time()
    with driver.session() as s:
        s.run(
            "MATCH (n) CALL (n) { DETACH DELETE n } IN TRANSACTIONS OF 10000 ROWS"
        ).consume()
    print(f"  wiped in {time.time() - t:.1f}s")


def ensure_constraint(session, label):
    session.run(
        f"CREATE CONSTRAINT {ident('uniq_' + label)} IF NOT EXISTS "
        f"FOR (n:{ident(label)}) REQUIRE n.identifier IS UNIQUE"
    ).consume()


def plan_sample(path, stride):
    """Pick every `stride`-th relationship, plus the first 3 of each pattern,
    and return (relationship identifiers, endpoint node identifiers)."""
    rel_ids, node_ids = set(), set()
    first_seen = Counter()
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f):
            r = json.loads(line)
            pattern = (r["source_labels"][0], r["label"], r["target_labels"][0])
            first_seen[pattern] += 1
            if i % stride == 0 or first_seen[pattern] <= 3:
                rel_ids.add(r["identifier"])
                node_ids.add(r["source_identifier"])
                node_ids.add(r["target_identifier"])
    print(
        f"sample plan: {len(rel_ids):,} relationships, {len(node_ids):,} nodes, "
        f"{len(first_seen)} patterns"
    )
    return rel_ids, node_ids


def load_nodes(driver, path, batch, limit, node_filter=None):
    t = time.time()
    buffers = defaultdict(list)
    known = set()
    counts = Counter()
    loaded_ids = set() if (limit or node_filter is not None) else None
    total = 0

    def flush(session, label):
        rows = buffers[label]
        if not rows:
            return
        run_write(
            session,
            f"UNWIND $rows AS row MERGE (n:{ident(label)} {{identifier: row.id}}) "
            f"SET n += row.props",
            rows,
        )
        counts[label] += len(rows)
        buffers[label] = []

    with driver.session() as s, open(path, encoding="utf-8") as f:
        for i, line in enumerate(f):
            if limit and i >= limit:
                break
            r = json.loads(line)
            if node_filter is not None and r["identifier"] not in node_filter:
                continue
            if len(r["labels"]) != 1:
                raise ValueError(f"expected exactly one label, got {r['labels']}")
            label = r["labels"][0]
            if label not in known:
                ensure_constraint(s, label)
                known.add(label)
            buffers[label].append(
                {"id": r["identifier"], "props": convert_props(r["properties"])}
            )
            if loaded_ids is not None:
                loaded_ids.add(r["identifier"])
            total += 1
            if len(buffers[label]) >= batch:
                flush(s, label)
            if total % PROGRESS_EVERY == 0:
                print(f"  nodes: {total:,} read ({time.time() - t:.0f}s)", flush=True)
        for label in list(buffers):
            flush(s, label)

    print(f"nodes done: {sum(counts.values()):,} in {time.time() - t:.1f}s")
    for label, n in counts.most_common():
        print(f"  {n:>8}  {label}")
    return loaded_ids


def load_relationships(driver, path, batch, loaded_ids, keep_all_props, rel_filter=None):
    t = time.time()
    buffers = defaultdict(list)
    counts = Counter()
    skipped = 0
    total = 0

    def flush(session, pattern):
        rows = buffers[pattern]
        if not rows:
            return
        src, rel, tgt = pattern
        run_write(
            session,
            f"UNWIND $rows AS row "
            f"MATCH (a:{ident(src)} {{identifier: row.s}}) "
            f"MATCH (b:{ident(tgt)} {{identifier: row.t}}) "
            f"MERGE (a)-[r:{ident(rel)} {{identifier: row.id}}]->(b) "
            f"SET r += row.props",
            rows,
        )
        counts[pattern] += len(rows)
        buffers[pattern] = []

    with driver.session() as s, open(path, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if rel_filter is not None and r["identifier"] not in rel_filter:
                skipped += 1
                continue
            if loaded_ids is not None and (
                r["source_identifier"] not in loaded_ids
                or r["target_identifier"] not in loaded_ids
            ):
                skipped += 1
                continue
            if len(r["source_labels"]) != 1 or len(r["target_labels"]) != 1:
                raise ValueError(f"unexpected endpoint labels in {r['identifier']}")
            pattern = (r["source_labels"][0], r["label"], r["target_labels"][0])
            props = r["properties"]
            if not keep_all_props:
                props = {k: v for k, v in props.items() if k in KEEP_REL_PROPS}
            buffers[pattern].append(
                {
                    "id": r["identifier"],
                    "s": r["source_identifier"],
                    "t": r["target_identifier"],
                    "props": convert_props(props),
                }
            )
            total += 1
            if len(buffers[pattern]) >= batch:
                flush(s, pattern)
            if total % PROGRESS_EVERY == 0:
                print(f"  rels: {total:,} read ({time.time() - t:.0f}s)", flush=True)
        for pattern in list(buffers):
            flush(s, pattern)

    print(
        f"relationships done: {sum(counts.values()):,} in {time.time() - t:.1f}s"
        + (f" (skipped {skipped:,} outside --limit)" if skipped else "")
    )
    return counts


def create_fulltext(driver, labels):
    t = time.time()
    label_expr = "|".join(ident(l) for l in sorted(labels))
    with driver.session() as s:
        s.run(
            f"CREATE FULLTEXT INDEX kg_search IF NOT EXISTS "
            f"FOR (n:{label_expr}) ON EACH [n.name, n.description]"
        ).consume()
    print(f"full-text index kg_search ensured in {time.time() - t:.1f}s")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/v1.17.0")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument(
        "--sample-stride",
        type=int,
        default=0,
        help="dry run: every Nth relationship (+ first 3 per pattern) and their nodes",
    )
    ap.add_argument("--batch", type=int, default=5000)
    ap.add_argument("--keep-rel-props", action="store_true")
    ap.add_argument("--wipe", action="store_true")
    ap.add_argument("--no-fulltext", action="store_true")
    args = ap.parse_args()

    data = Path(args.data)
    uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
    user = os.environ.get("NEO4J_USER", "neo4j")
    password = os.environ["NEO4J_PASSWORD"]

    t0 = time.time()
    with GraphDatabase.driver(uri, auth=(user, password)) as driver:
        driver.verify_connectivity()
        if args.wipe:
            wipe(driver)
        rel_filter = node_filter = None
        if args.sample_stride:
            rel_filter, node_filter = plan_sample(
                data / "relationships.jsonl", args.sample_stride
            )
        loaded_ids = load_nodes(
            driver, data / "nodes.jsonl", args.batch, args.limit, node_filter
        )
        load_relationships(
            driver,
            data / "relationships.jsonl",
            args.batch,
            loaded_ids,
            args.keep_rel_props,
            rel_filter,
        )
        if not args.no_fulltext:
            with driver.session() as s:
                labels = [
                    r["label"]
                    for r in s.run("CALL db.labels() YIELD label RETURN label")
                ]
            create_fulltext(driver, labels)
    print(f"TOTAL {time.time() - t0:.1f}s")


if __name__ == "__main__":
    sys.exit(main())
