"""POC 4: run the three dashboard queries against known-answer tests.

For each query: correctness (known answers + independent JSONL cross-checks),
latency (10 warm runs: median < 0.5 s, worst < 2 s) and PROFILE (no AllNodesScan).

Usage (password from the environment):
  set -a; . ./.env; set +a
  .venv/bin/python pocs/poc4/run_queries.py [data_dir]
Exit code 0 only if everything passes.
"""
import json
import os
import re
import statistics
import sys
import time
from collections import defaultdict, deque
from pathlib import Path

from neo4j import GraphDatabase

HERE = Path(__file__).resolve().parent
DATA = Path(sys.argv[1] if len(sys.argv) > 1 else "data/v1.17.0")

# ---------------------------------------------------------------- query file
BLOCK = re.compile(r"^// @(setup|query) (\w+)\s*$", re.M)


def parse_queries(text):
    marks = list(BLOCK.finditer(text))
    out = {"setup": {}, "query": {}}
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        body = "\n".join(
            ln for ln in text[m.end():end].splitlines() if not ln.strip().startswith("//")
        ).strip()
        out[m.group(1)][m.group(2)] = body
    return out


Q = parse_queries((HERE / "queries.cypher").read_text(encoding="utf-8"))

# ------------------------------------------------------------------- driver
driver = GraphDatabase.driver(
    os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
    auth=(os.environ.get("NEO4J_USER", "neo4j"), os.environ["NEO4J_PASSWORD"]),
)
driver.verify_connectivity()


def run(name, **params):
    with driver.session() as s:
        return s.run(Q["query"][name], **params).data()


def timed(name, n=10, **params):
    run(name, **params)  # warm-up
    times = []
    for _ in range(n):
        t = time.perf_counter()
        run(name, **params)
        times.append(time.perf_counter() - t)
    return times


def walk_profile(p, acc):
    if not p:
        return
    acc["hits"] += p.get("dbHits", 0) or (p.get("args", {}) or {}).get("DbHits", 0) or 0
    acc["ops"].append(p.get("operatorType", ""))
    for c in p.get("children", []) or []:
        walk_profile(c, acc)


def profile(name, **params):
    with driver.session() as s:
        summary = s.run("PROFILE " + Q["query"][name], **params).consume()
    acc = {"hits": 0, "ops": []}
    walk_profile(summary.profile, acc)
    return acc


# -------------------------------------------------------------------- setup
print("== setup: indexes")
with driver.session() as s:
    for name, cypher in Q["setup"].items():
        t = time.perf_counter()
        s.run(cypher).consume()
        print(f"   {name}: {time.perf_counter() - t:.2f}s")
    s.run("CALL db.awaitIndexes(300)").consume()
    states = s.run(
        "SHOW INDEXES YIELD name, state WHERE name STARTS WITH 'idx_' RETURN name, state"
    ).data()
print("   index states:", {r["name"]: r["state"] for r in states})

# ------------------------------------------------------------ independent data
print("== loading independent cross-check data from JSONL ...", flush=True)


def jsonl_grade_list(v):
    try:
        x = json.loads(v)
        return x if isinstance(x, list) else [v]
    except (TypeError, ValueError):
        return [v] if v else []


expected_wy_ela_g2 = 0
with open(DATA / "nodes.jsonl", encoding="utf-8") as f:
    for line in f:
        if '"jurisdiction":"Wyoming"' not in line:
            continue
        r = json.loads(line)
        p = r["properties"]
        if (
            r["labels"] == ["StandardsFrameworkItem"]
            and p.get("jurisdiction") == "Wyoming"
            and p.get("academicSubject") == "English Language Arts"
            and p.get("normalizedStatementType") == "Standard"
            and "2" in jsonl_grade_list(p.get("gradeLevel"))
        ):
            expected_wy_ela_g2 += 1

fwd, back = defaultdict(set), defaultdict(set)
with open(DATA / "relationships.jsonl", encoding="utf-8") as f:
    for line in f:
        if '"label":"buildsTowards"' not in line:
            continue
        r = json.loads(line)
        if r["label"] == "buildsTowards":
            fwd[r["source_identifier"]].add(r["target_identifier"])
            back[r["target_identifier"]].add(r["source_identifier"])


def bfs(adj, start, depth):
    dist = {start: 0}
    dq = deque([start])
    while dq:
        u = dq.popleft()
        if dist[u] == depth:
            continue
        for v in adj.get(u, ()):
            if v not in dist:
                dist[v] = dist[u] + 1
                dq.append(v)
    return dist


# ------------------------------------------------------------------- tests
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print(f"   [{'PASS' if ok else 'FAIL'}] {name}" + (f"  — {detail}" if detail else ""))


def find(jurisdiction, code):
    rows = run("Find_standard", jurisdiction=jurisdiction, code=code)
    return rows


