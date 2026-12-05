#!/bin/bash
# Rejoue la table de validation des adresses (test/TestAdresses.java) sur l'appareil connecté par adb.
# À lancer après ./construire.sh (utilise build/classes et libs/).
set -euo pipefail
cd "$(dirname "$0")"
SDK=~/Android/sdk; JAR=$SDK/platforms/android-34/android.jar; T=build/test
rm -rf $T && mkdir -p $T/classes $T/dex
javac -source 8 -target 8 -bootclasspath $JAR -cp build/classes -nowarn -Xlint:none -encoding UTF-8 -d $T/classes test/TestAdresses.java
$SDK/build-tools/34.0.0/d8 --min-api 24 --lib $JAR --classpath libs/annotation-1.2.0.jar --output $T/dex \
  $(find $T/classes build/classes -name '*.class') libs/webkit-1.11.0.jar
$SDK/platform-tools/adb push $T/dex/classes.dex /data/local/tmp/tdd-test-adresses.dex >/dev/null
$SDK/platform-tools/adb shell CLASSPATH=/data/local/tmp/tdd-test-adresses.dex app_process /system/bin org.tempsdedieu.savant.TestAdresses
