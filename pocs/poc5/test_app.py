"""POC 5: drive the Streamlit app headlessly (AppTest) through the main flows and edge cases.

Usage (password from the environment, Neo4j up):
  set -a; . ./.env; set +a
  .venv/bin/python pocs/poc5/test_app.py
Note: AppTest runs the script logic but does not render the browser iframe or the agraph
component, so visual readability is checked separately in a real browser.
"""
import sys
import time
from pathlib import Path

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parent / "app.py")
results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok)))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  — {detail}" if detail else ""))


def widget(at, kind, label):
    return next(w for w in getattr(at.sidebar, kind) if w.label == label)


def metric(at, label):
    return next(m.value for m in at.metric if m.label == label)


def fresh():
    return AppTest.from_file(APP, default_timeout=120).run()


# 1. default load -------------------------------------------------------------
t = time.perf_counter()
at = fresh()
check("Default load: no exception", not at.exception, f"{time.perf_counter() - t:.1f}s")
check("Default load: Wyoming / Mathematics / 8 preselected",
      (widget(at, "selectbox", "Jurisdiction").value, widget(at, "selectbox", "Subject").value,
       widget(at, "selectbox", "Grade").value) == ("Wyoming", "Mathematics", "8"))
check("Default load: shows a focus node and relationship table", bool(at.subheader) and len(at.dataframe) == 1)

# 2. most connected standard has a real neighborhood -----------------------------
widget(at, "radio", "Sort standards by").set_value("Most connected").run()
check("Sort by most connected: no exception", not at.exception)
n_neighbors = int(metric(at, "Neighbors shown"))
check("Sort by most connected: focus node has several neighbors", n_neighbors > 3, f"{n_neighbors} neighbors")

# 3. agraph renderer renders without error ---------------------------------------
widget(at, "radio", "Renderer").set_value("agraph").run()
check("agraph renderer: no exception", not at.exception)
widget(at, "radio", "Renderer").set_value("pyvis").run()

# 4. hub: truncation is announced and honest --------------------------------------
widget(at, "selectbox", "Jurisdiction").select("Multi-State").run()
widget(at, "selectbox", "Subject").select("Mathematics").run()
widget(at, "selectbox", "Grade").select("All").run()
widget(at, "radio", "Sort standards by").set_value("Most connected").run()
check("Hub: no exception", not at.exception)
shown_rels, _, total_rels = metric(at, "Relationships shown").partition(" of ")
hidden = int(metric(at, "Hidden by caps"))
check("Hub: 'Hidden by caps' == total - shown", hidden == int(total_rels) - int(shown_rels),
      f"shown {shown_rels} of {total_rels}, hidden {hidden}")
check("Hub: truncation warning displayed when hidden > 0",
      (hidden == 0) or any("Showing" in w.value for w in at.warning))

# 5. caps: raising the caps shows more, lowering shows fewer ----------------------
shown_default = int(shown_rels)
widget(at, "slider", "Max neighbors shown").set_value(200)
widget(at, "slider", "Max per relationship type").set_value(50)
t = time.perf_counter()
at.run()
dt = time.perf_counter() - t
shown_big = int(metric(at, "Relationships shown").partition(" of ")[0])
check("Caps 200/50: shows at least as many relationships", shown_big >= shown_default,
      f"{shown_default} -> {shown_big}")
check("Caps 200/50: rerun < 2 s (cached picker data, fresh neighborhood)", dt < 2.0, f"{dt:.2f}s")
widget(at, "slider", "Max neighbors shown").set_value(10)
widget(at, "slider", "Max per relationship type").set_value(5).run()
shown_small = int(metric(at, "Relationships shown").partition(" of ")[0])
check("Caps 10/5: shows fewer relationships", shown_small < shown_big, f"{shown_big} -> {shown_small}")
check("Caps 10/5: neighbors <= 10", int(metric(at, "Neighbors shown")) <= 10)

# 6. navigation: re-center on a neighbor, then Back ---------------------------------
before = at.subheader[0].value
next(b for b in at.button if b.label == "Re-center on this neighbor").click().run()
check("Re-center: no exception", not at.exception)
after = at.subheader[0].value
check("Re-center: focus changed", after != before, f"{before!r} -> {after!r}")
back = next(b for b in at.button if b.label.endswith("Back"))
check("Re-center: Back button enabled", not back.disabled)
back.click().run()
check("Back: returns to the previous focus", at.subheader[0].value == before)

# 6b. deep link opens the requested node and keeps the URL in sync ------------------
sys.path.insert(0, str(Path(__file__).resolve().parent))
import graph_queries as gq  # noqa: E402

_drv = gq.get_driver()
with _drv.session() as _s:
    _lc = _s.run("MATCH (l:LearningComponent) RETURN l.identifier AS id LIMIT 1").single()["id"]
dl = AppTest.from_file(APP, default_timeout=120)
dl.query_params["label"] = "LearningComponent"
dl.query_params["id"] = _lc
dl.query_params["cap"] = "30"
dl.run()
check("Deep link: no exception", not dl.exception)
check("Deep link: opens the requested LearningComponent", dl.subheader[0].value.startswith("Learning component"),
      dl.subheader[0].value)
check("Deep link: cap from URL applied to the slider", widget(dl, "slider", "Max neighbors shown").value == 30)
check("Deep link: URL keeps label and id", dl.query_params["id"] == [_lc] or dl.query_params["id"] == _lc)

# 7. an empty filter result does not crash ------------------------------------------
widget(at, "text_input", "Domain / strand contains").set_value("zzzz-no-such-domain").run()
check("Empty result set: no exception", not at.exception)

failed = [n for n, ok in results if not ok]
print(f"\nRESULT: {'PASS' if not failed else 'FAIL'} — {len(results) - len(failed)}/{len(results)} checks passed")
for n in failed:
    print("  FAILED:", n)
sys.exit(1 if failed else 0)
