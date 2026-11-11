"""POC 3: compare Neo4j counts against the source JSONL (full loads only).

Counts nodes per label and relationships per (source label, type, target
label) pattern in both places and diffs them. Exits non-zero on any mismatch.

Usage:
  set -a; . ./.env; set +a
  .venv/bin/python pocs/poc3/verify_counts.py [data_dir]
"""
import json
import os
import sys
from collections import Counter
from pathlib import Path

from neo4j import GraphDatabase

data = Path(sys.argv[1] if len(sys.argv) > 1 else "data/v1.17.0")

# --- expected, from the files (relationships deduped by identifier, as MERGE does)
exp_nodes = Counter()
seen_nodes = set()
with open(data / "nodes.jsonl", encoding="utf-8") as f:
    for line in f:
        r = json.loads(line)
        if r["identifier"] in seen_nodes:
            continue
        seen_nodes.add(r["identifier"])
        exp_nodes[r["labels"][0]] += 1

exp_rels = Counter()
seen_rels = set()
with open(data / "relationships.jsonl", encoding="utf-8") as f:
    for line in f:
        r = json.loads(line)
        pattern = (r["source_labels"][0], r["label"], r["target_labels"][0])
        if (pattern, r["identifier"]) in seen_rels:
            continue
        seen_rels.add((pattern, r["identifier"]))
        exp_rels[pattern] += 1

# --- actual, from Neo4j
uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
user = os.environ.get("NEO4J_USER", "neo4j")
password = os.environ["NEO4J_PASSWORD"]
act_nodes = Counter()
act_rels = Counter()
with GraphDatabase.driver(uri, auth=(user, password)) as driver:
    with driver.session() as s:
        for rec in s.run("MATCH (n) RETURN labels(n)[0] AS l, count(*) AS c"):
            act_nodes[rec["l"]] = rec["c"]
        for rec in s.run(
            "MATCH (a)-[r]->(b) "
            "RETURN labels(a)[0] AS s, type(r) AS t, labels(b)[0] AS g, count(*) AS c"
        ):
            act_rels[(rec["s"], rec["t"], rec["g"])] = rec["c"]


def diff(name, exp, act):
    bad = 0
    for key in sorted(set(exp) | set(act), key=str):
        if exp[key] != act[key]:
            bad += 1
            print(f"  MISMATCH {name} {key}: expected {exp[key]}, neo4j {act[key]}")
    return bad


print(f"nodes:         expected {sum(exp_nodes.values()):,}  neo4j {sum(act_nodes.values()):,}")
print(f"relationships: expected {sum(exp_rels.values()):,}  neo4j {sum(act_rels.values()):,}")
bad = diff("node-label", exp_nodes, act_nodes) + diff("rel-pattern", exp_rels, act_rels)
print("RESULT:", "PASS (all counts match)" if bad == 0 else f"FAIL ({bad} mismatches)")
sys.exit(0 if bad == 0 else 1)
