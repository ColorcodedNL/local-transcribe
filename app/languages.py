"""Taal per zin: een clip die van taal wisselt, zoals een Engels interview in een Nederlandse reportage.

Whisper krijgt één taal voor de hele opname en vertaalt wat in een andere taal gezegd wordt naar die taal.
Daarom na het gewone transcriberen per zin de taal op het geluid van alleen die zin, gekozen uit de te verwachten
talen. Opeenvolgende zinnen in een andere taal dan de clip gaan samen opnieuw door Whisper, met die taal. De nieuwe
woorden komen per zin terug, op tijd: een zin waar de nieuwe ronde niets heeft, houdt zijn oude tekst, zodat er
nooit spraak verdwijnt. Een vervangen woord krijgt "language"; transcript.from_pieces knipt een blok op een
taalwissel en zet de taal bij het blok.

Gemeten op 17 december (tools/probe_quality.py --per-sentence, drie afleveringen met Engelse interviews, en
tools/probe_reference.py op handmatig gecontroleerde Nederlandse ondertitels): een zin houdt zijn eigen taal vanaf
MIN_CERTAINTY. Maar een los "Ja" of "Oké" wordt net zo zeker (0.85 tot 0.97) als Engels gehoord als een echt Engels
interview; het verschil zit in de hoeveelheid spraak. Daarom drie regels:
1. Een reeks gaat pas opnieuw met minstens MIN_SPEECH seconden spraak die zelf zeker in die taal is.
2. Een twijfelzin krijgt een andere taal alleen als de zekere zinnen ervoor en erna allebei die taal hebben;
   anders de taal van de clip. (Met één kant genoeg trok één zekere zin een hele rij twijfelzinnen mee.)
3. Heeft de nieuwe ronde voor een zin minder dan de helft van de woorden, dan blijft de oude zin staan. Behalve als
   dezelfde woorden op hetzelfde moment al bij een zin ernaast terechtkwamen: dan zou hij er dubbel staan (doubles).
"""
import bisect
import re

from base import SAMPLE_RATE, print  # noqa: F401
from filters import expected_languages, is_loop, split_sentences
import names

MIN_CERTAINTY = 0.8   # vanaf deze kans telt de eigen taal van een zin
DETECT_MARGIN = 0.2   # seconden extra geluid rond een zin bij het bepalen van de taal
REDO_MARGIN = 0.3     # en bij het opnieuw transcriberen van een stuk
MIN_SPEECH = 3.0      # seconden zekere spraak in de andere taal voordat een reeks opnieuw gaat


# De taalwissels van de laatste per_sentence, voor metingen (tools/probe_reference.py): per reeks de tijden,
# de kans per zin, de oude en de nieuwe tekst.
last_runs = []


def sentences_of(segments):
    """De zinnen van Whisper: per zin het segment waar hij uit komt, de woorden en de tijden."""
    found = []
    for index, segment in enumerate(segments):
        for words in split_sentences(segment.get("words") or []):
            if words:
                found.append({"segment": index, "words": words, "start": words[0]["start"], "end": words[-1]["end"]})
    return found


def choose(found, clip_language, min_certainty=MIN_CERTAINTY):
    """De taal per zin uit (taal, kans) per zin: zeker genoeg de eigen taal; een twijfelzin de taal van de zekere
    buren als die aan beide kanten dezelfde is, anders de taal van de clip."""
    own = [code if probability >= min_certainty else None for code, probability in found]
    chosen = []
    for index, code in enumerate(own):
        if code is None:
            before = next((own[i] for i in range(index - 1, -1, -1) if own[i]), None)
            after = next((own[i] for i in range(index + 1, len(own)) if own[i]), None)
            code = before if before is not None and before == after else clip_language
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
    bounds = sorted((a["end"] + b["start"]) / 2 for a, b in zip(sentences, sentences[1:]))
    placed = [[] for _ in sentences]
    for word in words:
        middle = (word["start"] + word["end"]) / 2
        placed[bisect.bisect_right(bounds, middle)].append(word)
    return placed


def _plain(word):
    return re.sub(r"[\W_]+", "", word["word"]).casefold()


