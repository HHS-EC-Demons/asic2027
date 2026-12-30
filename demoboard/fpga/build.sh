#!/bin/sh
# makes a design file for the FPGA of Tiny Tapeout, our chip with 2 threads, and reads its circuit back from this file
# build.sh, needs oss-cad-suite, and tt-support-tools in folder tt
set -e
cd "$(dirname "$0")/../.."
OUT=demoboard/build/fpga
rm -rf "$OUT"
mkdir -p "$OUT/source" "$OUT/back"
cp src/*.v board/ram.v "$OUT/source"
rm "$OUT/source/sram_bb.v"
sed -i "s/localparam SLOTS = 14;/localparam SLOTS = 2;/" "$OUT/source/top.v"
grep -q "localparam SLOTS = 2;" "$OUT/source/top.v"
sed "s/__tt_um_placeholder/tt_um_hhs_asic2027/" tt/fpga/tt_fpga_top.v > "$OUT/fpga_top.v"
grep -v "rgb\|intclk" tt/fpga/tt_fpga_fabricfoxv2.pcf | sed "s/-nowarn //" > "$OUT/pins.pcf"

yosys -q -l "$OUT/yosys.log" -p "read_verilog $OUT/source/*.v $OUT/fpga_top.v
  synth_ice40 -device u -top tt_fpga_top -json $OUT/small.json"
seq 1 16 | xargs -P 4 -I{} sh -c "nextpnr-ice40 --up5k --package sg48 --pcf $OUT/pins.pcf --freq 15 \
  --timing-allow-fail --seed {} --json $OUT/small.json --asc $OUT/{}.asc > $OUT/{}.log 2>&1 || true"
for i in $(seq 1 16); do
  echo "$(grep -a "Max frequency for clock" "$OUT/$i.log" | tail -1 | sed 's/.*: *\([0-9.]*\) MHz.*/\1/') $i"
done | sort -rn > "$OUT/seeds"
read -r MHZ SEED < "$OUT/seeds"
echo "SMALL reaches $MHZ MHz with seed $SEED, all seeds $(cut -d' ' -f1 "$OUT/seeds" | tr '\n' ' ')"
grep -a "ICESTORM_LC\|ICESTORM_RAM" "$OUT/$SEED.log" | tail -2

icepack "$OUT/$SEED.asc" "$OUT/small.bin"
iceunpack "$OUT/small.bin" "$OUT/back.asc"
icebox_vlog -s -n tt_fpga_top -p "$OUT/pins.pcf" "$OUT/back.asc" > "$OUT/back.v"
python3 demoboard/fpga/back.py "$OUT/back.v" "$(yosys-config --datdir)/ice40/cells_sim.v" "$OUT/back/chip.v"
