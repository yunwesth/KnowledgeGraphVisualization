"""Renderers for a neighborhood dict (from graph_queries.neighborhood).

Two backends for the bake-off:
  to_pyvis_html  -> vis-network HTML for an iframe (no click events back to Python)
  to_agraph      -> streamlit-agraph objects (click returns the node id)
Also: legend_html (shape + color key for the labels actually on screen).
"""
import json

import graph_queries as gq

_SHAPE_GLYPH = {
    "dot": "●",
    "square": "■",
    "diamond": "◆",
    "triangle": "▲",
    "triangleDown": "▼",
    "star": "★",
    "hexagon": "⬢",
}


def _style(label):
    color, shape, category = gq.STYLE.get(label, ("#888888", "dot", "Other"))
    return color, shape, category


def _safe(text):
    """Database text ends up inside an iframe <script>; neutralize angle brackets so a
    stray '</script>' in a description cannot break out of the page."""
    return (text or "").replace("<", "‹").replace(">", "›")


def layout_params(n_nodes):
    """Spacing and label policy that scale with graph size (tuned against screenshots)."""
    return {
        "gravity": -6000 - 160 * n_nodes,  # stronger repulsion for bigger graphs; labels are multi-line
        "spring": 180 + n_nodes,
        "iterations": 300 if n_nodes <= 100 else 450,
        "font": 13 if n_nodes <= 40 else (11 if n_nodes <= 100 else 10),
        "hide_neighbor_labels": n_nodes > 120,  # tooltip still shows the full text
    }


def to_pyvis_html(hood, height=620, edge_labels=False, stop_physics=True, inline_js=True, show_inner=False,
                  navigate=True):
    from pyvis.network import Network

    lp = layout_params(len(hood["nodes"]))

    net = Network(
        height=f"{height}px",
        width="100%",
        directed=True,
        bgcolor="#ffffff",
        font_color="#222222",
        cdn_resources="in_line" if inline_js else "remote",
    )
    for n in hood["nodes"]:
        color, shape, _ = _style(n["label"])
        hide_label = lp["hide_neighbor_labels"] and not n["is_center"]
        kwargs = dict(
            label="" if hide_label else _safe(
                n.get("compact", n["short"])
                if not n["is_center"] and (n.get("hop") == 2 or len(hood["nodes"]) > 40)
                else n["short"]
            ),
            title=_safe(n["title"]),
            shape=shape,
            size=38 if n["is_center"] else (12 if n.get("hop") == 2 else 18),
            color={"background": color, "border": gq.CENTER_BORDER if n["is_center"] else "#555555"},
            borderWidth=5 if n["is_center"] else 1,
            font={"size": 16 if n["is_center"] else (max(lp["font"] - 2, 8) if n.get("hop") == 2 else lp["font"]),
                  "strokeWidth": 4, "strokeColor": "#ffffff"},
        )
        if n.get("hop") == 2:
            kwargs["shapeProperties"] = {"borderDashes": [3, 3]}
        if n["is_center"]:  # pin the focus node so the layout settles around it
            kwargs.update(x=0, y=0, fixed=True)
        net.add_node(n["eid"], **kwargs)
    for e in hood["edges"]:
        if e.get("inner") and not show_inner:
            continue
        net.add_edge(
            e["source"],
            e["target"],
            label=e["type"] if edge_labels else "",
            title=e["type"],
            arrows="to",
            color="#C8C8C8" if e.get("hop") == 2 else gq.EDGE_COLOR,  # lighter = to a second-hop node
            width=1,
            dashes=bool(e.get("inner")),  # dashed = edge between two neighbors
        )
    net.set_options(
        json.dumps(
            {
                "nodes": {
                    "font": {"size": lp["font"], "face": "sans-serif"},
                    # keep labels drawn at the zoom level a large graph is fitted to
                    "scaling": {"label": {"enabled": False, "drawThreshold": 1, "maxVisible": 40}},
                },
                "edges": {
                    "font": {"size": 10, "align": "middle", "strokeWidth": 3, "strokeColor": "#ffffff"},
                    "smooth": False,
                    "arrows": {"to": {"scaleFactor": 0.6}},
                },
                "physics": {
                    "solver": "barnesHut",
                    "barnesHut": {
                        "gravitationalConstant": lp["gravity"],
                        "springLength": lp["spring"],
                        "centralGravity": 0.12,
                        "avoidOverlap": 1,
                    },
                    "stabilization": {"enabled": True, "iterations": lp["iterations"]},
                },
                "interaction": {"hover": True, "tooltipDelay": 80, "navigationButtons": False},
            }
        )
    )
    html = net.generate_html(notebook=False)
    extra = ""
    if stop_physics:  # settle, then freeze: no endless jitter
        extra += (
            "network.once('stabilizationIterationsDone', function(){ "
            "network.setOptions({physics:{enabled:false}}); "
            "network.fit({animation:false}); "
            "network.moveTo({scale: network.getScale()*0.88, animation:false}); "  # room for labels
            "window.__kgSettledAt = performance.now(); });\n"
        )
    if navigate:  # click a neighbor -> post it to the kg_click component, which returns it to Python
        targets = {
            n["eid"]: [n["label"], n["identifier"]]
            for n in hood["nodes"]
            if not n["is_center"] and n.get("identifier") and n["label"] in gq.LABELS
        }
        data = json.dumps(targets).replace("<", "\\u003c")  # never let node text close the <script>
        extra += (
            f"window.KG_NAV = {data};\n"
            "network.on('click', function(p){ "
            "if(!p.nodes.length) return; var t = KG_NAV[p.nodes[0]]; if(!t) return; "
            "try { window.parent.postMessage({kgNav: t}, '*'); } "
            "catch(e) { window.__kgNavError = String(e); } });\n"
            "network.on('hoverNode', function(){ network.canvas.body.container.style.cursor='pointer'; });\n"
            "network.on('blurNode', function(){ network.canvas.body.container.style.cursor='default'; });\n"
        )
    if extra:
        html = html.replace("return network;", extra + " return network;", 1)
    return html


