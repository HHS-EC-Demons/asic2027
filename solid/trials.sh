#!/bin/bash
# runs several trials one after another, each up to some step, trials.sh <step such as RepairTiming or OpenROAD.STAPostPNR> <settings for all> < lines of name|commit|settings
step=$1; all=$2
case $step in *.*) ;; *) step=Project.$step;; esac
cp src/config.json /tmp/config.json
cp tt/project.py /tmp/project.py
while IFS='|' read -r name src set <&3; do
  [ -z "$name" ] && continue
  # all of one commit, and after it single files of others, such as c9792155 ccc35514:src/thread.v
  git checkout -q "${src%% *}" -- src || { echo "no commit $src"; exit 1; }
  for one in $src; do case $one in *:*) git show "$one" > "${one#*:}" || exit 1;; esac; done
  cp /tmp/config.json src/config.json
  jq --argjson all "$all" --argjson own "${set:-"{}"}" '. * $all * $own | del(.ABC)' src/config.json > /tmp/c.json && mv /tmp/c.json src/config.json
  abc=$(echo "${set:-"{}"}" | jq -r '.ABC // empty'); [ -n "$abc" ] && echo "$abc" | tr ';' '\n' | sed 's/^ *//' > src/map.abc
  sed "s|src/config_merged.json\"\$|src/config_merged.json --to $step\"|" /tmp/project.py > tt/project.py
  echo; echo "######## $name $src $set"; date -u +%T
  rm -rf runs
  ./tt/tt_tool.py --create-user-config --pdk $PDK > user.log 2>&1 || tail -20 user.log
  timeout 320m ./tt/tt_tool.py --harden --pdk $PDK > harden.log 2>&1 || tail -40 harden.log
  solid/try.sh "$(echo "$step" | tr A-Z. a-z-)" 4 > report.txt 2>&1
  grep -vE "^ +[0-9.]+ +[0-9.]+ [a-z]" report.txt | head -${LINES_EACH:-100}
  mkdir -p logs; cp harden.log "logs/$name.log"; cp report.txt "logs/$name.txt"
done 3<&0 < /dev/null
