"""POC 5: neighborhood graph explorer (Streamlit).

Run (password from the environment; Neo4j must be up):
  set -a; . ./.env; set +a
  .venv/bin/streamlit run pocs/poc5/app.py
"""
import sys
import time
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
import graph_queries as gq  # noqa: E402
import graph_render as gr  # noqa: E402

st.set_page_config(page_title="Knowledge Graph neighborhood", layout="wide")

GRADES = ["All", "PK", "K"] + [str(i) for i in range(1, 13)]
HEIGHT = 620


@st.cache_resource
def get_driver():
    return gq.get_driver()


@st.cache_data(ttl=3600)
def jurisdictions():
    return gq.list_jurisdictions(get_driver())


@st.cache_data(ttl=3600)
def subjects(jurisdiction):
    return gq.list_subjects(get_driver(), jurisdiction)


@st.cache_data(ttl=600)
def standards(jurisdiction, subject, grade, domain, status):
    return gq.browse_standards(get_driver(), jurisdiction, subject, grade, domain, status, limit=300)


@st.cache_data(ttl=600)
def degrees_for(ids):
    return gq.degrees(get_driver(), ids)


@st.cache_data(ttl=600)
def hood_for(label, identifier, per_type, node_cap):
    return gq.neighborhood(get_driver(), label, identifier, per_type, node_cap)


# ------------------------------------------------------------------ sidebar
st.sidebar.header("Find a standard")
js = jurisdictions()
jurisdiction = st.sidebar.selectbox("Jurisdiction", js, index=js.index("Wyoming") if "Wyoming" in js else 0)
subs = subjects(jurisdiction)
subject = st.sidebar.selectbox("Subject", subs, index=subs.index("Mathematics") if "Mathematics" in subs else 0)
status = st.sidebar.selectbox("Framework status", ["Adopted", "Retired", "All"])
grade = st.sidebar.selectbox("Grade", GRADES, index=GRADES.index("8"))
domain = st.sidebar.text_input("Domain / strand contains", "")
rows = standards(jurisdiction, subject, None if grade == "All" else grade, domain.strip() or None,
                 None if status == "All" else status)
st.sidebar.caption(f"{len(rows)} standards (max 300 shown)")
by_id = {r["id"]: r for r in rows}
deg = degrees_for(tuple(by_id))
order = st.sidebar.radio("Sort standards by", ["Code", "Most connected"], horizontal=True)
ids = sorted(by_id, key=lambda i: -deg.get(i, 0)) if order == "Most connected" else list(by_id)
picked = st.sidebar.selectbox(
    "Standard",
    ids,
    format_func=lambda i: (
        f"{by_id[i]['code'] or '·'} — {(by_id[i]['description'] or '')[:55]} ({deg.get(i, 0)} links)"
    ),
) if rows else None

st.sidebar.header("Graph")
def _qp_int(name, default, lo, hi):
    try:
        return min(hi, max(lo, int(st.query_params.get(name, default))))
    except (TypeError, ValueError):
        return default


node_cap = st.sidebar.slider("Max neighbors shown", 10, 200, _qp_int("cap", 100, 10, 200), step=10)
per_type = st.sidebar.slider("Max per relationship type", 5, 50, _qp_int("per", 25, 5, 50), step=5)
renderer = st.sidebar.radio("Renderer", ["pyvis", "agraph"], help="agraph: click a node to re-center")
edge_labels = st.sidebar.checkbox(
    "Show relationship names on edges", value=False, help="Always visible on hover; clutters large graphs"
)
show_inner = st.sidebar.checkbox(
    "Show links between neighbors", value=False, help="Dashed lines between two neighbors; adds clutter"
)

# --------------------------------------------------------------- focus state
ss = st.session_state
ss.setdefault("focus", None)
ss.setdefault("history", [])
ss.setdefault("last_picked", None)
ss.setdefault("last_click", None)

