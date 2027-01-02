#!/bin/sh
# slack of a trial layout that ended after a repair step, with its slow paths, try.sh <step such as repairplacedtiming> [MOST]
set -e
at=$(ls -d runs/wokwi/*-project-"$1" | tail -1)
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
ram="$ref/sg13cmos5l_sram/lib/RM_IHPSG13_1P_512x"
docker run --rm -v "$PWD:$PWD" -w "$PWD" -v /home/runner:/home/runner \
  -e LIBS="$ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_slow_1p08V_125C.lib ${ram}32_c2_bm_bist_slow_1p08V_125C.lib ${ram}16_c2_bm_bist_slow_1p08V_125C.lib" \
  -e ODB="$(jq -r .odb "$at/state_out.json")" -e SDC="$(jq -r .sdc "$at/state_out.json")" -e MOST="${2:-4}" -e OUT=paths.json \
  ghcr.io/librelane/librelane:3.1.0 openroad -no_splash -exit solid/paths.tcl
python3 solid/paths.py paths.json "$(jq -r .nl "$at/state_out.json")" "${2:-4}"
