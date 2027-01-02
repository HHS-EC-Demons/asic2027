#!/bin/bash
# layouts up to global routing from one synthesis, side by side, after a harden up to our power stripes
# sweep.sh 1000 58 59a 59ab, where 1000 tracks too many end a layout early, numbers are densities, and a letter
# moves legal cells once more for shorter wires, a after placement and b after hold repair
flow() {                        # folder, density, more words for librelane
  out=runs/$1
  density=${2%%[ab]*}
  first=0
  last=0
  case $2 in *a*) first=1 ;; esac
  case $2 in *b) last=1 ;; esac
  shift 2
  mkdir -p "$out"
  env -u PDK_ROOT python -m librelane --docker-no-tty --dockerized --pdk "$PDK" --run-tag try --force-run-dir "$out" --hide-progress-bar \
    -c "PL_TARGET_DENSITY_PCT=$density" -c "IMPROVE_PLACED=$first" -c "IMPROVE_REPAIRED=$last" "$@" src/config_merged.json < /dev/null
}

last() { ls "runs/$1"/*/state_out.json | sort -V | tail -1; }

one() {
  flow "place$1" "$1" --with-initial-state "$(last wokwi)" --from Odb.RemovePDNObstructions --to OpenROAD.GlobalRouting > "made/$1.log" 2>&1
  python3 .github/crowd.py "$(jq -r .odb "$(last "place$1")")" > "made/$1.crowd" 2>&1
  python3 .github/trial.py full "made/$1.log" "$most" && return
  flow "route$1" "$1" --with-initial-state "$(last "place$1")" --from OpenROAD.CheckAntennas --to Project.RepairTiming >> "made/$1.log" 2>&1
  at=$(last "route$1")
  cp "$(jq -r .nl "$at")" "made/$1.v"
  LOADS= power/early.sh $(jq -r '.nl, .odb, .sdc' "$at") > "made/$1.slack" 2>&1
}

mkdir -p made
most=$1
shift
for density in "$@"; do one "$density" & done
wait
for density in "$@"; do
  echo "TRY $density $(python3 .github/trial.py show "made/$density.log")" \
    "$(grep -hE "^(worst slack|CLOCK)" "made/$density.slack" 2> /dev/null | paste -sd ' ')" \
    "$(grep -hE "^(original|improved) HPWL" "made/$density.log" | tr -s ' ' | paste -sd ' ')"
done
tail -n 40 made/*.crowd
