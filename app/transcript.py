"""Het eigen transcriptmodel van Local Transcribe: wat een transcript is, los van waar het vandaan komt
of naartoe gaat.

Alles werkt op dit model. Iconik is één manier om het op te slaan (to_iconik / from_iconik); later
komen er andere bij, zoals een bestand naast de media. De editor (Refine) leest en schrijft dit model.

Tijden zijn overal hele milliseconden vanaf het begin van de media, ook van de woorden (in Iconik zijn
woordtijden relatief aan het segment; de omzetting regelt dat). Alleen de standaardbibliotheek.

Bestandsformaat: JSON met "format": "local-transcribe" en "version": 1 (zie to_dict / from_dict). Openbaar
beschreven in docs/format/ (uitleg, JSON Schema, voorbeelden); verander die mee, tests/test_format.py controleert het.
"""
from dataclasses import dataclass, field

TRANSLATION_ENGINE = "local-transcribe-translation"   # engine.name van een taalversie (en in Iconik engine_info)

FORMAT = "local-transcribe"
VERSION = 1
MINOR = 3        # 1: engine.replacements (de correctielijst, 3 december 2026); 2: language per segment (17 december 2026);
                 # 3: transcript per taal (translation, en per blok origin, approved, unlinked, source_text; 19 december 2026)
ORIGINS = ("spoken", "translated", "typed")   # waar een blok in een taalversie vandaan komt


@dataclass
class Word:
    text: str
    start: int          # ms vanaf het begin van de media
    end: int
    score: float = 0.0  # zekerheid van de herkenning, 0 tot 1


@dataclass
class Segment:
    """Een blok tekst van één spreker: een regel in Iconik, een blok in de editor."""
    start: int
    end: int
    speaker: str        # id uit Transcript.speakers
    words: list = field(default_factory=list)
    text: str = ""      # leeg: de woorden met spaties ertussen
    language: str = ""  # leeg: de taal van het transcript; anders de taal van dit blok (taal per zin, languages.py)
    # Alleen in een taalversie (Transcript.translation niet leeg):
    origin: str = ""        # spoken (zo gezegd), translated (voorstel of vertaling van het model), typed (zelf getypt)
    approved: bool = True   # False: een voorstel dat nog niemand heeft bekeken (schuin in Refine)
    unlinked: bool = False  # losgekoppeld: eigen tijden, niet meer die van het gesproken blok
    source_text: str = ""   # de gesproken tekst waaruit vertaald is; wijkt die af van nu, dan "origineel gewijzigd"

    def display_text(self):
        return self.text or " ".join(w.text for w in self.words)


@dataclass
class Speaker:
    id: str             # vast binnen een transcript ("1", "2", ...)
    name: str           # wat mensen zien ("Spreker 1", of een naam die iemand invulde)


@dataclass
class Track:
    """Een audiospoor van de media, zoals de sporenanalyse het zag."""
    number: int         # 1, 2, ... zoals ffprobe ze telt (kanalen los)
    label: str          # wat erop staat volgens de analyse ("zender", "camera", "tijdcode", "stilte", ...)
    used: bool          # meegenomen in de audio voor Whisper
    db: float = None    # gemiddeld niveau


@dataclass
class Transcript:
    language: str = ""
    speakers: list = field(default_factory=list)
    segments: list = field(default_factory=list)
    tracks: list = field(default_factory=list)
    engine: dict = field(default_factory=dict)   # {"name", "model", "revision", "version"}
    source: dict = field(default_factory=dict)   # waar het bij hoort, bv. {"connector": "iconik", "asset_id", "version_id", "title"}
    translation: dict = field(default_factory=dict)  # alleen in een taalversie: {"of", "model", "revision"}

    def speaker_name(self, speaker_id):
        for speaker in self.speakers:
            if speaker.id == speaker_id:
                return speaker.name
        return speaker_id


# --- van de herkenning naar het model ---

