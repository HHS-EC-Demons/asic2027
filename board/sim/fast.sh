#!/bin/sh
# compiles our bridge, our chip and fast.cpp into board/build/fast/fast, or two chips of pair/plain.v and world.cpp into
# board/build/plain/plain if its word is plain, needs docker, g++ and python3
set -e
cd "$(dirname "$0")/../.."
IMAGE=verilator/verilator:v5.054
NAME=${1:-fast}
OBJ=board/build/$NAME

rm -rf $OBJ
mkdir -p $OBJ
if [ $NAME = plain ]; then
  TOP=pair PREFIX=Vboard CPP=board/sim/world.cpp FILES="board/pair/plain.v board/pair/mate.v"
  cp board/pair/plain.h $OBJ/pads.h
else
  TOP=fast PREFIX=Vfast CPP=board/sim/fast.cpp FILES=board/sim/fast.v
fi
docker run --rm -u "$(id -u)" -v "$PWD:/work" -w /work $IMAGE \
  --cc --prefix $PREFIX --Mdir $OBJ --top-module $TOP \
  --flatten -O3 --no-timing --noassert --x-assign fast --x-initial fast \
  --timescale 1ns/1ps -Wno-fatal -Wno-lint -Wno-style -Wno-MULTIDRIVEN \
  $FILES board/bench.v board/ram.v $(ls src/*.v | grep -v sram_bb)
docker run --rm -u "$(id -u)" -v "$PWD:/work" --entrypoint cp $IMAGE \
  -r /usr/local/share/verilator/include /work/$OBJ/include

I=$OBJ/include
FLAGS="-O3 -march=x86-64-v3 -std=c++17 -include cstdint -I$OBJ -I$I -I$I/vltstd"

compile() {
  ls $CPP $OBJ/*.cpp $I/verilated.cpp $I/verilated_threads.cpp |
    xargs -P 4 -I{} sh -c 'g++ '"$FLAGS $*"' -c {} -o '$OBJ'/$(basename {} .cpp).o'
  g++ "$@" $OBJ/*.o -lpthread -o $OBJ/$NAME
}

# a first build counts which branches are taken, and a second one is laid out for these
compile -fprofile-generate
if [ $NAME = plain ]; then
  python3 -B board/sim/thousand.py look > /dev/null
else
  python3 -B board/sim/expect.py look 3 > /dev/null
fi
compile -fprofile-use -Wno-missing-profile
