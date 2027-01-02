#!/bin/bash
# tries of a last repair of edges, each from steps of a finished flow in runs/wokwi, side by side
# a line of stdin is a name, a first step, a number of a step before it, and settings
mkdir -p made
go() {
  name=$1; from=$2; before=$3; shift 3
  start=$(ls -d runs/wokwi/"$before"-*/state_out.json)
  words=()
  for word in "$@"; do words+=(-c "$word"); done
  mkdir -p "runs/$name"
  env -u PDK_ROOT python -m librelane --docker-no-tty --dockerized --pdk "$PDK" --run-tag try --force-run-dir "runs/$name" --hide-progress-bar \
    --with-initial-state "$start" --from "$from" --to Project.RepairTiming "${words[@]}" src/config_merged.json > "made/$name.log" 2>&1 < /dev/null
  python3 .github/pins.py "runs/$name" "made/$name" > "made/$name.pins" 2>&1
}
names=()
while read -r line; do
  [ -n "$line" ] || continue
  while [ "$(jobs -rp | wc -l)" -ge 4 ]; do wait -n; done
  go $line &
  names+=("${line%% *}")
done
wait
for name in "${names[@]}"; do
  echo "######## $name $(python3 .github/trial.py show "made/$name.log")"
  grep -hE "Inserted [0-9]+|Resized [0-9]+|Rerouted [0-9]+|Found [0-9]+ (slew|cap|slow|load)|[Ee]rror" "made/$name.log" | sort | uniq -c | head -20
  grep -vE "^ +LOAD|^$" "made/$name.pins"
done
