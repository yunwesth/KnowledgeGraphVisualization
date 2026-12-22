"""Neighborhood queries, label/tooltip helpers and styling for the POC 5 graph view.

Pure data code (no Streamlit): imported by graph_render.py, app.py and the tests.
Read-only against Neo4j. Labels are validated against an allowlist before being
placed in Cypher (a label is required to use the per-label `identifier` index).
"""
import os
import re
import textwrap
from collections import defaultdict
from pathlib import Path

from neo4j import GraphDatabase

LABELS = (
    "StandardsFramework",
    "StandardsFrameworkItem",
    "LearningComponent",
    "MasteryThreshold",
    "Course",
    "LessonGrouping",
    "Lesson",
    "Activity",
    "Assessment",
    "Misconception",
    "Construct",
    "GuidanceFramework",
    "GuidanceFrameworkItem",
)

# label -> (fill color, vis-network shape, category). Color AND shape distinguish types.
# Palette is Okabe-Ito based (color-blind safe) with lighter/darker tints inside a family.
STYLE = {
    "StandardsFrameworkItem": ("#0072B2", "dot", "Standards"),
    "StandardsFramework": ("#003F66", "square", "Standards"),
    "GuidanceFrameworkItem": ("#8C8C8C", "dot", "Guidance"),
    "GuidanceFramework": ("#4D4D4D", "square", "Guidance"),
    "LearningComponent": ("#E69F00", "diamond", "Learning components"),
    "MasteryThreshold": ("#F0E442", "star", "Learning components"),
    "Course": ("#005F46", "square", "Curriculum"),
    "LessonGrouping": ("#009E73", "square", "Curriculum"),
    "Lesson": ("#4FC3A1", "triangle", "Curriculum"),
    "Activity": ("#9AD9C4", "triangleDown", "Curriculum"),
    "Assessment": ("#CC79A7", "triangleDown", "Curriculum"),
    "Misconception": ("#D55E00", "hexagon", "Misconceptions"),
    "Construct": ("#8E3B7E", "hexagon", "Misconceptions"),
}
CENTER_BORDER = "#111111"
EDGE_COLOR = "#9A9A9A"

_HERE = Path(__file__).resolve().parent
_POC4_QUERIES = _HERE.parent / "poc4" / "queries.cypher"
_BLOCK = re.compile(r"^// @(setup|query) (\w+)\s*$", re.M)


def get_driver():
    """Driver from NEO4J_URI / NEO4J_USER / NEO4J_PASSWORD (password required)."""
    return GraphDatabase.driver(
        os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
        auth=(os.environ.get("NEO4J_USER", "neo4j"), os.environ["NEO4J_PASSWORD"]),
    )


def load_poc4_queries():
    """Reuse the verified POC 4 queries (Q1 browse/count etc.) instead of copying them."""
    text = _POC4_QUERIES.read_text(encoding="utf-8")
    marks = list(_BLOCK.finditer(text))
    out = {}
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        if m.group(1) == "query":
            body = "\n".join(
                ln for ln in text[m.end():end].splitlines() if not ln.strip().startswith("//")
            ).strip()
            out[m.group(2)] = body
    return out


def check_label(label):
    if label not in LABELS:
        raise ValueError(f"unknown label {label!r}")
    return label


# --------------------------------------------------------------- label helpers
TYPE_NAMES = {
    "StandardsFramework": "Standards framework",
    "StandardsFrameworkItem": "Standard",
    "LearningComponent": "Learning component",
    "MasteryThreshold": "Mastery threshold",
    "LessonGrouping": "Lesson group",
    "GuidanceFramework": "Guidance framework",
    "GuidanceFrameworkItem": "Guidance",
}


def type_name(props, label):
    """Plain-English kind of a node; prefers the data's own word (e.g. "Unit", "Standard Grouping")."""
    own = None
    if label in ("StandardsFrameworkItem", "GuidanceFrameworkItem"):
        own = props.get("statementType")
    elif label == "LessonGrouping":
        own = props.get("curriculumLabel")
    return own or TYPE_NAMES.get(label, label)


def summary(props, label):
    """One-line "what is it": name, else description; mastery thresholds have neither."""
    if label == "MasteryThreshold":
        gl = props.get("gradeLevel")
        parts = []
        if gl:
            parts.append("grade " + (", ".join(gl) if isinstance(gl, list) else str(gl)))
        if props.get("alignedItemCount"):
            parts.append(f"{props['alignedItemCount']} test items")
        return ", ".join(parts)
    return " ".join(str(props.get("name") or props.get("description") or "").split())


