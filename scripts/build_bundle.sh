#!/bin/bash
# Bouwt de zelfstandige app in build/: één bundel, één proces (nog niet in /Applications).
# Vereist: build/python met alle packages (zie stappen in de note).
set -e
HERE="$(cd "$(dirname "$0")/.." && pwd)"
. "$HERE/scripts/macos_min.sh"
OUT="$HERE/build/Local Transcribe.app"   # tot stap 6g: Local Transcribe for Iconik.app
PLIST="$OUT/Contents/Info.plist"
RES="$OUT/Contents/Resources"

[ -x "$HERE/build/python/bin/python3.12" ] || { echo "build/python ontbreekt, draai eerst scripts/build_python.sh"; exit 1; }
[ -x "$HERE/build/ffmpeg-out/bin/ffmpeg" ] || { echo "build/ffmpeg-out ontbreekt, draai eerst scripts/build_ffmpeg.sh"; exit 1; }
bash "$HERE/scripts/fetch_sparkle.sh"   # doet niets als de vaste versie er al staat

rm -rf "$OUT"
mkdir -p "$OUT/Contents/MacOS" "$OUT/Contents/Frameworks" "$RES/app"
VERSION="$(sed -n 's/^APP_VERSION = "\([0-9.]*\)".*/\1/p' "$HERE/app/transcribe.py")"
[ -n "$VERSION" ] || { echo "APP_VERSION niet gevonden in transcribe.py"; exit 1; }

# Hoofdprogramma: laadt de meegeleverde Python in dit proces en start main.py. Zo is de app
# één proces met de naam en het icoon van de app, in het Dock en in Activity Monitor.
clang -O2 -arch arm64 -mmacosx-version-min="$MACOS_MIN" -o "$OUT/Contents/MacOS/LocalTranscribe" "$HERE/scripts/launcher.c"
# Icoon: Assets.car (macOS 26 en nieuwer, Liquid Glass) en LocalTranscribe.icns (oudere macOS), beide uit
# scripts/AppIcon.icon gemaakt door scripts/make_icon.sh.
cp "$HERE/scripts/LocalTranscribe.icns" "$RES/LocalTranscribe.icns"
ICON_NAME=""
if [ -f "$HERE/scripts/Assets.car" ]; then
  cp "$HERE/scripts/Assets.car" "$RES/Assets.car"
  ICON_NAME="<key>CFBundleIconName</key><string>AppIcon</string>"
fi
# Sparkle (volledige updates): het adres van de appcast en de publieke EdDSA-sleutel. De privésleutel staat alleen in
# de sleutelhanger van de Mac die de releases bouwt (build/sparkle/bin/generate_keys), nooit in de repo. Elke release
# heeft een appcast.xml als bestand, dus latest/download wijst altijd naar de nieuwste. Zonder sleutel start de app
# Sparkle niet (app_main.start_sparkle) en biedt de updatebalk alleen Downloaden. SUAllowsAutomaticUpdates: zonder
# zelf zoeken staat Sparkle anders geen stille installatie toe; zijn vinkje daarvoor is general.auto_update (app_main).
SPARKLE_FEED="https://github.com/ColorcodedNL/local-transcribe/releases/latest/download/appcast.xml"
SPARKLE_PUBLIC_KEY="kxQLmdHZRVkUN6jfmHI4jFWOuzO7IUjBgDyY2zOv0ZY="   # Ed25519, base64; de privésleutel in de sleutelhanger (generate_keys)
SPARKLE_KEYS="<key>SUFeedURL</key><string>$SPARKLE_FEED</string>
  <key>SUEnableAutomaticChecks</key><false/>
  <key>SUAutomaticallyUpdate</key><false/>
  <key>SUAllowsAutomaticUpdates</key><true/>"
[ -n "$SPARKLE_PUBLIC_KEY" ] && SPARKLE_KEYS="$SPARKLE_KEYS
  <key>SUPublicEDKey</key><string>$SPARKLE_PUBLIC_KEY</string>"
