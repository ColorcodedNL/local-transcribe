"""Een model echt van de Mac halen (hf_cache.py), met de gedeelde map van huggingface_hub zelf in een eigen, lege cache.

Draaien: uv run --no-project --with huggingface_hub python -B tests/test_hf_cache.py
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

hub = Path(tempfile.mkdtemp()) / "hub"
hub.mkdir()
os.environ["HF_HUB_CACHE"] = str(hub)      # vóór huggingface_hub: nooit de echte modellen op deze Mac aanraken
sys.path.insert(0, "app")
import hf_cache  # noqa: E402
from huggingface_hub.utils import _shared_blobs  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    fails += not cond
    print(("OK   " if cond else "FOUT ") + name + (f"  [{detail}]" if detail and not cond else ""))


def download(model, etag, xet, size):
    """Zoals huggingface_hub een groot bestand wegzet: in de gedeelde map, met een link in de map van het model."""
    blob = hf_cache.folder(model) / "blobs" / etag
    blob.parent.mkdir(parents=True, exist_ok=True)
    if not _shared_blobs.try_link_from_shared_store(blob_path=str(blob), xet_hash=xet * 64, cache_dir=hub, expected_size=size):
        blob.write_bytes(b"x" * size)
        assert _shared_blobs.publish_blob_to_shared_store(blob_path=str(blob), xet_hash=xet * 64, cache_dir=hub, expected_size=size)
    return blob


def payloads():
    return sorted(p.name[0] for p in _shared_blobs.shared_store_blob_paths(hub))


OURS, OTHER = "wij/model", "ander/model"
blob = download(OURS, "groot", "a", 5000)
(blob.parent / "klein").write_bytes(b"x" * 10)
download(OURS, "samen", "b", 700)
download(OTHER, "samen", "b", 700)
download(OTHER, "eigen", "c", 300)
check("in de map van het model staat alleen een link", blob.is_symlink() and payloads() == ["a", "b", "c"])
check("de grootte telt het gedeelde bestand mee", hf_cache.size(OURS) == 5710, hf_cache.size(OURS))
hf_cache.remove(OURS)
check("verwijderen maakt de ruimte echt vrij, wat een ander model gebruikt blijft", payloads() == ["b", "c"], payloads())
check("daarna neemt het niets meer in", hf_cache.size(OURS) == 0 and not hf_cache.folder(OURS).exists())
check("het andere model werkt nog", (hf_cache.folder(OTHER) / "blobs" / "samen").read_bytes() == b"x" * 700 and hf_cache.size(OTHER) == 1000)

# Wat een eerdere versie liet staan: alleen de map weg, het gedeelde bestand nog op de schijf.
download(OURS, "groot", "a", 5000)
download("vreemd/weg", "x", "d", 50)
shutil.rmtree(hf_cache.folder(OURS))
shutil.rmtree(hf_cache.folder("vreemd/weg"))
check("een achtergebleven bestand telt mee", hf_cache.size(OURS) == 5000, hf_cache.size(OURS))
hf_cache.remove(OURS)
check("en is op te ruimen, dat van een ander niet", hf_cache.size(OURS) == 0 and payloads() == ["b", "c", "d"], payloads())

download(OURS, "groot", "a", 5000)
real, _shared_blobs.sweep_shared_blob = _shared_blobs.sweep_shared_blob, lambda path, cache_dir: 0
try:
    hf_cache.remove(OURS)
    check("lukt het niet, dan zegt hij dat", False)
except OSError:
    check("lukt het niet, dan zegt hij dat", True)
_shared_blobs.sweep_shared_blob = real

# Een huggingface_hub zonder gedeelde map: gewone bestanden in de map van het model.
hf_cache._shared = lambda: None
(hf_cache.folder("oud/model") / "blobs").mkdir(parents=True)
(hf_cache.folder("oud/model") / "blobs" / "x").write_bytes(b"x" * 40)
check("zonder gedeelde map werkt het ook", hf_cache.size("oud/model") == 40)
hf_cache.remove("oud/model")
check("en is het weg", hf_cache.size("oud/model") == 0)

shutil.rmtree(hub.parent, ignore_errors=True)
print("ALLES OK" if not fails else f"{fails} FOUT")
sys.exit(1 if fails else 0)
