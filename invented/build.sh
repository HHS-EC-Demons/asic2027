#!/bin/sh
# compiles our Verilog and bench.cpp into invented/obj/bench, needs docker, g++ and python3
set -e
cd "$(dirname "$0")/.."
IMAGE=verilator/verilator:v5.054
OBJ=invented/obj

rm -rf $OBJ
mkdir -p $OBJ
docker run --rm -u "$(id -u)" -v "$PWD:/work" -w /work $IMAGE \
  --cc --prefix Vchip --Mdir $OBJ --top-module tt_um_hhs_asic2027 \
  --flatten -O3 --no-timing --noassert --x-assign fast --x-initial fast \
  --timescale 1ns/1ps -Wno-fatal -Wno-lint -Wno-STMTDLY -Wno-TIMESCALEMOD \
  -DSIM -DFUNCTIONAL invented/inside.vlt src/*.v test/sram_model/*.v
docker run --rm -u "$(id -u)" -v "$PWD:/work" --entrypoint cp $IMAGE \
  -r /usr/local/share/verilator/include /work/$OBJ/include

I=$OBJ/include
FLAGS="-O3 -march=x86-64-v3 -std=c++17 -include cstdint -I$OBJ -I$I -I$I/vltstd"

compile() {
  ls invented/bench.cpp $OBJ/*.cpp $I/verilated.cpp $I/verilated_threads.cpp |
    xargs -P 4 -I{} sh -c 'g++ '"$FLAGS $*"' -c {} -o '$OBJ'/$(basename {} .cpp).o'
  g++ "$@" $OBJ/*.o -lpthread -o $OBJ/bench
}

# a first build counts which branches are taken, and a second one is laid out for these
compile -fprofile-generate
python3 invented/run.py play warm 12 --part 1/1 --out $OBJ/warm.json --fast >/dev/null
compile -fprofile-use -Wno-missing-profile
