#!/bin/bash
# Haalt Sparkle (MIT) op in build/sparkle: Sparkle.framework gaat de bundel in (volledige updates van de app),
# bin/ (generate_keys, sign_update, generate_appcast, BinaryDelta) gebruikt alleen de release op deze Mac.
# Vaste versie met sha256, zoals ffmpeg en dav1d. De hash staat bij het bestand op de releasepagina van Sparkle.
set -e
VERSION=2.11.2
SHA256=5bf1bedbee125ed4de7fa2499969976ba5bd8e2a5bd0c2e3a6ad8757178ac528
HERE="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$HERE/build/sparkle"
if [ -f "$OUT/VERSION.txt" ] && [ "$(cat "$OUT/VERSION.txt")" = "$VERSION" ]; then
  echo "Sparkle $VERSION staat al in build/sparkle"
  exit 0
fi
SRC="$HERE/build/sparkle-src"
mkdir -p "$SRC"
cd "$SRC"
[ -f "Sparkle-$VERSION.tar.xz" ] || curl -fLO "https://github.com/sparkle-project/Sparkle/releases/download/$VERSION/Sparkle-$VERSION.tar.xz"
echo "$SHA256  Sparkle-$VERSION.tar.xz" | shasum -a 256 -c -
rm -rf "$OUT"
mkdir -p "$OUT"
tar -xf "Sparkle-$VERSION.tar.xz" -C "$OUT"
[ -d "$OUT/Sparkle.framework" ] && [ -x "$OUT/bin/sign_update" ] || { echo "Onverwachte inhoud in Sparkle-$VERSION.tar.xz"; exit 1; }
echo "$VERSION" > "$OUT/VERSION.txt"
echo "Sparkle $VERSION staat in build/sparkle"
