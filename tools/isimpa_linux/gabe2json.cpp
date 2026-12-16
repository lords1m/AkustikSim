// Gibt eine GABE-Datei (z. B. "Sound level.recp") als JSON aus: {Spaltentitel: [Werte...]}
#include <input_output/gabe/gabe.h>
#include <iostream>
using namespace formatGABE;
int main(int argc, char** argv) {
  for (int a = 1; a < argc; a++) {
    GABE g; if (!g.Load(argv[a])) { std::cerr << "nicht lesbar: " << argv[a] << "\n"; return 2; }
    std::cout << (a == 1 ? "[" : ",") << "{";
    for (int c = 0; c < g.GetCols(); c++) {
      GABE_Object* o = g.GetCol(c);
      std::cout << (c ? "," : "") << "\"" << o->GetLabel() << "\":[";
      GABE_Data_Float* f = dynamic_cast<GABE_Data_Float*>(o);
      for (unsigned long r = 0; r < o->GetSize(); r++) {
        if (r) std::cout << ",";
        if (f) std::cout << f->GetValue(r); else std::cout << "\"" << o->GetStringEquiv(r) << "\"";
      }
      std::cout << "]";
    }
    std::cout << "}";
  }
  std::cout << "]\n";
}
