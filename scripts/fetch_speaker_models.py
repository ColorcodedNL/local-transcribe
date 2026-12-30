"""Haalt de modellen voor de sprekerherkenning op in build/speaker-models: één vaste revisie, en van elk bestand de
sha256 uit scripts/speaker_models.sha256. Wijkt er iets af, dan stopt het. Wat er al goed staat, blijft staan.
Een bestand dat hetzelfde is als een ander, wordt een link daarnaartoe: dat scheelt ruim 80 MB.

    build/python/bin/python3.12 -I -B scripts/fetch_speaker_models.py           (na build_python.sh)
    build/python/bin/python3.12 -I -B scripts/fetch_speaker_models.py --lock    een nieuwe revisie: hashes vastleggen
"""
import hashlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO, REVISION = "avencera/speakrs-models", "67f963b6a1d94fcd4678948237b3cc8bd69bf1d8"
LIST = ROOT / "scripts" / "speaker_models.sha256"
VOICE = ["wespeaker-multimask-tail.safetensors", "wespeaker-voxceleb-resnet34.min_num_samples.txt"]   # voice_mlx.py


def wanted():
    """Wat speakrs vraagt voor CoreML, en voor de processor als CoreML het niet doet, en wat voice_mlx leest."""
    import speakrs
    return sorted({*speakrs.required_model_files("CoreML"), *speakrs.required_model_files("CPU"), *VOICE})


def digest(path):
    with open(path, "rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def link_copies(folder, hashes):
    """Vervangt een dubbel bestand door een relatieve link naar het eerste met dezelfde inhoud."""
    first = {}
    for name in sorted(hashes):
        path, original = folder / name, first.setdefault(hashes[name], name)
        if original != name and not path.is_symlink():
            path.unlink()
            path.symlink_to(os.path.relpath(folder / original, path.parent))


def main():
    import requests

    import speakrs

    if (speakrs.DEFAULT_MODEL_REPOSITORY, speakrs.DEFAULT_MODEL_REVISION) != (REPO, REVISION):
        print(f"Let op: speakrs {speakrs.__version__} gaat uit van revisie {speakrs.DEFAULT_MODEL_REVISION}")
    lock = sys.argv[1:] == ["--lock"]
    folder = ROOT / "build" / "speaker-models"
    known = {}
    if LIST.is_file():
        known = {name: value for value, name in (line.split(maxsplit=1) for line in LIST.read_text().splitlines()
                                                 if not line.startswith("#"))}
    names = wanted()
    if not lock and set(names) != set(known):
        sys.exit(f"{LIST.relative_to(ROOT)} past niet bij de modellen die de app gebruikt. Nieuwe revisie of nieuw "
                 "speakrs: draai dit script een keer met --lock en bekijk het verschil in git.")
    hashes, fetched = {}, 0
    for name in names:
        path = folder / name
        if not path.is_file() or (not lock and digest(path) != known[name]):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.unlink(missing_ok=True)
            part = path.with_name(path.name + ".part")
            with requests.get(f"https://huggingface.co/{REPO}/resolve/{REVISION}/{name}", stream=True, timeout=60) as answer:
                answer.raise_for_status()
                with open(part, "wb") as handle:
                    for block in answer.iter_content(1 << 20):
                        handle.write(block)
            part.rename(path)
            fetched += 1
        hashes[name] = digest(path)
        if not lock and hashes[name] != known[name]:
            sys.exit(f"{name} heeft een andere inhoud dan verwacht: {hashes[name]}")
    if lock:
        LIST.write_text(f"# {REPO} {REVISION}\n" + "".join(f"{hashes[name]}  {name}\n" for name in names))
        print(f"{LIST.relative_to(ROOT)} geschreven")
    link_copies(folder, hashes)
    size = sum(path.stat().st_size for path in folder.rglob("*") if path.is_file() and not path.is_symlink())
    print(f"Sprekermodellen: {len(names)} bestanden, {fetched} opgehaald, {size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
