#!/bin/bash
# repairs of timing side by side, 4 at a time, each from saved steps of one flow in runs/wokwi, after.sh < lines of name|settings as json
start=$(ls -d runs/wokwi/*-openroad-repairantennaspostgrt/state_out.json) || exit 1
mkdir -p logs
try() {
  jq --argjson own "${2:-"{}"}" '. * $own' src/config_merged.json > "src/config_$1.json"
  mkdir -p "runs/$1"
  python -m librelane --docker-no-tty --dockerized --pdk "$PDK" --run-tag try --force-run-dir "runs/$1" --hide-progress-bar \
    --with-initial-state "$start" --from Project.RepairTiming --to Project.RepairTiming "src/config_$1.json" > "logs/$1.log" 2>&1 < /dev/null
  echo "$1 ended with $? at $(date -u +%T)"
}
names=()
while IFS='|' read -r name set; do
  [ -n "$name" ] || continue
  while [ "$(jobs -rp | wc -l)" -ge 4 ]; do wait -n; done
  try "$name" "$set" &
  names+=("$name")
done
wait
echo "| try | tracks too many | setup ns slow typ fast | hold ns slow typ fast | pins past edge limits (at memories) | past load limits | cells | area |"
echo "|---|---|---|---|---|---|---|---|"
for name in "${names[@]}"; do
  state=$(ls -d "runs/$name"/*-project-repairtiming/state_out.json 2> /dev/null)
  if [ -n "$state" ]; then python3 solid/edges.py row "$name" "$state" "logs/$name.log"; else echo "| $name | no end |"; tail -30 "logs/$name.log"; fi
done
