"""SPPS-Läufe unter Linux ohne I-Simpa-GUI (Bausteine für tools/isimpa_dwg.py).

Ersetzt die drei GUI-Schritte, die bisher Windows brauchten:
  vernetzen()        Dreiecke + Material-ID -> scene.poly -> tetgen -pq -A -n -> mesh.cbin/tetramesh.mbin
                     (meshconv bildet Objet3D_maillage.cpp LoadMaillage/ToCBINFormat/GetTetraMesh nach)
  config_schreiben() config.xml aus einer GUI-Vorlage, Materialien/Quelle/Empfänger ersetzt
  empfaenger_lesen() Punktempfänger "Sound level.recp" (GABE) -> {Name: {"125 Hz": [...], ...}}
Die Binärdateien baut tools/isimpa_linux/bauen.sh (Standard ~/.cache/isimpa-linux/build).
"""
import json
import math
import os
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

WINDOWS = os.name == "nt"
# Linux: selbst gebaute Programme (bauen.sh); Windows: spps.exe/tetgen.exe der I-Simpa-Installation,
# meshconv/gabe2json/rscut2f32 als simpa_win.py mit dem Python von I-Simpa (libsimpa).
BIN = Path(os.environ.get("ISIMPA_BIN", r"C:\Program Files\I-SIMPA" if WINDOWS
                          else Path.home() / ".cache" / "isimpa-linux" / "build"))


def _prog(name):
    if not WINDOWS:
        return [str(BIN / name)]
    if name in ("spps", "tetgen"):
        return [str(BIN / f"{name}.exe")]
    if name in ("meshconv", "gabe2json", "rscut2f32"):
        return [str(BIN / "python.exe"), str(Path(__file__).with_name("simpa_win.py")), name]
    raise NotImplementedError(f"{name} gibt es unter Windows nicht (nur Linux-Build)")
VORLAGE = Path(__file__).with_name("config_vorlage.xml")
OKTAVEN = [125, 250, 500, 1000, 2000, 4000]


