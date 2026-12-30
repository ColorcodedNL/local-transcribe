"""Wie praat wanneer (speakers.diarize): speakrs via CoreML, de processor als dat niet lukt, en Stop. Met een nagemaakte
speakrs; de echte draait bij het bouwen op de Mac (scripts/check_imports.py).

    uv run --no-project --with pynacl --with requests --with numpy python -B tests/test_speakers.py
"""
import os
import sys
import tempfile
import threading
import types
from pathlib import Path

os.environ["HOME"] = tempfile.mkdtemp()
keyring = types.ModuleType("keyring")
keyring.get_password = lambda *a: None
sys.modules.setdefault("keyring", keyring)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import numpy as np  # noqa: E402
import base  # noqa: E402
import speakers  # noqa: E402

wrong = 0


def check(name, good, detail=""):
    global wrong
    wrong += not good
    print(("OK   " if good else "FOUT ") + name + (f"  [{detail}]" if detail and not good else ""))


# --- een nagemaakte speakrs ---
loaded, heard, lines = [], [], []
broken, running, may_end = set(), threading.Event(), threading.Event()
may_end.set()


class CancelToken:
    cancelled = False

    def cancel(self):
        self.cancelled = True
        may_end.set()


class Pipeline:
    def __init__(self, mode):
        self.mode = mode

    @classmethod
    def from_prepared(cls, prepared, runtime_config=None):
        loaded.append((*prepared, runtime_config))
        return cls(prepared[0])

    def diarize_samples(self, samples, cancel_token=None):
        heard.append((self.mode, samples.dtype, samples.flags["C_CONTIGUOUS"]))
        running.set()
        may_end.wait(5)
        if cancel_token.cancelled:
            raise RuntimeError("operation was cancelled")
        if self.mode in broken:
            raise RuntimeError("kapot")
        turn = types.SimpleNamespace(start=0.5, end=2.0, speaker="SPEAKER_00")
        return types.SimpleNamespace(exclusive_segments=[turn], segments=[turn, turn])


sys.modules["speakrs"] = types.SimpleNamespace(
    CancelToken=CancelToken, Pipeline=Pipeline, RuntimeConfig=lambda **options: options,
    prepare=lambda mode, model_dir=None: (mode, model_dir))
speakers.print = lambda *a, **k: lines.append(" ".join(map(str, a)))
sound = np.zeros(32000, np.float64)[::2]

# --- gewoon ---
turns = speakers.diarize(sound)
check("sprekers: beurten als (start, eind, spreker), zonder overlap", turns == [(0.5, 2.0, "SPEAKER_00")], turns)
check("sprekers: via CoreML, met de modellen van de app en één stuk tegelijk", loaded
      == [("CoreML", speakers.LOCAL_SPEAKER_MODEL, {"coreml_segmentation_batch": 1})], loaded)
check("sprekers: speakrs krijgt float32, aaneengesloten", heard == [("CoreML", np.float32, True)], heard)
speakers.diarize(sound)
check("sprekers: het model blijft geladen", len(loaded) == 1)
speakers.release_speaker_model()
speakers.diarize(sound)
check("sprekers: na vrijgeven laadt het opnieuw", len(loaded) == 2)

# --- CoreML doet het niet ---
broken.add("CoreML")
loaded.clear()
check("terugval: dan op de processor", speakers.diarize(sound) == turns and loaded[-1][0] == "CPU" and loaded[-1][2] is None, loaded)
check("terugval: het staat in het log", any("op de processor" in line for line in lines), lines)
broken.clear()
speakers.diarize(sound)
check("terugval: de volgende opdracht probeert CoreML weer", [mode for mode, *_ in loaded] == ["CPU", "CoreML"], loaded)
broken.update(("CoreML", "CPU"))
try:
    speakers.diarize(sound)
    check("terugval: lukt geen van beide, dan een gewone fout", False)
except RuntimeError:
    check("terugval: lukt geen van beide, dan een gewone fout", True)
broken.clear()

# --- Stop ---
stop, outcome = base.Stop(), []


def job():
    base._local.stop = stop
    try:
        outcome.append(speakers.diarize(sound))
    except base.Stopped:
        outcome.append("gestopt")


speakers.diarize(sound)
running.clear()
may_end.clear()
heard.clear()
lines.clear()
thread = threading.Thread(target=job)
thread.start()
running.wait(5)
stop.ask()
thread.join(5)
check("stop: tijdens het werk van speakrs", outcome == ["gestopt"], outcome)
check("stop: daarna niet nog eens op de processor", [mode for mode, *_ in heard] == ["CoreML"] and not lines, (heard, lines))
heard.clear()
job()
check("stop: van tevoren gevraagd, dan begint het niet", outcome[-1] == "gestopt" and not heard, outcome)
base._local.stop = None
check("stop: een volgende opdracht werkt gewoon", speakers.diarize(sound) == turns)

print("ALLES OK" if not wrong else f"{wrong} FOUT(EN)")
sys.exit(1 if wrong else 0)