def node_label(props, label, lines=2, width=26):
    """On-graph label: kind (+ code), then what it is. Standards add jurisdiction (codes repeat)."""
    head = type_name(props, label)
    if props.get("statementCode"):
        head = f"{head} {props['statementCode']}"
    out = [head]
    out += textwrap.wrap(summary(props, label), width=width, max_lines=lines, placeholder="…")
    if label == "StandardsFrameworkItem" and props.get("jurisdiction"):
        out.append(props["jurisdiction"])
    return "\n".join(out)


def node_tooltip(props, label):
    """Plain-text hover tooltip (vis-network renders title strings as text)."""
    lines = [type_name(props, label)]
    for key in ("statementCode", "name", "jurisdiction", "academicSubject", "statementType"):
        if props.get(key):
            lines.append(f"{key}: {props[key]}")
    gl = props.get("gradeLevel")
    if gl:
        lines.append("grade: " + (", ".join(gl) if isinstance(gl, list) else str(gl)))
    desc = (props.get("description") or "").strip().replace("\n", " ")
    if desc:
        lines.append(desc if len(desc) <= 300 else desc[:299] + "…")
    return "\n".join(lines)


def _node_dict(node, is_center=False):
    label = next((l for l in node.labels if l in LABELS), next(iter(node.labels), "Unknown"))
    props = dict(node)
    return {
        "eid": node.element_id,
        "label": label,
        "identifier": props.get("identifier"),
        "props": props,
        "short": node_label(props, label),
        "compact": node_label(props, label, lines=1, width=22),
        "title": node_tooltip(props, label),
        "is_center": is_center,
    }


