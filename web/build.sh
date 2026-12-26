#!/bin/sh
# builds site/ from src/, programs/ and web/, needs docker and em++
set -e
cd "$(dirname "$0")/.."
IMAGE=verilator/verilator:v5.054

rm -rf site obj
mkdir -p site/programs obj

docker run --rm -u "$(id -u)" -v "$PWD:/work" -w /work $IMAGE \
  --cc --prefix Vchip --Mdir obj --top-module tt_um_hhs_asic2027 \
  --flatten -O3 --no-timing --noassert --x-assign fast --x-initial fast \
  --timescale 1ns/1ps -Wno-fatal -Wno-lint -Wno-STMTDLY -Wno-TIMESCALEMOD \
  -DSIM -DFUNCTIONAL web/sim/public.vlt src/*.v test/sram_model/*.v
docker run --rm -u "$(id -u)" -v "$PWD:/work" --entrypoint cp $IMAGE \
  -r /usr/local/share/verilator/include /work/obj/include

em++ -O3 -flto -std=c++17 -include cstdint -Iobj -Iobj/include -Iobj/include/vltstd \
  web/sim/chip.cpp obj/*.cpp obj/include/verilated.cpp obj/include/verilated_threads.cpp \
  --no-entry -sMODULARIZE=1 -sEXPORT_ES6=1 -sENVIRONMENT=web,worker,node -sFILESYSTEM=0 \
  -sALLOW_MEMORY_GROWTH=1 -sEXPORTED_RUNTIME_METHODS=HEAPU32 -o site/core.js

cp web/*.html web/*.css web/*.js site/
cp programs/*.s site/programs/
(cd programs && ls ./*.s) | sed 's/^\.\/\(.*\)$/\1/' | jq -R . | jq -s . > site/programs/list.json
ls -l site