print("== correctness")

# Q2 — Wyoming SL.2.3 (best-supported copy) has 30 components
wy = find("Wyoming", "SL.2.3")
wy_id = wy[0]["id"]
n_cnt = run("Q2_count", id=wy_id)[0]["components"]
comps = run("Q2_components", id=wy_id, limit=200)
check("Q2 Wyoming SL.2.3: count == 30", n_cnt == 30, f"count={n_cnt}")
check("Q2 Wyoming SL.2.3: component rows == count", len(comps) == n_cnt, f"rows={len(comps)}")
check(
    "Q2 components expose mastery key",
    all("mastery" in c for c in comps),
)

# Q2 reverse: a component's reverse lookup contains this standard
rev = run("Q2_reverse", id=comps[0]["lc_id"], limit=500)
check(
    "Q2 reverse: component -> includes Wyoming SL.2.3",
    any(r["id"] == wy_id for r in rev),
    f"{len(rev)} standards across {len({r['jurisdiction'] for r in rev})} jurisdictions",
)

# Q2 — a standard with no components: zero rows, no error
with driver.session() as s:
    none_id = s.run(
        "MATCH (s:StandardsFrameworkItem {jurisdiction:'Wyoming', normalizedStatementType:'Standard'}) "
        "WHERE NOT EXISTS { (s)<-[:supports]-() } RETURN s.identifier AS id LIMIT 1"
    ).single()["id"]
check(
    "Q2 standard without components: 0 rows, count 0",
    run("Q2_components", id=none_id, limit=200) == [] and run("Q2_count", id=none_id)[0]["components"] == 0,
)

# Q3 — Mississippi 8.F.4 and Wyoming 8.F.F.4.B both anchor to 8.F.B.4 -> HSS-ID.C.7
anchor_ids = {}
for j, code in (("Mississippi", "8.F.4"), ("Wyoming", "8.F.F.4.B")):
    std = find(j, code)
    std = sorted(std, key=lambda r: -r["aligned"])[0]
    anchors = run("Q3_anchors", id=std["id"])
    codes = {a["code"] for a in anchors}
    check(f"Q3 {j} {code}: anchors include 8.F.B.4", "8.F.B.4" in codes, f"anchors={sorted(codes)}")
    a = next(a for a in anchors if a["code"] == "8.F.B.4")
    check(f"Q3 {j} {code}: anchor is in progression", a["in_progression"])
    anchor_ids[j] = a["anchor_id"]
    sub = run("Q3_progression", anchor=a["anchor_id"], depth=3, node_cap=500)[0]
    fcodes = {n["statementCode"] for n in sub["forward_nodes"]}
    check(f"Q3 {j} {code}: forward set includes HSS-ID.C.7", "HSS-ID.C.7" in fcodes)
check(
    "Q3 both states share the same anchor",
    anchor_ids["Mississippi"] == anchor_ids["Wyoming"],
)

# Q3 — an ELA standard has no progression
ela_anchors = run("Q3_anchors", id=wy_id)
check(
    "Q3 ELA standard: no progression data",
    all(not a["in_progression"] for a in ela_anchors),
    f"{len(ela_anchors)} anchors, none in progression",
)

# Q3 — independent BFS cross-check (depth 3) and shortest-path cross-check
anchor = anchor_ids["Mississippi"]
sub = run("Q3_progression", anchor=anchor, depth=3, node_cap=5000)[0]
q_fwd = {n["identifier"] for n in sub["forward_nodes"]}
q_back = {n["identifier"] for n in sub["backward_nodes"]}
bfs_fwd = set(bfs(fwd, anchor, 3))
bfs_back = set(bfs(back, anchor, 3))
check("Q3 forward subgraph (depth 3) == independent BFS", q_fwd == bfs_fwd, f"{len(q_fwd)} nodes")
check("Q3 backward subgraph (depth 3) == independent BFS", q_back == bfs_back, f"{len(q_back)} nodes")
f_edges = {tuple(e) for e in sub["forward_edges"]}
bfs_f_edges = {(u, v) for u in bfs_fwd for v in fwd.get(u, ()) if v in bfs_fwd}
check("Q3 forward edges == independent buildsTowards edges (no relatesTo leakage)",
      f_edges == bfs_f_edges, f"{len(f_edges)} edges")
b_edges = {tuple(e) for e in sub["backward_edges"]}
bfs_b_edges = {(u, v) for u in bfs_back for v in fwd.get(u, ()) if v in bfs_back}
check("Q3 backward edges == independent buildsTowards edges",
      b_edges == bfs_b_edges, f"{len(b_edges)} edges")

