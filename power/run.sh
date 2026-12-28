#!/bin/sh
# power of a finished layout in made/, from gates simulated for LONG ns of each load
# power/run.sh loads, then power/run.sh report, which prints one line of each load such as POWER uart60 9.86 mW
set -e
cd "$(dirname "$0")/.."
LONG=200000
root=$PWD
layout=$(dirname "$(find made -path '*final/nl/*.nl.v' | head -1)")/..
libs=/home/runner/pdk/ihp-sg13cmos5l/libs.ref

one() {                         # load, MHz, ns before a dump
  dir=$root/power/out/$1$2
  mkdir -p "$dir"
  cd "$root/test"
  LOAD=$1 MHZ=$2 FROM=$3 LONG=$LONG PYTHONPATH=$root/power GATES=yes PDK=ihp-sg13cmos5l PDK_ROOT=/home/runner/pdk \
    VERILOG_SOURCES="$root/power/dump.v" COMPILE_ARGS="-s dump" COCOTB_TEST_MODULES=loads \
    make FST= SIM_BUILD="$dir/build" COCOTB_RESULTS_FILE="$dir/results.xml" \
    PLUSARGS="+vcd=$dir/all.vcd +from=$3" > "$dir/log" 2>&1 || true
  python3 -m cocotb_tools.check_results "$dir/results.xml" || { tail -60 "$dir/log"; exit 1; }
  python3 "$root/power/cut.py" "$dir/all.vcd" $LONG > "$dir/cut.vcd"
  rm "$dir/all.vcd"
  ls -l "$dir/cut.vcd"
}

if [ "$1" = loads ]; then
  cp "$layout"/nl/*.nl.v test/gate_level_netlist.v
  (cd test && make GATES=yes PDK=ihp-sg13cmos5l PDK_ROOT=/home/runner/pdk "$root/test/slowed.v")
  one idle 50 50000 & a=$!
  one uart 50 450000 & b=$!
  one uart 60 450000 & c=$!
  one threads 60 200000 & d=$!
  for task in $a $b $c $d; do wait $task; done
else
  for dir in power/out/*; do
    name=$(basename "$dir")
    echo "== $name"
    docker run --rm -v "$root:$root" -w "$root" -e LAYOUT="$layout" -e VCD="$dir/cut.vcd" -e MHZ="${name#"${name%??}"}" \
      -v /home/runner/pdk:/home/runner/pdk \
      -e CELLS="$libs/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib" \
      -e MEMORIES="$libs/sg13cmos5l_sram/lib/RM_IHPSG13_1P_512x32_c2_bm_bist_typ_1p20V_25C.lib $libs/sg13cmos5l_sram/lib/RM_IHPSG13_1P_512x16_c2_bm_bist_typ_1p20V_25C.lib" \
      ghcr.io/librelane/librelane:3.1.0 sta -no_splash -exit power/report.tcl | tee "$dir/report"
    awk -v load="$name" '$1 == "Total" { printf "POWER %s %.2f mW\n", load, $5 * 1000; n++ } END { exit !n }' "$dir/report"
  done
fi
