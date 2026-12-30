#!/bin/bash
# Bouwt de eigen LGPL-build van ffmpeg en ffprobe in build/ffmpeg-out. De enige externe bibliotheek is dav1d
# (BSD-2-Clause, statisch gelinkt): de AV1-decoder van ffmpeg zelf werkt alleen met hardwareversnelling, en die
# zit niet in deze build, dus zonder dav1d speelt Refine geen AV1-video af (YouTube-downloads).
set -e
VERSION=9.1
SHA256=1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433
DAV1D_VERSION=1.6.0
DAV1D_SHA256=bf6e056c1260cd0de03bacc41a49c738809750c7c3544ec2629070dc512562b7
HERE="$(cd "$(dirname "$0")/.." && pwd)"
. "$HERE/scripts/macos_min.sh"   # clang en meson bouwen voor deze macOS, niet voor die van deze Mac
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
# Alleen wat de app gebruikt (gemeten op 22 december 2026: twee programma's van samen 43 MB, waarvan veel nooit draait).
# - Alle beeld- en geluidscodecs om te lezen blijven: welke codec er in een mxf of mov van een klant zit, weet je niet.
#   Ondertitels lezen hoeft niet.
# - Containers alleen voor de extensies in base.MEDIA_EXTENSIONS. Een nieuwe extensie daar vraagt dus misschien een regel hier.
# - Schrijven: de stukjes voor Refine (MPEG-4 en AAC in mp4) en rauw geluid (s16le), meer niet.
# - Filters: die in audio.py en refine.py staan, plus wat ffmpeg er zelf tussen zet: aresample, format en scale voor het
#   omzetten, trim en atrim voor -t, en de draaifilters voor een telefoonopname op zijn kant.
DEMUXERS=aac,ac3,aiff,asf,avi,caf,dts,dv,eac3,flac,flv,h264,hevc,m4v,matroska,mov,mp3,mpegps,mpegts,mpegvideo,mxf,ogg,w64,wav
FILTERS=aformat,alimiter,amerge,amix,anull,aresample,atrim,format,hflip,null,pan,rotate,scale,transpose,trim,vflip
SUBTITLES=ass,cc_dec,dvbsub,dvdsub,jacosub,microdvd,mov_text,mpl2,pgssub,pjs,realtext,sami,srt,ssa,stl,subrip,subviewer,subviewer1,text,vplayer,webvtt,xsub
CONFIGURE=(--disable-gpl --disable-nonfree --disable-autodetect
  --enable-zlib --enable-libdav1d --pkg-config-flags=--static
  --disable-doc --disable-ffplay --disable-debug --disable-network
  --disable-avdevice --disable-protocols --enable-protocol=file,pipe
  --disable-demuxers "--enable-demuxer=$DEMUXERS" "--disable-decoder=$SUBTITLES"
  --disable-encoders --enable-encoder=aac,mpeg4,pcm_s16le --disable-muxers --enable-muxer=mp4,pcm_s16le
  --disable-filters "--enable-filter=$FILTERS")
STAGE="$HERE/build/ffmpeg-stage"
make distclean >/dev/null 2>&1 || true
./configure --prefix="$PREFIX" "${CONFIGURE[@]}"
make -j"$(sysctl -n hw.ncpu)"
rm -rf "$STAGE" "$HERE/build/ffmpeg-out"
make install DESTDIR="$STAGE"
mv "$STAGE$PREFIX" "$HERE/build/ffmpeg-out"
rm -rf "$STAGE"
mkdir -p "$HERE/build/ffmpeg-out/licenses"
cp "../dav1d-$DAV1D_VERSION/COPYING" "$HERE/build/ffmpeg-out/licenses/dav1d-COPYING.txt"
echo "$DAV1D_VERSION" > "$HERE/build/ffmpeg-out/licenses/dav1d-VERSION.txt"
# De versie en de configure-regel voor ffmpeg-README.txt in de bundel (de LGPL vraagt hoe hij gebouwd is).
echo "$VERSION" > "$HERE/build/ffmpeg-out/licenses/ffmpeg-VERSION.txt"
echo "./configure ${CONFIGURE[*]}" > "$HERE/build/ffmpeg-out/licenses/ffmpeg-CONFIGURE.txt"
"$HERE/build/ffmpeg-out/bin/ffmpeg" -version | head -1
# Zonder dav1d bouwt alles wel, maar speelt Refine geen AV1 af. Dan liever hier stoppen.
"$HERE/build/ffmpeg-out/bin/ffmpeg" -hide_banner -decoders | grep -q libdav1d \
  || { echo "ffmpeg is gebouwd zonder libdav1d"; exit 1; }
echo "dav1d $DAV1D_VERSION ingebouwd"
# Proef met wat de app echt doet: een stukje voor Refine en het geluid van twee sporen. Ontbreekt er een onderdeel, dan hier.
CHECK="$(mktemp -d)"
ff() { "$HERE/build/ffmpeg-out/bin/ffmpeg" -nostdin -v error "$@"; }
"$TOOLS/bin/python" - "$CHECK" <<'PY'
import os, sys, wave
folder = sys.argv[1]
with wave.open(folder + "/ruis.wav", "wb") as out:
    out.setnchannels(2); out.setsampwidth(2); out.setframerate(48000)
    out.writeframes(os.urandom(960000))
PY
ff -i "$CHECK/ruis.wav" -t 2 -filter_complex "[0:a:0]pan=mono|c0=c0[a];[0:a:0]pan=mono|c0=c1[b];[a][b]amix=inputs=2:normalize=0,alimiter=limit=0.95[mix]" \
  -map "[mix]" -c:a aac -b:a 128k -ac 2 -f mp4 -movflags frag_keyframe+empty_moov+default_base_moof "$CHECK/stuk.mp4"
ff -i "$CHECK/stuk.mp4" -i "$CHECK/ruis.wav" -vn -filter_complex "[0:a:0][1:a:0]amerge=inputs=2[all]" -map "[all]" \
  -ar 16000 -f s16le "$CHECK/geluid"
[ -s "$CHECK/geluid" ] || { echo "ffmpeg mist een onderdeel dat de app gebruikt"; exit 1; }
rm -r "$CHECK"
echo "proef met de opdrachten van de app: in orde"
ls -lh "$HERE/build/ffmpeg-out/bin"
