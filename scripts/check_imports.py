"""Laadt wat een opdracht laadt: Whisper, speakrs voor de sprekers, het venster, de
sleutelhanger, updates en het taalmodel voor vertalen (mlx-lm met transformers). Faalt dit, dan is er te veel weggelaten.

build_python.sh draait het op build/python, build_bundle.sh op de getekende bundel. In een lege thuismap, zodat
pakketten niets in de echte bewaren.

    <python> -I -B scripts/check_imports.py
"""
import importlib
import importlib.util
import os
import sys
import tempfile
from pathlib import Path

os.environ["HOME"] = tempfile.mkdtemp()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import numpy as np  # noqa: E402
import whisper_mlx  # noqa: E402

timing = whisper_mlx.load_whisper().timing     # zonder numba, met een eigen berekening voor de woordtijden
path = timing.dtw(-np.eye(4, 9, dtype=np.float32))
if timing.dtw_cpu is not whisper_mlx.word_path or path.shape[0] != 2:
    sys.exit("De woordtijden van Whisper lopen niet via whisper_mlx.word_path")

for name in """
speakrs scipy.cluster.hierarchy huggingface_hub hf_xet
webview keyring requests nacl.signing certifi
mlx_lm mlx_lm.sample_utils mlx_lm.models.qwen3_5 transformers tokenizers
""".split():
    importlib.import_module(name)
from mlx_lm import generate, load  # noqa: E402,F401

for name in ("torch", "pyannote", "numba"):   # honderden MB die de app niet gebruikt: niet ongemerkt terug
    if importlib.util.find_spec(name):
        sys.exit(f"{name} zit er weer in")
print("imports ok")
