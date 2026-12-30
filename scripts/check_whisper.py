"""Draait Whisper het op deze macOS, met de pakketten van de app? Eerst een som op de GPU, dan een zin die de Mac zelf
uitspreekt naar een bestand (het blijft stil), met een klein model van 75 MB. Het gaat om starten en rekenen, niet
om de kwaliteit. .github/workflows/macos.yml draait dit op oudere versies van macOS.

    build/python/bin/python3.12 -I -B scripts/check_whisper.py
"""
import platform
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import mlx.core as mx  # noqa: E402
import numpy as np  # noqa: E402
import whisper_mlx  # noqa: E402

print(f"macOS {platform.mac_ver()[0]}, MLX {mx.__version__}, {mx.default_device()}")
square = mx.arange(16, dtype=mx.float32).reshape(4, 4)
if float((square @ square).sum()) != 3920:
    sys.exit("MLX rekent op de GPU verkeerd")
print("MLX rekent op de GPU")

file = Path(tempfile.mkdtemp()) / "zin.wav"
subprocess.run(["/usr/bin/say", "-o", str(file), "--data-format=LEI16@16000",
                "This is a short test of the speech model. The weather is nice today and the train leaves at seven."],
               check=True)
with wave.open(str(file)) as handle:
    sound = np.frombuffer(handle.readframes(handle.getnframes()), np.int16).astype(np.float32) / 32768

result = whisper_mlx.transcribe(sound, "mlx-community/whisper-tiny", "en")
text = result["text"].strip()
words = [word for segment in result["segments"] for word in segment["words"]]
print(f"Whisper hoorde: {text}")
if "weather" not in text.lower() or len(words) < 10 or words[-1]["end"] <= words[0]["start"]:
    sys.exit("Whisper of de woordtijden kloppen niet")
print("whisper ok")
