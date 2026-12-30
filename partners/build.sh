#!/bin/sh
# compiles our Verilog and piped.cpp into partners/obj/chip, needs docker and g++
set -e
cd "$(dirname "$0")/.."
IMAGE=verilator/verilator:v5.054
OBJ=partners/obj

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
ls partners/piped.cpp $OBJ/*.cpp $I/verilated.cpp $I/verilated_threads.cpp |
  xargs -P 4 -I{} sh -c 'g++ -O3 -march=x86-64-v3 -std=c++17 -I'$OBJ' -I'$I' -I'$I'/vltstd -c {} -o '$OBJ'/$(basename {} .cpp).o'
g++ $OBJ/*.o -lpthread -o $OBJ/chip
