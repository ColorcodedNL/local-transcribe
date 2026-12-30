"""Whisper op MLX (Apple Silicon): de eerste engine. De vaste vorm staat in engine.py."""
import sys
import types
from importlib.metadata import version as pkg_version
from pathlib import Path

import numpy as np

from base import ENGINE_NAME, L, MEMORY_PROBES, SAMPLE_RATE, fail, load_config, print, tell  # noqa: F401
import settings

# Hoeveel GB MLX na een opdracht in zijn buffer mag houden. Hoort bij deze engine, dus hier aangemeld.
CACHE_SETTING = settings.register(settings.Setting(
    "transcription.mlx_cache_gb", "number", 2.0, ("Buffer van het model (GB)", "Model buffer (GB)"),
    flat="mlx_cache_gb", minimum=0, zero_ok=True, advanced=True))

NAME = ENGINE_NAME   # "mlx-whisper"; zo herkennen oudere versies het transcript in Iconik
DEFAULT_MODEL = "mlx-community/whisper-large-v3-mlx"


LANGUAGE_WINDOWS = 5  # aantal stukken van 30 seconden waarop de taal wordt bepaald


# Vaste revisie per model: elke Mac draait dezelfde, geteste versie, en een wijziging op Hugging Face
# komt pas mee na een test (zie docs/RELEASING.md). Een model dat hier niet staat volgt de nieuwste.
MODEL_REVISIONS = {
    "mlx-community/whisper-large-v3-mlx": "49e6aa286ad60c14352c404340ded53710378a11",
}


def word_path(matrix):
    """Het goedkoopste pad door een tabel van tekst (rijen) tegen tijd (kolommen): hieruit haalt Whisper wanneer elk
    woord klinkt. Precies hetzelfde pad als dtw_cpu van mlx_whisper, ook bij gelijke kosten, maar dan met numpy per
    schuine lijn: elk vakje hangt alleen af van de twee lijnen ervoor. Zo is numba niet nodig (met llvmlite 140 MB in de
    bundel, een paar seconden compileren bij de eerste opdracht en een uitzondering op de beveiliging van macOS)."""
    rows, columns = matrix.shape
    came = np.full((rows + 1, columns + 1), 2, np.int8)      # 0: schuin, 1: van boven, 2: van links
    before = np.full(rows + 1, np.inf, np.float32)           # de kosten op de lijn van twee terug, per rij
    last = before.copy()                                     # en op de vorige lijn
    before[0] = 0
    for line in range(2, rows + columns + 1):
        low, high = max(1, line - columns), min(rows, line - 1)
        row = np.arange(low, high + 1)
        slant, up, left = before[low - 1:high], last[low - 1:high], last[low:high + 1]
        is_slant = (slant < up) & (slant < left)
        is_up = (up < slant) & (up < left)
        cost = matrix[row - 1, line - row - 1] + np.where(is_slant, slant, np.where(is_up, up, left))
        came[row, line - row] = np.where(is_slant, 0, np.where(is_up, 1, 2))
        before, last = last, np.full(rows + 1, np.inf, np.float32)
        last[low:high + 1] = cost
    came[0, :] = 2
    came[:, 0] = 1
    came = came.tolist()
    path, i, j = [], rows, columns
    while i > 0 or j > 0:
        path.append((i - 1, j - 1))
        step = came[i][j]
        i, j = i - (step != 2), j - (step != 1)
    return np.array(path)[::-1].T


def load_whisper():
    """mlx_whisper, met word_path in plaats van de versie voor numba. Het pakket vraagt numba al bij het importeren;
    daarvoor staat er even een lege module, die daarna weer weg is (andere pakketten kijken ook of numba er is)."""
    if "mlx_whisper" not in sys.modules:
        stand_in = types.ModuleType("numba")
        stand_in.jit = lambda *args, **options: lambda function: function
        real = sys.modules.get("numba")
        sys.modules["numba"] = stand_in
        try:
            import mlx_whisper  # noqa: F401
        finally:
            if real is None:
                del sys.modules["numba"]
            else:
                sys.modules["numba"] = real
        sys.modules["mlx_whisper.timing"].dtw_cpu = word_path
    return sys.modules["mlx_whisper"]


def ensure_model(repo):
    """Haalt het Whisper-model eenmalig binnen als het er nog niet is, met voortgang voor het venster.

    Geeft het lokale pad van het model terug. Met een repo-naam raadpleegt mlx_whisper bij elke
    load eerst Hugging Face; een Mac die net uit de slaapstand komt en nog geen verbinding heeft,
    bleef daar hangen. Met een pad gebeurt er niets met het netwerk.
    Met een vaste revisie (een commit-hash) zoekt de cache direct die map op, ook zonder internet."""
    import os
    import threading
    from huggingface_hub import HfApi, constants, snapshot_download

    if os.path.isdir(repo):
        return repo
    revision = MODEL_REVISIONS.get(repo)
    try:
        return snapshot_download(repo, revision=revision, local_files_only=True)  # staat al in de cache
    except Exception:
        pass

    print(L("Whisper-model wordt eenmalig gedownload (ongeveer 3 GB)...",
            "Downloading the Whisper model once (about 3 GB)..."))
    tell("stage", name="model")
    total = 0
    try:
        info = HfApi().model_info(repo, revision=revision, files_metadata=True)
        total = sum(item.size or 0 for item in info.siblings)
    except Exception:
        pass  # zonder totaal laat het venster een lopende balk zien

    folder = Path(constants.HF_HUB_CACHE) / ("models--" + repo.replace("/", "--"))
    finished = threading.Event()

    def watch():
        while not finished.wait(0.7):
            try:
                size = sum(f.stat().st_size for f in (folder / "blobs").glob("*") if f.is_file())
            except OSError:
                continue
            if total:
                tell("progress", fraction=min(size / total, 0.99))

    threading.Thread(target=watch, daemon=True).start()
    try:
        return snapshot_download(repo, revision=revision)
    except Exception as error:
        fail(L(f"Het Whisper-model kon niet worden gedownload ({type(error).__name__}). Dat is eenmalig nodig, "
               "controleer de internetverbinding en probeer het opnieuw.",
               f"The Whisper model could not be downloaded ({type(error).__name__}). This is needed once, "
               "check the internet connection and try again."), local=True)
    finally:
        finished.set()


