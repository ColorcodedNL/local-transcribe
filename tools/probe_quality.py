#!/usr/bin/env python3
"""Meet wat Whisper van een clip maakt, voor de filter op verzinsels en voor sturen met namen (0.13).

Leest alleen, schrijft niets naast de media en niets naar Iconik. Per clip:
- de herkende taal en hoe zeker, zoals de app die bepaalt;
- per segment de tekst met wat Whisper er zelf over zegt: no_speech_prob, avg_logprob,
  compressieverhouding, temperatuur en de gemiddelde woordzekerheid;
- wat de huidige filters van de app ermee zouden doen (zonder sprekerherkenning);
- met --names: dezelfde clip ook met de namen als prompt, één keer zoals Whisper het zelf doet
  (alleen het eerste venster van 30 s) en één keer met de namen vooraan in elk venster. Per naam
  hoe vaak die in de tekst staat.

Gebruik (op de Mac, in de map van de repo):
    uv run tools/probe_quality.py <bestand of map> [...] [--names "Naam1, Naam2"] [--seconds 600] [--json uit.json]
"""

import argparse
import dataclasses
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE / "app"))
OWN_FFMPEG = HERE / "build" / "ffmpeg-out" / "bin"
if OWN_FFMPEG.is_dir():  # de eigen build (met dav1d) als die er is, zoals in de app
    os.environ["PATH"] = f"{OWN_FFMPEG}:{os.environ.get('PATH', '')}"

import transcribe  # noqa: E402,F401  zet de delen van de app klaar
from audio import load_audio_tracks  # noqa: E402
from base import MEDIA_EXTENSIONS, SAMPLE_RATE  # noqa: E402
from filters import MIN_CONFIDENCE, MIN_WORDS_OTHER_LANGUAGE, expected_languages, is_hallucination  # noqa: E402
import whisper_mlx  # noqa: E402

PROMPT_ROOM = 223  # zoveel prompttokens laat Whisper toe (n_ctx // 2 - 1)


def media_in(paths):
    for raw in paths:
        path = Path(raw).expanduser()
        if path.is_dir():
            yield from sorted(p for p in path.rglob("*")
                              if p.is_file() and p.suffix.lower() in MEDIA_EXTENSIONS and not p.name.startswith("."))
        else:
            yield path


def names_prompt(names):
    """De namen als korte zin; Whisper leest de prompt als 'wat hiervoor gezegd werd'."""
    return ", ".join(names) + "."


class EveryWindow:
    """Zet de namen vooraan de prompt van elk venster, niet alleen het eerste.

    mlx_whisper geeft als prompt de vorige tekst mee (de laatste 223 tokens, en niets meer na
    een venster met hoge temperatuur). We wikkelen model.decode van dit ene model om: de
    namen eerst, daarna zoveel van de vorige tekst als er nog past."""

    def __init__(self, model, prompt):
        from mlx_whisper.tokenizer import get_tokenizer
        tokenizer = get_tokenizer(model.is_multilingual, num_languages=model.num_languages, task="transcribe")
        self.tokens = tokenizer.encode(" " + prompt.strip())[:PROMPT_ROOM]
        self.model, self.original = model, model.decode

    def decode(self, segment, options):
        earlier = options.prompt or []
        if isinstance(earlier, str):
            earlier = []
        room = PROMPT_ROOM - len(self.tokens)
        tail = list(earlier[-room:]) if room > 0 else []
        return self.original(segment, dataclasses.replace(options, prompt=self.tokens + tail))

    def __enter__(self):
        self.model.decode = self.decode
        return self

    def __exit__(self, *exc):
        del self.model.decode  # terug naar de methode van de klasse


def model_for(model_path):
    import mlx.core as mx
    import mlx_whisper  # noqa: F401
    return sys.modules["mlx_whisper.transcribe"].ModelHolder.get_model(model_path, mx.float16)


def run(samples, model_path, language, mode, names):
    prompt = names_prompt(names) if names else None
    began = time.monotonic()
    if mode == "elk":
        with EveryWindow(model_for(model_path), prompt):
            result = whisper_mlx.transcribe(samples, model_path, language)
    else:
        result = whisper_mlx.transcribe(samples, model_path, language, prompt if mode == "eerste" else None)
    result["seconden"] = time.monotonic() - began
    return result


