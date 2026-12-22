#!/bin/bash
# Läuft auf Marwins PC (~/minepower-render): holt Skript und layout.json vom
# Branch, rendert mit der GPU und legt die PNGs auf den Branch render-out
# (nur Zwischenablage, vor dem Merge löschen).
#   BRANCH=feat/... SCENES="car_on water" ./render_all.sh
set -e
BRANCH=${BRANCH:?BRANCH setzen}
cd ~/minepower-render/xfer
git fetch -q origin "$BRANCH"
for f in $(git ls-tree --name-only FETCH_HEAD tools/render/ | grep "\.py$"); do
  git show "FETCH_HEAD:$f" > "../$(basename "$f")"
done
git show FETCH_HEAD:frontend/src/assets/scenes/layout.json > ../layout.json
cd ..
B=./blender-4.5.18-linux-x64/blender
SAMPLES=${SAMPLES:-128}
SIZE=${SIZE:-1440}
mkdir -p out
for s in ${SCENES:-car_on car_sleep car_empty water heatpump climate battery icon_pv icon_grid icon_battery icon_house icon_car icon_car_empty icon_water icon_heatpump icon_climate}; do
  $B -b --factory-startup -P scenes.py -- "$s" "out/$s.png" --layout layout.json --samples "$SAMPLES" --size "$SIZE" \
    > "out/$s.log" 2>&1 || { echo "FEHLER $s"; grep -E "Error|Traceback|line " "out/$s.log" | tail -8; }
  grep -h ANCHORS "out/$s.log" || true
done
cd xfer
rm -f ./*.png
for s in ${SCENES:-}; do cp "../out/$s.png" . 2>/dev/null || true; done
[ -n "${SCENES:-}" ] || cp ../out/*.png .
git add -A . && git -c user.name=Marwinrentz -c user.email=Marwinrentz@users.noreply.github.com commit -qm "Renderings" --allow-empty
git push -q origin render-out
ls -la ../out/*.png
