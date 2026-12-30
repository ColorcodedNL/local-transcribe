# De oudste macOS waar de app op draait. Eén plek: build_python.sh, build_ffmpeg.sh, build_bundle.sh en make_icon.sh
# lezen hem hier, check_macos.py controleert de bundel ertegen, en tests/test_macos_min.py de teksten.
# Zonder dit kiezen uv en clang wat past bij de Mac die bouwt: in 0.15.0 zat zo een MLX die macOS 27 vraagt.
# MACOSX_DEPLOYMENT_TARGET is de naam die uv, clang en meson kennen.
MACOS_MIN=15.0
export MACOSX_DEPLOYMENT_TARGET="$MACOS_MIN"