# The long chains run backward from 8.F.B.4 (forward only reaches depth 1), so test
# shortest path from a node 3+ prerequisite-hops away down to the anchor.
back_dist = bfs(back, anchor, 6)
source = next((n for n, d in sorted(back_dist.items(), key=lambda x: -x[1]) if d >= 3), None)
if source:
    sp = run("Q3_shortest", **{"from": source, "to": anchor})
    check(
        "Q3 shortest path hops == independent BFS distance",
        bool(sp) and sp[0]["hops"] == back_dist[source],
        f"hops={sp[0]['hops'] if sp else None}, bfs={back_dist[source]}",
    )
else:
    check("Q3 shortest path cross-check (needs a node >= 3 hops away)", False, "none found")

# Q3 — the node cap really truncates (backward set is ~99 nodes uncapped) and is fast
t = time.perf_counter()
big = run("Q3_progression", anchor=anchor, depth=12, node_cap=50)[0]
dt = time.perf_counter() - t
check(
    "Q3 depth 12, node_cap 50: truncated to the cap and < 2 s",
    len(big["backward_nodes"]) == 50 and len(big["forward_nodes"]) <= 50 and dt < 2,
    f"fwd={len(big['forward_nodes'])} back={len(big['backward_nodes'])} {dt:.2f}s",
)

# Q1 — Wyoming ELA grade 2 equals an independent count from nodes.jsonl
q1p = dict(jurisdiction="Wyoming", subject="English Language Arts", grade="2", domain=None, status=None)
total = run("Q1_count", **q1p)[0]["total"]
check("Q1 Wyoming ELA grade 2: count == independent JSONL count", total == expected_wy_ela_g2,
      f"neo4j={total}, jsonl={expected_wy_ela_g2}")
rows = run("Q1_browse", limit=1000, **q1p)
check("Q1 browse rows == min(count, limit)", len(rows) == min(total, 1000), f"rows={len(rows)}")
check("Q1 every row is grade 2 and has an ancestor chain",
      all("2" in (r["grade"] or []) and len(r["ancestors"]) >= 1 for r in rows))
dom = run("Q1_count", **{**q1p, "domain": "Speaking"})[0]["total"]
check("Q1 domain filter narrows the set (0 < n <= total)", 0 < dom <= total, f"'Speaking' -> {dom}")
status_adopted = run("Q1_count", jurisdiction="Wyoming", subject="Mathematics", grade=None, domain=None, status="Adopted")[0]["total"]
status_all = run("Q1_count", jurisdiction="Wyoming", subject="Mathematics", grade=None, domain=None, status=None)[0]["total"]
check("Q1 status filter works (Adopted < all, Wyoming math has a retired framework)",
      0 < status_adopted < status_all, f"adopted={status_adopted}, all={status_all}")

# ------------------------------------------------------------ latency + profile
print("== latency (10 warm runs) and PROFILE")
bench = [
    ("Q1_browse", dict(**q1p, limit=200)),
    ("Q1_count", q1p),
    # worst case: largest framework (Arkansas Science, 5,542 items), no grade filter
    ("Q1_browse", dict(jurisdiction="Arkansas", subject="Science", grade=None, domain=None, status=None, limit=200)),
    ("Q1_count", dict(jurisdiction="Arkansas", subject="Science", grade=None, domain=None, status=None)),
    ("Find_standard", dict(jurisdiction="Wyoming", code="SL.2.3")),
    ("Q2_count", dict(id=wy_id)),
    ("Q2_components", dict(id=wy_id, limit=200)),
    ("Q2_reverse", dict(id=comps[0]["lc_id"], limit=200)),
    ("Q3_anchors", dict(id=wy_id)),
    ("Q3_progression", dict(anchor=anchor, depth=6, node_cap=500)),
    ("Q3_shortest", {"from": source, "to": anchor} if source else None),
]
print(f"   {'query':<16}{'median ms':>10}{'max ms':>9}{'db hits':>11}  scans")
for name, params in bench:
    if params is None:
        continue
    times = timed(name, **params)
    prof = profile(name, **params)
    bad_scan = [o for o in prof["ops"] if "AllNodesScan" in o]
    med, mx = statistics.median(times) * 1000, max(times) * 1000
    label = name + (" (Arkansas)" if params.get("jurisdiction") == "Arkansas" else "")
    print(f"   {label:<26}{med:>8.1f}{mx:>9.1f}{prof['hits']:>11,}  {'AllNodesScan!' if bad_scan else 'ok'}")
    check(f"latency {label}: median<500ms and max<2s", med < 500 and mx < 2000, f"median={med:.0f}ms max={mx:.0f}ms")
    check(f"profile {label}: no AllNodesScan", not bad_scan)

failed = [n for n, ok in results if not ok]
print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {len(results) - len(failed)}/{len(results)} checks passed")
for n in failed:
    print("  FAILED:", n)
driver.close()
sys.exit(1 if failed else 0)
