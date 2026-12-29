#!/bin/sh
# compiles our bridge, our chip and fast.cpp into board/build/fast/fast, needs docker, g++ and python3
set -e
cd "$(dirname "$0")/../.."
IMAGE=verilator/verilator:v5.054
OBJ=board/build/fast

rm -rf $OBJ
mkdir -p $OBJ
docker run --rm -u "$(id -u)" -v "$PWD:/work" -w /work $IMAGE \
  --cc --prefix Vfast --Mdir $OBJ --top-module fast \
  --flatten -O3 --no-timing --noassert --x-assign fast --x-initial fast \
  --timescale 1ns/1ps -Wno-fatal -Wno-lint -Wno-style -Wno-MULTIDRIVEN \
  board/sim/fast.v board/bench.v board/ram.v $(ls src/*.v | grep -v sram_bb)
docker run --rm -u "$(id -u)" -v "$PWD:/work" --entrypoint cp $IMAGE \
  -r /usr/local/share/verilator/include /work/$OBJ/include

I=$OBJ/include
FLAGS="-O3 -march=x86-64-v3 -std=c++17 -include cstdint -I$OBJ -I$I -I$I/vltstd"

compile() {
  ls board/sim/fast.cpp $OBJ/*.cpp $I/verilated.cpp $I/verilated_threads.cpp |
    xargs -P 4 -I{} sh -c 'g++ '"$FLAGS $*"' -c {} -o '$OBJ'/$(basename {} .cpp).o'
  g++ "$@" $OBJ/*.o -lpthread -o $OBJ/fast
}

# a first build counts which branches are taken, and a second one is laid out for these
compile -fprofile-generate
LOOK=1 python3 -B board/sim/expect.py look 2 > /dev/null
compile -fprofile-use -Wno-missing-profile