cat > "$PLIST" <<INFO
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleExecutable</key><string>LocalTranscribe</string>
  <key>CFBundleIdentifier</key><string>nl.colorcoded.local-transcribe</string>
  <key>CFBundleName</key><string>Local Transcribe</string>
  <key>CFBundleDisplayName</key><string>Local Transcribe</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleDevelopmentRegion</key><string>en</string>
  <key>CFBundleLocalizations</key><array><string>en</string><string>nl</string></array>
  <key>CFBundleIconFile</key><string>LocalTranscribe</string>
  $ICON_NAME
  <key>CFBundleShortVersionString</key><string>$VERSION</string>
  <key>CFBundleVersion</key><string>$VERSION</string>
  <key>LSMinimumSystemVersion</key><string>$MACOS_MIN</string>
  <key>NSHighResolutionCapable</key><true/>
  $SPARKLE_KEYS
  <key>LSEnvironment</key>
  <dict>
    <key>MallocLargeCache</key><string>0</string>
  </dict>
  <key>CFBundleURLTypes</key>
  <array>
    <dict>
      <key>CFBundleURLName</key><string>Local Transcribe</string>
      <key>CFBundleURLSchemes</key><array><string>iconiktranscribe</string></array>
    </dict>
  </array>
</dict>
</plist>
INFO

# Eigen code
# De bestanden en het manifest komen uit tools/make_manifest.py, zodat de bundel en een
# code-update (build_update.sh) uit dezelfde lijst bouwen.
TOOLPY="$HERE/build/python/bin/python3.12"
for f in $("$TOOLPY" "$HERE/tools/make_manifest.py" --shell-list) $("$TOOLPY" "$HERE/tools/make_manifest.py" --list); do
  cp "$HERE/app/$f" "$RES/app/$f"
done
"$TOOLPY" "$HERE/tools/make_manifest.py" "$RES/app"   # vóór het ondertekenen, anders klopt de handtekening niet

# Python met packages (cp -c maakt clones op APFS, dus snel en zonder extra ruimte)
cp -Rc "$HERE/build/python" "$RES/python"

# ffmpeg (eigen LGPL-build) en sprekermodel
mkdir -p "$RES/bin" "$RES/models" "$RES/licenses"
cp "$HERE/build/ffmpeg-out/bin/ffmpeg" "$HERE/build/ffmpeg-out/bin/ffprobe" "$RES/bin/"
cp "$HERE/docs/licenses/ffmpeg-COPYING.LGPLv2.1.txt" "$RES/licenses/ffmpeg-COPYING.LGPLv2.1.txt"
# dav1d (BSD-2-Clause) zit statisch in ffmpeg en ffprobe; build_ffmpeg.sh legt de licentie en versie klaar.
[ -f "$HERE/build/ffmpeg-out/licenses/dav1d-COPYING.txt" ] || { echo "build/ffmpeg-out is gebouwd zonder dav1d, draai scripts/build_ffmpeg.sh opnieuw"; exit 1; }
DAV1D_VERSION="$(cat "$HERE/build/ffmpeg-out/licenses/dav1d-VERSION.txt")"
cp "$HERE/build/ffmpeg-out/licenses/dav1d-COPYING.txt" "$RES/licenses/dav1d-COPYING.txt"
[ -f "$HERE/build/ffmpeg-out/licenses/ffmpeg-CONFIGURE.txt" ] || { echo "build/ffmpeg-out is van een oudere versie, draai scripts/build_ffmpeg.sh opnieuw"; exit 1; }
FFMPEG_VERSION="$(cat "$HERE/build/ffmpeg-out/licenses/ffmpeg-VERSION.txt")"
cat > "$RES/licenses/ffmpeg-README.txt" <<TXT
FFmpeg $FFMPEG_VERSION (ffmpeg and ffprobe), licensed under the LGPL version 2.1 or later.
Source: https://ffmpeg.org/releases/ffmpeg-$FFMPEG_VERSION.tar.xz
Built unmodified with: $(cat "$HERE/build/ffmpeg-out/licenses/ffmpeg-CONFIGURE.txt")

