# Phase 4: Projekt aus der wasserdichten Geometrie gastraum.3ds (tools/isimpa_geometrie.py)
# aufbauen, Platzhalter-Materialien je Materialklasse, Quelle + Empfaenger, SPPS, speichern, rechnen.
# In der I-Simpa-Konsole:
#   exec(open(r"C:\Users\simeo\AkustikSim\isimpa\paerchen\phase4.py", encoding="utf-8").read())
import json, traceback
import uictrl as ui

_DIR = r"C:\Users\simeo\AkustikSim\isimpa\paerchen"
_out = {"log": []}
ET = ui.element_type

def _log(msg):
    _out["log"].append(msg)
    print("[phase4] " + str(msg))

# Gruppe -> Klasse. Je Klasse ein eigenes Bibliotheksmaterial (Platzhalter), damit die
# Klassen in config.xml getrennt sind; die echten Spektren setzt danach modify_run.
GRUPPE_KLASSE = {
    "BODEN": "boden", "DECKE": "putz", "WAENDE": "putz", "FASSADE": "glas",
    "THEKE": "holz_lackiert", "RUECKBUFFE": "holz_lackiert", "STEHTRESEN": "holz_lackiert",
    "WANDTRESEN": "holz_lackiert", "SCHRANK_BU": "holz_lackiert", "SCHRANK_FA": "holz_lackiert",
    "BUEHNE": "buehne", "BANK_LINKS": "sitzbank", "BANK_RECHT": "sitzbank",
}
KLASSE_IDMAT = {"putz": 25, "boden": 22, "glas": 21, "holz_lackiert": 20, "sitzbank": 19, "buehne": 23}
QUELLE = [9.74, 3.24, 1.7]
EMPFAENGER = [("bar_hocker", [4.74, 3.09, 1.2]), ("bank_links", [2.11, 2.14, 1.2]),
              ("fluegel_hinten", [2.71, 7.15, 1.6]), ("raummitte_fenster", [6.89, 1.19, 1.6])]

def _find_prop(eid, prop, depth=3):
    el = ui.element(eid)
    if el.hasproperty(prop):
        return el
    if depth > 0:
        for c in el.childs():
            r = _find_prop(c[0], prop, depth - 1)
            if r is not None:
                return r
    return None

def _new_child(parent_id, child_type, event):
    parent = ui.element(parent_id)
    before = set(parent.getallelementbytype(child_type))
    ui.application.sendevent(parent, event)
    new = [e for e in parent.getallelementbytype(child_type) if e not in before]
    return new[0] if new else None

spps = None
try:
    ui.application.newproject()
    ok = ui.application.importscene(_DIR + r"\gastraum.3ds", False, True)
    _log("importscene -> %s" % ok)
    root = ui.element(ui.application.getrootscene())
    surf_root = root.getelementbytype(ET.ELEMENT_TYPE_SCENE_GROUPESURFACES)

    gruppen = []
    for g in root.getallelementbytype(ET.ELEMENT_TYPE_SCENE_GROUPESURFACES_GROUPE):
        el = ui.element(g)
        label = el.getinfos()["label"]
        name = label.rstrip("0123456789")
        # Hinweis: "aire" ist direkt nach dem Import noch 0 - daher keine Leer-Pruefung.
        aire = None
        klasse = GRUPPE_KLASSE.get(name)
        if klasse is None:
            _log("WARNUNG: Gruppe %s ohne Zuordnung" % label)
            continue
        el.updateentierconfig("idmat", KLASSE_IDMAT[klasse])
        gruppen.append({"label": label, "klasse": klasse, "aire_m2": aire,
                        "idmat": el.getentierconfig("idmat")})
    _out["gruppen"] = gruppen
    _log("%d Gruppen mit Material" % len(gruppen))

    src_root = root.getelementbytype(ET.ELEMENT_TYPE_SCENE_SOURCES)
    src = _new_child(src_root, ET.ELEMENT_TYPE_SCENE_SOURCES_SOURCE, ui.idevent.IDEVENT_NEW_SOURCE)
    _find_prop(src, "pos_source").updatepositionconfig("pos_source", QUELLE)
    _log("Quelle angelegt")

    rec_root = root.getelementbytype(ET.ELEMENT_TYPE_SCENE_RECEPTEURSP)
    _out["empfaenger"] = []
    for name, pos in EMPFAENGER:
        r = _new_child(rec_root, ET.ELEMENT_TYPE_SCENE_RECEPTEURSP_RECEPTEUR, ui.idevent.IDEVENT_NEW_RECEPTEUR_P)
        _find_prop(r, "pos_recepteur").updatepositionconfig("pos_recepteur", pos)
        _out["empfaenger"].append({"name": name, "label": ui.element(r).getinfos()["label"]})
    _log("Empfaenger: %s" % [(e["name"], e["label"]) for e in _out["empfaenger"]])

    core_root = ui.element(ui.application.getrootcore())
    spps = core_root.getelementbylibelle("SPPS")
    props = _find_prop(spps, "nbparticules")
    props.updateentierconfig("nbparticules", 20000)
    props.updatedecimalconfig("duree_simulation", 2.0)
    _log("SPPS-Erstlauf: 20000 Partikel, 2 s")

    ui.application.saveproject(_DIR + r"\gastraum.proj")
    _log("Projekt gespeichert: gastraum.proj")
except Exception:
    _out["error"] = traceback.format_exc()
    print(_out["error"])

with open(_DIR + r"\phase4.json", "w", encoding="utf-8") as fh:
    json.dump(_out, fh, ensure_ascii=False, indent=1)

if "error" not in _out:
    _log("starte SPPS-Rechnung ...")
    ui.application.sendevent(ui.element(spps), ui.idevent.IDEVENT_RUN_CALCULATION)
    ui.application.saveproject(_DIR + r"\gastraum.proj")
    _log("fertig")
