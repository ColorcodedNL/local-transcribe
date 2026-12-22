"""De taalmodellen op deze Mac via MLX, voor vertalen en inkorten (translator.py): Qwen 3.5 4B (aanbevolen) en 9B.

Gekozen 19 december 2026 na vier proefrondes op echt tweetalig materiaal (vertalen/voorstel.md in de
projectbestanden): sneller en kleiner dan Qwen 3.5 9B, Hy-MT2 en Apple Translation, en de beste vertalingen met
context. Licentie: Apache 2.0 (Qwen/Qwen3.5-4B, ongewijzigd; de 4-bit-versie van mlx-community neemt die over).

Sinds 22 december 2026 is 9B een extra keuze: in een vijfde proef (130 blokken) duidelijk beter Nederlands ("dit bier",
"maakt het uit"), maar twee keer zo groot en bijna twee keer zo langzaam (0,46 tegen 0,27 s per blok). Onder
MEMORY_GB waarschuwen de vensters (tight). Licentie ook Apache 2.0 (Qwen/Qwen3.5-9B, gecontroleerd).

Net als Whisper (whisper_mlx.py) een vaste revisie: elke Mac draait dezelfde, geteste versie. Het model staat in de
gewone Hugging Face-cache en wordt pas gedownload als iemand vertalen aanzet (ensure_model, met voortgang).
Alleen dit bestand en whisper_mlx.py raken MLX aan.
"""
import gc
import re
import shutil
import sys
import threading
from pathlib import Path

import base
import system

MODEL = "mlx-community/Qwen3.5-4B-MLX-4bit"
REVISION = "32f3e8ecf65426fc3306969496342d504bfa13f3"   # de versie van de proef van 19 december 2026
TITLE = "Qwen 3.5 4B"
MAKER = "Alibaba"
SIZE_GB = 3.0
LICENSE = "Apache 2.0"

# De keuzes van refine.translate_with die hier draaien. memory_gb: het geheugen van de Mac waaronder gewaarschuwd wordt.
LOCAL = {
    "qwen": {"model": MODEL, "revision": REVISION, "title": TITLE, "maker": MAKER, "size_gb": SIZE_GB, "license": LICENSE,
             "memory_gb": 0},
    "qwen9": {"model": "mlx-community/Qwen3.5-9B-MLX-4bit", "revision": "938d8919941c6e7efd3c7150eff7fe9d12afa631",
              "title": "Qwen 3.5 9B", "maker": MAKER, "size_gb": 6.0, "license": LICENSE, "memory_gb": 24},
}

_lock = threading.Lock()
_loaded = {}   # "which", "model", "tokenizer"


def tight(which):
    """Heeft deze Mac minder geheugen dan aangeraden voor dit model? Onbekend telt niet als te weinig."""
    total = system.total_memory()
    return bool(total) and total / 2 ** 30 < LOCAL[which]["memory_gb"]


def describe(which):
    """Wat de vensters over een model laten zien."""
    spec = LOCAL[which]
    return {**{key: spec[key] for key in ("title", "maker", "size_gb", "license", "memory_gb")},
            "tight": tight(which), "mac_gb": round((system.total_memory() or 0) / 2 ** 30)}


def downloaded(which="qwen"):
    """Staat het model al op deze Mac (in de cache, op de vaste revisie)?"""
    try:
        from huggingface_hub import snapshot_download
        snapshot_download(LOCAL[which]["model"], revision=LOCAL[which]["revision"], local_files_only=True)
        return True
    except Exception:
        return False


def _folder(which):
    """De map van het model in de gewone Hugging Face-cache; andere modellen en programma's hebben daar hun eigen map."""
    from huggingface_hub import constants
    return Path(constants.HF_HUB_CACHE) / ("models--" + LOCAL[which]["model"].replace("/", "--"))


def on_disk():
    """{keuze: bytes} van onze taalmodellen op deze Mac, ook een half gedownload model."""
    found = {}
    for which in LOCAL:
        try:
            size = sum(f.stat().st_size for f in (_folder(which) / "blobs").glob("*") if f.is_file())
        except OSError:
            continue
        if size:
            found[which] = size
    return found


def remove(choices=tuple(LOCAL)):
    """Verwijdert deze taalmodellen van deze Mac, en niets anders uit de cache. OSError als het niet lukt."""
    release()
    for which in choices:
        folder = _folder(which)
        if folder.is_dir():
            shutil.rmtree(folder)


def ensure_model(progress=None, which="qwen"):
    """Haalt het model eenmalig binnen. `progress(fraction, binnen, totaal)` krijgt de voortgang (0 tot 1, en de
    bytes). Geeft het lokale pad."""
    from huggingface_hub import HfApi, snapshot_download
    model, revision = LOCAL[which]["model"], LOCAL[which]["revision"]
    try:
        return snapshot_download(model, revision=revision, local_files_only=True)
    except Exception:
        pass
    total = 0
    try:
        info = HfApi().model_info(model, revision=revision, files_metadata=True)
        total = sum(item.size or 0 for item in info.siblings)
    except Exception:
        pass
    folder = _folder(which)
    finished = threading.Event()

    def watch():
        while not finished.wait(0.7):
            try:
                size = sum(f.stat().st_size for f in (folder / "blobs").glob("*") if f.is_file())
            except OSError:
                continue
            if total and progress:
                progress(min(size / total, 0.99), size, total)

    threading.Thread(target=watch, daemon=True).start()
    try:
        return snapshot_download(model, revision=revision)
    finally:
        finished.set()


class Asker:
    """Stelt het model een vraag en geeft het antwoord als tekst. Laadt het model bij de eerste vraag."""

    def __init__(self, which="qwen"):
        self.which, self.name, self.revision = which, LOCAL[which]["model"], LOCAL[which]["revision"]

    def _load(self):
        if _loaded and _loaded.get("which") != self.which:
            release()    # nooit twee taalmodellen tegelijk in het geheugen
        with _lock:
            if "model" not in _loaded:
                from mlx_lm import load
                path = ensure_model(which=self.which)
                _loaded["model"], _loaded["tokenizer"] = load(path)
                _loaded["which"] = self.which
        return _loaded["model"], _loaded["tokenizer"]

    def ask(self, prompt, max_tokens=300, temperature=0.3):
        from mlx_lm import generate
        from mlx_lm.sample_utils import make_logits_processors, make_sampler
        model, tokenizer = self._load()
        # Zonder "denken": het antwoord is de vertaling zelf (zo gemeten in de proef).
        text = tokenizer.apply_chat_template([{"role": "user", "content": prompt}], add_generation_prompt=True,
                                             tokenize=False, enable_thinking=False)
        out = generate(model, tokenizer, text, max_tokens=max_tokens,
                       sampler=make_sampler(temp=temperature, top_p=0.8 if temperature else 0.0), logits_processors=make_logits_processors(repetition_penalty=1.05))
        return re.sub(r"<think>.*?</think>", "", out, flags=re.S)

    def release(self):
        release()


def release():
    """Haalt het model uit het geheugen (na het vertalen, en voordat Whisper weer laadt)."""
    with _lock:
        loaded = bool(_loaded)
        _loaded.clear()
    if not loaded:
        return
    gc.collect()
    mx = sys.modules.get("mlx.core")
    if mx is not None:
        try:
            mx.clear_cache()
        except Exception:
            pass
    base.print("Vertaalmodel uit het geheugen.")
