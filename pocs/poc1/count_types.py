"""POC 1: count nodes/relationships by type and check key consistency.

Usage: python3 -I count_types.py <data_dir>
"""
import json
import sys
from collections import Counter
from pathlib import Path

d = Path(sys.argv[1])

node_labels = Counter()
node_ids = set()
dup_ids = 0
node_prop_keys = {}
with open(d / "nodes.jsonl", encoding="utf-8") as f:
    for line in f:
        r = json.loads(line)
        key = "|".join(r["labels"])
        node_labels[key] += 1
        if r["identifier"] in node_ids:
            dup_ids += 1
        node_ids.add(r["identifier"])
        node_prop_keys.setdefault(key, set()).update(r["properties"].keys())

rel_types = Counter()
rel_shapes = Counter()
key_modes = Counter()
missing_src = missing_tgt = 0
with open(d / "relationships.jsonl", encoding="utf-8") as f:
    for line in f:
        r = json.loads(line)
        rel_types[r["label"]] += 1
        rel_shapes[
            (
                "|".join(r["source_labels"]),
                r["label"],
                "|".join(r["target_labels"]),
            )
        ] += 1
        p = r["properties"]
        key_modes[(p.get("sourceEntityKey"), p.get("targetEntityKey"))] += 1
        if r["source_identifier"] not in node_ids:
            missing_src += 1
        if r["target_identifier"] not in node_ids:
            missing_tgt += 1

print(f"NODES total={sum(node_labels.values())} unique_ids={len(node_ids)} dup_ids={dup_ids}")
for k, v in node_labels.most_common():
    print(f"  {v:>8}  {k}  ({len(node_prop_keys[k])} property keys)")

print(f"\nRELATIONSHIPS total={sum(rel_types.values())}")
for k, v in rel_types.most_common():
    print(f"  {v:>8}  {k}")

print("\nPATTERNS (source)-[type]->(target)")
for (s, t, g), v in rel_shapes.most_common():
    print(f"  {v:>8}  ({s})-[{t}]->({g})")

print("\nKEY MODES (sourceEntityKey, targetEntityKey)")
for k, v in key_modes.most_common():
    print(f"  {v:>8}  {k}")

print(f"\nDANGLING: source_identifier not in nodes={missing_src}, target_identifier not in nodes={missing_tgt}")
