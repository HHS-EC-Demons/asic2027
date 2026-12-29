#!/bin/sh
# compiles our Verilog and world.cpp, needs docker and g++, build.sh [folder with other sources] [name of this board]
set -e
cd "$(dirname "$0")/../.."
IMAGE=verilator/verilator:v5.054
SRC=${1:-src}
OBJ=demoboard/build/${2:-board}.obj
MEMORIES=
[ -f "$SRC/sram_bb.v" ] && MEMORIES="test/sram_model/*.v"        # a copy for an FPGA brings its own

rm -rf "$OBJ"
mkdir -p "$OBJ"
docker run --rm -u "$(id -u)" -v "$PWD:/work" -w /work $IMAGE \
  --cc --prefix Vchip --Mdir "$OBJ" --top-module tt_um_hhs_asic2027 \
  --flatten -O3 --no-timing --noassert --x-assign unique --x-initial unique \
  --timescale 1ns/1ps -Wno-fatal -Wno-lint -Wno-STMTDLY -Wno-TIMESCALEMOD \
  -DSIM -DFUNCTIONAL "$SRC"/*.v $MEMORIES
[ -d demoboard/build/include ] || docker run --rm -u "$(id -u)" -v "$PWD:/work" --entrypoint cp $IMAGE \
  -r /usr/local/share/verilator/include /work/demoboard/build/include
I=demoboard/build/include
ls demoboard/sim/world.cpp "$OBJ"/*.cpp $I/verilated.cpp $I/verilated_random.cpp $I/verilated_threads.cpp |
  xargs -P 4 -I{} sh -c 'g++ -O2 -march=x86-64-v3 -std=c++17 -include cstdint -I'"$OBJ -I$I -I$I/vltstd"' -c {} \
    -o '"$OBJ"'/$(basename {} .cpp).o'
g++ "$OBJ"/*.o -lpthread -o "demoboard/build/${2:-board}"
