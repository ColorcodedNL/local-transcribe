"""Het aanbevolen taalmodel op deze Mac: Qwen 3.5 4B (4-bit) via MLX, voor vertalen en inkorten (translator.py).

Gekozen 19 december 2026 na vier proefrondes op echt tweetalig materiaal (vertalen/voorstel.md in de
projectbestanden): sneller en kleiner dan Qwen 3.5 9B, Hy-MT2 en Apple Translation, en de beste vertalingen met
context. Licentie: Apache 2.0 (Qwen/Qwen3.5-4B, ongewijzigd; de 4-bit-versie van mlx-community neemt die over).

Net als Whisper (whisper_mlx.py) een vaste revisie: elke Mac draait dezelfde, geteste versie. Het model staat in de
gewone Hugging Face-cache en wordt pas gedownload als iemand vertalen aanzet (ensure_model, met voortgang).
Alleen dit bestand en whisper_mlx.py raken MLX aan.
"""
import gc
import re
import sys
import threading
from pathlib import Path

import base

MODEL = "mlx-community/Qwen3.5-4B-MLX-4bit"
REVISION = "32f3e8ecf65426fc3306969496342d504bfa13f3"   # de versie van de proef van 19 december 2026
TITLE = "Qwen 3.5 4B"
MAKER = "Alibaba"
SIZE_GB = 3.0
LICENSE = "Apache 2.0"

_lock = threading.Lock()
_loaded = {}   # "model", "tokenizer"


def downloaded():
    """Staat het model al op deze Mac (in de cache, op de vaste revisie)?"""
    try:
        from huggingface_hub import snapshot_download
        snapshot_download(MODEL, revision=REVISION, local_files_only=True)
        return True
    except Exception:
        return False


def ensure_model(progress=None):
    """Haalt het model eenmalig binnen. `progress(fraction, binnen, totaal)` krijgt de voortgang (0 tot 1, en de
    bytes). Geeft het lokale pad."""
    from huggingface_hub import HfApi, constants, snapshot_download
    try:
        return snapshot_download(MODEL, revision=REVISION, local_files_only=True)
    except Exception:
        pass
    total = 0
    try:
        info = HfApi().model_info(MODEL, revision=REVISION, files_metadata=True)
        total = sum(item.size or 0 for item in info.siblings)
    except Exception:
        pass
    folder = Path(constants.HF_HUB_CACHE) / ("models--" + MODEL.replace("/", "--"))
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
        return snapshot_download(MODEL, revision=REVISION)
    finally:
        finished.set()


class Asker:
    """Stelt het model een vraag en geeft het antwoord als tekst. Laadt het model bij de eerste vraag."""
    name = MODEL
    revision = REVISION

    def _load(self):
        with _lock:
            if "model" not in _loaded:
                from mlx_lm import load
                path = ensure_model()
                _loaded["model"], _loaded["tokenizer"] = load(path)
        return _loaded["model"], _loaded["tokenizer"]

    def ask(self, prompt, max_tokens=300):
        from mlx_lm import generate
        from mlx_lm.sample_utils import make_logits_processors, make_sampler
        model, tokenizer = self._load()
        # Zonder "denken": het antwoord is de vertaling zelf (zo gemeten in de proef).
        text = tokenizer.apply_chat_template([{"role": "user", "content": prompt}], add_generation_prompt=True,
                                             tokenize=False, enable_thinking=False)
        out = generate(model, tokenizer, text, max_tokens=max_tokens,
                       sampler=make_sampler(temp=0.3, top_p=0.8), logits_processors=make_logits_processors(repetition_penalty=1.05))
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
