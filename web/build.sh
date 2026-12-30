#!/bin/sh
# builds site/ from src/, programs/ and web/, needs docker, em++ and npm
set -e
cd "$(dirname "$0")/.."
IMAGE=verilator/verilator:v5.054

rm -rf site obj
mkdir -p site/programs site/fonts site/three obj

docker run --rm -u "$(id -u)" -v "$PWD:/work" -w /work $IMAGE \
  --cc --prefix Vchip --Mdir obj --top-module tt_um_hhs_asic2027 \
  --flatten -O3 --no-timing --noassert --x-assign fast --x-initial fast \
  --timescale 1ns/1ps -Wno-fatal -Wno-lint -Wno-STMTDLY -Wno-TIMESCALEMOD \
  -DSIM -DFUNCTIONAL web/sim/public.vlt src/*.v test/sram_model/*.v
docker run --rm -u "$(id -u)" -v "$PWD:/work" --entrypoint cp $IMAGE \
  -r /usr/local/share/verilator/include /work/obj/include

slots=$(sed -n 's/.*localparam SLOTS = \([0-9]*\);.*/\1/p' src/top.v)
em++ -O3 -std=c++17 -DSLOTS="$slots" -include cstdint -Iobj -Iobj/include -Iobj/include/vltstd \
  web/sim/chip.cpp web/sim/stubs.cpp obj/*.cpp obj/include/verilated.cpp obj/include/verilated_threads.cpp \
  --no-entry -sMODULARIZE=1 -sEXPORT_ES6=1 -sENVIRONMENT=web,worker,node -sFILESYSTEM=0 \
  -sALLOW_MEMORY_GROWTH=1 -sEXPORTED_RUNTIME_METHODS=HEAPU32 -o site/core.js

em++ -O3 -std=c++17 --no-entry -sEXPORTED_FUNCTIONS=_where,_state,_init,_tick,_outputs,_run \
  -o site/gates.wasm web/sim/gates.cpp

npm install --prefix obj --no-save --no-package-lock --silent three@0.188.0 @fontsource-variable/saira@6.0.0 esbuild@0.28.2
three=obj/node_modules/three saira=obj/node_modules/@fontsource-variable/saira
node web/bundle.mjs
cp $three/LICENSE site/three/
cp $saira/files/saira-latin-wght-normal.woff2 site/fonts/saira.woff2
cp $saira/LICENSE site/fonts/
cp programs/*.s site/programs/
for plan in eight_a eight_b; do python3 tools/join.py programs/$plan.txt site/programs/$plan.s; done
(cd site/programs && ls ./*.s) | sed 's/^\.\/\(.*\)$/\1/' | jq -R . | jq -s . > site/programs/list.json
cp learn/ear.s site/programs/                 # no entry in our list, since only our learning view runs this one
ls -l site
