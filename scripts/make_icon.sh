#!/bin/bash
# Maakt het app-icoon uit scripts/AppIcon.icon (Icon Composer): Assets.car voor macOS 26 en nieuwer
# (Liquid Glass, met de modi licht, donker, helder en getint) en LocalTranscribe.icns voor macOS 15.
# Alleen nodig na een wijziging aan het icoon; beide uitkomsten staan in git, zodat build_bundle.sh zonder Xcode bouwt.
# Vereist: Xcode (actool zit niet in de losse command line tools).
set -e
HERE="$(cd "$(dirname "$0")/.." && pwd)"
. "$HERE/scripts/macos_min.sh"
SRC="$HERE/scripts/AppIcon.icon"
[ -d "$SRC" ] || { echo "scripts/AppIcon.icon ontbreekt"; exit 1; }
xcrun --find actool >/dev/null 2>&1 || { echo "actool niet gevonden: installeer Xcode en kies het met sudo xcode-select -s /Applications/Xcode.app"; exit 1; }

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
xcrun actool "$SRC" --compile "$TMP" --app-icon AppIcon \
  --enable-on-demand-resources NO --development-region en \
  --target-device mac --platform macosx --minimum-deployment-target "$MACOS_MIN" \
  --output-partial-info-plist "$TMP/partial.plist" >/dev/null

[ -f "$TMP/Assets.car" ] && [ -f "$TMP/AppIcon.icns" ] || { echo "actool gaf niet wat verwacht werd:"; ls -la "$TMP"; exit 1; }
cp "$TMP/Assets.car" "$HERE/scripts/Assets.car"
cp "$TMP/AppIcon.icns" "$HERE/scripts/LocalTranscribe.icns"
echo "Klaar: scripts/Assets.car en scripts/LocalTranscribe.icns"
