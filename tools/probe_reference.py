#!/usr/bin/env python3
"""Vergelijkt met ondertitels die een ondertitelbureau maakte en controleerde (.srt naast de media).

Leest alleen, schrijft niets naast de media. Twee delen:

1. Stijl, op alle .srt's onder de map (zonder Whisper): tekens per regel, regels per ondertitel, tekens per
   seconde, duur en tussenruimte, naast de voorkeuzes van onze ondertitels (subtitles.PRESETS).
2. Tekst, op een steekproef (--limit, verspreid over de mappen; 0 slaat dit over): de clip gaat door Whisper
   zoals in de app (taal herkennen, transcriberen, taal per zin) en wordt woord voor woord naast de
   ondertitels gelegd. Ondertitels zijn ingekort en bewerkt, dus "gevonden" is geen foutpercentage: het is
   een maat om twee versies van de app te vergelijken. Daarnaast de plekken waar de ondertitels een woord
   met een hoofdletter hebben (een naam, merk of plaats) en wij iets anders: kandidaten voor de namenlijst
   en de correctielijst.

Gebruik (op de Mac, in de map van de repo):
    uv run tools/probe_reference.py "<map>" [--limit 20] [--seconds 600] [--match deel-van-pad] [--json uit.json]

Per taalwissel (taal per zin) staat erbij hoe zeker de herkenning was, wat we eerst en opnieuw hoorden en wat
de ondertitel op die plek zegt: let op, ondertitels vertalen Engels naar Nederlands.
"""

import argparse
import difflib
import html
import json
import os
import re
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE / "app"))
OWN_FFMPEG = HERE / "build" / "ffmpeg-out" / "bin"
if OWN_FFMPEG.is_dir():  # de eigen build (met dav1d) als die er is, zoals in de app
    os.environ["PATH"] = f"{OWN_FFMPEG}:{os.environ.get('PATH', '')}"

import transcribe  # noqa: E402,F401  zet de delen van de app klaar
import languages  # noqa: E402
import subtitles  # noqa: E402
from base import MEDIA_EXTENSIONS, SAMPLE_RATE  # noqa: E402

SENTENCE_END = (".", "?", "!", ":", "…")


# --- de .srt's ---

def clock(seconds):
    """Tijd zoals in een speler: m:ss."""
    return f"{int(seconds // 60)}:{int(seconds % 60):02d}"


def read_srt(path):
    """[{"start", "end", "lines"}] in ms; opmaak weg, de regels zoals ze in beeld staan."""
    data = path.read_bytes()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
    cues = []
    for block in re.split(r"\n[ \t]*\n", text.replace("\r\n", "\n").replace("\r", "\n")):
        lines = [line for line in block.split("\n") if line.strip()]
        at = next((i for i, line in enumerate(lines) if subtitles._TIMING.match(line)), None)
        if at is None:
            continue
        found = subtitles._TIMING.match(lines[at]).groups()
        shown = [" ".join(html.unescape(subtitles._TAG.sub("", line)).split()) for line in lines[at + 1:]]
        shown = [line for line in shown if line]
        if shown:
            cues.append({"start": subtitles._ms(*found[:4]), "end": subtitles._ms(*found[4:]), "lines": shown})
    cues.sort(key=lambda cue: cue["start"])
    return cues


def media_for(srt):
    """clip.mp4.srt hoort bij clip.mp4; clip.srt bij clip.<een mediatype>."""
    direct = srt.with_suffix("")
    if direct.suffix.lower() in MEDIA_EXTENSIONS and direct.is_file():
        return direct
    for other in sorted(srt.parent.glob(glob_escape(srt.stem) + ".*")):
        if other.suffix.lower() in MEDIA_EXTENSIONS and other.is_file():
            return other
    return None


def glob_escape(text):
    return re.sub(r"([*?\[])", r"[\1]", text)


def percentile(values, share):
    ordered = sorted(values)
    return ordered[min(int(len(ordered) * share), len(ordered) - 1)] if ordered else 0


