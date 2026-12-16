#!/bin/sh
# Baut SPPS 2.2.1, tetgen sowie meshconv/gabe2json (Ersatz für die Vernetzung und den
# Empfänger-Export der I-Simpa-GUI) unter Linux. Braucht cmake, g++ und Boost >= 1.83
# (apt-get install libboost-dev libboost-filesystem-dev libboost-random-dev libboost-thread-dev).
#   tools/isimpa_linux/bauen.sh [ZIELORDNER]      (Standard: ~/.cache/isimpa-linux)
set -e
HIER=$(cd "$(dirname "$0")" && pwd)
ZIEL=${1:-$HOME/.cache/isimpa-linux}
mkdir -p "$ZIEL"
STAND=929a5c8e5f590b189f29155faeff8670f3699479   # I-Simpa master, 14.01.2026 (SPPS 2.2.1)
if [ ! -d "$ZIEL/src/.git" ]; then
  git init -q "$ZIEL/src"
  git -C "$ZIEL/src" fetch -q --depth 1 https://github.com/Universite-Gustave-Eiffel/I-Simpa.git $STAND
  git -C "$ZIEL/src" checkout -q FETCH_HEAD
  # SPPS ruft in RaySphere()/ParticuleFreeTranslation() abs() mit double auf; mit GCC greift
  # die int-Version, Wege < 1 m durch die Empfängerkugel werden zu 0 -> Punktempfänger falsch.
  git -C "$ZIEL/src" apply "$HIER/spps_linux.patch"
fi
export ISIMPA_SRC="$ZIEL/src"
cmake -S "$HIER" -B "$ZIEL/build" -DCMAKE_BUILD_TYPE=Release
cmake --build "$ZIEL/build" -j"$(nproc)" --target spps tetgen meshconv gabe2json rscut2f32
echo "fertig: $ZIEL/build"
