"""POC 5 tests for graph_queries.py: honest caps, edge cases, helpers, latency.

Usage (password from the environment):
  set -a; . ./.env; set +a
  .venv/bin/python pocs/poc5/test_graph_queries.py
Exit code 0 only if every check passes.
"""
import re
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import graph_queries as gq  # noqa: E402

driver = gq.get_driver()
driver.verify_connectivity()
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  — {detail}" if detail else ""))


def scalar(cypher, **params):
    with driver.session() as s:
        return s.run(cypher, **params).single()[0]


def independent_total(label, identifier, rel_type, direction):
    """Count relationships of one type/direction straight from Neo4j (not via neighborhood())."""
    assert re.fullmatch(r"[A-Za-z]+", rel_type)
    pattern = f"(c)-[:{rel_type}]->()" if direction == "out" else f"(c)<-[:{rel_type}]-()"
    return scalar(
        f"MATCH (c:`{label}` {{identifier: $id}}) RETURN count {{ {pattern} }}", id=identifier
    )


def invariants(name, hood, label, per_type, node_cap):
    gids = {n["eid"] for n in hood["nodes"]}
    ok_totals = all(
        g["shown"] + g["hidden"] == g["total"]
        == independent_total(label, hood["center"]["identifier"], g["type"], g["direction"])
        for g in hood["groups"]
    )
    check(f"{name}: shown + hidden == independent total for every group", ok_totals,
          f"{len(hood['groups'])} groups")
    check(f"{name}: per-type cap respected (<= {per_type})",
          all(g["shown"] <= per_type for g in hood["groups"]))
    check(f"{name}: node cap respected (<= {node_cap} neighbors)", hood["neighbor_count"] <= node_cap,
          f"{hood['neighbor_count']} neighbors")
    check(f"{name}: every edge endpoint is a returned node",
          all(e["source"] in gids and e["target"] in gids for e in hood["edges"]))
    check(f"{name}: no duplicate edge ids", len({e['id'] for e in hood["edges"]}) == len(hood["edges"]))
    check(f"{name}: truncated flag matches hidden counts",
          hood["truncated"] == any(g["hidden"] > 0 for g in hood["groups"]))


# ---------------------------------------------------------------- fixtures
Q4 = gq.load_poc4_queries()
with driver.session() as s:
    wy = s.run(Q4["Find_standard"], jurisdiction="Wyoming", code="SL.2.3").data()[0]["id"]
    hub = s.run(
        "MATCH (n:StandardsFrameworkItem) WITH n, COUNT { (n)--() } AS d ORDER BY d DESC LIMIT 1 "
        "RETURN n.identifier AS id, d"
    ).single()
    lc = s.run(
        "MATCH (l:LearningComponent) WITH l, COUNT { (l)-[:supports]->() } AS d ORDER BY d DESC LIMIT 1 "
        "RETURN l.identifier AS id, d"
    ).single()
    lesson = s.run(
        "MATCH (l:Lesson) WITH l, COUNT { (l)--() } AS d ORDER BY d DESC LIMIT 1 RETURN l.identifier AS id"
    ).single()["id"]
    nameless = s.run(
        "MATCH (n:StandardsFrameworkItem) WHERE n.statementCode IS NULL AND n.name IS NULL "
        "AND n.description IS NOT NULL RETURN n.identifier AS id LIMIT 1"
    ).single()["id"]
hub_id, hub_deg = hub["id"], hub["d"]
lc_id, lc_deg = lc["id"], lc["d"]
print(f"fixtures: hub degree {hub_deg}, LC supports {lc_deg} standards\n")

# ------------------------------------------------------------------- Wyoming SL.2.3
h = gq.neighborhood(driver, "StandardsFrameworkItem", wy, per_type_cap=50, node_cap=200)
sup = next((g for g in h["groups"] if g["type"] == "supports" and g["direction"] == "in"), None)
check("Wyoming SL.2.3: 30 supporting components in the 'supports' group", sup and sup["total"] == 30,
      f"group={sup}")
check("Wyoming SL.2.3: has a parent (hasChild incoming)",
      any(g["type"] == "hasChild" and g["direction"] == "in" for g in h["groups"]))
check("Wyoming SL.2.3: center flagged and styled label includes jurisdiction",
      h["center"]["is_center"] and "Wyoming" in h["center"]["short"], repr(h["center"]["short"]))