def style(all_cues):
    lines = [len(line) for cue in all_cues for line in cue["lines"]]
    per_cue = Counter(len(cue["lines"]) for cue in all_cues)
    durations = [cue["end"] - cue["start"] for cue in all_cues]
    cps = [sum(len(line) for line in cue["lines"]) / max((cue["end"] - cue["start"]) / 1000, 0.1) for cue in all_cues]
    gaps = [b["start"] - a["end"] for a, b in zip(all_cues, all_cues[1:]) if 0 <= b["start"] - a["end"] < 2000]
    return {
        "ondertitels": len(all_cues),
        "tekens_per_regel": {"mediaan": statistics.median(lines), "p95": percentile(lines, 0.95), "max": max(lines)},
        "regels_per_ondertitel": dict(sorted(per_cue.items())),
        "duur_ms": {"min": min(durations), "p5": percentile(durations, 0.05), "mediaan": statistics.median(durations),
                    "p95": percentile(durations, 0.95), "max": max(durations)},
        "tekens_per_seconde": {"mediaan": round(statistics.median(cps), 1), "p95": round(percentile(cps, 0.95), 1)},
        "tussenruimte_ms": {"min": min(gaps) if gaps else None, "mediaan": statistics.median(gaps) if gaps else None},
    }


def print_style(found):
    print(f"\n=== Stijl: {found['ondertitels']} ondertitels")
    for key in ("tekens_per_regel", "regels_per_ondertitel", "duur_ms", "tekens_per_seconde", "tussenruimte_ms"):
        print(f"  {key:22} {found[key]}")
    print("  onze voorkeuzes:")
    for name, rules in subtitles.PRESETS.items():
        print(f"    {name:10} {rules}")


# --- de tekst naast de ondertitels ---

def plain(word):
    return re.sub(r"[^\w]", "", word.lower())


def lowercase_seen(all_cues):
    """Alle woorden die ergens in de ondertitels zonder hoofdletter staan: die zijn aan het begin van een zin geen naam."""
    return {plain(token) for cue in all_cues for line in cue["lines"] for token in line.split()
            if re.sub(r"^[^\w]+", "", token)[:1].islower()}


def reference_words(cues, lower=frozenset()):
    """De woorden van de ondertitels, met of het een naam lijkt: een hoofdletter midden in een zin, of aan het begin
    van een zin een woord dat nergens zonder hoofdletter voorkomt."""
    words, sentence_start = [], True
    for cue in cues:
        for token in " ".join(cue["lines"]).split():
            if token.startswith("-"):
                token, sentence_start = token.lstrip("-"), True   # een streepje: een nieuwe spreker
            if not plain(token):
                continue
            first = re.sub(r"^[^\w]+", "", token)
            upper = first[:1].isupper()
            words.append({"text": token, "name": upper and (not sentence_start or plain(token) not in lower)})
            sentence_start = token.endswith(SENTENCE_END)
    return words


def compare(reference, ours):
    """Hoeveel woorden van de ondertitels wij ook hebben, en de plekken met een naam die bij ons anders is."""
    a, b = [plain(w["text"]) for w in reference], [plain(w) for w in ours]
    matcher = difflib.SequenceMatcher(None, a, b, autojunk=False)
    found = sum(block.size for block in matcher.get_matching_blocks())
    names = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag in ("replace", "delete") and any(w["name"] for w in reference[i1:i2]):
            names.append((" ".join(w["text"] for w in reference[i1:i2]), " ".join(ours[j1:j2])))
    return {"woorden_ondertitels": len(a), "woorden_wij": len(b), "gevonden": found / max(len(a), 1), "namen": names}


def transcribe_clip(media, args):
    import filters
    import whisper_mlx
    from audio import load_audio_tracks
    samples, _ = load_audio_tracks(media)
    if args.seconds:
        samples = samples[: int(args.seconds * SAMPLE_RATE)]
    model = whisper_mlx.ensure_model(args.model or whisper_mlx.DEFAULT_MODEL)
    whisper_mlx.start()
    language, _ = whisper_mlx.detect_language(samples, model)
    result = whisper_mlx.transcribe(samples, model, language)
    result = filters.redo_loops(result, samples, whisper_mlx, model, language)
    languages.last_runs.clear()
    result = languages.per_sentence(result, samples, whisper_mlx, model, language)
    filters.join_hyphens(result["segments"])
    whisper_mlx.clear_working_memory()
    words = [w for s in result["segments"] for w in s.get("words") or [] if w.get("word", "").strip()]
    return language, words, len(samples) / SAMPLE_RATE


