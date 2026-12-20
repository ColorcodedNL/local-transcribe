"""Wat er na Whisper afgaat: zinnen splitsen, herhalingen, hallucinaties en taal die niet klopt.
"""
import re
import unicodedata

from base import SAMPLE_RATE, load_config, print  # noqa: F401
import settings
from speakers import speech_share  # noqa: F401


# Een regel van Whisper wordt op zinseinden in zinnen geknipt; elke zin krijgt een spreker.
SENTENCE_END = (".", "?", "!", "\u2026")

REPEAT_LIMIT = 4  # dezelfde zin zo vaak achter elkaar geldt als een lus van Whisper

# Verzonnen tekst begint met een eerste woord waar Whisper nauwelijks in gelooft,
# op een plek waar het sprekermodel weinig of geen spraak hoort. Beide moeten gelden.
FIRST_WORD_MIN_PROBABILITY = 0.05
MIN_SPEECH_SHARE = 0.5

# Gemiddelde woordzekerheid waaronder een heel asset als onverstaanbaar geldt.
# Gemeten: geroezemoes via cameramicrofoon 0.47, heldere spraak 0.96.
MIN_CONFIDENCE = 0.65
EXPECTED_LANGUAGES = ("nl", "en")   # standaard; in config.json: expected_languages
MIN_WORDS_OTHER_LANGUAGE = 10       # minder woorden in een onverwachte taal: waarschijnlijk muziek die Whisper verkeerd hoort

# Een lus van Whisper: hetzelfde zinnetje tientallen keren, of "la la la", meestal op muziek. Whisper meet zelf
# hoe goed een venster zich laat inpakken (compressieverhouding); boven 2.4 probeert het opnieuw met meer
# willekeur, tot temperatuur 1.0, en geeft het daarna op met de lus erin. Gemeten 17 december (Nederlandse
# reportages met muziek): lussen 9 tot 10.5, gewone spraak 1.2 tot 2.3. Zo'n stuk gaat nog één keer door Whisper,
# los van de tekst ervoor (een lus ontstaat vaak doordat Whisper op zijn eigen vorige zin doorgaat); blijft het
# een lus, dan gaat het eruit.
LOOP_RATIO = 2.4   # dezelfde grens als Whisper zelf

# Talen in het Latijnse schrift: een woord met letters uit een ander schrift (gezien: een Chinees teken midden
# in een Nederlandse zin) is verzonnen.
LATIN_LANGUAGES = {"nl", "en", "de", "fr", "es", "it", "pt", "da", "sv", "no", "nn", "fi", "is", "pl", "cs", "sk",
                   "sl", "hr", "bs", "hu", "ro", "tr", "lt", "lv", "et", "ga", "cy", "eu", "ca", "gl", "af", "id",
                   "ms", "sw", "tl", "vi", "mt", "sq", "lb", "fo", "br", "oc", "la", "haw", "mi", "so", "uz", "az"}

# Bekende verzinsels van Whisper bij stilte of muziek. Vergelijking is hoofdletterongevoelig.
# Per taal, want een Nederlands patroon mag geen Engelse zin wegfilteren.
HALLUCINATION_PATTERNS = {
    "nl": [
        r"tv gelderland",
        r"ondertiteld door",
        r"ondertiteling[: ]",
        r"ondertitels[: ]",
        r"^\W*intromuziek\W*$",
        r"^\W*muziek\W*$",
        r"^\W*applaus\W*$",
        r"bedankt voor het kijken",
    ],
    "en": [
        r"thanks? (you )?for watching",
        r"subtitles by",
        r"amara\.org",
        r"^\W*music\W*$",
        r"^\W*applause\W*$",
    ],
}


def split_sentences(words):
    """Knipt de woorden van een Whisper-regel in zinnen."""
    sentences, current = [], []
    for index, word in enumerate(words):
        current.append(word)
        following = words[index + 1]["word"] if index + 1 < len(words) else " "
        # Alleen knippen als het volgende stuk een nieuw woord is ("ad" + ".nl" blijft heel).
        if word["word"].strip().endswith(SENTENCE_END) and following.startswith(" "):
            sentences.append(current)
            current = []
    if current:
        sentences.append(current)
    return sentences


