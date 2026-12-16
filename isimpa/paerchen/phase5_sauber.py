# Phase 5 (Detailmodell): neues Projekt mit bereinigter DXF-Geometrie paerchen_gastraum_sauber.3ds, Materialien zuordnen, Quelle + Empfaenger anlegen,
# SPPS einstellen, speichern und rechnen.
# In der I-Simpa-Konsole ausfuehren (eigener Dateiname, nicht mit phase4.py der anderen Session verwechseln):
#   exec(open(r"C:\Users\simeo\AkustikSim\isimpa\paerchen\phase5_sauber.py", encoding="utf-8").read())
import json, traceback
import uictrl as ui

_DIR = r"C:\Users\simeo\AkustikSim\isimpa\paerchen"
_out = {"log": []}
ET = ui.element_type

def _log(msg):
    _out["log"].append(msg)
    print("[phase5] " + str(msg))

# Platzhalter-Materialien aus der I-Simpa-Bibliothek (idmateriau). Je Materialklasse ein
# eigenes, damit die Klassen im Solver getrennt bleiben; die echten Spektren werden
# danach headless gesetzt.
KLASSE_IDMAT = {"putz": 25, "holz_parkett": 22, "fenster_glas": 21,
                "holz_lackiert": 20, "sitzbank_gepolstert": 19, "offen": 24}
LAYER_KLASSE = {
    "DECKE": "putz", "WAND": "putz", "WAND_BUEHN": "putz", "WINDFANG": "putz",
    "BODEN": "holz_parkett", "PODEST_BUE": "holz_parkett",
    "FASSADE_GL": "fenster_glas",
    "TRESEN_PLA": "holz_lackiert", "TRESEN_KOR": "holz_lackiert", "RUECKBUFFE": "holz_lackiert",
    "ABLAGE": "holz_lackiert", "REGAL": "holz_lackiert", "FENSTERBAN": "holz_lackiert",
    "LAMELLEN": "holz_lackiert",
    "BANK": "sitzbank_gepolstert", "HOCHBANK": "sitzbank_gepolstert",
    "OEFFNUNG": "offen",
}
QUELLE = [9.74, 3.24, 1.7]
EMPFAENGER = [("bar_hocker", [4.74, 3.09, 1.2]), ("bank_links", [2.11, 2.14, 1.2]),
              ("fluegel_hinten", [2.71, 7.15, 1.6]), ("raummitte_fenster", [6.89, 1.19, 1.6])]

def _layer(label):
    return label.rstrip("0123456789")

def _find_prop(eid, prop, depth=3):
    """Element (eid oder Kind) suchen, das die Eigenschaft prop besitzt."""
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
    after = parent.getallelementbytype(child_type)
    new = [e for e in after if e not in before]
    return new[0] if new else None

try:
    ui.application.newproject()
    ok = ui.application.importscene(_DIR + r"\paerchen_gastraum_sauber.3ds", False, False)
    _log("importscene -> %s" % ok)
    root = ui.element(ui.application.getrootscene())

    # 1) Material je Layer setzen (leere Duplikat-Gruppen stoeren nicht)
    groups = root.getallelementbytype(ET.ELEMENT_TYPE_SCENE_GROUPESURFACES_GROUPE)
    gruppen = []
    for g in groups:
        el = ui.element(g)
        label = el.getinfos()["label"]
        klasse = LAYER_KLASSE.get(_layer(label))
        if klasse is None:
            _log("WARNUNG: Layer %s ohne Zuordnung" % label)
            continue
        el.updateentierconfig("idmat", KLASSE_IDMAT[klasse])
        gruppen.append({"id": g, "label": label, "klasse": klasse, "idmat": el.getentierconfig("idmat")})
    _out["gruppen"] = gruppen
    _log("%d Gruppen mit Material" % len(gruppen))

    # 2) Quelle
    src_root = root.getelementbytype(ET.ELEMENT_TYPE_SCENE_SOURCES)
    src = _new_child(src_root, ET.ELEMENT_TYPE_SCENE_SOURCES_SOURCE, ui.idevent.IDEVENT_NEW_SOURCE)
    pel = _find_prop(src, "pos_source")
    pel.updatepositionconfig("pos_source", QUELLE)
    _out["quelle"] = {"id": src, "label": ui.element(src).getinfos()["label"],
                      "pos": list(pel.getpositionconfig("pos_source"))}
    _log("Quelle: %s" % _out["quelle"])

    # 3) Punktempfaenger
    rec_root = root.getelementbytype(ET.ELEMENT_TYPE_SCENE_RECEPTEURSP)
    _out["empfaenger"] = []
    for name, pos in EMPFAENGER:
        r = _new_child(rec_root, ET.ELEMENT_TYPE_SCENE_RECEPTEURSP_RECEPTEUR, ui.idevent.IDEVENT_NEW_RECEPTEUR_P)
        pel = _find_prop(r, "pos_recepteur")
        pel.updatepositionconfig("pos_recepteur", pos)
        _out["empfaenger"].append({"name": name, "id": r, "label": ui.element(r).getinfos()["label"],
                                   "pos": list(pel.getpositionconfig("pos_recepteur"))})
    _log("Empfaenger: %s" % [(e["name"], e["label"]) for e in _out["empfaenger"]])

    # 4) SPPS: kurzer Erstlauf (danach rechne ich headless mit mehr Partikeln)
    core_root = ui.element(ui.application.getrootcore())
    spps = core_root.getelementbylibelle("SPPS")
    props = _find_prop(spps, "nbparticules")
    props.updateentierconfig("nbparticules", 50000)
    props.updatedecimalconfig("duree_simulation", 3.0)
    _out["spps"] = {"nbparticules": props.getentierconfig("nbparticules"),
                    "duree_simulation": props.getdecimalconfig("duree_simulation"),
                    "pasdetemps": props.getdecimalconfig("pasdetemps")}
    _log("SPPS: %s" % _out["spps"])

    # 5) Vernetzung: tetgen bricht mit Qualitaet 1.414 an kleinen Details ab -> 2.0, ohne Vorverarbeitung
    mesh = _find_prop(spps, "minratio")
    if mesh is not None:
        mesh.updatedecimalconfig("minratio", 2.0)
        if mesh.hasproperty("preprocess"):
            mesh.updateboolconfig("preprocess", False)
        _out["meshing"] = {"minratio": mesh.getdecimalconfig("minratio")}
    else:
        mesh = _find_prop(ui.application.getrootcore(), "minratio", 4)
        if mesh is not None:
            mesh.updatedecimalconfig("minratio", 2.0)
            _out["meshing"] = {"minratio": mesh.getdecimalconfig("minratio"), "ort": "core"}
        else:
            _out["meshing"] = "minratio nicht gefunden"
    _log("Vernetzung: %s" % _out["meshing"])

    ui.application.saveproject(_DIR + r"\paerchen_sauber.proj")
    _log("Projekt gespeichert")
except Exception:
    _out["error"] = traceback.format_exc()
    print(_out["error"])

with open(_DIR + r"\phase5_sauber.json", "w", encoding="utf-8") as fh:
    json.dump(_out, fh, ensure_ascii=False, indent=1)

if "error" not in _out:
    _log("starte SPPS-Rechnung ...")
    ui.application.sendevent(ui.element(spps), ui.idevent.IDEVENT_RUN_CALCULATION)
    ui.application.saveproject(_DIR + r"\paerchen_sauber.proj")
    _log("Rechnung gestartet/fertig - wenn I-Simpa noch rechnet: danach Projekt speichern (Strg+S)")
