"""Windows-Gegenstück zu meshconv.cpp und gabe2json.cpp (über libsimpa statt eigener C++-Programme).

Muss mit dem Python von I-Simpa laufen:
    "C:\\Program Files\\I-SIMPA\\python.exe" simpa_win.py meshconv --facetten material.txt scene_mesh.1 .
    "C:\\Program Files\\I-SIMPA\\python.exe" simpa_win.py gabe2json "Sound level.recp"
lauf.py ruft es unter Windows anstelle der Linux-Programme auf; Verhalten wie dort.
"""
import json
import os
import sys

ISIMPA = os.environ.get("ISIMPA_DIR", r"C:\Program Files\I-SIMPA")
sys.path.insert(0, os.path.join(ISIMPA, "libsimpa"))
sys.path.insert(0, ISIMPA)
import libsimpa as ls  # noqa: E402


def lines(p):
    out = []
    with open(p) as f:
        for l in f:
            l = l.split("#", 1)[0].split()
            if l:
                out.append(l)
    return out


def meshconv(argv):
    facetten = argv[0] == "--facetten"
    o = 1 if facetten else 0
    modell, pre, out = argv[o], argv[o + 1], argv[o + 2]
    io = ls.ioModel()
    N = lines(pre + ".node")
    F = lines(pre + ".face")
    if not facetten:
        M = lines(modell)
        nv, nf = int(M[0][0]), int(M[0][1])
        for i in range(nv):
            io.vertices.push_back(ls.t_pos(*(float(x) for x in M[1 + i][:3])))
        for i in range(nf):
            a, b, c, m = (int(x) for x in M[1 + nv + i][:4])
            io.faces.push_back(ls.ioFace(a, b, c, m, -1, -1))
    else:
        facet_mat = [int(w[0]) for w in lines(modell)[1:]]
        n0 = int(N[0][0])
        pos = [None] * n0
        for w in N[1:1 + n0]:
            pos[int(w[0]) - 1] = (float(w[1]), float(w[2]), float(w[3]))
        for p in pos:
            io.vertices.push_back(ls.t_pos(*p))
        for w in F[1:1 + int(F[0][0])]:
            mk = int(w[4])
            if not 0 <= mk < len(facet_mat):
                sys.exit(f"Facettenmarker ohne Material: {mk}")
            io.faces.push_back(ls.ioFace(int(w[1]) - 1, int(w[2]) - 1, int(w[3]) - 1, facet_mat[mk], -1, -1))
    if not ls.CformatBIN().ExportBIN(os.path.join(out, "mesh.cbin"), io):
        sys.exit("cbin fehlgeschlagen")

    tm = ls.trimeshmodel()
    nn = int(N[0][0])
    knoten = [None] * nn
    for w in N[1:1 + nn]:
        knoten[int(w[0]) - 1] = (float(w[1]), float(w[2]), float(w[3]))
    for p in knoten:
        tm.nodes.push_back(ls.t_binNode(*p))
    E = lines(pre + ".ele")
    nt = int(E[0][0])
    nattr = int(E[0][2]) if len(E[0]) > 2 else 0
    tets = [None] * nt
    vt = [[] for _ in range(nn)]
    for w in E[1:1 + nt]:
        tid = int(w[0]) - 1
        a, b, c, d = (int(x) - 1 for x in w[1:5])
        idv = int(float(w[5])) if nattr > 0 else 0
        fv = [[b, d, c], [c, d, a], [a, d, b], [b, c, a]]
        tets[tid] = [(a, b, c, d), idv, fv, [-1] * 4, [0] * 4]
        for v in (a, b, c, d):
            vt[v].append(tid)
    gesetzt = 0
    for i, w in enumerate(F[1:1 + int(F[0][0])], 1):
        s = sorted(int(x) - 1 for x in w[1:4])
        marker = i - 1 if facetten else int(w[4])
        for t in vt[s[0]]:
            T = tets[t]
            for k in range(4):
                if sorted(T[2][k]) == s:
                    T[3][k] = marker
                    gesetzt += 1
                    break
    G = lines(pre + ".neigh")
    for w in G[1:]:
        tid = int(w[0]) - 1
        tets[tid][4] = [int(x) - 1 for x in w[1:5]]
    for (a, b, c, d), idv, fv, mk, nb in tets:
        T = ls.bintetrahedre()
        T.vertices = ls.ivec4(a, b, c, d)
        T.idVolume = idv
        for k in range(4):
            f = ls.bintetraface()
            f.vertices = ls.ivec3(*fv[k])
            f.marker = mk[k]
            f.neighbor = nb[k]
            T.setFace(k, f)
        tm.tetrahedres.push_back(T)
    mb = ls.CMBIN()
    if not mb.SaveMesh(os.path.join(out, "tetramesh.mbin"), tm):
        sys.exit("mbin fehlgeschlagen")
    vol = ls.CMBIN.ComputeVolume(tm)
    print(f"Knoten {nn} Tetraeder {nt} Randflaechen {int(F[0][0])} markiert {gesetzt} Volumen {vol}")


def gabe2json(argv):
    res = []
    for p in argv:
        g = ls.Gabe_rw()
        if not g.Load(p):
            sys.exit(f"nicht lesbar: {p}")
        cols = {}
        for c in range(g.size()):
            t = g.GetColTitle(c)
            try:
                cols[t] = list(g.ReadColFloat(c))
            except Exception:
                cols[t] = list(g.ReadColStr(c))
        res.append(cols)
    json.dump(res, sys.stdout)


def rscut2f32(argv):
    """rs_cut.csbin -> AUSGABE/<schnitt>.json (Dreiecke, dt, n_t) + <schnitt>.f32 (Energie [Dreieck x Zeitschritt])."""
    import array
    path, out = argv[0], argv[1]
    d = ls.rsurf_data()
    if not ls.rsurf_io.Load(path, d):
        sys.exit(f"nicht lesbar: {path}")
    nodes = []
    for i in range(d.GetNodesCount()):
        p = d.GetNodePositionValue(i)  # vec3: nicht iterieren (kein Bounds-Check)
        nodes.append([p[0], p[1], p[2]])
    nt = d.GetTimeStepCount()
    for r in range(d.GetRsCount()):
        name = d.GetRsName(r)
        nf = d.GetRsFaceCount(r)
        tris, e = [], array.array("f", [0.0]) * (nf * nt)
        for f in range(nf):
            v = d.GetFaceVertices(r, f)
            tris.append([nodes[v[0]], nodes[v[1]], nodes[v[2]]])
            for k in range(d.GetFaceRecordCount(r, f)):
                e[f * nt + d.GetFaceTimeStep(r, f, k)] += d.GetFaceEnergy(r, f, k)
        with open(os.path.join(out, name + ".json"), "w") as fh:
            json.dump({"name": name, "dt": d.GetTimeStep(), "n_t": nt, "dreiecke": tris}, fh)
        with open(os.path.join(out, name + ".f32"), "wb") as fh:
            e.tofile(fh)
        print(f"{name} {nf} Dreiecke, {nt} Zeitschritte")


if __name__ == "__main__":
    {"meshconv": meshconv, "gabe2json": gabe2json, "rscut2f32": rscut2f32}[sys.argv[1]](sys.argv[2:])