Statically linked: dav1d $DAV1D_VERSION (AV1 decoder by VideoLAN), BSD-2-Clause, license in dav1d-COPYING.txt.
Source: https://downloads.videolan.org/pub/videolan/dav1d/$DAV1D_VERSION/dav1d-$DAV1D_VERSION.tar.xz
TXT
# Sparkle (MIT): volledige updates van de app, naast de kleine code-updates van updater.py. ditto houdt de
# symbolische links van het framework heel. De XPC-diensten zijn alleen voor apps in de sandbox; deze app zit
# daar niet in, dus ze gaan eruit (dan hoeven ze ook niet ondertekend).
ditto "$HERE/build/sparkle/Sparkle.framework" "$OUT/Contents/Frameworks/Sparkle.framework"
rm -rf "$OUT/Contents/Frameworks/Sparkle.framework/Versions/B/XPCServices" "$OUT/Contents/Frameworks/Sparkle.framework/XPCServices"
SPARKLE_LICENSE="$(ls "$HERE/build/sparkle"/LICENSE* 2>/dev/null | head -1)"
[ -n "$SPARKLE_LICENSE" ] || { echo "Licentie van Sparkle niet gevonden in build/sparkle"; exit 1; }
cp "$SPARKLE_LICENSE" "$RES/licenses/sparkle-LICENSE.txt"
echo "Sparkle $(cat "$HERE/build/sparkle/VERSION.txt")" > "$RES/licenses/sparkle-VERSION.txt"
# De modellen voor de sprekerherkenning (speakrs en voice_mlx.py), met gecontroleerde hashes.
# cp -R zonder -L: een dubbel bestand blijft een link binnen de map, zo weegt het maar één keer.
"$HERE/build/python/bin/python3.12" -I -B "$HERE/scripts/fetch_speaker_models.py"
cp -R "$HERE/build/speaker-models" "$RES/models/speakers"
cp "$HERE/docs/licenses/speaker-models.txt" "$RES/licenses/speaker-models.txt"

# Onderdelen die de app nooit gebruikt eruit: testmappen van pakketten, C-headers om
# uitbreidingen te bouwen, Tk/IDLE, en pip met wat erbij hoort (de app installeert niets).
# Scheelt ongeveer 260 MB. Alleen mappen met de naam "tests": een module tests.py (jinja2)
# en torch/testing blijven staan. mlx/include bevat ook een script dat bij compileall een
# SyntaxWarning gaf. setuptools blijft: torch laadt het. site-packages/build is de bouwmap van
# mlx-whisper 0.4.3, per ongeluk in het wiel meegekomen (drie lagen build/lib met kopieën).
PYLIB="$RES/python/lib"
SP="$PYLIB/python3.12/site-packages"
find "$SP" -type d \( -name tests -o -name PyObjCTest \) -prune -exec rm -rf {} +
rm -rf "$SP/torch/include" "$SP/torch/share" "$SP/mlx/include" \
       "$SP/pip" "$SP"/pip-*.dist-info "$PYLIB/python3.12/ensurepip" "$PYLIB/python3.12/lib2to3" \
       "$SP/build" \
       "$PYLIB/python3.12/idlelib" "$PYLIB/python3.12/tkinter" "$PYLIB/python3.12/turtledemo" \
       "$PYLIB"/python3.12/lib-dynload/_tkinter.*.so \
       "$PYLIB/tcl9" "$PYLIB/tcl9.0" "$PYLIB/tk9.0" "$PYLIB/itcl4.3.8" "$PYLIB/thread3.0.6" \
       "$PYLIB/libtcl9.0.dylib" "$PYLIB/libtcl9tk9.0.dylib" \
       "$SP"/torch/bin/protoc*
# torch/testing blijft: gewone onderdelen van torch (torch/utils/checkpoint.py) laden het.
# De taalmodellen in transformers die de app niet gebruikt; het script controleert zelf of de tokenizer nog klopt.
"$RES/python/bin/python3.12" -I -B "$HERE/scripts/slim_transformers.py"

# Telemetrie van pyannote ook in de standaardinstelling uit, niet alleen via de code.
TELEMETRY="$SP/pyannote/audio/telemetry/config.yaml"
if [ -f "$TELEMETRY" ]; then
  sed -i '' 's/^metrics_enabled: true/metrics_enabled: false/' "$TELEMETRY"
  grep -q '^metrics_enabled: false' "$TELEMETRY" || { echo "Telemetrie van pyannote kon niet uit"; exit 1; }
fi

