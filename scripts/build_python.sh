#!/bin/bash
# Maakt build/python: de verplaatsbare Python van uv met alle pakketten uit uv.lock.
# Draai dit eerst, daarna build_ffmpeg.sh en build_bundle.sh.
#
# - De nieuwste Python 3.12 van uv (beveiligingsfixes in Python en de meegebakken OpenSSL).
# - Precies wat in uv.lock staat, met gecontroleerde hashes en zonder opnieuw op te lossen:
#   uv export met hashes, uv pip install met --require-hashes en --no-deps.
# - Pakketten die een job nooit laadt, worden niet geïnstalleerd (gemeten met
#   scripts/probe_imports.py op 23 oktober 2026). De controle onderaan laadt wat een job wel
#   laadt, zodat een te ruim weggelaten pakket bij het bouwen opvalt en niet bij een gebruiker.
set -e
cd "$(dirname "$0")/.."
if [ -e build/python ]; then
  echo "build/python bestaat al. Verwijder die map eerst voor een schone opbouw."
  exit 1
fi
mkdir -p build
. scripts/macos_min.sh

# Niet nodig voor de app: telemetrie-export via gRPC (staat uit), de database van optuna,
# kleurtjes in tracebacks van rich, en netwerk voor fsspec. Met wat er alleen aan hangt.
# numba (met llvmlite, 140 MB): mlx-whisper rekent er de woordtijden mee uit, de app doet dat zelf
# (whisper_mlx.word_path).
LEAVE_OUT=(grpcio opentelemetry-exporter-otlp-proto-grpc
           sqlalchemy alembic mako
           pygments
           numba llvmlite
           aiohttp aiohappyeyeballs aiosignal attrs frozenlist multidict propcache yarl)

uv python upgrade 3.12 || echo "Let op: uv python upgrade lukte niet, de geïnstalleerde 3.12 wordt gebruikt."
PY=$(uv python find --no-project 3.12)
SRC=$(dirname "$(dirname "$(realpath "$PY")")")
echo "Python: $SRC"
cp -R "$SRC" build/python
build/python/bin/python3.12 -I -c "import ssl, sys; print('Python', sys.version.split()[0], '/', ssl.OPENSSL_VERSION)"

EXCLUDE=()
for p in "${LEAVE_OUT[@]}"; do EXCLUDE+=(--no-emit-package "$p"); done
uv export --quiet --frozen --no-emit-project "${EXCLUDE[@]}" -o build/requirements.txt
# --python-platform met MACOSX_DEPLOYMENT_TARGET: de wielen voor de oudste macOS van de app, niet die van deze Mac.
uv pip install --python build/python/bin/python3.12 --break-system-packages --require-hashes --no-deps \
  --python-platform aarch64-apple-darwin \
  -r build/requirements.txt

for p in "${LEAVE_OUT[@]}"; do
  if build/python/bin/python3.12 -I -c "import importlib.metadata as m, sys; m.distribution(sys.argv[1])" "$p" 2>/dev/null; then
    echo "$p is toch geïnstalleerd"; exit 1
  fi
done

build/python/bin/python3.12 -I -B scripts/check_macos.py "$MACOS_MIN" build/python

# Laadt alles wat een job laadt; faalt dit, dan is er te veel weggelaten.
build/python/bin/python3.12 -I -B scripts/check_imports.py