# Deep link: ?label=<Label>&id=<identifier> opens that node directly (shareable URLs).
_qp = st.query_params
if ss.focus is None and _qp.get("id") and _qp.get("label") in gq.LABELS:
    ss.focus = {"label": _qp["label"], "identifier": _qp["id"]}
    ss.last_picked = picked  # don't let the sidebar default override the deep link

if picked and picked != ss.last_picked:  # a new pick in the sidebar resets focus
    ss.last_picked = picked
    ss.focus = {"label": "StandardsFrameworkItem", "identifier": picked}
    ss.history = []


def go(label, identifier):
    ss.history.append(ss.focus)
    ss.focus = {"label": label, "identifier": identifier}


# ---------------------------------------------------------------------- main
st.title("Knowledge Graph neighborhood")
if not ss.focus:
    st.info("Pick a standard in the sidebar to see its neighborhood.")
    st.stop()

t0 = time.perf_counter()
hood = hood_for(ss.focus["label"], ss.focus["identifier"], per_type, node_cap)
if hood is None:
    st.error("That node no longer exists.")
    st.stop()
center = hood["center"]
st.query_params.update({"label": ss.focus["label"], "id": ss.focus["identifier"]})  # keep URL shareable

top = st.columns([6, 1])
top[0].subheader(center["short"].replace("\n", " · ") + f"  ({center['label']})")
if top[1].button("← Back", disabled=not ss.history):
    ss.focus = ss.history.pop()
    st.rerun()
st.caption(center["title"].split("\n", 1)[-1][:400])

total_rels = sum(g["total"] for g in hood["groups"])
shown_rels = sum(g["shown"] for g in hood["groups"])
m1, m2, m3 = st.columns(3)
m1.metric("Neighbors shown", hood["neighbor_count"])
m2.metric("Relationships shown", f"{shown_rels} of {total_rels}")
m3.metric("Hidden by caps", total_rels - shown_rels)
if hood["truncated"]:
    st.warning(
        f"Showing {shown_rels} of {total_rels} relationships. "
        "Raise the caps in the sidebar, or re-center on a neighbor to see its own neighborhood."
    )

if len(hood["nodes"]) == 1:
    st.info("This node has no neighbors to draw.")
elif renderer == "pyvis":
    # HTML is built from our own template + sanitized database text (see graph_render._safe)
    st.iframe(
        gr.to_pyvis_html(hood, height=HEIGHT, edge_labels=edge_labels, show_inner=show_inner),
        width="stretch",
        height=HEIGHT + 10,
    )
else:
    from streamlit_agraph import agraph

    nodes, edges, config = gr.to_agraph(hood, edge_labels=edge_labels, height=HEIGHT, show_inner=show_inner)
    clicked = agraph(nodes=nodes, edges=edges, config=config)
    if clicked and clicked != ss.last_click:
        ss.last_click = clicked
        target = next((n for n in hood["nodes"] if n["eid"] == clicked), None)
        if target and not target["is_center"]:
            go(target["label"], target["identifier"])
            st.rerun()

st.markdown(gr.legend_html(hood), unsafe_allow_html=True)
st.caption(f"Query + render prep: {(time.perf_counter() - t0) * 1000:.0f} ms")

# ------------------------------------------------------------- details/nav
left, right = st.columns(2)
with left:
    st.markdown("**Relationships**")
    st.dataframe(
        pd.DataFrame(hood["groups"])
        .rename(columns={"type": "relationship", "direction": "dir"})
        .assign(dir=lambda d: d["dir"].map({"out": "→ out", "in": "← in"})),
        hide_index=True,
        width="stretch",
    )
with right:
    st.markdown("**Jump to a neighbor**")
    neighbors = [n for n in hood["nodes"] if not n["is_center"]]
    if neighbors:
        pick = st.selectbox(
            "Neighbor",
            range(len(neighbors)),
            format_func=lambda i: f"{neighbors[i]['short'].replace(chr(10), ' · ')}  [{neighbors[i]['label']}]",
            label_visibility="collapsed",
        )
        if st.button("Re-center on this neighbor"):
            go(neighbors[pick]["label"], neighbors[pick]["identifier"])
            st.rerun()
