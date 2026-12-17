"""Taal per zin: een clip die van taal wisselt, zoals een Engels interview in een Nederlandse reportage.

Whisper krijgt één taal voor de hele opname en vertaalt wat in een andere taal gezegd wordt naar die taal.
Daarom na het gewone transcriberen per zin de taal op het geluid van alleen die zin, gekozen uit de te verwachten
talen. Opeenvolgende zinnen in een andere taal dan de clip gaan samen opnieuw door Whisper, met die taal. De nieuwe
woorden komen per zin terug, op tijd: een zin waar de nieuwe ronde niets heeft, houdt zijn oude tekst, zodat er
nooit spraak verdwijnt. Een vervangen woord krijgt "language"; transcript.from_pieces knipt een blok op een
taalwissel en zet de taal bij het blok.

Gemeten op 17 december (tools/probe_quality.py --per-sentence, drie afleveringen met Engelse interviews):
korte zinnen worden vaak met 0.9 of meer herkend, dus een zin houdt zijn eigen taal vanaf MIN_CERTAINTY, hoe
kort ook; minder zeker krijgt hij de taal van de vorige zekere zin (anders van de volgende).
"""
from base import SAMPLE_RATE, print  # noqa: F401
from filters import expected_languages, split_sentences

MIN_CERTAINTY = 0.8   # vanaf deze kans telt de eigen taal van een zin
DETECT_MARGIN = 0.2   # seconden extra geluid rond een zin bij het bepalen van de taal
REDO_MARGIN = 0.3     # en bij het opnieuw transcriberen van een stuk


def sentences_of(segments):
    """De zinnen van Whisper: per zin het segment waar hij uit komt, de woorden en de tijden."""
    found = []
    for index, segment in enumerate(segments):
        for words in split_sentences(segment.get("words") or []):
            if words:
                found.append({"segment": index, "words": words, "start": words[0]["start"], "end": words[-1]["end"]})
    return found


def choose(found, clip_language, min_certainty=MIN_CERTAINTY):
    """De taal per zin uit (taal, kans) per zin: zeker genoeg de eigen taal, anders die van de buren."""
    own = [code if probability >= min_certainty else None for code, probability in found]
    chosen = []
    for index, code in enumerate(own):
        if code is None:
            before = next((own[i] for i in range(index - 1, -1, -1) if own[i]), None)
            after = next((own[i] for i in range(index + 1, len(own)) if own[i]), None)
            code = before or after or clip_language
        chosen.append(code)
    return chosen


def runs_of(chosen, clip_language):
    """Reeksen opeenvolgende zinnen in dezelfde andere taal: [(taal, [zinnummers])]."""
    runs = []
    for index, code in enumerate(chosen):
        if code == clip_language:
            continue
        if runs and runs[-1][0] == code and runs[-1][1][-1] == index - 1:
            runs[-1][1].append(index)
        else:
            runs.append((code, [index]))
    return runs


def place(sentences, words):
    """De nieuwe woorden per zin van een reeks, op het midden van elk woord. De grens tussen twee zinnen ligt
    halverwege de pauze ertussen. Geeft per zin de nieuwe woorden (een lege lijst: niets op die plek)."""
    bounds = [(a["end"] + b["start"]) / 2 for a, b in zip(sentences, sentences[1:])]
    placed = [[] for _ in sentences]
    for word in words:
        middle = (word["start"] + word["end"]) / 2
        placed[sum(1 for bound in bounds if middle >= bound)].append(word)
    return placed


def per_sentence(result, samples, engine, model, clip_language, min_certainty=MIN_CERTAINTY):
    """Het resultaat van engine.transcribe met de stukken in een andere taal opnieuw gedaan in hun eigen taal.

    Alleen met twee of meer te verwachten talen en als de taal van de clip daar een van is; een engine zonder
    detect_languages doet niets. Geeft het resultaat terug (een nieuw dict als er iets veranderde)."""
    candidates = expected_languages()
    if len(candidates) < 2 or clip_language not in candidates or not hasattr(engine, "detect_languages"):
        return result
    segments = result.get("segments") or []
    sentences = sentences_of(segments)
    if not sentences:
        return result
    spans = [(s["start"] - DETECT_MARGIN, s["end"] + DETECT_MARGIN) for s in sentences]
    found = engine.detect_languages(samples, model, spans, candidates)
    chosen = choose(found, clip_language, min_certainty)
    runs = runs_of(chosen, clip_language)
    if not runs:
        print(f"Talen:   alles {clip_language} ({len(sentences)} zinnen)")
        return result

    replaced, touched = 0, set()
    for code, numbers in runs:
        run = [sentences[n] for n in numbers]
        start = max(run[0]["start"] - REDO_MARGIN, 0.0)
        end = run[-1]["end"] + REDO_MARGIN
        new = engine.transcribe(samples[int(start * SAMPLE_RATE): int(end * SAMPLE_RATE)], model, code)
        words = [dict(w, start=w["start"] + start, end=w["end"] + start, language=code)
                 for segment in new.get("segments") or [] for w in segment.get("words") or [] if w.get("word", "").strip()]
        for sentence, fresh in zip(run, place(run, words)):
            if not fresh:
                continue   # niets op deze plek in de nieuwe ronde: de oude zin blijft
            if not fresh[0]["word"].startswith(" "):
                fresh[0] = dict(fresh[0], word=" " + fresh[0]["word"])   # een nieuwe zin plakt niet aan de vorige
            sentence["words"] = fresh
            touched.add(sentence["segment"])
            replaced += 1
        print(f"Talen:   {start:7.2f}-{end:7.2f}s opnieuw als {code} ({len(run)} zinnen)")
    print(f"Talen:   {replaced} van {len(sentences)} zinnen vervangen")
    if not touched:
        return result

    # De segmenten opnieuw uit hun zinnen; een segment dat helemaal in een andere taal is, krijgt die taal.
    rebuilt = [dict(segment) for segment in segments]
    by_segment = {}
    for sentence in sentences:
        by_segment.setdefault(sentence["segment"], []).extend(sentence["words"])
    for index in sorted(touched):
        words = by_segment[index]
        segment = rebuilt[index]
        segment["words"] = words
        segment["text"] = "".join(w["word"] for w in words)
        segment["start"] = min(segment.get("start", words[0]["start"]), words[0]["start"])
        segment["end"] = max(segment.get("end", words[-1]["end"]), words[-1]["end"])
        found_languages = {w.get("language") for w in words}
        if len(found_languages) == 1 and None not in found_languages:
            segment["language"] = found_languages.pop()
    return dict(result, segments=rebuilt)
