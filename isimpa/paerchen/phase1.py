# Phase 1: neues Projekt, 3DS importieren, API und Projektbaum in phase1.json schreiben.
# In der I-Simpa-Konsole ausfuehren:
#   exec(open(r"C:\Users\simeo\AkustikSim\isimpa\paerchen\phase1.py", encoding="utf-8").read())
import json, traceback
import uictrl as ui

_DIR = r"C:\Users\simeo\AkustikSim\isimpa\paerchen"
_out = {"log": []}

def _log(msg):
    _out["log"].append(msg)
    print("[phase1] " + str(msg))

def _node(eid, depth, maxd):
    el = ui.element(eid)
    try:
        inf = el.getinfos()
    except Exception as e:
        inf = {"error": str(e)}
    n = {"id": eid, "infos": {k: (v if isinstance(v, (int, float, str, bool)) else repr(v)) for k, v in inf.items()}}
    kids = el.childs()
    if depth < maxd:
        n["c"] = [_node(c[0], depth + 1, maxd) for c in kids]
    else:
        n["nchild"] = len(kids)
    return n

try:
    _out["element_type"] = {n: int(getattr(ui.element_type, n)) for n in dir(ui.element_type) if n.startswith("ELEMENT_TYPE")}
    _out["idevent"] = {n: int(getattr(ui.idevent, n)) for n in dir(ui.idevent) if n.startswith("IDEVENT")}
    _out["element_api"] = {n: (getattr(ui.element, n).__doc__ or "")[:400] for n in dir(ui.element) if not n.startswith("_")}

    ui.application.newproject()
    _log("neues Projekt")
    ok = ui.application.importscene(_DIR + r"\paerchen_gastraum.3ds", False, True)
    _log("importscene -> %s" % ok)

    root = ui.element(ui.application.getrootscene())
    grp = root.getallelementbytype(ui.element_type.ELEMENT_TYPE_SCENE_GROUPESURFACES_GROUPE)
    _out["groups"] = [_node(g, 0, 2) for g in grp]
    _log("%d Flaechengruppen" % len(grp))

    _out["scene_tree"] = _node(ui.application.getrootscene(), 0, 3)
    _out["core_tree"] = _node(ui.application.getrootcore(), 0, 3)

    mats = {}
    for n, t in _out["element_type"].items():
        if "MATERIAU" in n and "GROUPE" not in n:
            ids = root.getallelementbytype(getattr(ui.element_type, n))
            mats[n] = [_node(i, 0, 0)["infos"] for i in ids[:400]]
    _out["materials"] = mats
    _log("Materialtypen: " + ", ".join("%s=%d" % (k, len(v)) for k, v in mats.items()))

    ui.application.saveproject(_DIR + r"\paerchen_gastraum.proj")
    _log("Projekt gespeichert")
except Exception:
    _out["error"] = traceback.format_exc()
    print(_out["error"])

with open(_DIR + r"\phase1.json", "w", encoding="utf-8") as fh:
    json.dump(_out, fh, ensure_ascii=False, indent=1)
print("[phase1] fertig -> phase1.json")