def doubles(sentences):
    """Oude zinnen waarvan precies dezelfde woorden op hetzelfde moment ook in de nieuwe ronde staan: Whisper gaf zo'n
    zin soms bijna geen duur, en dan kwamen zijn nieuwe woorden bij de zin ernaast. Wie echt twee keer hetzelfde zegt,
    doet dat na elkaar; die zinnen overlappen niet en blijven."""
    fresh = sorted((w for s in sentences for w in s["words"] if "_group" in w and _plain(w)), key=lambda w: w["start"])
    texts = [_plain(w) for w in fresh]
    found = []
    for sentence in sentences:
        old = [w for w in sentence["words"] if _plain(w)]
        if not old or any("_group" in w for w in old):
            continue
        wanted = [_plain(w) for w in old]
        for at in range(len(fresh) - len(old) + 1):
            if (texts[at:at + len(old)] == wanted and fresh[at]["start"] <= sentence["end"]
                    and fresh[at + len(old) - 1]["end"] >= sentence["start"]):
                found.append(sentence)
                break
    return found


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
    last_runs.clear()
    if not runs:
        print(f"Talen:   alles {clip_language} ({len(sentences)} zinnen)")
        return result

    replaced, skipped, touched = 0, 0, set()
    for number, (code, numbers) in enumerate(runs):
        run = [sentences[n] for n in numbers]
        heard = [found[n] for n in numbers]
        speech = sum(s["end"] - s["start"] for s in run)
        certain = sum(s["end"] - s["start"] for s, (c, p) in zip(run, heard) if c == code and p >= min_certainty)
        if certain < MIN_SPEECH:
            # Te weinig zekere spraak: een los "ja" of "oké" klinkt voor het model al snel Engels.
            last_runs.append({"start": run[0]["start"], "end": run[-1]["end"], "taal": code, "zinnen": len(run),
                              "spraak_s": speech, "zeker_s": certain, "zekerheid": heard, "overgeslagen": True,
                              "oud": "".join(w["word"] for sentence in run for w in sentence["words"]).strip()})
            skipped += 1
            continue
        old = "".join(w["word"] for sentence in run for w in sentence["words"]).strip()
        start = max(run[0]["start"] - REDO_MARGIN, 0.0)
        end = run[-1]["end"] + REDO_MARGIN
        new = engine.transcribe(samples[int(start * SAMPLE_RATE): int(end * SAMPLE_RATE)], model, code)
        # Elk nieuw woord onthoudt uit welk segment van de nieuwe ronde het komt: de blokken volgen daarna de
        # zinsindeling van de nieuwe ronde, niet die van de oude (vertaalde) tekst.
        words = [dict(w, start=w["start"] + start, end=w["end"] + start, language=code, _group=(number, index))
                 for index, segment in enumerate(new.get("segments") or [])
                 for w in segment.get("words") or [] if w.get("word", "").strip()]
        for sentence, fresh in zip(run, place(run, words)):
            if len(fresh) * 2 < len([w for w in sentence["words"] if w["word"].strip()]):
                continue   # te weinig op deze plek in de nieuwe ronde: de oude zin blijft, er gaat geen spraak verloren
            if not fresh[0]["word"].startswith(" "):
                fresh[0] = dict(fresh[0], word=" " + fresh[0]["word"])   # een nieuwe zin plakt niet aan de vorige
            sentence["words"] = fresh
            touched.add(sentence["segment"])
            replaced += 1
        sure = [p for c, p in heard if c == code]
        last_runs.append({"start": start, "end": end, "taal": code, "zinnen": len(run), "spraak_s": speech,
                          "zeker_s": certain, "zekerheid": heard, "oud": old,
                          "nieuw": "".join(w["word"] for w in words).strip()})
        print(f"Talen:   {start:7.2f}-{end:7.2f}s opnieuw als {code} ({len(run)} zinnen, {speech:.1f} s spraak, "
              f"zekerheid {min(sure, default=0):.2f}-{max(sure, default=0):.2f})")
    for sentence in doubles(sentences):
        print(f"Talen:   {sentence['start']:7.2f}s dubbele zin weggelaten, dezelfde woorden staan ernaast")
        sentence["words"] = []
        touched.add(sentence["segment"])
    if skipped:
        print(f"Talen:   {skipped} korte wissel(s) overgeslagen, minder dan {MIN_SPEECH:.0f} s zekere spraak")
    print(f"Talen:   {replaced} van {len(sentences)} zinnen vervangen")
    if not touched:
        return result
    return dict(result, segments=rebuild(segments, sentences, touched))


