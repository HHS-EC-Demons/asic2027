#!/bin/sh
# power of a chip, also before its wires are drawn, from gates simulated for LONG ns of each load
# power/early.sh <netlist> <odb> <sdc> [spef], with PDK_ROOT set, prints one line of each load such as POWER uart50 8.90 mW
set -e
net=$(realpath "$1")
odb=$(realpath "$2")
sdc=$(realpath "$3")
spef=${4:+$(realpath "$4")}
cd "$(dirname "$0")/.."
root=$PWD
LONG=200000
LOADS=${LOADS-uart50 later50 rest50 threads60}
libs=$PDK_ROOT/ihp-sg13cmos5l/libs.ref

one() {                         # name, load, MHz, ns before a dump
  dir=$root/power/out/$1
  mkdir -p "$dir"
  cd "$root/test"
  LOAD=$2 MHZ=$3 FROM=$4 LONG=$LONG PYTHONPATH=$root/power GATES=yes PDK=ihp-sg13cmos5l \
    VERILOG_SOURCES="$root/power/dump.v" COMPILE_ARGS="-s dump" COCOTB_TEST_MODULES=loads \
    make FST= SIM_BUILD="$dir/build" COCOTB_RESULTS_FILE="$dir/results.xml" \
    PLUSARGS="+vcd=$dir/all.vcd +from=$4" > "$dir/log" 2>&1 || true
  python3 -m cocotb_tools.check_results "$dir/results.xml" || { tail -60 "$dir/log"; exit 1; }
  python3 "$root/power/cut.py" "$dir/all.vcd" $LONG > "$dir/cut.vcd"
  rm "$dir/all.vcd"
}

road() {                        # corner of cells, corner of memories, more settings
  cells="$libs/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_$1.lib"
  ram="$libs/sg13cmos5l_sram/lib/RM_IHPSG13_1P_512x"
  shift
  corner=$1
  shift
  docker run --rm -v "$root:$root" -v "$PDK_ROOT:$PDK_ROOT" -w "$root" -e ODB="$odb" -e SDC="$sdc" -e SPEF="$spef" \
    -e LIBS="$cells ${ram}32_c2_bm_bist_$corner.lib ${ram}16_c2_bm_bist_$corner.lib" "$@" \
    ghcr.io/librelane/librelane:3.1.0 openroad -no_splash -exit power/early.tcl
}

echo "== slack in slow silicon"
road slow_1p08V_125C slow_1p08V_125C
[ -n "$LOADS" ] || exit 0
cp "$net" test/gate_level_netlist.v
(cd test && make GATES=yes PDK=ihp-sg13cmos5l "$root/test/slowed.v")
tasks=
for name in $LOADS; do
  case $name in
    uart50) one uart50 uart 50 450000 & ;;
    later50) one later50 uart 50 2900000 & ;;
    rest50) one rest50 idle 50 2900000 & ;;
    threads60) one threads60 threads 60 200000 & ;;
  esac
  tasks="$tasks $!"
done
for task in $tasks; do wait $task; done
for name in $LOADS; do
  dir=$root/power/out/$name
  echo "== $name"
  road typ_1p20V_25C typ_1p20V_25C -e VCD="$dir/cut.vcd" -e MHZ="${name#"${name%??}"}" | tee "$dir/report"
  awk -v name="$name" '$1 == "Total" { printf "POWER %s %.2f mW\n", name, $5 * 1000; n++ } END { exit !n }' "$dir/report"
done