def words_from_whisper(words):
    """Whisper-woorden (seconden, met een spatie voor elk nieuw woord) naar Word's in ms.

    Ontbreekt de spatie, dan hoort dit stuk bij het vorige woord ("woke" + "-predikant"). Lege stukken
    vallen weg. Dit zijn precies de regels die to_iconik_segment in transcribe.py altijd volgde."""
    result = []
    for word in words:
        raw = word["word"]
        value = raw.strip()
        if not value:
            continue
        start = round(word["start"] * 1000)
        end = max(round(word["end"] * 1000), start)
        score = round(float(word.get("probability", 0.0)), 2)
        if result and not raw.startswith(" "):
            previous = result[-1]
            previous.text += value
            previous.end = max(previous.end, end)
            previous.score = min(previous.score, score)
            continue
        result.append(Word(value, start, end, score))
    return result


def from_pieces(pieces, language, speaker_label, engine=None, tracks=None, source=None):
    """Uit de uitkomst van de herkenning: `pieces` is een lijst van (sprekernummer vanaf 0, Whisper-woorden).
    `speaker_label` is het woord voor een spreker in de taal van de app ("Spreker" of "Speaker").

    Het segment loopt van het eerste tot het laatste Whisper-woord, ook als een woord leeg bleek: zo is het
    hetzelfde als wat er tot nu toe naar Iconik ging."""
    numbers = sorted({number for number, _ in pieces})
    transcript = Transcript(
        language=language,
        speakers=[Speaker(str(n + 1), f"{speaker_label} {n + 1}") for n in numbers],
        engine=dict(engine or {}), tracks=list(tracks or []), source=dict(source or {}))
    for number, words in pieces:
        # Een blok heeft één taal: op een taalwissel (een woord met "language", languages.py) in tweeën.
        for part in _by_language(words):
            code = part[0].get("language") or ""
            start = round(part[0]["start"] * 1000)
            end = max(round(part[-1]["end"] * 1000), start)
            transcript.segments.append(Segment(start, end, str(number + 1), words_from_whisper(part),
                                               language="" if code == language else code))
    return transcript


def _by_language(words):
    """Opeenvolgende Whisper-woorden met dezelfde taal; een stuk zonder spatie ervoor blijft bij zijn woord."""
    parts = []
    for word in words:
        code = word.get("language") or ""
        if parts and ((parts[-1][0].get("language") or "") == code or not word["word"].startswith(" ")):
            parts[-1].append(word)
        else:
            parts.append([word])
    return parts


def tracks_from_infos(infos):
    """De sporen zoals de sporenanalyse ze aan het venster meldt (track_info in transcribe.py)."""
    return [Track(int(i["n"]), str(i.get("note") or ""), bool(i.get("used")), i.get("db")) for i in infos or []]


# --- Iconik ---

def _speaker_index(transcript):
    """Iconik telt sprekers als getallen vanaf 0, in de volgorde van transcript.speakers."""
    return {speaker.id: index for index, speaker in enumerate(transcript.speakers)}


def to_iconik(transcript, transcription_id, version_id):
    """(properties, segmenten) voor de transcription-API van Iconik. Zonder de velden die alleen de app zet
    (engine_info): die vult de schrijvende kant aan."""
    index = _speaker_index(transcript)
    properties = {
        "language": transcript.language,
        "speaker_labels": {str(index[s.id]): s.name for s in transcript.speakers},
    }
    segments = []
    for segment in transcript.segments:
        words = [{"value": w.text,
                  "start_ms": max(w.start - segment.start, 0),
                  "end_ms": max(w.end - segment.start, max(w.start - segment.start, 0)),
                  "score": w.score} for w in segment.words]
        segments.append({
            "segment_type": "TRANSCRIPTION",
            "transcription_id": transcription_id,
            "version_id": version_id,
            "time_start_milliseconds": segment.start,
            "time_end_milliseconds": segment.end,
            "segment_text": segment.display_text() if segment.text else " ".join(w["value"] for w in words),
            "transcription": {"speaker": index.get(segment.speaker, 0), "words": words},
        })
    return properties, segments


