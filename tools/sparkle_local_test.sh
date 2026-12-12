#!/bin/bash
# Proef van een volledige update via Sparkle, zonder iets te publiceren. Bouwt twee keer: de huidige versie (de app
# die bijgewerkt wordt) en dezelfde code als <versie>+0.0.1 (de update), maakt daarvan een appcast met een delta,
# en zet die op een eigen server op 127.0.0.1. De app krijgt dat adres als feed (alleen in zijn eigen voorkeuren,
# en weer weg aan het eind). Testbuilds: getekend, niet genotariseerd. APP_VERSION in git verandert niet.
# Sluit eerst elke draaiende Local Transcribe af: de proef-app gebruikt dezelfde poort.
# AUTO=1: proef van automatisch updaten. De server geeft dan ook een nep-release (release.json) die de app bij de
# start leest in plaats van GitHub; zet in de proef-app Instellingen › Algemeen › Updates automatisch installeren
# aan en binnen een minuut installeert Sparkle zonder venster.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
cd "$HERE"
BUNDLE_ID="nl.colorcoded.local-transcribe"
PORT=8777
VERSION="$(sed -n 's/^APP_VERSION = "\([0-9.]*\)".*/\1/p' app/transcribe.py)"
NEXT="$(echo "$VERSION" | awk -F. '{print $1"."$2"."$3+1}')"
WORK="$HERE/build/sparkle-test"
ARCHIVE="$WORK/archives"
pgrep -qf "Local Transcribe.app/Contents/MacOS/" && { echo "Sluit eerst Local Transcribe (Cmd+Q)"; exit 1; }
git diff --quiet -- app/transcribe.py || { echo "app/transcribe.py heeft niet-gecommitte wijzigingen; eerst committen"; exit 1; }
rm -rf "$WORK"
mkdir -p "$ARCHIVE"

build() {   # $1: versie
  { bash scripts/build_bundle.sh && NOTARIZE=0 SKIP_TESTS=1 bash scripts/build_dmg.sh; } >"$WORK/build-$1.log" 2>&1 \
    || { tail -20 "$WORK/build-$1.log"; echo "Bouwen van $1 mislukt (log: $WORK/build-$1.log)"; exit 1; }
  cp -c "dist/Local Transcribe.dmg" "$ARCHIVE/Local-Transcribe-$1.dmg"
}

echo "1/3 Bouwen: $VERSION (de app die bijgewerkt wordt)"
build "$VERSION"
ditto "build/Local Transcribe.app" "$WORK/Local Transcribe.app"

echo "2/3 Bouwen: $NEXT (de update)"
trap 'git checkout -- app/transcribe.py' EXIT
sed -i '' "s/^APP_VERSION = \"$VERSION\"/APP_VERSION = \"$NEXT\"/" app/transcribe.py
build "$NEXT"
git checkout -- app/transcribe.py
printf '# %s\n\nProefupdate via Sparkle.\n' "$NEXT" > "$ARCHIVE/Local-Transcribe-$NEXT.md"

echo "3/3 Appcast en delta"
# Alleen de nieuwste versie hoort in de appcast; de oude dmg is er om de delta van te maken.
build/sparkle/bin/generate_appcast --download-url-prefix "http://127.0.0.1:$PORT/" --embed-release-notes \
  --maximum-deltas 3 "$ARCHIVE"
echo
ls -lh "$ARCHIVE" | awk 'NR>1 {print "  " $5 "\t" $9, $10, $11}'
echo

REPO="$(sed -n 's/^RELEASES_REPO = "\([^"]*\)".*/\1/p' app/transcribe.py)"
printf '{"tag_name": "v%s", "html_url": "https://github.com/%s/releases/tag/v%s", "assets": []}\n' \
  "$NEXT" "$REPO" "$NEXT" > "$ARCHIVE/release.json"

defaults delete "$BUNDLE_ID" SUSkippedVersion 2>/dev/null || true   # "Sla deze versie over" van een vorige proef
defaults write "$BUNDLE_ID" SUFeedURL "http://127.0.0.1:$PORT/appcast.xml"
python3 -m http.server "$PORT" --bind 127.0.0.1 --directory "$ARCHIVE" >"$WORK/server.log" 2>&1 &
SERVER=$!
trap 'kill $SERVER 2>/dev/null; defaults delete "$BUNDLE_ID" SUFeedURL 2>/dev/null; defaults delete "$BUNDLE_ID" SUSkippedVersion 2>/dev/null; git checkout -- app/transcribe.py' EXIT
if [ "${AUTO:-0}" = 1 ]; then
  open --env "LOCALTRANSCRIBE_RELEASE_URL=http://127.0.0.1:$PORT/release.json" "$WORK/Local Transcribe.app"
  echo "De proef-app ($VERSION) draait en ziet $NEXT in de updatebalk. Zet Instellingen › Algemeen ›"
  echo "Updates automatisch installeren aan; binnen een minuut installeert hij zonder venster en start opnieuw."
else
  open "$WORK/Local Transcribe.app"
  echo "De proef-app ($VERSION) draait. Kies Local Transcribe › Zoek naar updates… en installeer $NEXT."
fi
echo "Na de herstart moet Over Local Transcribe versie $NEXT tonen."
read -r -p "Druk op Enter als je klaar bent (de server stopt en het testadres gaat weg) "
echo "Wat de app ophaalde:"
grep -o '"GET [^"]*" [0-9]*' "$WORK/server.log" | sed 's/^/  /'
