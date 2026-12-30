#!/bin/sh
# compiles our Verilog and learn/bench.cpp into learn/obj/bench, needs docker, g++ and python3
set -e
cd "$(dirname "$0")/.."
OBJ=invented/obj

invented/build.sh               # our Verilog as C++, and a bench of our lottery which stays out here
mkdir -p learn/obj
g++ -O3 -march=x86-64-v3 -std=c++17 -include cstdint -I$OBJ -I$OBJ/include -I$OBJ/include/vltstd \
  learn/bench.cpp $(ls $OBJ/*.o | grep -v /bench.o) -lpthread -o learn/obj/bench