# ----------------------------------------------------------------- neighborhood
def neighborhood(driver, label, identifier, per_type_cap=25, node_cap=100, max_inner_edges=300,
                 depth=1, second_per_parent=3, second_node_cap=150):
    """1-hop (or, with depth=2, 2-hop) neighborhood of one node with honest, per-(type, direction) truncation.

    depth=2 additionally pulls up to `second_per_parent` further nodes per shown neighbor
    (never the center or another shown neighbor), at most `second_node_cap` in total.
    Those nodes have hop == 2 and their edges have hop == 2; hop-1 caps/groups are unchanged.

    Returns None if the node does not exist. Otherwise a dict:
      center, nodes (incl. center), edges, groups[{type, direction, total, shown, hidden}],
      neighbor_count, truncated.
    Invariant (tested): for every group, shown + hidden == total relationships.
    Edges: center<->neighbor edges selected by the caps, plus edges among shown neighbors.
    """
    check_label(label)
    q_groups = (
        f"MATCH (c:`{label}` {{identifier: $id}})-[r]-(n) "
        f"WITH c, type(r) AS t, startNode(r) = c AS outgoing, r, n "
        f"ORDER BY n.identifier "
        f"WITH t, outgoing, collect({{r: r, n: n}}) AS rows "
        f"RETURN t, outgoing, size(rows) AS total, rows[..$per_type] AS picked "
        f"ORDER BY total DESC, t, outgoing"
    )
    with driver.session() as s:
        rec = s.run(f"MATCH (c:`{label}` {{identifier: $id}}) RETURN c", id=identifier).single()
        if rec is None:
            return None
        center = _node_dict(rec["c"], is_center=True)
        groups = [
            {
                "type": r["t"],
                "direction": "out" if r["outgoing"] else "in",
                "total": r["total"],
                "picked": r["picked"],
                "shown": 0,
            }
            for r in s.run(q_groups, id=identifier, per_type=per_type_cap)
        ]

        nodes = {center["eid"]: center}
        edges = {}
        neighbor_ids = set()
        idx = [0] * len(groups)
        progress = True
        while progress:  # round-robin so one hub type can't starve the others
            progress = False
            for gi, g in enumerate(groups):
                if idx[gi] >= len(g["picked"]):
                    continue
                item = g["picked"][idx[gi]]
                idx[gi] += 1
                progress = True
                n, rel = item["n"], item["r"]
                if n.element_id not in neighbor_ids:
                    if len(neighbor_ids) >= node_cap:
                        continue  # over the node cap: stays hidden
                    neighbor_ids.add(n.element_id)
                    nodes[n.element_id] = _node_dict(n)
                outgoing = g["direction"] == "out"
                edges[rel.element_id] = {
                    "id": rel.element_id,
                    "source": center["eid"] if outgoing else n.element_id,
                    "target": n.element_id if outgoing else center["eid"],
                    "type": g["type"],
                    "inner": False,
                }
                g["shown"] += 1

        if neighbor_ids:
            inner = s.run(
                "MATCH (a)-[r]->(b) "
                "WHERE elementId(a) IN $eids AND elementId(b) IN $eids "
                "RETURN elementId(r) AS id, type(r) AS t, elementId(a) AS s, elementId(b) AS e "
                "LIMIT $lim",
                eids=list(neighbor_ids),
                lim=max_inner_edges,
            )
            for r in inner:
                edges.setdefault(
                    r["id"],
                    {"id": r["id"], "source": r["s"], "target": r["e"], "type": r["t"], "inner": True},
                )

        for nd in nodes.values():
            nd["hop"] = 0 if nd["is_center"] else 1
        second_ids = set()
        if depth >= 2 and neighbor_ids:
            exclude = list(neighbor_ids | {center["eid"]})
            rows2 = s.run(
                "UNWIND $eids AS eid "
                "MATCH (a) WHERE elementId(a) = eid "
                "CALL (a) { "
                "  MATCH (a)-[r]-(b) WHERE NOT elementId(b) IN $exclude "
                "  RETURN r, b ORDER BY b.identifier LIMIT $per_parent } "
                "RETURN eid, r, b",
                eids=list(neighbor_ids),
                exclude=exclude,
                per_parent=second_per_parent,
            )
            for r in rows2:
                b, rel = r["b"], r["r"]
                if b.element_id not in nodes:
                    if len(second_ids) >= second_node_cap:
                        continue
                    nodes[b.element_id] = _node_dict(b)
                    nodes[b.element_id]["hop"] = 2
                    second_ids.add(b.element_id)
                start = rel.start_node.element_id
                edges.setdefault(
                    rel.element_id,
                    {"id": rel.element_id, "source": start,
                     "target": rel.end_node.element_id, "type": rel.type,
                     "inner": False, "hop": 2},
                )

    out_groups = [
        {
            "type": g["type"],
            "direction": g["direction"],
            "total": g["total"],
            "shown": g["shown"],
            "hidden": g["total"] - g["shown"],
        }
        for g in groups
    ]
    return {
        "center": center,
        "nodes": list(nodes.values()),
        "edges": list(edges.values()),
        "groups": out_groups,
        "neighbor_count": len(neighbor_ids),
        "second_count": len(second_ids),
        "truncated": any(g["hidden"] > 0 for g in out_groups),
    }


# ------------------------------------------------------------------- pickers
def list_jurisdictions(driver):
    with driver.session() as s:
        return [
            r["j"]
            for r in s.run(
                "MATCH (f:StandardsFramework) WHERE f.jurisdiction IS NOT NULL "
                "RETURN DISTINCT f.jurisdiction AS j ORDER BY j"
            )
        ]


def list_subjects(driver, jurisdiction):
    with driver.session() as s:
        return [
            r["subj"]
            for r in s.run(
                "MATCH (f:StandardsFramework {jurisdiction: $j}) WHERE f.academicSubject IS NOT NULL "
                "RETURN DISTINCT f.academicSubject AS subj ORDER BY subj",
                j=jurisdiction,
            )
        ]


def degrees(driver, identifiers):
    """Total relationship count per StandardsFrameworkItem identifier (for the picker)."""
    ids = list(identifiers)
    if not ids:
        return {}
    with driver.session() as s:
        return {
            r["id"]: r["d"]
            for r in s.run(
                "MATCH (s:StandardsFrameworkItem) WHERE s.identifier IN $ids "
                "RETURN s.identifier AS id, COUNT { (s)--() } AS d",
                ids=ids,
            )
        }


def browse_standards(driver, jurisdiction, subject, grade=None, domain=None, status="Adopted", limit=300):
    """POC 4 Q1 (verified): standards for a jurisdiction + subject, optionally by grade/domain."""
    q = load_poc4_queries()["Q1_browse"]
    with driver.session() as s:
        return s.run(
            q,
            jurisdiction=jurisdiction,
            subject=subject,
            grade=grade,
            domain=domain or None,
            status=status,
            limit=limit,
        ).data()
