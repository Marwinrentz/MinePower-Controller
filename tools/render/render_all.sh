#!/bin/bash
# Läuft auf Marwins PC: holt das Skript vom Branch, rendert, legt die Bilder auf render-out.
set -e
cd ~/minepower-render/xfer
git fetch -q origin feat/sqlite-persistenz
git show FETCH_HEAD:tools/render/scenes.py > ../scenes.py
cd ..
B=./blender-4.5.18-linux-x64/blender
SAMPLES=${SAMPLES:-96}
SIZE=${SIZE:-1440}
for s in ${SCENES:-car_on car_sleep car_empty water heatpump climate battery}; do
  $B -b --factory-startup -P scenes.py -- "$s" "out/$s.png" --samples "$SAMPLES" --size "$SIZE" > "out/$s.log" 2>&1 || { echo "FEHLER $s"; grep -E "Error|Traceback|line " "out/$s.log" | tail -8; }
done
cd xfer
cp ../out/*.png .
git add -A . && git -c user.name=Marwinrentz -c user.email=Marwinrentz@users.noreply.github.com commit -qm "Renderings" --allow-empty
git push -q origin render-out
ls -la ../out/*.png