# Geen paden van deze Mac in de bundel: iedereen die de dmg opent, kan ze lezen (gebruikersnaam en mappen).
# - Scripts van pakketten in python/bin (hf, numba, pip, ...): de app gebruikt ze niet, en hun eerste regel
#   is het volledige pad van de bouwmap. Alleen de Python zelf blijft.
# - De naam waaronder libpython zichzelf kent, was het pad in de uv-map van deze gebruiker.
# - _sysconfigdata onthoudt waar uv deze Python had neergezet.
# - Bytecode onthoudt het pad van elk bronbestand: oude bytecode uit build/python weg, en de nieuwe krijgt
#   het pad dat klopt als de app in Programma's staat (compileall -s en -p).
find "$RES/python/bin" -mindepth 1 ! -name python ! -name python3 ! -name python3.12 -delete
# Losse debugbestanden van pyobjc (.dSYM): de app gebruikt ze niet, en ze zijn niet te ondertekenen.
find "$RES" -type d -name "*.dSYM" -prune -exec rm -rf {} +
install_name_tool -id @rpath/libpython3.12.dylib "$PYLIB/libpython3.12.dylib"
sed -i '' "s|$HOME|/Users/build|g" "$PYLIB"/python3.12/_sysconfigdata*.py
find "$RES" -type d -name __pycache__ -prune -exec rm -rf {} +

# Bytecode vooraf maken, zodat de eerste start niet traag is en de bundel na ondertekenen niet meer verandert
INSTALLED_RES="/Applications/Local Transcribe.app/Contents/Resources"
# -B: de Python die dit draait, schrijft zelf geen bytecode voor wat hij daarbij laadt (die kreeg anders het
# echte pad van de bouwmap, en compileall sloeg die bestanden daarna over). -f: alles opnieuw, wat er ook staat.
"$RES/python/bin/python3.12" -B -m compileall -q -f -j 0 -s "$RES" -p "$INSTALLED_RES" "$RES/python/lib" "$RES/app" || true

# Controle: staat er toch nog een pad van deze Mac in de bundel, dan niet verder. Zo komt een nieuw lek
# (een pakket dat iets anders bewaart, een eigen build met een pad erin) bij het bouwen aan het licht.
# Alleen bij nood overslaan met ALLOW_LOCAL_PATHS=1.
LEAKS="$(grep -rlaF -e "$HOME" -e "/Users/$(id -un)/" "$RES" | head -20 || true)"
if [ -n "$LEAKS" ] && [ "${ALLOW_LOCAL_PATHS:-}" != 1 ]; then
  echo "STOP: een pad van deze Mac ($HOME) staat in de bundel, in onder meer:"
  echo "$LEAKS" | sed "s|^$RES/|  |"
  echo "Staat ffmpeg erbij: bouw die opnieuw met scripts/build_ffmpeg.sh (verwijder eerst build/ffmpeg-out)."
  exit 1
fi

# Belooft de app een oudere macOS dan een onderdeel aankan? Vóór het ondertekenen, dat duurt langer.
"$TOOLPY" -I -B "$HERE/scripts/check_macos.py" "$MACOS_MIN" "$OUT"

# Gewone rechten voor alles in de bundel: lezen voor iedereen, schrijven alleen voor de eigenaar. Bestanden uit de
# repo of uit pakketten kunnen 0600 of 0444 zijn; een andere gebruiker op dezelfde Mac kan 0600 niet lezen, en
# Sparkle waarschuwt erover bij het maken van delta's (gezien 12 december). Vóór het ondertekenen.
chmod -R u+rwX,go+rX,go-w "$OUT"
touch "$OUT"
# Ondertekenen, voor een testbuild hetzelfde als voor de release: zo gedraagt hij zich als wat gebruikers krijgen.
# Met een Developer ID Application-certificaat in de sleutelhanger: daarmee en met de hardened runtime.
# Alleen RELEASE=1 vraagt per bestand een tijdstempel bij Apple: notarisatie eist dat (build_dmg.sh controleert
# het), maar het kost minuten en verandert niets aan hoe de app zich gedraagt, dus een testbuild slaat het over. Het certificaat
# wordt in de sleutelhanger gezocht, dus er staat geen naam of Team ID in de repo. SIGN_IDENTITY kiest er een
# als er meer zijn; SIGN_IDENTITY=- dwingt ad hoc af.
# Zonder certificaat (een andere Mac): ad hoc. Zo'n build draait, maar is niet te notariseren.
IDENTITY="${SIGN_IDENTITY:-$(security find-identity -v -p codesigning | sed -n 's/.*"\(Developer ID Application: .*\)"$/\1/p' | head -1)}"
if [ "${RELEASE:-0}" = 1 ]; then STAMP="--timestamp"; else STAMP="--timestamp=none"; fi
if [ -n "$IDENTITY" ] && [ "$IDENTITY" != "-" ]; then
  # Elk Mach-O-bestand apart (bibliotheken van pakketten, ffmpeg, de Python zelf), herkend aan de eerste
  # bytes en niet aan de naam. --deep vindt wat onder Resources staat niet en Apple raadt het af.
  # Daarna de bundel: die tekent het hoofdprogramma, met de uitzonderingen uit entitlements.plist.
  MACHOS="$HERE/build/machos.txt"
  "$TOOLPY" -B - "$OUT" > "$MACHOS" <<'PY'
