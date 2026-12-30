"""De stemafdruk per zin (voice_mlx.py en speakers.make_voiceprint) en het ophalen van de sprekermodellen.

De verwachte getallen kwamen uit deze code nadat die op 30 december 2026 naast pyannote was gelegd, met dezelfde
gewichten: gelijk op afronding na. Het netwerk zelf draait alleen als MLX er is (op Linux: --with 'mlx[cpu]').

    uv run --no-project --with pynacl --with requests --with numpy python -B tests/test_voice.py
"""
import os
import sys
import tempfile
import types
from pathlib import Path

os.environ["HOME"] = tempfile.mkdtemp()
keyring = types.ModuleType("keyring")
keyring.get_password = lambda *a: None
sys.modules.setdefault("keyring", keyring)
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "scripts")]
import numpy as np  # noqa: E402
import base  # noqa: E402
import fetch_speaker_models as fetch  # noqa: E402
import speakers  # noqa: E402
import voice_mlx  # noqa: E402

wrong = 0


def check(name, good, detail=""):
    global wrong
    wrong += not good
    print(("OK   " if good else "FOUT ") + name + (f"  [{detail}]" if detail and not good else ""))


folder = Path(tempfile.mkdtemp())
time = np.arange(8000) / 16000
sound = (0.1 * np.sin(2 * np.pi * 220 * time) + 0.05 * np.sin(2 * np.pi * 1700 * time * (1 + time))).astype(np.float32)

# --- wat het netwerk hoort ---
bands = voice_mlx.features(sound)
check("kenmerken: per 10 ms tachtig banden", bands.shape == (48, 80) and bands.dtype == np.float32, bands.shape)
found = [round(float(bands[at]), 3) for at in ((0, 0), (0, 40), (24, 10), (47, 79))]
check("kenmerken: dezelfde getallen als toen het naast pyannote lag", np.allclose(found, [1.352, 6.654, 0.046, 1.132], atol=2e-3), found)
check("kenmerken: stilte geeft gewone getallen", np.isfinite(voice_mlx.features(np.zeros(4000, np.float32))).all())

# --- het netwerk, met vaste willekeurige gewichten ---
try:
    import mlx.core as mx
    mx.conv2d
except (ImportError, AttributeError):
    mx = None
    print("     het netwerk is overgeslagen: geen MLX in deze omgeving")
if mx:
    random, weights = np.random.default_rng(7), {}

    def layer(name, out, into, size):
        weights[f"resnet.{name}.weight"] = random.normal(0, (2 / (into * size * size)) ** 0.5 / 1.5, (out, into, size, size))
        weights[f"resnet.{name}.weight_bias"] = random.normal(0, 0.05, out)

    layer("conv1", 32, 1, 3)
    into = 32
    for stage, ((blocks, _), out) in enumerate(zip(voice_mlx.STAGES, (32, 64, 128, 256)), 1):
        for block in range(blocks):
            layer(f"layer{stage}.{block}.conv1", out, into, 3)
            layer(f"layer{stage}.{block}.conv2", out, out, 3)
            if into != out:
                layer(f"layer{stage}.{block}.shortcut.0", out, into, 1)
            into = out
    weights["resnet.seg_1.weight"] = random.normal(0, 0.01, (256, 5120))
    weights["resnet.seg_1.bias"] = random.normal(0, 0.01, 256)
    mx.save_safetensors(str(folder / voice_mlx.WEIGHTS), {k: mx.array(v.astype(np.float32)) for k, v in weights.items()})
    (folder / voice_mlx.MINIMUM).write_text("400\n")
    vector = voice_mlx.Voice(folder)(sound)
    found = [round(float(value), 4) for value in vector[:4] / np.linalg.norm(vector)]
    check("netwerk: 256 getallen, dezelfde als eerst", vector.shape == (256,) and np.allclose(found, [-0.047, 0.0327, -0.0698, -0.1035], atol=5e-4), found)

# --- make_voiceprint ---
asked, cleared, loaded = [], [], []


class Fake:
    minimum = 400

    def __init__(self, place):
        loaded.append(place)

    def __call__(self, samples):
        asked.append(len(samples))
        return np.zeros(4) if not samples.any() else np.array([3.0, 4.0, 0, 0])


voice_mlx.Voice, voice_mlx.clear_cache = Fake, lambda: cleared.append(1)
voiceprint = speakers.make_voiceprint(sound)
check("stemafdruk: lengte 1", np.allclose(voiceprint(0.1, 0.3), [0.6, 0.8, 0, 0]) and asked[-1] == 3200, asked)
voiceprint(0.2, 0.21)
check("stemafdruk: een te kort stuk wordt iets ruimer genomen", asked[-1] == 400, asked)
voiceprint(0, 0.01)
voiceprint(0.495, 0.5)
check("stemafdruk: ook aan het begin en het eind lang genoeg", asked[-2:] == [400, 400] and len(asked) == 4, asked)
check("stemafdruk: stilte geeft None", speakers.make_voiceprint(np.zeros(16000, np.float32))(0, 0.5) is None)
check("stemafdruk: een opname die te kort is geeft None", speakers.make_voiceprint(sound[:300])(0, 0.01) is None)
check("stemafdruk: het model laadt één keer", len(loaded) == 1, loaded)
for _ in range(speakers.VOICE_CACHE_EVERY):
    voiceprint(0.1, 0.3)
check("stemafdruk: het werkgeheugen gaat af en toe leeg", len(cleared) == 1, cleared)
base._local.stop = base.Stop()
base._local.stop.ask()
try:
    voiceprint(0.1, 0.3)
    check("stemafdruk: Stop werkt tussen twee zinnen", False)
except base.Stopped:
    check("stemafdruk: Stop werkt tussen twee zinnen", True)
base._local.stop = None
speakers.release_speaker_model()
speakers.make_voiceprint(sound)
check("stemafdruk: na vrijgeven laadt het model opnieuw", len(loaded) == 2, loaded)

# --- modellen ophalen: dubbele bestanden worden links ---
models = folder / "models"
for name, text in (("a/weights/weight.bin", "zelfde"), ("b/weights/weight.bin", "zelfde"), ("c.txt", "anders")):
    (models / name).parent.mkdir(parents=True, exist_ok=True)
    (models / name).write_text(text)
hashes = {str(p.relative_to(models)): fetch.digest(p) for p in models.rglob("*") if p.is_file()}
fetch.link_copies(models, hashes)
fetch.link_copies(models, hashes)   # een tweede keer verandert niets
second = models / "b/weights/weight.bin"
check("modellen: een dubbel bestand wordt een relatieve link", second.is_symlink()
      and os.readlink(second) == "../../a/weights/weight.bin" and second.read_text() == "zelfde", os.path.lexists(second))
check("modellen: de rest blijft een gewoon bestand", not (models / "a/weights/weight.bin").is_symlink()
      and not (models / "c.txt").is_symlink())
check("modellen: een vaste revisie", len(fetch.REVISION) == 40)

print("ALLES OK" if not wrong else f"{wrong} FOUT(EN)")
sys.exit(1 if wrong else 0)
