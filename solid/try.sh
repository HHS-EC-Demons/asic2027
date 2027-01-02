#!/bin/sh
# slack of a trial layout that ended after some step, with its slow paths, try.sh <step such as project-repairtiming> [MOST]
set -e
at=$(ls -d runs/wokwi/*-"$1" | tail -1)
pdk=$(ls -d /home/runner/.ciel/ciel/ihp-sg13/versions/* | head -1)
ref=$pdk/ihp-sg13cmos5l/libs.ref
grep -hE "Chip area for module .*hhs" harden.log | tail -1
grep -hE "Delay *= *[0-9.]+ ps" harden.log | tail -1 | cut -c1-120
# how far cells move to get a legal place
grep -iE "(total|average|max) displacement|legalized HPWL|delta HPWL" harden.log | tr -s " " | paste -sd" " - | cut -c1-600
# wires over what each layer has room for, after each global routing
grep -E "^ *Total +[0-9]+ +[0-9]+ " harden.log | tr -s ' ' | tail -3
# slack before and after each repair, first pass and last one
sed 's/^|//' harden.log | tr -d '\n' | sed 's/  *//g' | grep -oE "\+repair_timing-verbose-(setup|hold)[-_a-z0-9.]*|[^0-9]0\*\|0\|0\|0\|0\|0\|[^|]*\|-?[0-9.]+\|[^|]*\|[0-9]+|final\|[^_u]*" | cut -c1-120
# a layout with all its wires says more
jq -r '.metrics|to_entries[]|select(.key|test("^timing__(setup|hold)__ws__corner|^route__(drc_errors|wirelength$)|antenna_violation__count$|^power__.*total$|instance__area__stdcell$"))|"\(.value) \(.key)"' "$at/state_out.json"
grep -E "Completing 100% with|elapsed time" harden.log | tail -4
net=$(jq -r .nl "$at/state_out.json")
spef=$(jq -r '.spef // {} | to_entries[0].value // empty | if type == "array" then .[0] else . end' "$at/state_out.json")
if [ -n "$spef" ]; then tool=sta wires="-e NET=$net -e SPEF=$spef"; else tool=openroad wires="-e ODB=$(jq -r .odb "$at/state_out.json")"; fi
ram="$ref/sg13cmos5l_sram/lib/RM_IHPSG13_1P_512x"
docker run --rm -v "$PWD:$PWD" -w "$PWD" -v /home/runner:/home/runner \
  -e LIBS="$ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_slow_1p08V_125C.lib ${ram}32_c2_bm_bist_slow_1p08V_125C.lib ${ram}16_c2_bm_bist_slow_1p08V_125C.lib" \
  $wires -e SDC="$(jq -r .sdc "$at/state_out.json")" -e MOST="${2:-4}" -e OUT=paths.json \
  ghcr.io/librelane/librelane:3.1.0 $tool -no_splash -exit solid/paths.tcl
python3 solid/edges.py run "$(jq -r .odb "$at/state_out.json")" "$(jq -r .sdc "$at/state_out.json")" $spef || true
python3 solid/paths.py paths.json "$net" "${2:-4}"