def to_agraph(hood, edge_labels=False, height=620, show_inner=False):
    from streamlit_agraph import Config, Edge, Node

    nodes = []
    for n in hood["nodes"]:
        color, shape, _ = _style(n["label"])
        nodes.append(
            Node(
                id=n["eid"],
                label=_safe(n["short"]),
                title=_safe(n["title"]),
                shape=shape,
                size=34 if n["is_center"] else 20,
                color=color,
                borderWidth=4 if n["is_center"] else 1,
            )
        )
    edges = [
        Edge(
            source=e["source"],
            target=e["target"],
            label=e["type"] if edge_labels else "",
            color=gq.EDGE_COLOR,
            dashes=bool(e.get("inner")),
        )
        for e in hood["edges"]
        if show_inner or not e.get("inner")
    ]
    config = Config(
        height=height,
        width="100%",
        directed=True,
        physics=True,
        hierarchical=False,
        nodeHighlightBehavior=True,
    )
    return nodes, edges, config


def legend_html(hood):
    """Small color+shape key for the entity types present in this graph."""
    seen = []
    for n in hood["nodes"]:
        if n["label"] not in seen:
            seen.append(n["label"])
    parts = []
    for label in seen:
        color, shape, _ = _style(label)
        glyph = _SHAPE_GLYPH.get(shape, "●")
        parts.append(
            f'<span style="margin-right:18px;white-space:nowrap">'
            f'<span style="color:{color};font-size:1.25em;text-shadow:0 0 1px #000">{glyph}</span> {gq.TYPE_NAMES.get(label, label)}</span>'
        )
    parts.append(
        '<span style="margin-right:18px;white-space:nowrap"><b>Bold outline</b> = focus node</span>'
        '<span style="margin-right:18px;white-space:nowrap">- - dashed = link between two neighbors</span>'
    )
    if any(n.get("hop") == 2 for n in hood["nodes"]):
        parts.append('<span style="white-space:nowrap">Small, dotted outline = 2nd hop (grandchild)</span>')
    return '<div style="line-height:2">' + "".join(parts) + "</div>"
