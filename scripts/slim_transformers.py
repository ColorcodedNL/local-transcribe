"""Haalt uit de bundel de code van de taalmodellen die de app niet gebruikt (transformers/models: ruim 500 mappen,
samen 105 MB). mlx-lm heeft van transformers alleen de tokenizer nodig; het model zelf draait op MLX.

Eerst gemeten, dan pas weg: dit script maakt een kleine tokenizer zoals die van Qwen, laadt hem zoals mlx-lm dat doet
en kijkt welke modelmappen Python daarbij opent. Die blijven staan, met KEEP. Daarna laadt een nieuw proces dezelfde
tokenizer nog een keer; geeft die iets anders, dan stopt de build.

    <bundel>/python/bin/python3.12 -B scripts/slim_transformers.py        (build_bundle.sh doet dit)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_VERBOSITY"] = "error"

# Wat de app gebruikt (translate_mlx.LOCAL: Qwen 3.5), met de tokenizer waarop die voortbouwt.
KEEP = {"auto", "qwen2", "qwen3", "qwen3_5"}
MODEL_TYPE = "qwen3_5"   # in config.json van het model


def make_tokenizer(folder):
    """Een tokenizer in de vorm van Qwen, van een paar zinnen: genoeg om dezelfde code te laten laden."""
    from tokenizers import Tokenizer, decoders, models, pre_tokenizers, trainers
    small = Tokenizer(models.BPE())
    small.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
    small.decoder = decoders.ByteLevel()
    small.train_from_iterator(["De kok kookt vis. The cook cooks fish."] * 20, trainers.BpeTrainer(
        vocab_size=300, show_progress=False, special_tokens=["<|endoftext|>", "<|im_start|>", "<|im_end|>"],
        initial_alphabet=pre_tokenizers.ByteLevel.alphabet()))
    small.save(str(folder / "tokenizer.json"))
    (folder / "config.json").write_text(json.dumps({"model_type": MODEL_TYPE}))
    (folder / "tokenizer_config.json").write_text(json.dumps({
        "tokenizer_class": "TokenizersBackend", "eos_token": "<|im_end|>", "pad_token": "<|endoftext|>",
        "chat_template": "{% for m in messages %}<|im_start|>{{ m.role }}\n{{ m.content }}<|im_end|>\n{% endfor %}"}))


def load(folder):
    """Laadt de tokenizer zoals mlx-lm. Geeft wat eruit komt en welke modelmappen Python opende."""
    try:
        from mlx_lm.tokenizer_utils import load as load_tokenizer
        tokenizer = load_tokenizer(Path(folder))
    except ImportError as error:
        if "mlx" not in str(error):
            raise
        from transformers import AutoTokenizer    # zonder MLX (Linux): dezelfde stap zonder het jasje van mlx-lm
        tokenizer = AutoTokenizer.from_pretrained(folder)
    chat = tokenizer.apply_chat_template([{"role": "user", "content": "De kok"}], tokenize=False)
    result = [tokenizer.encode("De kok kookt"), tokenizer.decode(tokenizer.encode("fish é")), chat]
    used = sorted({name.split(".")[2] for name in sys.modules if name.startswith("transformers.models.")})
    return {"result": result, "used": used}


def load_apart(folder):
    out = subprocess.run([sys.executable, "-I", "-B", __file__, "--load", str(folder)], capture_output=True, text=True)
    if out.returncode:
        sys.exit("De tokenizer laadt niet:\n" + out.stderr[-2000:])
    return json.loads(out.stdout.strip().splitlines()[-1])


def main():
    if sys.argv[1:2] == ["--load"]:
        print(json.dumps(load(sys.argv[2])))
        return
    import importlib.util
    models = Path(importlib.util.find_spec("transformers").origin).parent / "models"
    if not (models / "auto").is_dir():
        sys.exit(f"Onverwachte indeling van transformers: {models}")
    with tempfile.TemporaryDirectory() as temporary:
        make_tokenizer(Path(temporary))
        before = load_apart(temporary)
        keep = KEEP | {name for name in before["used"] if (models / name).is_dir()}
        folders = [f for f in models.iterdir() if f.is_dir() and not f.is_symlink() and (f / "__init__.py").is_file()]
        missing = KEEP - {f.name for f in folders}
        if missing:
            sys.exit(f"Niet gevonden in transformers/models: {', '.join(sorted(missing))}")
        gone = [f for f in folders if f.name not in keep]
        for folder in gone:
            shutil.rmtree(folder)
        after = load_apart(temporary)
    if after["result"] != before["result"]:
        sys.exit("De tokenizer geeft iets anders na het opruimen van transformers")
    print(f"transformers: {len(gone)} modelmappen weg, {len(folders) - len(gone)} gebleven ({', '.join(sorted(keep))})")


main()