# Whisper zet in samenstellingen een spatie voor het koppelteken ("IP -adres", "Rotterdam -Zuid"):
# het streepje begint een nieuw stuk tekst. Een los gedachtestreepje (" - ") blijft staan.
GLUED_HYPHEN = re.compile(r"^ -\w")


def join_hyphens(segments):
    """Plakt "IP -adres" terug aan elkaar tot "IP-adres". Geeft het aantal herstelde woorden terug."""
    fixed, previous = 0, None
    for segment in segments:
        words = segment.get("words") or []
        changed = False
        for index, word in enumerate(words):
            text = word["word"]
            following = words[index + 1]["word"] if index + 1 < len(words) else " "
            glued = GLUED_HYPHEN.match(text) or (text == " -" and following[:1].isalnum())
            if glued and previous is not None and previous["word"][-1:].isalnum():
                word["word"] = text[1:]
                fixed += 1
                changed = True
            previous = word
        if changed:
            segment["text"] = "".join(word["word"] for word in words)
    return fixed


def foreign_script(text, language):
    """True als een tekst in een Latijnse taal letters uit een ander schrift heeft."""
    if language not in LATIN_LANGUAGES:
        return False
    return any(c.isalpha() and not unicodedata.name(c, "").startswith("LATIN") for c in text)


def is_loop(segments):
    """True als Whisper hier in een lus zat: een te sterk in te pakken venster, of één zin vaak achter elkaar."""
    if any(segment.get("compression_ratio", 0.0) > LOOP_RATIO for segment in segments):
        return True
    pieces = [(None, words) for segment in segments for words in split_sentences(segment.get("words") or [])]
    return drop_repeats(pieces)[1] > 0


def redo_loops(result, samples, engine, model, language):
    """Het resultaat zonder lussen. Elk stuk tussen de gewone segmenten eromheen gaat nog één keer door Whisper,
    zonder de tekst ervoor; is het dan nog een lus, dan blijft het leeg. Geeft het resultaat terug (een nieuw
    dict als er iets veranderde)."""
    segments = result.get("segments") or []
    bad = [s.get("compression_ratio", 0.0) > LOOP_RATIO for s in segments]
    if not any(bad):
        return result
    out, index, total = [], 0, len(samples) / SAMPLE_RATE
    while index < len(segments):
        if not bad[index]:
            out.append(segments[index])
            index += 1
            continue
        end_index = index
        while end_index + 1 < len(segments) and bad[end_index + 1]:
            end_index += 1
        # De tijden in een lus kloppen vaak niet: het hele stuk tussen de gewone buren.
        start = out[-1]["end"] if out else 0.0
        end = segments[end_index + 1]["start"] if end_index + 1 < len(segments) else total
        new = engine.transcribe(samples[int(start * SAMPLE_RATE): int(end * SAMPLE_RATE)], model, language)
        fresh = []
        for segment in new.get("segments") or []:
            words = [dict(w, start=w["start"] + start, end=w["end"] + start) for w in segment.get("words") or []]
            fresh.append(dict(segment, words=words, start=segment["start"] + start, end=segment["end"] + start))
        fresh = [s for s in fresh if (s.get("text") or "").strip()]
        if fresh and not is_loop(fresh):
            print(f"Lus:     {start:7.2f}-{end:7.2f}s opnieuw, {len(fresh)} segmenten")
            out.extend(fresh)
        else:
            print(f"Lus:     {start:7.2f}-{end:7.2f}s weg ({end_index - index + 1} segmenten in een lus)")
        index = end_index + 1
    return dict(result, segments=out)


# Een gat in de tekst: Whisper sluit een venster van 30 s soms te vroeg af en springt dan naar het volgende,
# waardoor de rest van dat venster nooit gelezen wordt. Gemeten 20 december (reportage, Engelse man met zwaar
# accent in een Nederlandse clip): het venster 3:20-3:50 stopte na 6,5 s; vanaf 3:26,5 opnieuw gaf het alle acht
# zinnen foutloos, in elke opgegeven taal. Zo'n gat gaat daarom nog één keer door Whisper, vanaf het eind van de
# zin ervoor. Een stil gat (onder GAP_MIN_LEVEL) slaan we over; wat terugkomt telt alleen als het echte tekst is.
GAP_MIN = 4.0              # seconden zonder tekst
GAP_MIN_LEVEL = 0.015      # gemiddelde luidheid (RMS); spraak in de meting 0,06 tot 0,18, stilte onder 0,005
GAP_MIN_PROBABILITY = 0.5  # gemiddelde woordzekerheid van wat terugkomt


