# Phase 4: Projekt aus der wasserdichten Geometrie gastraum.3ds (tools/isimpa_geometrie.py)
# aufbauen, je Materialklasse ein Projekt-Material (Spektrum aus materials.json, Streugesetz
# Lambert), Quelle + Empfaenger, SPPS, speichern, rechnen.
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
    "PERSONEN": "person", "VORHANG": "vorhang",
}
KLASSE_IDMAT = {"putz": 25, "boden": 22, "glas": 21, "holz_lackiert": 20, "sitzbank": 19,
                "buehne": 23, "person": 24, "vorhang": 21}
# Je Klasse wird ein Projekt-Material (User material) mit dem echten Spektrum aus materials.json
# angelegt. Streugesetz: Die Bibliotheksmaterialien stehen auf "Specular" (loi = 0) - damit ignoriert
# SPPS den Streugrad komplett. Hier wird fuer alle Baender Lambert (loi = 2) gesetzt.
KLASSE_MATERIAL = {"putz": "putz", "boden": "holz_parkett", "glas": "fenster_glas",
                   "holz_lackiert": "holz_lackiert", "sitzbank": "sitzbank_gepolstert",
                   "buehne": "holz_parkett", "person": "person_stehend",
                   "vorhang": "filzvorhang_vor_glas"}
LOI_LAMBERT = 2
# Glatter Putz mit s = 0,05 unterschaetzt die Streuung einer moeblierten Gastwirtschaft (Fenster-
# laibungen, Bilder, Lampen, Regale). Sensitivitaetsstudie Dez. 2026: Waende/Decke s = 0,10...0,30.
STREUUNG_UEBERSCHREIBEN = {"putz": [0.10, 0.15, 0.20, 0.25, 0.30, 0.30]}
_MATERIALS_JSON = r"C:\Users\simeo\AkustikSim\materials.json"
# Andere Geometrie: vor dem exec z. B. VARIANTE = "voll" setzen -> gastraum_voll.3ds/.proj
_NAME = "gastraum" + ("_" + VARIANTE if globals().get("VARIANTE") else "")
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

def _descendants(eid, depth=6):
    out = []
    for c in ui.element(eid).childs():
        out.append(c[0])
        if depth > 0:
            out.extend(_descendants(c[0], depth - 1))
    return out

def _band_value(freq, werte, bands):
    # Terzband -> naechstes Oktavband (logarithmisch), ausserhalb 125-4000 Hz Randwert
    import math
    i = min(range(len(bands)), key=lambda k: abs(math.log(freq / bands[k])))
    return werte[i]

def _user_material(bdd_user, klasse, spec, bands):
    """Legt ein User-Material an, setzt Spektrum + Lambert, gibt (element_id, idmat, info) zurueck."""
    mid = _new_child(bdd_user, ET.ELEMENT_TYPE_SCENE_BDD_MATERIAUX_USER_MATERIAU, ui.idevent.IDEVENT_NEW_USERMAT)
    if mid is None:
        raise RuntimeError("IDEVENT_NEW_USERMAT hat kein Material angelegt")
    mat = ui.element(mid)
    alpha = spec["absorption"]
    streu = STREUUNG_UEBERSCHREIBEN.get(klasse, spec["scattering"])
    n_band, idmat = 0, None
    for d in _descendants(mid):
        el = ui.element(d)
        if not el.hasproperty("loi"):
            continue
        name = el.getinfos()["name"]
        try:
            freq = float(str(name).split()[0])
        except ValueError:
            continue
        el.updatelistconfig("loi", LOI_LAMBERT)
        el.updatedecimalconfig("absorb", _band_value(freq, alpha, bands))
        el.updatedecimalconfig("diffusion", _band_value(freq, streu, bands))
        n_band += 1
    info = {"klasse": klasse, "element": mid, "baender": n_band,
            "xmlid": str(mat.getinfos()["xmlIdElement"])}
    return mid, idmat, info

def _idmat_aus_projekt(proj_path):
    """uictrl liefert die idmateriau eines User-Materials nicht. Sie steht aber im gespeicherten
    Projekt: <usermat wxid=xmlIdElement><materiau idmateriau=...>. -> {xmlid: idmat}"""
    import zipfile, re
    z = zipfile.ZipFile(proj_path)
    name = [n for n in z.namelist() if n.endswith("projet_config.xml") and "/report/" not in n][0]
    s = z.read(name).decode("utf-8", "replace")
    return {m.group(1): int(m.group(2)) for m in
            re.finditer(r'<usermat [^>]*wxid="(\d+)"[^>]*>\s*<materiau [^>]*idmateriau="(\d+)"', s)}

spps = None
try:
    ui.application.newproject()
    ok = ui.application.importscene(_DIR + "\\" + _NAME + ".3ds", False, True)
    _log("importscene -> %s" % ok)
    root = ui.element(ui.application.getrootscene())
    surf_root = root.getelementbytype(ET.ELEMENT_TYPE_SCENE_GROUPESURFACES)

    with open(_MATERIALS_JSON, encoding="utf-8") as fh:
        _lib = json.load(fh)
    _bands = _lib["_bands"]
    bdd_user = root.getelementbytype(ET.ELEMENT_TYPE_SCENE_BDD_MATERIAUX_USER)
    _out["materialien"] = []
    for klasse in sorted(set(GRUPPE_KLASSE.values())):
        mid, idmat, info = _user_material(bdd_user, klasse, _lib[KLASSE_MATERIAL[klasse]], _bands)
        _out["materialien"].append(info)
    ui.application.saveproject(_DIR + "\\" + _NAME + ".proj")
    _ids = _idmat_aus_projekt(_DIR + "\\" + _NAME + ".proj")
    for info in _out["materialien"]:
        klasse = info["klasse"]
        idmat = _ids.get(info["xmlid"])
        info["idmat"] = idmat
        if idmat is not None and info["baender"] > 0:
            KLASSE_IDMAT[klasse] = idmat
        else:
            _log("WARNUNG: Material %s nicht vollstaendig (idmat=%s, Baender=%d) - Bibliotheksplatzhalter"
                 % (klasse, idmat, info["baender"]))
    _log("User-Materialien (Lambert): %s" % KLASSE_IDMAT)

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

    ui.application.saveproject(_DIR + "\\" + _NAME + ".proj")
    _log("Projekt gespeichert: " + _NAME + ".proj")
except Exception:
    _out["error"] = traceback.format_exc()
    print(_out["error"])

with open(_DIR + r"\phase4_" + _NAME + ".json", "w", encoding="utf-8") as fh:
    json.dump(_out, fh, ensure_ascii=False, indent=1)

if "error" not in _out:
    _log("starte SPPS-Rechnung ...")
    ui.application.sendevent(ui.element(spps), ui.idevent.IDEVENT_RUN_CALCULATION)
    ui.application.saveproject(_DIR + "\\" + _NAME + ".proj")
    _log("fertig")
