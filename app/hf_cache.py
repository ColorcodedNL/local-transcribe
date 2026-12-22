"""Hoeveel ruimte een model op deze Mac inneemt, en het echt verwijderen (translate_mlx.py en uninstall.py).

huggingface_hub 2 zet grote bestanden in één gedeelde map, `<cache>/blobs/<xx>/<hash>`; in de map van een model staan
dan alleen links daarheen. De map van een model weggooien maakt dus geen ruimte vrij (gezien 22 december 2026). Naast
elk gedeeld bestand staat `<hash>.refs`: welke modellen het gebruiken. Een gedeeld bestand gaat alleen weg als ons
model erin staat en geen ander model het nog gebruikt. Dat ruimt ook op wat na alleen de map weggooien is achtergebleven.
"""
import shutil
from pathlib import Path


def _cache():
    from huggingface_hub import constants
    return Path(constants.HF_HUB_CACHE)


def folder(model):
    """De map van het model in de gewone Hugging Face-cache; andere modellen en programma's hebben daar hun eigen map."""
    return _cache() / ("models--" + model.replace("/", "--"))


def _shared():
    """Het deel van huggingface_hub dat de gedeelde map beheert, of None (een oudere versie heeft die map niet)."""
    try:
        from huggingface_hub.utils import _shared_blobs
        return _shared_blobs
    except ImportError:
        return None


def _ours(model):
    """De gedeelde bestanden die dit model gebruikt of gebruikte."""
    shared, found = _shared(), []
    for path in (shared.shared_store_blob_paths(_cache()) if shared else ()):
        try:
            lines = path.with_name(path.name + ".refs").read_text().splitlines()
        except (OSError, UnicodeError):
            continue
        if any(line.startswith(folder(model).name + "/") for line in lines):
            found.append(path)
    return found


def _left(model):
    """{bestand: bytes}: gedeelde bestanden van dit model die geen enkel model meer gebruikt."""
    ours = _ours(model)
    unused = _shared().unreferenced_shared_blobs(_cache()) if ours else {}
    return {path: unused[path] for path in ours if path in unused}


def size(model):
    """Bytes van dit model op deze Mac: ook half gedownload, en ook wat na het verwijderen is achtergebleven."""
    total = sum(_left(model).values())
    for blob in (folder(model) / "blobs").glob("*"):
        try:
            total += blob.stat().st_size if blob.is_file() else 0   # volgt de link naar het gedeelde bestand
        except OSError:
            pass
    return total


def remove(model):
    """Verwijdert dit model van deze Mac, en niets van een ander. OSError als het niet lukt."""
    if folder(model).is_dir():
        shutil.rmtree(folder(model))
    for path in _ours(model):
        _shared().sweep_shared_blob(path, cache_dir=_cache())   # doet niets als een ander model het nog gebruikt
    if _left(model):
        raise OSError("een gedeeld modelbestand kon niet weg")
