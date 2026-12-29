#!/bin/sh
# tries how many threads of our chip fit an iCE40UP5K, fit.sh <threads>, needs yosys, nextpnr-ice40 and tt-support-tools in tt
cd "$(dirname "$0")/../.." || exit 1
N=$1
OUT=demoboard/build/fit$N
mkdir -p "$OUT"
sed "s/localparam SLOTS = 14;/localparam SLOTS = $N;/" src/top.v > "$OUT/top.v"
grep -q "SLOTS = $N;" "$OUT/top.v" || exit 1
sed "s/__tt_um_placeholder/tt_um_hhs_asic2027/" tt/fpga/tt_fpga_top.v > "$OUT/fpga_top.v"
FILES="$OUT/fpga_top.v $OUT/top.v board/ram.v $(ls src/*.v | grep -v 'top.v\|sram_bb.v' | tr '\n' ' ')"
try() {
  name=$1
  shift
  yosys -q -l "$OUT/$name.log" -p "read_verilog $FILES; synth_ice40 -device u -top tt_fpga_top $* -json $OUT/$name.json; tee -o $OUT/$name.stat stat" > /dev/null 2>&1
  awk -v n="$N $name" '/SB_LUT4|SB_CARRY|SB_DFF|SB_RAM40/ {for (i = 1; i <= NF; i++) if ($i ~ /^SB_/) k = $i; for (i = 1; i <= NF; i++) if ($i ~ /^[0-9]+$/) v = $i; if (k ~ /DFF/) d += v; else s = s " " k " " v} END {print "FIT", n, s, "DFF", d}' "$OUT/$name.stat"
  nextpnr-ice40 --up5k --package sg48 --pcf tt/fpga/tt_fpga_fabricfoxv2.pcf --pcf-allow-unconstrained --freq 12 --json "$OUT/$name.json" \
    --asc "$OUT/$name.asc" > "$OUT/$name.pnr" 2>&1
  echo "FIT $N $name placed, exit $?, $(grep -a 'ICESTORM_LC' "$OUT/$name.pnr" | tail -1 | tr -s ' '), $(grep -a 'Max frequency' "$OUT/$name.pnr" | tail -1 | tr -s ' ')"
  grep -a "ERROR" "$OUT/$name.pnr" | head -3
}
try plain &
try abc9 -abc9 &
try dff -abc9 -dff &
wait
