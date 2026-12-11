#!/bin/bash
# Maakt de bestanden voor Sparkle (volledige updates) bij een release, na build_dmg.sh:
#   dist/release-<versie>/appcast.xml      de lijst die de app leest (via releases/latest/download/appcast.xml)
#   dist/release-<versie>/*.delta          kleine updates vanaf de vorige versies met Sparkle
# De volledige update is de genotariseerde dmg die toch al bij de release staat: geen extra groot bestand.
#
# dist/sparkle/ blijft op deze Mac staan tussen releases: daar staan de dmg's van de laatste versies (om delta's van
# te maken), hun notes en de appcast, die generate_appcast bij elke release bijwerkt. Gooi die map niet weg; zonder
# de oude dmg's komen er geen delta's (de volledige update werkt dan nog wel).
# Alles wordt ondertekend met de EdDSA-sleutel uit de sleutelhanger (build/sparkle/bin/generate_keys); het script
# stopt als die niet bij SPARKLE_PUBLIC_KEY in build_bundle.sh hoort.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
cd "$HERE"
VERSION="$(sed -n 's/^APP_VERSION = "\([0-9.]*\)".*/\1/p' app/transcribe.py)"
[ -n "$VERSION" ] || { echo "APP_VERSION niet gevonden in transcribe.py"; exit 1; }
SPARKLE="$HERE/build/sparkle/bin"
[ -x "$SPARKLE/generate_appcast" ] || bash scripts/fetch_sparkle.sh
PUBLIC="$(sed -n 's/^SPARKLE_PUBLIC_KEY="\([^"]*\)".*/\1/p' scripts/build_bundle.sh)"
[ -n "$PUBLIC" ] || { echo "SPARKLE_PUBLIC_KEY ontbreekt in build_bundle.sh"; exit 1; }
IN_KEYCHAIN="$("$SPARKLE/generate_keys" -p 2>/dev/null || true)"
[ "$IN_KEYCHAIN" = "$PUBLIC" ] || { echo "STOP: de Sparkle-sleutel in de sleutelhanger hoort niet bij SPARKLE_PUBLIC_KEY in build_bundle.sh."
  echo "  sleutelhanger: ${IN_KEYCHAIN:-(geen)}"; echo "  app verwacht:  $PUBLIC"
  echo "  Terugzetten uit de back-up: build/sparkle/bin/generate_keys -f <bestand>"; exit 1; }
REPO="ColorcodedNL/local-transcribe"
PREFIX="https://github.com/$REPO/releases/download/v$VERSION/"
DMG_NAME="Local-Transcribe-$VERSION.dmg"   # dezelfde naam als bij de release op GitHub

# De dmg van deze versie: genotariseerd, en met de app van deze versie erin.
DMG="dist/$DMG_NAME"
[ -f "$DMG" ] || { [ -f "dist/Local Transcribe.dmg" ] && cp -c "dist/Local Transcribe.dmg" "$DMG"; } || true
[ -f "$DMG" ] || { echo "Geen $DMG: draai eerst RELEASE=1 bash scripts/build_bundle.sh && bash scripts/build_dmg.sh"; exit 1; }
spctl --assess --type open --context context:primary-signature "$DMG" 2>/dev/null \
  || { echo "$DMG is niet genotariseerd (een testbuild?). Sparkle-updates alleen van een release-dmg."; exit 1; }
MOUNT="$(mktemp -d)"
hdiutil attach -nobrowse -readonly -mountpoint "$MOUNT" "$DMG" >/dev/null
IN_DMG="$(/usr/libexec/PlistBuddy -c "Print :CFBundleVersion" "$MOUNT/Local Transcribe.app/Contents/Info.plist" 2>/dev/null || true)"
KEY_IN_DMG="$(/usr/libexec/PlistBuddy -c "Print :SUPublicEDKey" "$MOUNT/Local Transcribe.app/Contents/Info.plist" 2>/dev/null || true)"
hdiutil detach "$MOUNT" >/dev/null
rmdir "$MOUNT"
[ "$IN_DMG" = "$VERSION" ] || { echo "In $DMG zit versie '$IN_DMG', niet $VERSION"; exit 1; }
[ "$KEY_IN_DMG" = "$PUBLIC" ] || { echo "De app in $DMG heeft een andere Sparkle-sleutel dan build_bundle.sh"; exit 1; }

# Notes in het venster van Sparkle: het Engelse stuk uit de notes in de app, zonder wat alleen voor GitHub is.
ARCHIVE="dist/sparkle"
mkdir -p "$ARCHIVE"
cp -c "$DMG" "$ARCHIVE/$DMG_NAME"
python3 app/notes.py en "$VERSION" --app > "$ARCHIVE/Local-Transcribe-$VERSION.md" \
  || { echo "Geen notes voor $VERSION in app/notes.en.md"; exit 1; }

# Delta's van de laatste drie versies; de appcast houdt de laatste drie versies.
"$SPARKLE/generate_appcast" --download-url-prefix "$PREFIX" --embed-release-notes \
  --maximum-deltas 3 --maximum-versions 3 --link "https://github.com/$REPO/releases" "$ARCHIVE"

# Klaarzetten voor de release. GitHub vervangt in namen van bestanden onder meer spaties door punten, en dan klopt
# het adres in de appcast niet meer. Daarom krijgen de delta's van deze versie hier al een naam met alleen
# letters, cijfers, punt, streepje en liggend streepje, en wijst de appcast (ook die in dist/sparkle) daarnaar.
OUT="dist/release-$VERSION"
rm -rf "$OUT"
mkdir -p "$OUT"
python3 - "$ARCHIVE" "$OUT" "$PREFIX" <<'PY'
import re, shutil, sys
from pathlib import Path
from urllib.parse import quote, unquote
archive, out, prefix = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
appcast = archive / "appcast.xml"
text = appcast.read_text(encoding="utf-8")
for url in sorted(set(re.findall(r'url="(' + re.escape(prefix) + r'[^"]+\.delta)"', text))):
    name = unquote(url[len(prefix):])
    safe = re.sub(r"[^A-Za-z0-9._-]", ".", name)
    if not (archive / name).exists() and not (archive / safe).exists():
        sys.exit(f"Delta {name} uit de appcast staat niet in {archive}")
    if safe != name:
        (archive / name).rename(archive / safe)
        text = text.replace(url, prefix + quote(safe))
    shutil.copy2(archive / safe, out / safe)
    print(f"  {safe} ({(out / safe).stat().st_size / 1e6:.1f} MB)")
appcast.write_text(text, encoding="utf-8")
shutil.copy2(appcast, out / "appcast.xml")
PY
grep -q "$PREFIX$DMG_NAME" "$OUT/appcast.xml" || { echo "De appcast noemt $DMG_NAME niet bij deze release"; exit 1; }
echo "Klaar: $OUT (appcast.xml en de delta's hierboven)"
echo "Bij de release komen ook: $OUT/*"