invariants("Wyoming SL.2.3", h, "StandardsFrameworkItem", 50, 200)

# ------------------------------------------------------------------- the hub
h = gq.neighborhood(driver, "StandardsFrameworkItem", hub_id, per_type_cap=25, node_cap=100)
total_rels = sum(g["total"] for g in h["groups"])
check("Hub: all relationships counted (total == degree)", total_rels == hub_deg,
      f"groups total {total_rels} vs degree {hub_deg}")
check("Hub: truncated at the default caps", h["truncated"], f"{h['neighbor_count']} of {hub_deg} shown")
check("Hub: every relationship type still represented (round-robin)",
      all(g["shown"] >= 1 for g in h["groups"]), f"{len(h['groups'])} groups")
invariants("Hub (25/100)", h, "StandardsFrameworkItem", 25, 100)
h30 = gq.neighborhood(driver, "StandardsFrameworkItem", hub_id, per_type_cap=25, node_cap=30)
invariants("Hub (25/30)", h30, "StandardsFrameworkItem", 25, 30)

# ------------------------------------------------- learning component / lesson
h = gq.neighborhood(driver, "LearningComponent", lc_id, per_type_cap=50, node_cap=100)
sup = next(g for g in h["groups"] if g["type"] == "supports" and g["direction"] == "out")
check("LearningComponent: supports group total equals its out-degree", sup["total"] == lc_deg,
      f"{sup['total']} vs {lc_deg}")
juris = {n["props"].get("jurisdiction") for n in h["nodes"] if n["label"] == "StandardsFrameworkItem"}
check("LearningComponent: neighbors span several jurisdictions", len(juris) > 3, f"{len(juris)} jurisdictions")
invariants("LearningComponent", h, "LearningComponent", 50, 100)

h = gq.neighborhood(driver, "Lesson", lesson, per_type_cap=25, node_cap=100)
check("Lesson: neighbors include curriculum and standards labels",
      {"Activity", "StandardsFrameworkItem"} <= {n["label"] for n in h["nodes"]},
      f"labels={sorted({n['label'] for n in h['nodes']})}")
invariants("Lesson", h, "Lesson", 25, 100)

# --------------------------------------------------------------- edge cases
check("Nonexistent node returns None", gq.neighborhood(driver, "StandardsFrameworkItem", "no-such-id") is None)
try:
    gq.neighborhood(driver, "Foo`) DETACH DELETE (n", "x")
    check("Unsafe label is rejected", False, "no exception")
except ValueError:
    check("Unsafe label is rejected", True)
with driver.session() as s:
    node = s.run(
        "MATCH (n:StandardsFrameworkItem {identifier: $id}) RETURN n", id=nameless
    ).single()["n"]
short = gq.node_label(dict(node), "StandardsFrameworkItem")
check("Node with no code/name still gets a readable label (description fallback)",
      bool(short) and short.split("\n")[0] != "StandardsFrameworkItem", repr(short))
check("Label fallback with nothing at all falls back to the entity type",
      gq.node_label({}, "Lesson") == "Lesson")
check("Every label has a color and a shape", all(l in gq.STYLE for l in gq.LABELS))
shapes_by_color = {}
for label, (color, shape, _) in gq.STYLE.items():
    shapes_by_color.setdefault((color, shape), []).append(label)
check("No two labels share the same color+shape", all(len(v) == 1 for v in shapes_by_color.values()))

# ------------------------------------------------- renderer: untrusted text is neutralized
import graph_render as gr  # noqa: E402

evil = "x</script><script>alert(1)</script><img src=x onerror=alert(2)>"
fake = {
    "center": {"eid": "c", "label": "Lesson", "identifier": "c", "short": evil, "title": evil,
               "is_center": True, "props": {}},
    "nodes": [
        {"eid": "c", "label": "Lesson", "identifier": "c", "short": evil, "title": evil,
         "is_center": True, "props": {}},
        {"eid": "n", "label": "Activity", "identifier": "n", "short": evil, "title": evil,
         "is_center": False, "props": {}},
    ],
    "edges": [{"id": "e", "source": "c", "target": "n", "type": "hasPart", "inner": False}],
    "groups": [], "neighbor_count": 1, "truncated": False,
}
html = gr.to_pyvis_html(fake, inline_js=False)
check("Renderer: injected </script> / <img> from database text is neutralized",
      "alert(1)</script>" not in html and "<script>alert" not in html and "<img src=x" not in html
      and "\\u2039/script\\u203a" in html)  # pyvis JSON-escapes the replacement characters