def spread(pairs, limit):
    """Een steekproef verspreid over de mappen: om de beurt een clip uit elke map."""
    by_folder = {}
    for pair in pairs:
        by_folder.setdefault(pair[0].parent, []).append(pair)
    queues, chosen = [list(v) for _, v in sorted(by_folder.items())], []
    while len(chosen) < limit and any(queues):
        for queue in queues:
            if queue and len(chosen) < limit:
                chosen.append(queue.pop(0))
    return chosen


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder")
    parser.add_argument("--limit", type=int, default=20, help="zoveel clips door Whisper (0: alleen de stijl)")
    parser.add_argument("--seconds", type=float, default=600, help="hooguit zoveel seconden per clip (0: alles)")
    parser.add_argument("--model", default=None)
    parser.add_argument("--match", default=None, help="alleen clips met deze tekst in het pad")
    parser.add_argument("--json", default=None, help="alles ook als JSON in dit bestand")
    args = parser.parse_args()

    root = Path(args.folder).expanduser()
    srts = sorted(p for p in root.rglob("*") if p.suffix.lower() == ".srt" and not p.name.startswith("."))
    cues_of, pairs = {}, []
    for srt in srts:
        try:
            cues_of[srt] = read_srt(srt)
        except OSError as error:
            print(f"  niet te lezen: {srt.name} ({error})")
            continue
        media = media_for(srt)
        if media is not None and cues_of[srt]:
            pairs.append((srt, media))
    print(f"{len(srts)} .srt's, {len(pairs)} met media ernaast")
    all_cues = [cue for cues in cues_of.values() for cue in cues]
    lower = lowercase_seen(all_cues)
    report = {"srts": len(srts), "met_media": len(pairs), "stijl": style(all_cues) if all_cues else None, "clips": []}
    if report["stijl"]:
        print_style(report["stijl"])

    names = Counter()
    if args.match:
        pairs = [(srt, media) for srt, media in pairs if args.match.lower() in str(media).lower()]
    for srt, media in spread(pairs, args.limit):
        print(f"\n=== {media.relative_to(root)}")
        began = time.monotonic()
        try:
            language, words, seconds = transcribe_clip(media, args)
        except BaseException as error:  # fail() van de app stopt met SystemExit
            print(f"  overgeslagen: {error}")
            report["clips"].append({"clip": str(media.relative_to(root)), "fout": str(error)})
            continue
        limit_ms = seconds * 1000
        reference = reference_words([c for c in cues_of[srt] if c["start"] < limit_ms], lower)
        found = compare(reference, [w["word"].strip() for w in words])
        print(f"  taal {language}, {seconds:.0f} s, {time.monotonic() - began:.0f} s rekenen")
        print(f"  ondertitels {found['woorden_ondertitels']} woorden, wij {found['woorden_wij']}, "
              f"gevonden {found['gevonden']:.0%}")
        for theirs, ours in found["namen"]:
            print(f"  naam?  {theirs!r:40} wij: {ours!r}")
            names[(theirs, ours)] += 1
        switches = []
        for run in languages.last_runs:
            said = " ".join(" ".join(c["lines"]) for c in cues_of[srt]
                            if c["end"] > run["start"] * 1000 and c["start"] < run["end"] * 1000)
            sure = ", ".join(f"{code} {p:.2f}" for code, p in run["zekerheid"])
            skipped = "  OVERGESLAGEN" if run.get("overgeslagen") else ""
            print(f"  wissel {clock(run['start'])}-{clock(run['end'])} {run['taal']}  {run['zinnen']} zinnen, "
                  f"{run['spraak_s']:.1f} s spraak, {run['zeker_s']:.1f} s zeker, zekerheid {sure}{skipped}")
            print(f"         wij eerst: {run['oud'][:100]!r}")
            if not run.get("overgeslagen"):
                print(f"         opnieuw:   {run['nieuw'][:100]!r}")
            print(f"         ondertitel: {said[:100]!r}")
            switches.append(dict(run, ondertitel=said))
        report["clips"].append({"clip": str(media.relative_to(root)), "taal": language, "seconden": seconds,
                                "wissels": switches, **found})

    done = [c for c in report["clips"] if "gevonden" in c]
    if done:
        print(f"\n=== Samen: {len(done)} clips, gemiddeld gevonden {statistics.mean(c['gevonden'] for c in done):.0%}")
        for (theirs, ours), count in names.most_common(40):
            print(f"  {count}x  {theirs!r:40} wij: {ours!r}")
    if args.json:
        Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
        print(f"\nJSON: {args.json}")


if __name__ == "__main__":
    main()