def from_iconik(properties, segments, source=None):
    """Een transcript uit Iconik terug naar het model, bijvoorbeeld om het in de editor te openen.
    Velden die Iconik zelf toevoegt (id's, datums) worden genegeerd; onbekende sprekers krijgen een naam."""
    labels = {str(k): v for k, v in ((properties or {}).get("speaker_labels") or {}).items()}
    rows = sorted(segments or [], key=lambda s: (s.get("time_start_milliseconds") or 0, s.get("time_end_milliseconds") or 0))
    used = sorted({int((s.get("transcription") or {}).get("speaker") or 0) for s in rows} | {int(k) for k in labels if k.isdigit()})
    transcript = Transcript(
        language=(properties or {}).get("language") or "",
        speakers=[Speaker(str(n + 1), labels.get(str(n), f"Speaker {n + 1}")) for n in used],
        engine=dict((properties or {}).get("engine_info") or {}), source=dict(source or {}))
    for row in rows:
        start = int(row.get("time_start_milliseconds") or 0)
        end = max(int(row.get("time_end_milliseconds") or start), start)
        info = row.get("transcription") or {}
        words = [Word(str(w.get("value", "")), start + int(w.get("start_ms") or 0),
                      start + int(w.get("end_ms") or w.get("start_ms") or 0), float(w.get("score") or 0.0))
                 for w in info.get("words") or []]
        text = row.get("segment_text") or ""
        segment = Segment(start, end, str(int(info.get("speaker") or 0) + 1), words)
        if text != " ".join(w.text for w in words):
            segment.text = text    # tekst die iemand anders aanpaste dan de woorden: die gaat voor
        transcript.segments.append(segment)
    return transcript


# --- bestand ---

def to_dict(transcript):
    return {
        "format": FORMAT, "version": VERSION, "minor": MINOR,
        "language": transcript.language,
        "engine": transcript.engine, "source": transcript.source,
        **({"translation": transcript.translation} if transcript.translation else {}),
        "speakers": [{"id": s.id, "name": s.name} for s in transcript.speakers],
        "tracks": [{"number": t.number, "label": t.label, "used": t.used, "db": t.db} for t in transcript.tracks],
        "segments": [{"start": s.start, "end": s.end, "speaker": s.speaker,
                      **({"text": s.text} if s.text else {}),
                      **({"language": s.language} if s.language else {}),
                      **({"origin": s.origin} if s.origin else {}),
                      **({"approved": False} if not s.approved else {}),
                      **({"unlinked": True} if s.unlinked else {}),
                      **({"source_text": s.source_text} if s.source_text else {}),
                      "words": [[w.text, w.start, w.end, w.score] for w in s.words]} for s in transcript.segments],
    }


def from_dict(data):
    if data.get("format") != FORMAT:
        raise ValueError("Geen Local Transcribe-transcript")
    if int(data.get("version") or 0) > VERSION:
        raise ValueError(f"Transcript in een nieuwere versie van het formaat ({data.get('version')})")
    return Transcript(
        language=data.get("language") or "",
        engine=dict(data.get("engine") or {}), source=dict(data.get("source") or {}),
        translation=dict(data.get("translation") or {}),
        speakers=[Speaker(str(s["id"]), str(s["name"])) for s in data.get("speakers") or []],
        tracks=[Track(int(t["number"]), str(t.get("label") or ""), bool(t.get("used")), t.get("db")) for t in data.get("tracks") or []],
        segments=[Segment(int(s["start"]), int(s["end"]), str(s["speaker"]),
                          [Word(str(w[0]), int(w[1]), int(w[2]), float(w[3])) for w in s.get("words") or []],
                          str(s.get("text") or ""), str(s.get("language") or ""),
                          str(s.get("origin") or "") if s.get("origin") in ORIGINS else "",
                          s.get("approved") is not False, s.get("unlinked") is True,
                          str(s.get("source_text") or "")) for s in data.get("segments") or []],
    )


# --- taalversies (minor 3) ---
# Een taalversie is een volledig transcript in één taal: wat al in die taal gezegd is staat er zoals gesproken
# (met de echte woordtijden), de rest is vertaald of zelf getypt. Elk blok hoort bij een gesproken blok met
# dezelfde tijden (gekoppeld), tenzij iemand het losmaakte (unlinked).