import os, sys
MAGIC = {b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\xca\xfe\xba\xbf"}
for root, _, files in os.walk(sys.argv[1]):
    for name in sorted(files):
        path = os.path.join(root, name)
        if os.path.islink(path) or "/Contents/MacOS/" in path or "/Contents/Frameworks/" in path:
            continue
        with open(path, "rb") as handle:
            if handle.read(4) in MAGIC:
                print(path)
PY
  # Namen van interne functies (alleen voor debuggers) uit de bibliotheken; wat ze naar buiten aanbieden blijft staan.
  # Vóór het ondertekenen, want strip breekt een handtekening. Een bestand dat strip niet aankan, blijft zoals het is.
  BEFORE="$(du -sm "$OUT" | cut -f1)"
  tr '\n' '\0' < "$MACHOS" | xargs -0 -n 1 -P 8 strip -x 2>"$HERE/build/strip.log" || true
  echo "Debugnamen eruit: $((BEFORE - $(du -sm "$OUT" | cut -f1))) MB minder, $(grep -c "error:" "$HERE/build/strip.log" || true) bestanden overgeslagen"
  echo "Ondertekenen met $(echo "$IDENTITY" | sed 's/ (.*//'): $(wc -l < "$MACHOS" | tr -d ' ') bibliotheken en programma's ($([ "$STAMP" = --timestamp ] && echo "met tijdstempel, release" || echo "zonder tijdstempel, testbuild"))"
  tr '\n' '\0' < "$MACHOS" | xargs -0 -n 50 codesign --force --options runtime $STAMP -s "$IDENTITY" 2>"$HERE/build/codesign.log" \
    || { grep -v "replacing existing signature" "$HERE/build/codesign.log"; echo "Ondertekenen mislukt"; exit 1; }
  # Sparkle van binnen naar buiten, zoals Sparkle het voorschrijft: eerst de hulpprogramma's, dan het framework.
  SPK="$OUT/Contents/Frameworks/Sparkle.framework"
  for part in "$SPK/Versions/B/Autoupdate" "$SPK/Versions/B/Updater.app" "$SPK"; do
    codesign --force --options runtime $STAMP -s "$IDENTITY" "$part"
  done
  codesign --force --options runtime $STAMP --entitlements "$HERE/scripts/entitlements.plist" -s "$IDENTITY" "$OUT"
  codesign --verify --deep --strict "$OUT" || { echo "Handtekening van de app klopt niet"; exit 1; }
else
  echo "Geen Developer ID Application-certificaat in de sleutelhanger: ad hoc ondertekend (niet te notariseren)"
  codesign --force --deep -s - "$OUT"
fi
# De bundel zoals hij nu is, uitgekleed en getekend: laadt hij nog alles wat een opdracht nodig heeft?
"$RES/python/bin/python3.12" -I -B "$HERE/scripts/check_imports.py" || { echo "STOP: de bundel mist iets"; exit 1; }
LOCALTRANSCRIBE_RES="$RES" "$RES/python/bin/python3.12" -I -B "$HERE/scripts/check_speakers.py" || { echo "STOP: de sprekerherkenning in de bundel werkt niet"; exit 1; }
echo "Gebouwd: $OUT (versie $VERSION)"
if pgrep -qf "$OUT/Contents/MacOS/"; then
  echo "Let op: deze app draait nog met de oude code. Sluit hem (Cmd+Q) en open hem opnieuw."
fi
du -sh "$OUT"
