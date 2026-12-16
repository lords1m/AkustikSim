// Ersetzt den Vernetzungsschritt der I-Simpa-GUI:
// liest modell.txt (Dreiecke mit Material-ID) und die tetgen-Ausgabe (-pq -A -n),
// schreibt mesh.cbin und tetramesh.mbin wie Objet3D_maillage.cpp (LoadMaillage/ToCBINFormat/GetTetraMesh).
#include <input_output/bin.h>
#include <input_output/importExportMaillage/mbin.h>
#include <fstream>
#include <sstream>
#include <iostream>
#include <vector>
#include <map>
#include <array>
#include <algorithm>
using namespace std;

static vector<vector<string>> lines(const string& p) {
  ifstream f(p); vector<vector<string>> out; string l;
  if (!f) { cerr << "fehlt: " << p << endl; exit(2); }
  while (getline(f, l)) { auto c = l.find('#'); if (c != string::npos) l = l.substr(0, c);
    istringstream s(l); vector<string> w; string t; while (s >> t) w.push_back(t); if (!w.empty()) out.push_back(w); }
  return out;
}

int main(int argc, char** argv) {
  if (argc < 4) { cerr << "meshconv modell.txt tetgen_prefix ausgabeordner\n"
                       << "meshconv --facetten material.txt tetgen_prefix ausgabeordner\n"
                       << "  (Modellflaechen = Randdreiecke aus tetgen .face, Material je Facettenmarker)\n"; return 1; }
  bool facetten = string(argv[1]) == "--facetten";
  int o = facetten ? 1 : 0;
  string modell = argv[1+o], pre = argv[2+o], out = argv[3+o];
  formatCoreBIN::ioModel model;
  vector<int> facetMat;
  if (!facetten) {
  // modell.txt: nv nf / nv Zeilen x y z / nf Zeilen a b c idMat (0-basiert)
  auto M = lines(modell);
  int nv = stoi(M[0][0]), nf = stoi(M[0][1]);
  for (int i = 0; i < nv; i++) model.vertices.push_back(formatCoreBIN::t_pos(stof(M[1+i][0]), stof(M[1+i][1]), stof(M[1+i][2])));
  for (int i = 0; i < nf; i++) { auto& w = M[1+nv+i];
    model.faces.push_back(formatCoreBIN::ioFace(stoi(w[0]), stoi(w[1]), stoi(w[2]), stoi(w[3]), -1, -1)); }
  } else {
    // material.txt: n / n Zeilen idMat (Index = Facettenmarker der .poly)
    auto M = lines(modell);
    for (size_t i = 1; i < M.size(); i++) facetMat.push_back(stoi(M[i][0]));
    auto N0 = lines(pre + ".node");
    int n0 = stoi(N0[0][0]);
    model.vertices.resize(n0);
    for (int i = 1; i <= n0; i++) model.vertices[stoi(N0[i][0]) - 1] = formatCoreBIN::t_pos(stof(N0[i][1]), stof(N0[i][2]), stof(N0[i][3]));
    auto F0 = lines(pre + ".face");
    for (int i = 1; i <= stoi(F0[0][0]); i++) { auto& w = F0[i]; int mk = stoi(w[4]);
      if (mk < 0 || mk >= (int)facetMat.size()) { cerr << "Facettenmarker ohne Material: " << mk << endl; return 5; }
      model.faces.push_back(formatCoreBIN::ioFace(stoi(w[1]) - 1, stoi(w[2]) - 1, stoi(w[3]) - 1, facetMat[mk], -1, -1)); }
  }
  formatCoreBIN::CformatBIN cb;
  if (!cb.ExportBIN((out + "/mesh.cbin").c_str(), model)) { cerr << "cbin fehlgeschlagen\n"; return 3; }

  formatMBIN::trimeshmodel tm;
  auto N = lines(pre + ".node");
  int nn = stoi(N[0][0]); tm.nodes.resize(nn);
  for (int i = 1; i <= nn; i++) { int id = stoi(N[i][0]);
    tm.nodes[id-1] = formatMBIN::t_binNode(stof(N[i][1]), stof(N[i][2]), stof(N[i][3])); }
  auto E = lines(pre + ".ele");
  int nt = stoi(E[0][0]); int nattr = E[0].size() > 2 ? stoi(E[0][2]) : 0;
  tm.tetrahedres.resize(nt);
  vector<vector<int>> vt(nn);
  for (int i = 1; i <= nt; i++) { auto& w = E[i]; int id = stoi(w[0]) - 1;
    int a = stoi(w[1])-1, b = stoi(w[2])-1, c = stoi(w[3])-1, d = stoi(w[4])-1;
    auto& T = tm.tetrahedres[id];
    T.vertices = ivec4(a, b, c, d);
    T.idVolume = nattr > 0 ? (int)stod(w[5]) : 0;
    int fv[4][3] = {{b,d,c},{c,d,a},{a,d,b},{b,c,a}};
    for (int k = 0; k < 4; k++) { T.tetrafaces[k].vertices = ivec3(fv[k][0], fv[k][1], fv[k][2]); T.tetrafaces[k].marker = -1; }
    for (int v : {a,b,c,d}) vt[v].push_back(id); }
  auto F = lines(pre + ".face");
  int nfa = stoi(F[0][0]); long gesetzt = 0;
  for (int i = 1; i <= nfa; i++) { auto& w = F[i];
    array<int,3> s = {stoi(w[1])-1, stoi(w[2])-1, stoi(w[3])-1}; sort(s.begin(), s.end());
    int marker = facetten ? i - 1 : stoi(w[4]);
    for (int t : vt[s[0]]) { auto& T = tm.tetrahedres[t];
      for (int k = 0; k < 4; k++) { array<int,3> q = {T.tetrafaces[k].vertices.a, T.tetrafaces[k].vertices.b, T.tetrafaces[k].vertices.c};
        sort(q.begin(), q.end()); if (q == s) { T.tetrafaces[k].marker = marker; gesetzt++; break; } } } }
  auto G = lines(pre + ".neigh");
  for (size_t i = 1; i < G.size(); i++) { auto& w = G[i]; int id = stoi(w[0]) - 1;
    for (int k = 0; k < 4; k++) tm.tetrahedres[id].tetrafaces[k].neighbor = stoi(w[1+k]) - 1; }
  formatMBIN::CMBIN mb;
  if (!mb.SaveMesh((out + "/tetramesh.mbin").c_str(), tm)) { cerr << "mbin fehlgeschlagen\n"; return 4; }
  double vol = formatMBIN::CMBIN::ComputeVolume(tm);
  cout << "Knoten " << nn << " Tetraeder " << nt << " Randflaechen " << nfa << " markiert " << gesetzt
       << " Volumen " << vol << endl;
  return 0;
}
