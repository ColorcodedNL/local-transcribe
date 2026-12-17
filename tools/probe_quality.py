#!/usr/bin/env python3
"""Meet wat Whisper van een clip maakt, voor de filter op verzinsels en voor sturen met namen (0.13).

Leest alleen, schrijft niets naast de media en niets naar Iconik. Per clip:
- de herkende taal en hoe zeker, zoals de app die bepaalt;
- per segment de tekst met wat Whisper er zelf over zegt: no_speech_prob, avg_logprob,
  compressieverhouding, temperatuur en de gemiddelde woordzekerheid;
- wat de huidige filters van de app ermee zouden doen (zonder sprekerherkenning);
- met --per-sentence: per zin de taal op alleen het geluid van die zin (gekozen uit de te verwachten
  talen; een zin houdt zijn eigen taal als Whisper daar zeker van is, anders die van zijn buren);
  opeenvolgende zinnen in een andere taal dan de clip gaan samen opnieuw door Whisper met die taal,
  en de nieuwe tekst staat naast de oude;
- met --names: dezelfde clip ook met de namen als prompt, één keer zoals Whisper het zelf doet
  (alleen het eerste venster van 30 s) en één keer met de namen vooraan in elk venster. Per naam
  hoe vaak die in de tekst staat.

Gebruik (op de Mac, in de map van de repo):
    uv run tools/probe_quality.py <bestand of map> [...] [--names "Naam1, Naam2"] [--seconds 600] [--per-sentence] [--json uit.json]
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
from filters import (MIN_CONFIDENCE, MIN_WORDS_OTHER_LANGUAGE, expected_languages, is_hallucination,  # noqa: E402
                     split_sentences)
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


def sentence_language(model, samples, start, end):
    """De taal van één stuk geluid: alle kansen van Whisper, en de beste uit de te verwachten talen
    met zijn aandeel binnen die talen."""
    import mlx.core as mx
    from mlx_whisper.audio import N_FRAMES, log_mel_spectrogram, pad_or_trim
    piece = samples[max(int(start * SAMPLE_RATE), 0): int(end * SAMPLE_RATE)]
    mel = log_mel_spectrogram(piece, n_mels=model.dims.n_mels)
    mel = pad_or_trim(mel, N_FRAMES, axis=-2).astype(mx.float16)
    _, probabilities = model.detect_language(mel)
    probabilities = {code: float(p) for code, p in probabilities.items()}
    top = max(probabilities, key=probabilities.get)
    expected = {code: probabilities.get(code, 0.0) for code in expected_languages()}
    best = max(expected, key=expected.get)
    share = expected[best] / max(sum(expected.values()), 1e-9)
    return {"top": top, "top_kans": probabilities[top], "taal": best, "kans": expected[best], "aandeel": share}


def per_sentence(samples, model_path, language, result, args):
    """Taal per zin, en de stukken in een andere taal opnieuw (zie de uitleg bovenaan)."""
    model = model_for(model_path)
    began = time.monotonic()
    sentences = []
    for segment in result["segments"]:
        for words in split_sentences(segment.get("words") or []):
            if words:
                sentences.append({"start": words[0]["start"], "end": words[-1]["end"],
                                  "tekst": "".join(w["word"] for w in words).strip()})
    for sentence in sentences:
        found = sentence_language(model, samples, sentence["start"] - 0.2, sentence["end"] + 0.2)
        sentence.update(found, zelf=bool(found["kans"] >= args.min_certainty))
    detect_seconds = time.monotonic() - began
    # Bij twijfel: de taal van de vorige zekere zin, anders van de volgende.
    known = [s["taal"] if s["zelf"] else None for s in sentences]
    for index, value in enumerate(known):
        if value is None:
            before = next((known[i] for i in range(index - 1, -1, -1) if sentences[i]["zelf"]), None)
            after = next((known[i] for i in range(index + 1, len(known)) if sentences[i]["zelf"]), None)
            known[index] = before or after or language
    for sentence, value in zip(sentences, known):
        sentence["gekozen"] = value
    print(f"\n-- taal per zin   ({detect_seconds:.0f} s voor {len(sentences)} zinnen)")
    for s in sentences:
        mark = "" if s["gekozen"] == language else "  <=="
        guess = f"{s['taal']} {s['kans']:.2f}" if s["zelf"] else f"({s['gekozen']}, twijfel)"
        print(f"  [{s['start']:7.2f}-{s['end']:7.2f}] {guess:16} top {s['top']} {s['top_kans']:.2f}  "
              f"{s['tekst'][:80]}{mark}")
    # Opeenvolgende zinnen in een andere taal: samen opnieuw.
    runs, current = [], []
    for s in sentences:
        if s["gekozen"] != language and current and current[-1]["gekozen"] == s["gekozen"]:
            current.append(s)
            continue
        if current:
            runs.append(current)
        current = [s] if s["gekozen"] != language else []
    if current:
        runs.append(current)
    redone = []
    for run_ in runs:
        start, end, other = max(run_[0]["start"] - 0.3, 0.0), run_[-1]["end"] + 0.3, run_[0]["gekozen"]
        began = time.monotonic()
        new = whisper_mlx.transcribe(samples[int(start * SAMPLE_RATE): int(end * SAMPLE_RATE)], model_path, other)
        whisper_mlx.clear_working_memory()
        text = " ".join(seg["text"].strip() for seg in new["segments"]).strip()
        old = " ".join(s["tekst"] for s in run_)
        print(f"\n  opnieuw als {other} [{start:7.2f}-{end:7.2f}] ({time.monotonic() - began:.1f} s)")
        print(f"    was:  {old}")
        print(f"    nu:   {text}")
        redone.append({"start": start, "end": end, "taal": other, "was": old, "nu": text})
    return {"zinnen": sentences, "opnieuw": redone, "seconden_taal": detect_seconds}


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
        if mode == "geen" and args.per_sentence:
            report["per_zin"] = per_sentence(samples, model_path, language, result, args)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("paths", nargs="+")
    parser.add_argument("--names", default="", help="namen, met komma's ertussen")
    parser.add_argument("--seconds", type=float, default=600, help="hooguit zoveel seconden per clip (0: alles)")
    parser.add_argument("--language", default=None, help="vaste taal; zonder: herkennen zoals de app")
    parser.add_argument("--per-sentence", action="store_true", help="taal per zin bepalen en afwijkende stukken opnieuw")
    parser.add_argument("--min-certainty", type=float, default=0.8,
                        help="minder zeker: de zin krijgt de taal van zijn buren")
    parser.add_argument("--model", default=whisper_mlx.DEFAULT_MODEL)
    parser.add_argument("--json", default=None, help="alles ook als JSON in dit bestand")
    args = parser.parse_args()
    names = [n.strip() for n in args.names.split(",") if n.strip()]
    if names:
        print(f"Namen: {names_prompt(names)}")
    reports = [probe(path, args, names) for path in media_in(args.paths)]
    if args.json:
        Path(args.json).write_text(json.dumps(reports, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
        print(f"\nJSON: {args.json}")


if __name__ == "__main__":
    main()
