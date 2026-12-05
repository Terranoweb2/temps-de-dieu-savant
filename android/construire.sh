#!/bin/bash
# Construit l'APK signé de Temps de DIEU (sans Gradle) : ./construire.sh [code_version] [nom_version]
# TDD_TEST=1 ./construire.sh … construit une version de test inspectable (--debug-mode) : test-NOM.apk
set -euo pipefail
cd "$(dirname "$0")"
CODE=${1:-1}; NOM=${2:-1.0.0}
SDK=~/Android/sdk; BT=$SDK/build-tools/34.0.0; JAR=$SDK/platforms/android-34/android.jar
K=${TDD_CLE_ANDROID:-~/.config/tempsdedieu/android}   # dossier contenant tempsdedieu.jks et mot-de-passe.txt (jamais publiés)

# Bibliothèque androidx.webkit (WebViewCompat.addWebMessageListener), version et empreintes épinglées.
# Seul classes.jar est utilisé : la bibliothèque n'a ni ressources ni manifeste utiles.
MAVEN=https://dl.google.com/android/maven2/androidx
LIBS=libs
WEBKIT=webkit-1.11.0.aar;     WEBKIT_SHA=4801af58afed7f7f88f5a0216d3f8cafb00473475eba44974e48f957179dd110
ANNOT=annotation-1.2.0.jar;   ANNOT_SHA=9029262bddce116e6d02be499e4afdba21f24c239087b76b3b57d7e98b490a36
mkdir -p $LIBS
recuperer() {   # recuperer FICHIER CHEMIN_MAVEN SHA256
  if [ ! -f "$LIBS/$1" ]; then
    curl -fsSL --max-time 120 -o "$LIBS/$1.tmp" "$MAVEN/$2/$1"
    mv "$LIBS/$1.tmp" "$LIBS/$1"
  fi
  echo "$3  $LIBS/$1" | sha256sum -c --quiet - || { echo "Empreinte inattendue pour $1 : arrêt" >&2; rm -f "$LIBS/$1"; exit 1; }
}
recuperer $WEBKIT webkit/webkit/1.11.0 $WEBKIT_SHA
recuperer $ANNOT annotation/annotation/1.2.0 $ANNOT_SHA
unzip -p $LIBS/$WEBKIT classes.jar > $LIBS/webkit-1.11.0.jar

DEBUG=(); SORTIE="temps-de-dieu-$NOM.apk"
if [ "${TDD_TEST:-0}" = 1 ]; then DEBUG=(--debug-mode); SORTIE="test-$NOM.apk"; fi

rm -rf build && mkdir -p build/gen build/classes build/dex
$BT/aapt2 compile --dir res -o build/res.zip
$BT/aapt2 link -o build/base.apk -I $JAR --manifest AndroidManifest.xml --java build/gen build/res.zip \
  --min-sdk-version 24 --target-sdk-version 34 --version-code "$CODE" --version-name "$NOM" --auto-add-overlay "${DEBUG[@]}"
javac -source 8 -target 8 -bootclasspath $JAR -classpath $LIBS/webkit-1.11.0.jar:$LIBS/$ANNOT \
  -nowarn -Xlint:none -encoding UTF-8 -d build/classes $(find build/gen src -name '*.java')
# webkit-1.11.0.jar est intégré à l'APK ; les annotations androidx ne servent qu'à la compilation.
$BT/d8 --release --min-api 24 --lib $JAR --classpath $LIBS/$ANNOT --output build/dex \
  $(find build/classes -name '*.class') $LIBS/webkit-1.11.0.jar
cp build/base.apk build/non-signe.apk
(cd build/dex && zip -q -j ../non-signe.apk classes*.dex)
$BT/zipalign -p -f 4 build/non-signe.apk build/aligne.apk
$BT/apksigner sign --ks $K/tempsdedieu.jks --ks-key-alias tempsdedieu --ks-pass file:$K/mot-de-passe.txt \
  --out "$SORTIE" build/aligne.apk
$BT/apksigner verify --verbose "$SORTIE" | head -4
ls -la "$SORTIE"
