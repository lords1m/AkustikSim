// Ersetzt tools/isimpa_export_schnitte.py (libsimpa) unter Linux: Schnitt-Flächenempfänger
// rs_cut.csbin -> AUSGABE/<schnitt>.json (Dreiecke, dt, n_t) + <schnitt>.f32 (Energie [Dreieck x Zeitschritt]).
#include <input_output/exportRecepteurSurf/std_rsbin.hpp>
#include <fstream>
#include <iostream>
#include <vector>
using namespace formatRSBIN;
int main(int argc, char** argv) {
  if (argc < 3) { std::cerr << "rscut2f32 rs_cut.csbin AUSGABEORDNER\n"; return 1; }
  rsurf_data d;
  if (!rsurf_io::Load(argv[1], d)) { std::cerr << "nicht lesbar: " << argv[1] << "\n"; return 2; }
  std::string out = argv[2];
  size_t nt = d.GetTimeStepCount();
  for (size_t r = 0; r < d.GetRsCount(); r++) {
    std::string name = d.GetRsName(r);
    size_t nf = d.GetRsFaceCount(r);
    std::vector<float> e(nf * nt, 0.f);
    std::ofstream js(out + "/" + name + ".json");
    js.precision(7);
    js << "{\"name\": \"" << name << "\", \"dt\": " << d.GetTimeStep() << ", \"n_t\": " << nt << ", \"dreiecke\": [";
    for (size_t f = 0; f < nf; f++) {
      ivec3 v = d.GetFaceVertices(r, f);
      js << (f ? "," : "") << "[";
      for (int k = 0; k < 3; k++) { vec3 p = d.GetNodePositionValue(v[k]); js << (k ? "," : "") << "[" << p.x << "," << p.y << "," << p.z << "]"; }
      js << "]";
      for (size_t k = 0; k < d.GetFaceRecordCount(r, f); k++) e[f * nt + d.GetFaceTimeStep(r, f, k)] += d.GetFaceEnergy(r, f, k);
    }
    js << "]}";
    std::ofstream bin(out + "/" + name + ".f32", std::ios::binary);
    bin.write((const char*)e.data(), e.size() * sizeof(float));
    std::cout << name << " " << nf << " Dreiecke, " << nt << " Zeitschritte\n";
  }
}