def segment_language(transcript, segment):
    return segment.language or transcript.language


def spread_words(text, start, end):
    """Woorden zonder echte tijden (een vertaling): de duur van het blok naar verhouding van de lengte verdeeld,
    zodat lezers die per woord werken gewoon blijven werken. Score 0: niet herkend, wel tekst."""
    parts = str(text or "").split()
    if not parts:
        return []
    total = sum(len(p) + 1 for p in parts)
    span, at, words = max(end - start, 0), 0, []
    for part in parts:
        begin = start + span * at // total
        at += len(part) + 1
        words.append(Word(part, begin, max(start + span * at // total, begin), 0.0))
    return words


def _spoken_copy(spoken, segment):
    return Segment(segment.start, segment.end, segment.speaker, [Word(w.text, w.start, w.end, w.score) for w in segment.words],
                   segment.text, "", "spoken", True, False, "")


def _proposal(segment, text=""):
    """Een leeg of gevuld voorstel bij een gesproken blok in een andere taal."""
    return Segment(segment.start, segment.end, segment.speaker, spread_words(text, segment.start, segment.end),
                   "", "", "translated", False, False, segment.display_text())


def language_version(spoken, language, of="", model="", revision=""):
    """Het begin van een taalversie: gesproken blokken in `language` zoals ze zijn, de andere als lege voorstellen."""
    version = Transcript(language=language, speakers=list(spoken.speakers), tracks=list(spoken.tracks),
                         engine={"name": TRANSLATION_ENGINE}, source=dict(spoken.source),
                         translation={"of": of, **({"model": model} if model else {}), **({"revision": revision} if revision else {})})
    for segment in spoken.segments:
        if segment_language(spoken, segment) == language:
            version.segments.append(_spoken_copy(spoken, segment))
        else:
            version.segments.append(_proposal(segment))
    return version


def sync(version, spoken):
    """Brengt een taalversie in lijn met het gesproken transcript zoals het nu is. Een gekoppeld blok volgt het
    gesproken blok met dezelfde tijden; een gesproken blok zonder tegenhanger krijgt een leeg voorstel (of komt
    er zo in als het in deze taal is). Een vertaling waarvan het gesproken blok weg is (gesplitst, verschoven)
    gaat niet verloren: die blijft staan als losgekoppeld blok. Geeft de nieuwe versie."""
    by_time = {}
    for segment in version.segments:
        by_time.setdefault((segment.start, segment.end), []).append(segment)
    used, result = set(), []
    for segment in spoken.segments:
        own = [s for s in by_time.get((segment.start, segment.end), []) if not s.unlinked]
        in_language = segment_language(spoken, segment) == version.language
        if own:
            kept = own[0]
            used.add(id(kept))
            if in_language and kept.origin in ("", "spoken"):
                kept = _spoken_copy(spoken, segment)
            kept.speaker = segment.speaker
            result.append(kept)
        else:
            result.append(_spoken_copy(spoken, segment) if in_language else _proposal(segment))
    for segment in version.segments:
        if id(segment) in used:
            continue
        if segment.unlinked or (segment.display_text().strip() and segment.origin != "spoken"):
            segment.unlinked = True
            result.append(segment)
    result.sort(key=lambda s: (s.start, s.end))
    version.segments = result
    version.speakers = list(spoken.speakers)
    return version


def changed_sources(version, spoken):
    """De indexen van vertaalde blokken waarvan de gesproken tekst sinds het vertalen veranderde
    ("origineel gewijzigd")."""
    now = {(s.start, s.end): s.display_text() for s in spoken.segments}
    return [i for i, s in enumerate(version.segments)
            if s.origin in ("translated", "typed") and s.source_text and not s.unlinked
            and now.get((s.start, s.end)) not in (None, s.source_text)]


def open_proposals(version):
    """Hoeveel voorstellen nog niet bekeken zijn (de teller in Refine)."""
    return sum(1 for s in version.segments if not s.approved)