def verdict(result, language, chose_language):
    """Wat de app nu met deze uitkomst zou doen (zonder sprekerherkenning)."""
    kept, dropped = [], []
    for segment in result["segments"]:
        reason = is_hallucination(segment, None, language)
        (dropped if reason else kept).append((segment, reason))
    scores = [w.get("probability", 0.0) for s, _ in kept for w in s.get("words") or []]
    mean = sum(scores) / len(scores) if scores else None
    words = len(scores)
    if not kept:
        outcome = "overslaan: geen spraak"
    elif mean is not None and mean < MIN_CONFIDENCE:
        outcome = f"overslaan: zekerheid {mean:.2f} < {MIN_CONFIDENCE}"
    elif chose_language and language not in expected_languages() and words < MIN_WORDS_OTHER_LANGUAGE:
        outcome = f"overslaan: {words} woorden in {language}"
    else:
        outcome = "schrijven"
    return {"uitkomst": outcome, "zekerheid": mean, "woorden": words,
            "weg": [(round(s["start"], 2), s["text"].strip(), r) for s, r in dropped if r != "geen woorden"]}


def segment_line(segment):
    words = segment.get("words") or []
    mean = sum(w.get("probability", 0.0) for w in words) / len(words) if words else 0.0
    return (f"  [{segment['start']:7.2f}-{segment['end']:7.2f}] ns {segment.get('no_speech_prob', 0):.2f}  "
            f"lp {segment.get('avg_logprob', 0):5.2f}  cr {segment.get('compression_ratio', 0):4.2f}  "
            f"t {segment.get('temperature', 0):.1f}  wz {mean:.2f}  {segment['text'].strip()[:90]}")


def name_hits(result, names):
    text = " ".join(s["text"] for s in result["segments"]).lower()
    return {name: text.count(name.lower()) for name in names}


def slim(result):
    keep = ("start", "end", "text", "no_speech_prob", "avg_logprob", "compression_ratio", "temperature")
    return [dict({k: s.get(k) for k in keep},
                 words=[(w["word"], round(w["start"], 2), round(w.get("probability", 0.0), 3)) for w in s.get("words") or []])
            for s in result["segments"]]


def probe(path, args, names):
    print(f"\n=== {path.name}")
    try:
        samples, _ = load_audio_tracks(path)
    except BaseException as error:  # fail() van de app stopt met SystemExit
        print(f"  overgeslagen: {error}")
        return {"bestand": path.name, "fout": str(error)}
    if args.seconds:
        samples = samples[: int(args.seconds * SAMPLE_RATE)]
    model_path = whisper_mlx.ensure_model(args.model)
    whisper_mlx.start()
    chose = not args.language
    if chose:
        language, certainty = whisper_mlx.detect_language(samples, model_path)
    else:
        language, certainty = args.language, None
    print(f"duur {len(samples) / SAMPLE_RATE:.0f} s, taal {language}"
          + (f" (herkend, {certainty:.0%})" if certainty is not None else " (ingesteld)"))
    report = {"bestand": path.name, "duur": len(samples) / SAMPLE_RATE, "taal": language, "taalzekerheid": certainty,
              "runs": {}}
    for mode in (["geen", "eerste", "elk"] if names else ["geen"]):
        result = run(samples, model_path, language, mode, names)
        whisper_mlx.clear_working_memory()
        judged = verdict(result, language, chose)
        hits = name_hits(result, names) if names else {}
        print(f"\n-- prompt: {mode}   ({result['seconden']:.0f} s rekenen)   app: {judged['uitkomst']}"
              + (f", zekerheid {judged['zekerheid']:.2f}" if judged["zekerheid"] is not None else ""))
        for segment in result["segments"]:
            print(segment_line(segment))
        for start, text, reason in judged["weg"]:
            print(f"  weggefilterd [{start:7.2f}] {text[:70]!r} ({reason})")
        if hits:
            print("  namen: " + ", ".join(f"{n} {c}x" for n, c in hits.items()))
        report["runs"][mode] = {"oordeel": judged, "namen": hits, "seconden": result["seconden"],
                                "segmenten": slim(result)}
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="+")
    parser.add_argument("--names", default="", help="namen, met komma's ertussen")
    parser.add_argument("--seconds", type=float, default=600, help="hooguit zoveel seconden per clip (0: alles)")
    parser.add_argument("--language", default=None, help="vaste taal; zonder: herkennen zoals de app")
    parser.add_argument("--model", default=whisper_mlx.DEFAULT_MODEL)
    parser.add_argument("--json", default=None, help="alles ook als JSON in dit bestand")
    args = parser.parse_args()
    names = [n.strip() for n in args.names.split(",") if n.strip()]
    if names:
        print(f"Namen: {names_prompt(names)}")
    reports = [probe(path, args, names) for path in media_in(args.paths)]
    if args.json:
        Path(args.json).write_text(json.dumps(reports, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\nJSON: {args.json}")


if __name__ == "__main__":
    main()