def with_names(result, samples, engine, model, language, wanted):
    """Zinnen waarin iets op een naam uit de namenlijst lijkt, nog een keer door Whisper met alleen die namen als
    prompt (names.candidates). De nieuwe versie telt alleen als een van die namen er nu in staat, er niet minder
    dan de helft van de woorden over is, Whisper de prompt niet als tekst teruggaf en het geen lus werd; anders
    blijft de oude zin. Geeft het resultaat terug (een nieuw dict als er iets veranderde)."""
    if not wanted:
        return result
    segments = result.get("segments") or []
    sentences = sentences_of(segments)
    touched, tried, kept, refused = set(), 0, [], {}
    for number, sentence in enumerate(sentences):
        old = [w for w in sentence["words"] if w["word"].strip()]
        found = names.candidates([w["word"] for w in old], wanted)
        if not found:
            continue
        tried += 1
        code = old[0].get("language") if old else None
        start = max(sentence["start"] - REDO_MARGIN, 0.0)
        end = sentence["end"] + REDO_MARGIN
        prompt = ", ".join(found) + "."
        new = engine.transcribe(samples[int(start * SAMPLE_RATE): int(end * SAMPLE_RATE)], model, code or language,
                                prompt=prompt)
        parts = new.get("segments") or []
        fresh = [dict(w, start=w["start"] + start, end=w["end"] + start, _group=("naam", number, index),
                      **({"language": code} if code else {}))
                 for index, segment in enumerate(parts) for w in segment.get("words") or [] if w.get("word", "").strip()]
        text = "".join(w["word"] for w in fresh)
        right = [n for n in found if names.present(text, n)]
        if not right:
            why = "naam niet terug"
        elif len(fresh) * 2 < len(old):
            why = "te weinig woorden"
        elif len(fresh) > 2 * len(old) + 3 or is_loop(parts):
            why = "lus"
        elif len(found) > 1 and names.present(text, ", ".join(found)):
            why = "prompt herhaald"
        else:
            why = None
        if why:
            # Waarom de nieuwe versie niet bleef, met wat Whisper de tweede keer schreef: zo is te zien of de regels
            # te streng zijn of dat Whisper de naam echt anders hoort (dan hoort het in de correctielijst).
            refused.setdefault(why, []).append(f"{', '.join(found)}: \"{text.strip()[:60]}\"")
            continue
        if not fresh[0]["word"].startswith(" "):
            fresh[0] = dict(fresh[0], word=" " + fresh[0]["word"])
        sentence["words"] = fresh
        touched.add(sentence["segment"])
        kept.append(", ".join(right))
    if tried:
        print(f"Namen:   {tried} zinnen opnieuw met namen, {len(kept)} verbeterd"
              + (f" ({'; '.join(kept[:10])})" if kept else ""))
        for why, examples in refused.items():
            print(f"Namen:   niet gehouden, {why}: {len(examples)}x")
            for example in examples[:5]:
                print(f"           {example}")
    if not touched:
        return result
    return dict(result, segments=rebuild(segments, sentences, touched))


def rebuild(segments, sentences, touched):
    """De segmenten opnieuw: een onaangeroerd segment blijft zoals het was; in de rest vormen opeenvolgende woorden
    van hetzelfde segment van de nieuwe ronde één segment, en de oude woorden die bleven één segment per oud segment.
    Een segment dat helemaal in een andere taal is, krijgt die taal."""
    by_segment = {}
    for sentence in sentences:
        by_segment.setdefault(sentence["segment"], []).append(sentence)
    out, current, key = [], [], None

    def flush():
        if not current:
            return
        words = [{k: v for k, v in w.items() if k != "_group"} for w in current]
        old = key[0] == "oud"
        segment = dict(segments[key[1]]) if old else {}
        segment.update(words=words, text="".join(w["word"] for w in words),
                       start=words[0]["start"], end=words[-1]["end"])
        codes = {w.get("language") for w in words}
        if len(codes) == 1 and None not in codes:
            segment["language"] = codes.pop()
        else:
            segment.pop("language", None)
        out.append(segment)
        current.clear()

    for index, segment in enumerate(segments):
        if index not in touched:
            flush()
            key = None
            out.append(segment)
            continue
        for sentence in by_segment.get(index, []):
            for word in sentence["words"]:
                group = ("nieuw", word["_group"]) if "_group" in word else ("oud", index)
                if group != key:
                    flush()
                    key = group
                current.append(word)
    flush()
    return out
