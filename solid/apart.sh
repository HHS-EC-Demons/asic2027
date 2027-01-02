#!/bin/bash
# our flow with one of our steps changed back at a time, 4 side by side, apart.sh < lines of name, start and filter for jq
# a start is placed, one placement in runs/wokwi for all, or a name above whose first guides are used
mkdir -p logs
try() {
  jq "$3" src/config_merged.json > "src/config_$1.json"
  if [ "$2" = placed ]; then at="$(ls -d runs/wokwi/*-checker-powergridviolations/state_out.json)" from=RepairDesign
  else at="$(ls -d "runs/$2"/*-openroad-repairantennaspostgrt/state_out.json)" from=RepairTiming; fi
  mkdir -p "runs/$1"
  timeout 150m python -m librelane --docker-no-tty --dockerized --pdk "$PDK" --run-tag try --force-run-dir "runs/$1" --hide-progress-bar \
    --with-initial-state "$at" --from "Project.$from" --to Project.RepairTiming "src/config_$1.json" > "logs/$1.log" 2>&1 < /dev/null
  echo "$1 ended with $? at $(date -u +%T)"
}
names=()
while read -r name start filter; do
  [ -n "$name" ] || continue
  # a start from another try needs its end
  if [ "$start" != placed ] && ! ls "runs/$start"/*-project-repairtiming/state_out.json > /dev/null 2>&1; then wait; fi
  while [ "$(jobs -rp | wc -l)" -ge 4 ]; do wait -n; done
  try "$name" "$start" "$filter" &
  names+=("$name")
done
wait
echo "| try | tracks too many | setup ns slow typ fast | hold ns slow typ fast | pins past edge limits (at memories) | past load limits | cells | area |"
echo "|---|---|---|---|---|---|---|---|"
for name in "${names[@]}"; do
  state=$(ls -d "runs/$name"/*-project-repairtiming/state_out.json 2> /dev/null)
  if [ -n "$state" ]; then python3 solid/edges.py row "$name" "$state" "logs/$name.log"; else echo "| $name | no end |"; tail -30 "logs/$name.log"; fi
done
count() { grep -oE "$1" "logs/$2.log" | grep -oE "[0-9]+" | paste -sd' ' -; }
for name in "${names[@]}"; do
  echo "BUFFERS $name clock $(count 'Created [0-9]+ clock buffers' "$name" | tr ' ' '\n' | awk '{n += $1} END {print n + 0}'), edges $(count 'Inserted [0-9]+ buffers' "$name"), hold $(count 'Inserted [0-9]+ hold buffers' "$name")"
  echo "WIRES $name um $(count 'Total wirelength: [0-9]+' "$name")"
  echo "LOADS $name $(jq -c '[.MAX_FANOUT_CONSTRAINT, .REPAIR_MAX_FANOUT, .CLOCK_MAX_FANOUT, .REPAIR_HOLD_SETUP_MARGIN, .IMPROVE_REPAIRED, .REPAIR_LAST, .REPAIR_MEMORY_SHARE]' "runs/$name/resolved.json")"
done
