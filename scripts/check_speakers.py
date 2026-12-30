"""Doet de sprekerherkenning het echt, met de modellen in deze bundel? Laat de Mac een zin uitspreken naar een bestand
(het blijft stil), en zoekt daarin de spreker: via CoreML, op de processor, en met de stemafdruk per zin.

build_bundle.sh draait dit op de getekende bundel.

    LOCALTRANSCRIBE_RES=<bundel>/Contents/Resources <python> -I -B scripts/check_speakers.py
"""
import os
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

folder = tempfile.mkdtemp()
os.environ["HOME"] = folder
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import numpy as np  # noqa: E402
import speakers  # noqa: E402

file = Path(folder) / "zin.wav"
subprocess.run(["/usr/bin/say", "-o", str(file), "--data-format=LEI16@16000",
                "This is a short test of the speaker model. It should find one voice in this recording, from start to end."],
               check=True)
with wave.open(str(file)) as handle:
    sound = np.frombuffer(handle.readframes(handle.getnframes()), np.int16).astype(np.float32) / 32768

lines = []
speakers.print = lambda *a, **k: lines.append(" ".join(map(str, a)))
turns = speakers.diarize(sound)
if lines or len({speaker for *_, speaker in turns}) != 1:
    sys.exit(f"Sprekers via CoreML: {turns} {lines}")
processor = [(turn.start, turn.end) for turn in speakers._run(speakers._load("CPU"), sound).exclusive_segments]
if not processor:
    sys.exit("Sprekers op de processor: niets gevonden")
speakers.diarize(sound[:3000])      # een heel korte opname mag geen fout geven
if lines:
    sys.exit(f"Sprekers in een heel korte opname: {lines}")
voiceprint = speakers.make_voiceprint(sound)
half = len(sound) / 16000 / 2
same = float(voiceprint(0, half) @ voiceprint(half, 2 * half))
if same < 0.6:
    sys.exit(f"Stemafdruk: twee helften van dezelfde stem lijken maar {same:.2f} op elkaar")
print(f"sprekers ok (gelijkenis van dezelfde stem {same:.2f})")
