#!/bin/bash
# Bouwt de eigen LGPL-build van ffmpeg en ffprobe in build/ffmpeg-out. De enige externe bibliotheek is dav1d
# (BSD-2-Clause, statisch gelinkt): de AV1-decoder van ffmpeg zelf werkt alleen met hardwareversnelling, en die
# zit niet in deze build, dus zonder dav1d speelt Refine geen AV1-video af (YouTube-downloads).
set -e
VERSION=9.0.3
SHA256=ca9648b3add91f598ae8fecdddc18d8e58adc210efff22fd14a3ed39664aa7da
DAV1D_VERSION=1.5.5
DAV1D_SHA256=ca96b1d0ba3f01f55de7231d775892b64994ba061aaeeaaa4f662a390b3abf9e
HERE="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$HERE/build/ffmpeg-src"
cd "$HERE/build/ffmpeg-src"

# Bouwgereedschap voor dav1d (meson, ninja) en pkg-config voor ffmpeg, vastgezet in een eigen venv,
# zodat er niets uit Homebrew nodig is.
TOOLS="$HERE/build/ffmpeg-tools"
if [ ! -x "$TOOLS/bin/pkg-config" ]; then
  uv venv -q "$TOOLS"
  uv pip install -q --python "$TOOLS" meson==1.12.1 ninja==1.13.2 pkgconf==3.0.7.post0
fi
export PATH="$TOOLS/bin:$PATH"

# dav1d als statische bibliotheek in een eigen map; alleen ffmpeg en ffprobe gaan de bundel in.
if [ ! -d "dav1d-$DAV1D_VERSION" ]; then
  curl -fLO "https://downloads.videolan.org/pub/videolan/dav1d/$DAV1D_VERSION/dav1d-$DAV1D_VERSION.tar.xz"
  echo "$DAV1D_SHA256  dav1d-$DAV1D_VERSION.tar.xz" | shasum -a 256 -c -
  tar -xf "dav1d-$DAV1D_VERSION.tar.xz"
fi
DEPS="$HERE/build/ffmpeg-deps"
rm -rf "$DEPS" "dav1d-$DAV1D_VERSION/build"
(cd "dav1d-$DAV1D_VERSION" && meson setup build --prefix="$DEPS" --libdir=lib --buildtype=release \
   --default-library=static -Denable_tools=false -Denable_tests=false -Denable_examples=false -Denable_docs=false \
   && meson install -C build)
export PKG_CONFIG_PATH="$DEPS/lib/pkgconfig"

if [ ! -d "ffmpeg-$VERSION" ]; then
  curl -fLO "https://ffmpeg.org/releases/ffmpeg-$VERSION.tar.xz"
  echo "$SHA256  ffmpeg-$VERSION.tar.xz" | shasum -a 256 -c -
  tar -xf "ffmpeg-$VERSION.tar.xz"
fi
cd "ffmpeg-$VERSION"
# ffmpeg bakt zijn prefix in het programma (zichtbaar in `ffmpeg -version` en als pad voor presets). Daarom
# een neutrale prefix en installeren via DESTDIR, zodat het pad van de bouwmap niet in de dmg komt.
# dav1d komt via pkg-config binnen (PKG_CONFIG_PATH), niet via een pad in de configure-regel.
PREFIX=/opt/local-transcribe/ffmpeg
STAGE="$HERE/build/ffmpeg-stage"
make distclean >/dev/null 2>&1 || true
./configure --prefix="$PREFIX" --disable-gpl --disable-nonfree --disable-autodetect \
  --enable-zlib --enable-libdav1d --pkg-config-flags=--static \
  --disable-doc --disable-ffplay --disable-debug --disable-network
make -j"$(sysctl -n hw.ncpu)"
rm -rf "$STAGE" "$HERE/build/ffmpeg-out"
make install DESTDIR="$STAGE"
mv "$STAGE$PREFIX" "$HERE/build/ffmpeg-out"
rm -rf "$STAGE"
mkdir -p "$HERE/build/ffmpeg-out/licenses"
cp "../dav1d-$DAV1D_VERSION/COPYING" "$HERE/build/ffmpeg-out/licenses/dav1d-COPYING.txt"
echo "$DAV1D_VERSION" > "$HERE/build/ffmpeg-out/licenses/dav1d-VERSION.txt"
"$HERE/build/ffmpeg-out/bin/ffmpeg" -version | head -1
# Zonder dav1d bouwt alles wel, maar speelt Refine geen AV1 af. Dan liever hier stoppen.
"$HERE/build/ffmpeg-out/bin/ffmpeg" -hide_banner -decoders | grep -q libdav1d \
  || { echo "ffmpeg is gebouwd zonder libdav1d"; exit 1; }
echo "dav1d $DAV1D_VERSION ingebouwd"
