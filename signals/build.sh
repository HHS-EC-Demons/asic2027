#!/bin/sh
# compiles our Verilog and play.cpp into signals/obj/play, needs docker, g++ and python3-numpy,
# and HOST=2 makes a host which sends sck at a fourth of clk and not at an eighth
set -e
cd "$(dirname "$0")/.."
IMAGE=verilator/verilator:v5.054
OBJ=signals/obj

rm -rf $OBJ
mkdir -p $OBJ
docker run --rm -u "$(id -u)" -v "$PWD:/work" -w /work $IMAGE \
  --cc --prefix Vchip --Mdir $OBJ --top-module tt_um_hhs_asic2027 \
  --flatten -O3 --no-timing --noassert --x-assign fast --x-initial fast \
  --timescale 1ns/1ps -Wno-fatal -Wno-lint -Wno-STMTDLY -Wno-TIMESCALEMOD \
  -DSIM -DFUNCTIONAL src/*.v test/sram_model/*.v
docker run --rm -u "$(id -u)" -v "$PWD:/work" --entrypoint cp $IMAGE \
  -r /usr/local/share/verilator/include /work/$OBJ/include

I=$OBJ/include
FLAGS="-O3 -march=x86-64-v3 -std=c++17 -include cstdint -I$OBJ -I$I -I$I/vltstd ${HOST:+-DHOST=$HOST}"

compile() {
  ls signals/play.cpp $OBJ/*.cpp $I/verilated.cpp $I/verilated_threads.cpp |
    xargs -P 4 -I{} sh -c 'g++ '"$FLAGS $*"' -c {} -o '$OBJ'/$(basename {} .cpp).o'
  g++ "$@" $OBJ/*.o -lpthread -o $OBJ/play
}

# a first build counts which branches are taken, and a second one is laid out for these
compile -fprofile-generate
/usr/bin/python3 signals/replay.py --frames >$OBJ/frames
/usr/bin/python3 -c '
import random, struct, sys
r, at = random.Random(1), 0
while at < 2000000:
    at += r.choice([60, 130, 520, 5200])
    sys.stdout.buffer.write(struct.pack("<II", at, r.randrange(256)))
' >$OBJ/changes
$OBJ/play $OBJ/frames $OBJ/changes 2000000 1 >/dev/null
compile -fprofile-use -Wno-missing-profile