def fill_gaps(result, samples, engine, model, language):
    """Leest elk gat van GAP_MIN of langer waar wel geluid is nog één keer, los van de tekst ervoor. Wat erin
    past en geen lus, verzinsel of gegok is, komt erbij. Geeft het resultaat terug (een nieuw dict als er iets
    bijkwam)."""
    import numpy as np
    segments = sorted(result.get("segments") or [], key=lambda s: s["start"])
    total = len(samples) / SAMPLE_RATE
    edges = [0.0] + [s["end"] for s in segments]
    starts = [s["start"] for s in segments] + [total]
    added, tried, empty = [], 0, 0
    for start, end in zip(edges, starts):
        if end - start < GAP_MIN:
            continue
        piece = samples[int(start * SAMPLE_RATE): int(end * SAMPLE_RATE)]
        if not len(piece) or float(np.sqrt(np.mean(np.square(piece, dtype=np.float64)))) < GAP_MIN_LEVEL:
            continue
        tried += 1
        new = engine.transcribe(piece, model, language)
        fresh = []
        for segment in new.get("segments") or []:
            words = [dict(w, start=w["start"] + start, end=w["end"] + start) for w in segment.get("words") or []]
            segment = dict(segment, words=words, start=segment["start"] + start, end=segment["end"] + start)
            if not (segment.get("text") or "").strip() or not words or segment["end"] > end + 0.5:
                continue
            if sum(w.get("probability", 0.0) for w in words) / len(words) < GAP_MIN_PROBABILITY:
                continue
            if is_hallucination(segment, None, new.get("language") or language or "nl"):
                continue
            fresh.append(segment)
        if fresh and not is_loop(fresh):
            print(f"Gat:     {start:7.2f}-{end:7.2f}s opnieuw, {len(fresh)} segmenten")
            added.extend(fresh)
        else:
            empty += 1
    if tried:
        print(f"Gat:     {tried} gat(en) met geluid opnieuw gelezen, {tried - empty} met tekst")
    if not added:
        return result
    return dict(result, segments=sorted(segments + added, key=lambda s: s["start"]))


def drop_repeats(pieces):
    """Haalt herhalingslussen weg: dezelfde zin vier keer of vaker achter elkaar.

    Whisper blijft soms in een zin hangen, vooral bij muziek of een filmpje dat
    op de achtergrond speelt. Van zo'n reeks blijft alleen de eerste staan.
    """
    def text(piece):
        return "".join(word["word"] for word in piece[1]).strip().lower()

    result, removed, index = [], 0, 0
    while index < len(pieces):
        end = index
        while end + 1 < len(pieces) and text(pieces[end + 1]) == text(pieces[index]):
            end += 1
        run = end - index + 1
        if run >= REPEAT_LIMIT:
            result.append(pieces[index])
            removed += run - 1
        else:
            result.extend(pieces[index:end + 1])
        index = end + 1
    return result, removed


def is_hallucination(segment, turns=None, language="nl"):
    """Geeft de reden terug als dit segment verzonnen lijkt, anders None.

    `turns` is de uitkomst van het sprekermodel, of None als dat niet gedraaid heeft.
    Een laag eerste woord alleen is niet genoeg: dat komt ook voor bij echte zinnen
    na een pauze. Pas samen met "hier is nauwelijks spraak" telt het.
    """
    words = segment.get("words") or []
    if not words:
        return "geen woorden"
    text = segment.get("text", "").strip().lower()
    for pattern in HALLUCINATION_PATTERNS.get(language, []):
        if re.search(pattern, text):
            return f"zwarte lijst: {pattern}"
    if foreign_script(text, language):
        return "letters uit een ander schrift"
    probability = words[0].get("probability", 1.0)
    if probability < FIRST_WORD_MIN_PROBABILITY and turns is not None:
        share = speech_share(words[0]["start"], words[-1]["end"], turns)
        if share < MIN_SPEECH_SHARE:
            return f"eerste woord kans {probability:.3f}, {share:.0%} spraak"
    return None


def expected_languages():
    """De talen die in dit archief te verwachten zijn (config.json: expected_languages)."""
    return tuple(v.lower() for v in settings.get("transcription.expected_languages"))
