#!/bin/bash
# Construit l'APK signé de Temps de DIEU (sans Gradle) : ./construire.sh [code_version] [nom_version]
set -euo pipefail
cd "$(dirname "$0")"
CODE=${1:-1}; NOM=${2:-1.0.0}
SDK=~/Android/sdk; BT=$SDK/build-tools/34.0.0; JAR=$SDK/platforms/android-34/android.jar
K=${TDD_CLE_ANDROID:-~/.config/tempsdedieu/android}   # dossier contenant tempsdedieu.jks et mot-de-passe.txt (jamais publiés)
rm -rf build && mkdir -p build/gen build/classes build/dex
$BT/aapt2 compile --dir res -o build/res.zip
$BT/aapt2 link -o build/base.apk -I $JAR --manifest AndroidManifest.xml --java build/gen build/res.zip \
  --min-sdk-version 24 --target-sdk-version 34 --version-code "$CODE" --version-name "$NOM" --auto-add-overlay
javac -source 8 -target 8 -bootclasspath $JAR -nowarn -Xlint:none -encoding UTF-8 -d build/classes \
  $(find build/gen src -name '*.java')
$BT/d8 --release --min-api 24 --lib $JAR --output build/dex $(find build/classes -name '*.class')
cp build/base.apk build/non-signe.apk
(cd build/dex && zip -q -j ../non-signe.apk classes.dex)
$BT/zipalign -p -f 4 build/non-signe.apk build/aligne.apk
$BT/apksigner sign --ks $K/tempsdedieu.jks --ks-key-alias tempsdedieu --ks-pass file:$K/mot-de-passe.txt \
  --out "temps-de-dieu-$NOM.apk" build/aligne.apk
$BT/apksigner verify --verbose "temps-de-dieu-$NOM.apk" | head -4
ls -la "temps-de-dieu-$NOM.apk"
