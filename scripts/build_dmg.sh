#!/bin/bash
# Maakt dist/Local Transcribe.dmg: de app, een snelkoppeling naar Programma's
# en de handleidingen (NL en EN). Draai eerst build_bundle.sh.
set -euo pipefail
cd "$(dirname "$0")/.."
# Eerst alle tests, ook de browsertest. Alleen bij nood overslaan met SKIP_TESTS=1.
[ "${SKIP_TESTS:-}" = 1 ] || bash scripts/run_tests.sh || { echo "Niet gebouwd: tests mislukt"; exit 1; }

NAME="Local Transcribe"   # tot stap 6g: Local Transcribe for Iconik
APP="build/$NAME.app"
STAGE="build/dmg-stage"
OUT="dist/$NAME.dmg"

[ -d "$APP" ] || { echo "Geen $APP, draai eerst scripts/build_bundle.sh"; exit 1; }
for f in "docs/Handleiding Local Transcribe.pdf" "docs/Guide Local Transcribe.pdf"; do
  [ -f "$f" ] || { echo "Ontbreekt: $f"; exit 1; }
done
codesign --verify --deep --strict "$APP" || { echo "Handtekening van de app klopt niet"; exit 1; }

# Notarisatie: Apple controleert de app en geeft een bewijs af, zodat Gatekeeper hem zonder waarschuwing opent.
# Kan alleen als build_bundle.sh met een Developer ID heeft getekend. De inlog bij Apple staat in de
# sleutelhanger onder een profielnaam (één keer: xcrun notarytool store-credentials "local-transcribe"
# --apple-id <adres> --team-id <team>), dus er staat geen adres of wachtwoord in de repo.
# NOTARY_PROFILE kiest een ander profiel, NOTARIZE=0 slaat het over (de dmg geeft dan een waarschuwing).
PROFILE="${NOTARY_PROFILE:-local-transcribe}"
IDENTITY="$(codesign -dv --verbose=2 "$APP" 2>&1 | sed -n 's/^Authority=\(Developer ID Application: .*\)/\1/p' | head -1)"
NOTARIZE="${NOTARIZE:-1}"
if [ -z "$IDENTITY" ]; then
  echo "De app is ad hoc getekend: geen notarisatie, de dmg geeft een waarschuwing van Gatekeeper"
  NOTARIZE=0
fi
# Eerst in een variabele: met pipefail breekt grep -q de pijp af en telt de SIGPIPE van codesign als fout.
SIGNATURE="$(codesign -dv --verbose=2 "$APP" 2>&1)"
if [ "$NOTARIZE" = 1 ] && ! grep -q "^Timestamp=" <<<"$SIGNATURE"; then
  echo "De app heeft geen tijdstempel van Apple (een testbuild). Bouw hem voor de release opnieuw:"
  echo "  RELEASE=1 bash scripts/build_bundle.sh && bash scripts/build_dmg.sh"
  exit 1
fi

notarize() {   # $1: een zip of dmg. Wacht op Apple en stopt als het antwoord niet Accepted is.
  local result id
  result="$(xcrun notarytool submit "$1" --keychain-profile "$PROFILE" --wait 2>&1)" || { echo "$result"; echo "Aanbieden bij Apple mislukt"; exit 1; }
  id="$(echo "$result" | sed -n 's/^ *id: //p' | head -1)"
  if ! grep -q "status: Accepted" <<<"$result"; then
    echo "$result" | tail -5
    echo "Apple keurde $1 af. Het verslag:"
    xcrun notarytool log "$id" --keychain-profile "$PROFILE" || true
    exit 1
  fi
  echo "Apple keurde goed: $(basename "$1") ($id)"
}

if [ "$NOTARIZE" = 1 ]; then
  # Eerst de app zelf, en het bewijs erin vastmaken: dan opent hij ook zonder internet zonder waarschuwing,
  # nadat iemand hem uit de dmg naar Programma's heeft gesleept.
  ZIP="build/notarize.zip"
  rm -f "$ZIP"
  ditto -c -k --keepParent "$APP" "$ZIP"
  notarize "$ZIP"
  rm -f "$ZIP"
  xcrun stapler staple "$APP"
fi

rm -rf "$STAGE"
mkdir -p "$STAGE" dist
cp -Rc "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
cp "docs/Handleiding Local Transcribe.pdf" "docs/Guide Local Transcribe.pdf" "$STAGE/"

rm -f "$OUT"
# diskutil image create vervangt hdiutil create (deprecated sinds macOS 27); het volume wordt APFS, dat macOS 13 leest.
# Op een oudere Mac zonder die opdracht blijft het hdiutil.
if diskutil image create from --help >/dev/null 2>&1; then
  diskutil image create from --format UDZO --volumeName "$NAME" "$STAGE" "$OUT"
else
  hdiutil create -volname "$NAME" -srcfolder "$STAGE" -fs HFS+ -format UDZO -ov "$OUT"
fi
rm -rf "$STAGE"

if [ "$NOTARIZE" = 1 ]; then
  # Dan de dmg: tekenen, aanbieden en het bewijs eraan vastmaken. De laatste regel is de vraag aan Gatekeeper zelf.
  codesign --force --timestamp -s "$IDENTITY" "$OUT"
  notarize "$OUT"
  xcrun stapler staple "$OUT"
  spctl --assess --type open --context context:primary-signature -v "$OUT" || { echo "Gatekeeper keurt de dmg af"; exit 1; }
fi

hdiutil verify "$OUT" >/dev/null && echo "dmg gecontroleerd"
echo "Klaar: $OUT"
du -h "$OUT"
shasum -a 256 "$OUT"