def vernetzen(dreiecke, ordner, qualitaet=2.0, max_volumen=None):
    """dreiecke: Liste ((p1, p2, p3), idMat) mit p = (x, y, z) in m. Gibt meshconv-Ausgabe zurück."""
    ordner = Path(ordner)
    ordner.mkdir(parents=True, exist_ok=True)
    index, V, F = {}, [], []
    for tri, mat in dreiecke:
        ids = []
        for p in tri:
            k = tuple(round(c, 5) for c in p)
            if k not in index:
                index[k] = len(V)
                V.append(k)
            ids.append(index[k])
        if len(set(ids)) == 3:
            F.append((*ids, mat))
    zeilen = [f"{len(V)} {len(F)}"] + [f"{x} {y} {z}" for x, y, z in V] + [f"{a} {b} {c} {m}" for a, b, c, m in F]
    (ordner / "modell.txt").write_text("\n".join(zeilen) + "\n")
    poly = [f"{len(V)} 3 0 0"] + [f"{i + 1} {x} {y} {z}" for i, (x, y, z) in enumerate(V)]
    poly += [f"{len(F)} 1"]
    for i, (a, b, c, _) in enumerate(F):
        poly += [f"1 0 {i}", f"3 {a + 1} {b + 1} {c + 1}"]
    poly += ["0", "0"]
    (ordner / "scene_mesh.poly").write_text("\n".join(poly) + "\n")
    arg = f"-pq{qualitaet}AnQ" + (f"a{max_volumen}" if max_volumen else "")
    r = subprocess.run([*_prog("tetgen"), arg, "scene_mesh.poly"], cwd=ordner, capture_output=True, text=True)
    if r.returncode != 0 or not (ordner / "scene_mesh.1.ele").exists():
        raise RuntimeError("tetgen: " + r.stdout[-2000:] + r.stderr[-2000:])
    r = subprocess.run([*_prog("meshconv"), "modell.txt", "scene_mesh.1", "."], cwd=ordner,
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("meshconv: " + r.stdout + r.stderr)
    for f in ordner.glob("scene_mesh.1.*"):
        f.unlink()
    return r.stdout.strip()


def vernetzen_plc(punkte, facetten, loecher, ordner, qualitaet=None, max_volumen=None):
    """Vernetzung aus einem stückweise linearen Modell (tetgen-.poly) mit Polygonfacetten.

    punkte: [(x, y, z)], facetten: [([Punktindizes eines ebenen Polygons], idMat)],
    loecher: Punkte in geschlossenen Körpern (Einbauten, Gäste), die nicht vernetzt werden.
    qualitaet=None: reine eingeschränkte Delaunay-Vernetzung (tetgen -p) ohne Verfeinerung. Bei dünnen
    Bauteilen (Latten, Platten, 1-cm-Fugen) erzeugt -pq über eine Million Tetraeder; SPPS verliert im
    groben Netz weniger Teilchen (0,1 % statt 2-3 %) und rechnet etwa dreimal so schnell.
    Die Modellflächen für SPPS sind die Randdreiecke, die tetgen aus den Facetten bildet
    (meshconv --facetten); das Material folgt dem Facettenmarker."""
    ordner = Path(ordner)
    ordner.mkdir(parents=True, exist_ok=True)
    poly = [f"{len(punkte)} 3 0 0"] + [f"{i + 1} {x:.6f} {y:.6f} {z:.6f}" for i, (x, y, z) in enumerate(punkte)]
    poly += [f"{len(facetten)} 1"]
    for i, (ids, _) in enumerate(facetten):
        poly += [f"1 0 {i}", f"{len(ids)} " + " ".join(str(k + 1) for k in ids)]
    poly += [str(len(loecher))] + [f"{i + 1} {x:.6f} {y:.6f} {z:.6f}" for i, (x, y, z) in enumerate(loecher)]
    poly += ["0"]
    (ordner / "scene_mesh.poly").write_text("\n".join(poly) + "\n")
    (ordner / "material.txt").write_text("\n".join([str(len(facetten))] + [str(m) for _, m in facetten]) + "\n")
    arg = "-p" + (f"q{qualitaet}" if qualitaet else "") + "nQ" + (f"a{max_volumen}" if max_volumen else "")
    r = subprocess.run([*_prog("tetgen"), arg, "scene_mesh.poly"], cwd=ordner, capture_output=True, text=True)
    if r.returncode != 0 or not (ordner / "scene_mesh.1.ele").exists():
        raise RuntimeError("tetgen: " + r.stdout[-3000:] + r.stderr[-2000:])
    r = subprocess.run([*_prog("meshconv"), "--facetten", "material.txt", "scene_mesh.1", "."], cwd=ordner,
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("meshconv: " + r.stdout + r.stderr)
    for f in ordner.glob("scene_mesh.1.*"):
        f.unlink()
    return r.stdout.strip()


def _baender(werte):
    """Oktavwerte 125-4000 Hz -> Wert je Terzband der Vorlage (nächstes Oktavband, logarithmisch)."""
    return lambda f: werte[min(range(6), key=lambda k: abs(math.log(f / OKTAVEN[k])))]


def config_schreiben(ordner, materialien, quelle, empfaenger, seed=1, teilchen=250000, dauer=3.0, schnitte=(),
                     zeitschritt=0.01):
    """materialien: {idMat: (alpha[6], s[6])}; quelle: (x, y, z); empfaenger: [(name, (x, y, z)), ...];
    schnitte: Schnitt-Flächenempfänger [(name, a, b, c, aufloesung)] mit Eckpunkten a, b, c wie in I-Simpa;
    zeitschritt: pasdetemps in s (Auflösung der Energie-Zeitreihen, Vorlage 10 ms)."""
    ordner = Path(ordner)
    tree = ET.parse(VORLAGE)
    r = tree.getroot()
    sim = r.find("simulation")
    if WINDOWS:  # Pfade wie in den GUI-Läufen, Richtcharakteristiken aus der I-Simpa-Installation
        r.set("workingdirectory", str(ordner.resolve()) + "\\")
    else:
        r.set("workingdirectory", str(ordner.resolve()) + "/")
        for k in ("recepteurss_directory", "particules_directory"):
            sim.set(k, sim.get(k).replace("\\", "/"))
        sim.set("directivities_directory", str(ordner.resolve()) + "/")
    sim.set("nbparticules", str(teilchen))
    sim.set("random_seed", str(seed))
    sim.set("duree_simulation", str(dauer))
    sim.set("pasdetemps", str(zeitschritt))
    sa = r.find("surface_absorption_enum")
    vorlage = sa.find("type_surface")
    for el in list(sa):
        sa.remove(el)
    for mid, (alpha, s) in sorted(materialien.items()):
        el = ET.fromstring(ET.tostring(vorlage))
        el.set("id", str(mid))
        a_, s_ = _baender(alpha), _baender(s)
        for b in el.findall("bfreq"):
            f = float(b.get("freq"))
            b.set("absorb", str(a_(f)))
            b.set("diffusion", str(s_(f)))
            b.set("loi", "2")
        sa.append(el)
    src = r.find("sources").find("source")
    for k, v in zip("xyz", quelle):
        src.set(k, str(v))
    rp = r.find("recepteursp")
    rvorlage = rp.find("recepteur_ponctuel")
    for el in list(rp):
        rp.remove(el)
    for j, (name, p) in enumerate(empfaenger, 1):
        el = ET.fromstring(ET.tostring(rvorlage))
        el.set("id", str(9000 + j))
        el.set("name", name)
        el.set("lbl", name)
        for k, v in zip("xyz", p):
            el.set(k, str(v))
        rp.append(el)
    rs = r.find("recepteurss")
    for el in list(rs):
        rs.remove(el)
    for j, (name, a, b, c, res) in enumerate(schnitte, 1):
        el = ET.SubElement(rs, "recepteur_surfacique_coupe", id=str(9500 + j), name=name, lbl=name,
                           resolution=str(res))
        for k, p in zip("abc", (a, b, c)):
            for ax, v in zip("xyz", p):
                el.set(k + ax, str(v))
    tree.write(ordner / "config.xml", encoding="utf-8", xml_declaration=True)


def rechnen(ordner):
    ordner = Path(ordner)
    with open(ordner / "solver.log", "wb") as log:
        subprocess.run([*_prog("spps"), str((ordner / "config.xml").resolve())], cwd=ordner,
                       stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    return fertig(ordner)


def fertig(ordner):
    log = Path(ordner) / "solver.log"
    return log.exists() and "End of calculation" in log.read_text(errors="ignore")


def empfaenger_lesen(ordner):
    """{Empfängername: {"125 Hz": [Energie je Zeitschritt], ...}} aus Punctual receivers/*/Sound level.recp."""
    base = Path(ordner) / "Punctual receivers"
    out = {}
    for d in sorted(base.iterdir()):
        f = d / "Sound level.recp"
        if not f.exists():
            continue
        r = subprocess.run([*_prog("gabe2json"), str(f)], capture_output=True, text=True, check=True)
        cols = json.loads(r.stdout)[0]
        out[d.name] = {k: v for k, v in cols.items() if k.endswith(" Hz")}
    return out


def schnitte_exportieren(ordner, ziel, band="1000 Hz"):
    """Schnitt-Flächenempfänger eines Bandes -> ziel/<schnitt>.json/.f32 (Format von isimpa_export_schnitte.py)."""
    ziel = Path(ziel)
    ziel.mkdir(parents=True, exist_ok=True)
    f = Path(ordner) / "Surface receiver" / band / "rs_cut.csbin"
    subprocess.run([*_prog("rscut2f32"), str(f), str(ziel)], check=True, capture_output=True)