check("Renderer: stabilize-then-freeze physics hook injected", "stabilizationIterationsDone" in html)
check("Renderer: legend lists only labels on screen",
      "Lesson" in gr.legend_html(fake) and "Misconception" not in gr.legend_html(fake))

# ------------------------------------------------------------------ 2-hop depth
h1 = gq.neighborhood(driver, "StandardsFrameworkItem", hub_id, depth=1)
h2 = gq.neighborhood(driver, "StandardsFrameworkItem", hub_id, depth=2, second_per_parent=2, second_node_cap=40)
ids2 = {n["eid"] for n in h2["nodes"]}
hop1_ids = {n["eid"] for n in h1["nodes"] if not n["is_center"]}
hop2_nodes = [n for n in h2["nodes"] if n["hop"] == 2]
check("Depth 1: no second-hop nodes", h1["second_count"] == 0 and all(n["hop"] <= 1 for n in h1["nodes"]))
check("Depth 2: keeps the same center + hop-1 neighbors as depth 1",
      {n["eid"] for n in h2["nodes"] if n["hop"] == 1} == hop1_ids)
check("Depth 2: adds second-hop nodes, count matches", len(hop2_nodes) > 0 and h2["second_count"] == len(hop2_nodes))
check("Depth 2: second-hop cap respected", len(hop2_nodes) <= 40)
check("Depth 2: second-hop nodes are never the center or a hop-1 neighbor",
      all(n["eid"] not in hop1_ids and not n["is_center"] for n in hop2_nodes))
check("Depth 2: no dangling edges", all(e["source"] in ids2 and e["target"] in ids2 for e in h2["edges"]))
check("Depth 2: hop-1 relationship groups unchanged", h2["groups"] == h1["groups"])
hop2_edges = [e for e in h2["edges"] if e.get("hop") == 2]
check("Depth 2: every second-hop node is reached by a hop-2 edge",
      {n["eid"] for n in hop2_nodes} <= {x for e in hop2_edges for x in (e["source"], e["target"])})
check("Depth 2: render marks 2nd hop in legend", "2nd hop" in gr.legend_html(h2) and "2nd hop" not in gr.legend_html(h1))

# ------------------------------------------------------------- click navigation
nav_html = gr.to_pyvis_html(h2, inline_js=False)
nav_map = re.search(r"window\.KG_NAV = (\{.*?\});\n", nav_html, re.S)
check("Click nav: handler injected and posts to the component (no top navigation)",
      nav_map is not None and "network.on('click'" in nav_html and "postMessage({kgNav: t}" in nav_html
      and "location.assign" not in nav_html)
check("Click nav: center is not clickable, every other node is mapped",
      nav_map is not None and h2["center"]["eid"] not in nav_map.group(1)
      and nav_map.group(1).count('"StandardsFrameworkItem"') + nav_map.group(1).count('"Activity"') > 0)
check("Click nav: navigate=False omits the handler", "KG_NAV" not in gr.to_pyvis_html(h2, inline_js=False, navigate=False))
check("Click nav: injected </script> in an identifier cannot break out of the page",
      "</script>evil" not in gr.to_pyvis_html(
          {**fake, "nodes": [fake["nodes"][0], {**fake["nodes"][1], "identifier": "</script>evil"}]},
          inline_js=False))

# ---------------------------------------------------------------------- latency
times = []
gq.neighborhood(driver, "StandardsFrameworkItem", hub_id, per_type_cap=50, node_cap=200)
for _ in range(10):
    t = time.perf_counter()
    gq.neighborhood(driver, "StandardsFrameworkItem", hub_id, per_type_cap=50, node_cap=200)
    times.append(time.perf_counter() - t)
med, mx = statistics.median(times) * 1000, max(times) * 1000
check("Latency: hub neighborhood at cap 200, median < 300 ms", med < 300, f"median={med:.0f}ms max={mx:.0f}ms")

failed = [n for n, ok in results if not ok]
print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {len(results) - len(failed)}/{len(results)} checks passed")
for n in failed:
    print("  FAILED:", n)
driver.close()
sys.exit(1 if failed else 0)