def detect_language(samples, model_repo):
    """Bepaalt de gesproken taal op de luidste stukken van de opname, niet alleen
    op de eerste 30 seconden: daar zit vaak een leader of muziek.
    Geeft (taalcode, zekerheid) terug."""
    import mlx.core as mx
    load_whisper()   # ook mlx_whisper.transcribe, waar ModelHolder hieronder vandaan komt
    from mlx_whisper.audio import N_FRAMES, log_mel_spectrogram, pad_or_trim

    model = sys.modules["mlx_whisper.transcribe"].ModelHolder.get_model(model_repo, mx.float16)
    window = 30 * SAMPLE_RATE
    starts = list(range(0, max(len(samples) - window, 0) + 1, window))
    starts.sort(key=lambda start: -float((samples[start:start + window] ** 2).mean()))
    chosen = starts[:LANGUAGE_WINDOWS]
    totals = {}
    for start in chosen:
        mel = log_mel_spectrogram(samples[start:start + window], n_mels=model.dims.n_mels)
        mel = pad_or_trim(mel, N_FRAMES, axis=-2).astype(mx.float16)
        _, probabilities = model.detect_language(mel)
        for code, probability in probabilities.items():
            totals[code] = totals.get(code, 0.0) + float(probability)
    best = max(totals, key=totals.get)
    return best, totals[best] / len(chosen)


def detect_languages(samples, model_repo, spans, candidates, batch=8):
    """Per stuk (begin, eind in seconden) de beste taal uit `candidates` met de kans die Whisper erop geeft.
    Een stuk wordt tot 30 s aangevuld, zoals Whisper het wil; per `batch` stukken tegelijk door het model,
    want dat aanvullen maakt elk stuk even duur als een heel venster."""
    import mlx.core as mx
    load_whisper()
    from mlx_whisper.audio import N_FRAMES, log_mel_spectrogram, pad_or_trim

    model = sys.modules["mlx_whisper.transcribe"].ModelHolder.get_model(model_repo, mx.float16)
    found = []
    for first in range(0, len(spans), batch):
        mels = []
        for start, end in spans[first:first + batch]:
            piece = samples[max(int(start * SAMPLE_RATE), 0): max(int(end * SAMPLE_RATE), 0)]
            if len(piece) == 0:
                piece = samples[:SAMPLE_RATE // 10] * 0
            mel = log_mel_spectrogram(piece, n_mels=model.dims.n_mels)
            mels.append(pad_or_trim(mel, N_FRAMES, axis=-2).astype(mx.float16))
        _, probabilities = model.detect_language(mx.stack(mels))
        for chance in probabilities:
            best = max(candidates, key=lambda code: chance.get(code, 0.0))
            found.append((best, float(chance.get(best, 0.0))))
    return found


# --- de vaste vorm (engine.py) ---

def start(on_progress=None):
    """Voor een opdracht: de cachegrens van MLX zetten en de voortgang van Whisper volgen."""
    load_whisper()   # pas hier, dat scheelt opstarttijd bij fouten eerder in de opdracht
    import mlx.core as mx

    # MLX bewaart vrijgegeven werkgeheugen voor hergebruik. Bij Whisper groeit dat zonder
    # grens uit tot vele GB die niet meer gebruikt worden. Instelbaar (CACHE_SETTING); 0 is geen buffer.
    cache_gb = settings.get(CACHE_SETTING.key)
    mx.set_cache_limit(int(cache_gb * 1e9))

    if on_progress:
        # Whisper toont zijn voortgang met tqdm; daar lezen we op mee.
        try:
            import tqdm as tqdm_module

            class Watched(tqdm_module.tqdm):
                def update(self, n=1):
                    result = super().update(n)
                    if self.total:
                        on_progress(min(self.n / self.total, 1.0))
                    return result

            sys.modules["mlx_whisper.transcribe"].tqdm = type("Shim", (), {"tqdm": Watched})
        except Exception:
            pass


def transcribe(samples, model, language=None, prompt=None):
    mlx_whisper = load_whisper()
    options = dict(path_or_hf_repo=model, language=language, word_timestamps=True,
                   verbose=False)  # verbose=False: voortgangsbalk in de terminal
    if prompt:
        options["initial_prompt"] = prompt
    return mlx_whisper.transcribe(samples, **options)


def clear_working_memory():
    try:
        import mlx.core as mx
        mx.clear_cache()
    except Exception:
        pass


def release():
    holder = getattr(sys.modules.get("mlx_whisper.transcribe"), "ModelHolder", None)
    if holder is not None:
        holder.model = None
        holder.model_path = None


def info(model):
    return {"type": "EXTERNAL", "name": NAME, "model": model, "version": pkg_version("mlx-whisper")}


def revision(model):
    return MODEL_REVISIONS.get(model)


def memory_text():
    mx = sys.modules.get("mlx.core")
    if mx is None:
        return None
    return f"MLX actief {mx.get_active_memory() / 1e9:.1f} / cache {mx.get_cache_memory() / 1e9:.1f} GB"


MEMORY_PROBES.append(memory_text)
