"""Eén opdracht van begin tot eind: asset openen, audio lezen, transcriberen, sprekers, filters, wegschrijven.
Ook de commandoregel (transcribe.py <asset_id>).
"""
import argparse
import json
import os
import sys
from pathlib import Path
import transcript as tmodel

import base
from base import (  # noqa: F401
    ENGINE_NAME, L, LISTENER, SAMPLE_RATE, _local, fail, load_config, memory_report, print, tell,
)
import connectors
import items
from items import save_transcript  # noqa: F401
from iconik_api import make_client  # noqa: F401
from audio import load_audio_tracks, save_waves  # noqa: F401
from speakers import (  # noqa: F401
    diarize, empty_gpu_cache, make_voiceprint, refine_speakers, speaker_at, speaker_from_tracks, speaker_model_available, release_speaker_model,
)
from filters import (  # noqa: F401
    MIN_CONFIDENCE, MIN_WORDS_OTHER_LANGUAGE, drop_repeats, expected_languages, is_hallucination, split_sentences,
)
import engine as engines
import filters
import languages
import proxy
import refine
import vocabulary


def main():
    parser = argparse.ArgumentParser(description="Whisper-transcript naar Iconik.")
    parser.add_argument("asset_id")
    parser.add_argument("--model", default=engines.get().DEFAULT_MODEL)
    parser.add_argument("--language", default="auto", help="Taalcode zoals nl of en; auto herkent de taal.")
    parser.add_argument("--mount", help="Lokaal pad van de storage, eenmalig, zonder het te onthouden.")
    parser.add_argument("--ask-mount", action="store_true",
                        help="Opnieuw vragen waar de storage op deze Mac staat.")
    parser.add_argument("--push", action="store_true", help="Schrijf het transcript naar Iconik.")
    parser.add_argument("--replace", action="store_true",
                        help="Vervang een eerder transcript van dit script.")
    parser.add_argument("--speakers", type=int, help="Aantal sprekers, als je dat weet.")
    parser.add_argument("--no-speakers", action="store_true", help="Sprekerherkenning overslaan.")
    parser.add_argument("--track", type=int, help="Nummer van het audiospoor (1, 2, ...).")
    parser.add_argument("--no-voice-check", action="store_true",
                        help="Stemcontrole per zin overslaan.")
    parser.add_argument("--out", default="/tmp/whisper-test", help="Map voor de proefoutput.")
    args = parser.parse_args()

    iconik = make_client()
    if iconik is None:
        fail("Niet ingelogd. Log in via de app, of zet ICONIK_APP_ID en ICONIK_TOKEN (source ~/.iconik-env).")
    print("Iconik:  " + ("ingelogd als gebruiker" if iconik.uses_login else "persoonlijk token"))
    connectors.start_all()

    hf_token = os.environ.get("HF_TOKEN")
    if not args.no_speakers and not speaker_model_available(hf_token):
        fail("Geen sprekermodel: de lokale kopie ontbreekt en er is geen HF_TOKEN. Gebruik --no-speakers om zonder te draaien.")

    process_asset(args, hf_token)


def item_of(args):
    """Het item van deze opdracht: wat de app meegeeft, of (de commandoregel) het asset in de enige Iconik."""
    return getattr(args, "item", None) or items.iconik(args.asset_id)


class AskProxy(Exception):
    """Het origineel is hier niet te vinden, maar de bron heeft een proxy: iemand moet kiezen. De tekst is waarom het
    origineel er niet is; `offer` is wat de proxy is: {"channels" (0 is een mix), "size"}."""

    def __init__(self, reason, offer):
        super().__init__(reason)
        self.offer = offer


def _proxies(source, item):
    return connectors.call(source, "proxies", key=items.key(item)) if connectors.can(source, "proxy") else []


def find_original(args, source, info, interactive):
    """Het pad van het origineel. Met `offer_proxy` (een opdracht die iemand zelf startte) opent er geen mapvenster als
    het er niet is, maar gaat de vraag met de proxy erbij naar de opdrachtenlijst (AskProxy)."""
    def find(may_ask):
        return Path(connectors.call(source, "find_media", info=info, mount=args.mount,
                                    ask_mount=bool(getattr(args, "ask_mount", False)), interactive=may_ask)[0])
    if not getattr(args, "offer_proxy", False):
        return find(bool(interactive))
    try:
        return find(False)
    except (base.NeedsFolder, base.Problem) as error:
        if getattr(error, "skip", False):   # geen audio of video op dit asset: dan helpt een proxy ook niet
            raise
        try:
            found = proxy.best(_proxies(source, item_of(args)))
        except Exception as trouble:
            found = None
            print(f"Proxy:   opvragen lukte niet ({type(trouble).__name__})")
        if found is None:
            if interactive and isinstance(error, base.NeedsFolder):
                return find(True)
            raise
        reason = str(error)
        if isinstance(error, base.NeedsFolder):
            reason = L(f"De map van ISG {error} is op deze Mac nog niet ingesteld.",
                       f"The folder of ISG {error} is not set on this Mac yet.")
        raise AskProxy(reason, {"channels": found["channels"] if found["multichannel"] else 0, "size": found["size"]}) from None


def fetch_proxy(args, source):
    """Haalt de hele proxy op om op te transcriberen: (proxy.Proxy, "tracks" of "mix"). Sluiten doet de aanroeper."""
    item = item_of(args)
    tell("stage", name="proxy")
    opened = None
    try:
        found = proxy.best(_proxies(source, item))
        if found is None:
            fail(L("Iconik heeft geen proxy van dit asset.", "Iconik has no proxy of this asset."))
        print(f"Bestand: proxy uit Iconik, {found['size'] / 1e6:.0f} MB, "
              + (f"{found['channels']} kanalen" if found["multichannel"] else "een mix"))
        opened = proxy.open_item(item, found, lambda: _proxies(source, item))
        opened.need_all(lambda fraction: tell("progress", fraction=fraction))
        if refine.keep_proxies(item) and proxy.room(opened.size):
            proxy.keep(item, opened, found)
        return opened, "tracks" if found["multichannel"] else "mix"
    except BaseException as error:
        if opened is not None:
            opened.close()
        if isinstance(error, proxy.ProxyError):
            fail(str(error))
        raise


def prepare_asset(args, on_info=None, interactive=True):
    """Alles voor de GPU: controles bij de bron (de connector van het item), het bestand vinden en de audio lezen.
    Kan vooruit draaien terwijl een andere opdracht transcribeert."""
    source = items.source(item_of(args))
    info = connectors.call(source, "open", key=items.key(item_of(args)), push=bool(args.push), replace=bool(args.replace))
    asset, version_id, own = info["asset"], info["version_id"], info["own"]
    if info.get("write_existing"):
        # Deze Mac heeft het transcript al (een kopie elders, of een nieuwe plek): alleen neerzetten.
        if on_info:
            on_info(asset.get("title"), None)
        return {"asset": asset, "version_id": version_id, "own": own, "info": info, "write_existing": True}
    opened, made_on = None, ""
    if getattr(args, "use_proxy", False):
        opened, made_on = fetch_proxy(args, source)
        path = opened.path
    else:
        try:
            path = find_original(args, source, info, interactive)
        except AskProxy:
            if on_info:
                on_info(asset.get("title"), None)   # de vraag in de lijst hoort bij een titel, niet bij een ID
            raise
        print(f"Bestand: {path}")

    try:
        print(f"Model:   {args.model}")
        model_path = engines.get(getattr(args, "engine", None)).ensure_model(args.model)
        memory_report("begin")
        tell("stage", name="audio")
        _local.tracks, _local.peaks = None, {}
        samples, microphones = load_audio_tracks(path, getattr(args, "track", None))
        tracks, peaks = getattr(_local, "tracks", None) or [], _local.peaks
    finally:
        _local.peaks = None
        if opened is not None:
            opened.close()
    print(f"Audio:   {len(samples) / SAMPLE_RATE:.0f} seconden")
    memory_report("audio")
    if on_info:
        on_info(asset.get("title"), len(samples) / SAMPLE_RATE)
    return {"asset": asset, "version_id": version_id, "own": own, "info": info,
            # Nooit het pad van de tijdelijke proxy: dit is waar Refine en de exports het origineel zoeken.
            "media_path": "" if made_on else str(path), "proxy": made_on, "tracks": tracks, "peaks": peaks,
            "samples": samples, "microphones": microphones, "model_path": model_path}


def nothing_written(args, own):
    """Eén slechte run (verkeerd spoor, kapotte audio, muziek) mag een eerder goed transcript niet kosten:
    dat blijft staan. Tot 0.3.6 werd het bij te weinig zekerheid verwijderd."""
    if args.push and args.replace and own:
        return L("Het eerdere transcript is behouden.", "The earlier transcript was kept.")
    return L("Er is niets naar Iconik geschreven.", "Nothing was written to Iconik.")


def process_asset(args, hf_token, on_info=None, prepared=None):
    """Transcribeert een asset. `args` heeft de velden van de opties hierboven.
    Geeft een korte samenvatting terug; gooit Problem bij een fout.
    `on_info(titel, seconden)` wordt aangeroepen zodra die bekend zijn.
    `prepared` is de uitkomst van prepare_asset als die al vooruit gelezen is."""
    if prepared is None:
        prepared = prepare_asset(args, on_info)
    else:
        memory_report("audio (vooruit gelezen)")
    if prepared.get("write_existing"):
        return write_existing(args, prepared)
    asset, version_id, own = prepared["asset"], prepared["version_id"], prepared["own"]
    samples, microphones = prepared["samples"], prepared["microphones"]
    model_path = prepared.get("model_path") or args.model  # een lokaal pad: laden raakt het netwerk niet
    print("Transcriberen...")
    tell("stage", name="transcriberen")
    engine = engines.get(getattr(args, "engine", None))
    quiet = []   # bij het opnieuw doen van stukken in een andere taal begint de balk niet weer bij nul

    def on_progress(fraction):
        base.check_stop()             # ook bij het opnieuw doen
        if not quiet:
            tell("progress", fraction=fraction)
    engine.start(on_progress if LISTENER else None)

    language = args.language
    if not language or language == "auto":
        try:
            language, certainty = engine.detect_language(samples, model_path)
            print(f"Taal:    {language} (herkend, {certainty:.0%})")
        except Exception as error:
            language = None  # dan bepaalt Whisper het zelf op het begin van de opname
            print(f"Taal:    herkennen lukte niet ({type(error).__name__}: {error}), Whisper kiest zelf")
    else:
        print(f"Taal:    {language} (ingesteld)")
    memory_report("taal")

    result = engine.transcribe(samples, model_path, language)
    quiet.append(True)
    try:
        result = filters.redo_loops(result, samples, engine, model_path, language)
    except Exception as error:   # dan het gewone resultaat; de filters hieronder doen wat ze kunnen
        print(f"Lus:     opnieuw lukte niet ({type(error).__name__}: {error})")
    try:
        result = filters.fill_gaps(result, samples, engine, model_path, language)
    except Exception as error:   # dan zoals Whisper het las
        print(f"Gat:     opnieuw lukte niet ({type(error).__name__}: {error})")
    if language and (not args.language or args.language == "auto"):
        # Een vast gekozen taal is een bewuste keuze: dan geen taal per zin.
        try:
            result = languages.per_sentence(result, samples, engine, model_path, language)
        except Exception as error:   # dan het gewone resultaat, zoals voor 0.13
            print(f"Talen:   per zin lukte niet ({type(error).__name__}: {error}), één taal voor alles")
    try:
        wanted = refine.NAMES.names()
    except Exception as error:   # de lijst is niet te lezen: dan zonder namen
        wanted = []
        print(f"Namen:   lijst niet te lezen ({type(error).__name__}: {error})")
    if wanted:
        try:
            result = languages.with_names(result, samples, engine, model_path, language, wanted)
        except Exception as error:   # dan zoals Whisper het eerst hoorde
            print(f"Namen:   opnieuw met namen lukte niet ({type(error).__name__}: {error})")
    glued = filters.join_hyphens(result["segments"])
    if glued:
        print(f"Koppeltekens: {glued} samenstellingen aan elkaar gezet")
    memory_report("transcriberen")
    engine.clear_working_memory()  # het model blijft geladen, het losse werkgeheugen gaat terug voor de sprekerherkenning

    language = language or result.get("language") or "nl"
    tell("language", code=language)

    turns = None
    if not args.no_speakers:
        print("Sprekers herkennen...")
        tell("stage", name="sprekers")
        turns = diarize(samples, hf_token, args.speakers)
        memory_report("sprekers")

    kept, dropped = [], []
    for segment in result["segments"]:
        reason = is_hallucination(segment, turns, segment.get("language") or language)
        if reason:
            dropped.append((segment, reason))
        else:
            kept.append(segment)

    print(f"\nSegmenten: {len(kept)} behouden, {len(dropped)} weggefilterd")
    empty = sum(1 for _, reason in dropped if reason == "geen woorden")
    if empty:
        print(f"  waarvan {empty} lege segmenten")
    for segment, reason in dropped:
        if reason != "geen woorden":
            print(f"  weg  [{segment['start']:7.2f}s] {segment['text'].strip()!r}  ({reason})")

    # Meting: hoe zeker is Whisper van de tekst? Verzonnen tekst scoort laag.
    scores = [w.get("probability", 0.0) for s in kept for w in s.get("words") or []]
    if scores:
        ordered = sorted(scores)
        low = sum(1 for p in scores if p < 0.5) / len(scores)
        print(f"Zekerheid: gemiddeld {sum(scores) / len(scores):.2f}, "
              f"mediaan {ordered[len(ordered) // 2]:.2f}, "
              f"{low:.0%} van {len(scores)} woorden onder 0.50")
        if sum(scores) / len(scores) < MIN_CONFIDENCE:
            for s in kept[:5]:
                print(f"  [{s['start']:7.2f}s] {s['text'].strip()[:70]}")
            note = nothing_written(args, own)
            mean = sum(scores) / len(scores)
            fail(L(f"Geen verstaanbare spraak (zekerheid {mean:.2f}, grens {MIN_CONFIDENCE}). {note}",
                   f"No intelligible speech (confidence {mean:.2f}, threshold {MIN_CONFIDENCE}). {note}"), skip=True)
    if not kept:
        fail(L("Geen spraak gevonden, er is niets om te pushen.", "No speech found, nothing to send."), skip=True)

    # Muziek zonder spraak wordt soms als een andere taal herkend, met één verzonnen regel (gezien:
    # Nederlandse spots met muziek als Russisch). Een paar woorden in een onverwachte taal: overslaan.
    # Een echt anderstalig item heeft meer tekst. Een vast gekozen taal is een bewuste keuze: dan niet.
    words = sum(len(s.get("words") or []) for s in kept)
    expected = expected_languages()
    if (not args.language or args.language == "auto") and language not in expected and words < MIN_WORDS_OTHER_LANGUAGE:
        note = nothing_written(args, own)
        fail(L(f"Geen verstaanbare spraak: {words} woorden herkend als {language}, verwacht {', '.join(expected)}. {note}",
               f"No intelligible speech: {words} words recognised as {language}, expected {', '.join(expected)}. {note}"),
             skip=True)

    # Stukken: (spreker van pyannote of None, woorden)
    if microphones and not args.no_speakers:
        pieces, previous = [], None
        for segment in kept:
            for words in split_sentences(segment["words"]):
                previous = speaker_from_tracks(words, microphones, previous)
                pieces.append((previous, words))
        print("Sprekers: afgelezen uit de sporen")
    elif not turns:
        if turns is not None:
            print(L("Geen sprekers gevonden, alles onder Spreker 1.", "No speakers found, everything under Speaker 1."))
        pieces = [(None, s["words"]) for s in kept]
    else:
        pieces = []
        for segment in kept:
            for words in split_sentences(segment["words"]):
                pieces.append((speaker_at(words[0]["start"], words[-1]["end"], turns), words))
        if not args.no_voice_check:
            pieces, note = refine_speakers(pieces, turns, make_voiceprint(samples))
            empty_gpu_cache()
            print(f"Stemcontrole: {note}")
            memory_report("stemcontrole")

    torch = sys.modules.get("torch")
    if torch is not None and torch.backends.mps.is_available():
        torch.mps.empty_cache()

    pieces, repeated = drop_repeats(pieces)
    if repeated:
        print(f"Herhalingen: {repeated} regels weggehaald uit lussen van dezelfde zin")

    # Sprekers nummeren op volgorde van eerste optreden.
    numbers = {}
    for speaker, _ in pieces:
        numbers.setdefault(speaker, len(numbers))
    pieces = [(numbers[speaker], words) for speaker, words in pieces]
    print(f"Sprekers: {len(numbers)}, stukken: {len(pieces)}")

    engine_info = engine.info(args.model)
    # Het transcript in het eigen model; de payload voor Iconik komt daaruit. De sporen en de vaste
    # modelrevisie staan alleen in het model: Iconik kent er geen velden voor.
    doc = tmodel.from_pieces(
        pieces, language, L("Spreker", "Speaker"),
        engine=dict(engine_info, revision=engine.revision(args.model)),
        tracks=tmodel.tracks_from_infos(prepared.get("tracks")),
        source={"connector": connectors.kind_of(items.source(item_of(args))), "item": item_of(args),
                "asset_id": args.asset_id, "version_id": version_id,
                "title": asset.get("title") or "", "media": prepared.get("media_path") or "",
                **({"proxy": prepared["proxy"]} if prepared.get("proxy") else {})})
    raw = apply_word_list(doc)
    properties = dict(tmodel.to_iconik(doc, "", version_id)[0], engine_info=engine_info)

    if not args.push:
        segments = tmodel.to_iconik(doc, "<transcription_id>", version_id)[1]
        out_dir = Path(args.out)
        out_dir.mkdir(parents=True, exist_ok=True)
        out_file = out_dir / f"{args.asset_id}.iconik.json"
        out_file.write_text(json.dumps(
            {"properties": properties, "segments": segments}, ensure_ascii=False, indent=2
        ))
        (out_dir / f"{args.asset_id}.transcript.json").write_text(
            json.dumps(tmodel.to_dict(doc), ensure_ascii=False, indent=2))
        print()
        for segment in segments[:25]:
            seconds = segment["time_start_milliseconds"] / 1000
            number = segment["transcription"]["speaker"] + 1
            print(f"  {seconds:7.2f}s  {L('Spreker', 'Speaker')} {number}  {segment['segment_text']}")
        if len(segments) > 25:
            print(f"  ... en nog {len(segments) - 25} stukken")
        print("\nProefrun klaar, niets naar Iconik geschreven.")
        print(f"Volledige payload: {out_file}")
        return {"title": asset.get("title"), "segments": len(segments),
                "speakers": len(numbers), "pushed": False, "language": language}

    tell("stage", name="schrijven")
    info = prepared.get("info") or {"asset_id": args.asset_id, "version_id": version_id,
                                    "title": asset.get("title") or "", "own": own}
    try:
        result = connectors.call(items.source(item_of(args)), "write", info=info, doc=tmodel.to_dict(doc),
                                 engine_info=engine_info, from_queue=bool(getattr(args, "from_queue", False)))
    except base.Problem as problem:
        if getattr(problem, "place", False):
            # Kon niet schrijven (alleen-lezen, geen rechten): het transcript op deze Mac bewaren, zodat een andere
            # plek kiezen het alleen nog wegschrijft, zonder opnieuw te transcriberen (stap 6d).
            save_transcript(doc, item_of(args))
            keep_raw(item_of(args), raw, doc)
            save_waves(item_of(args), prepared.get("peaks"))
        raise
    transcription_id, written = result["id"], result["segments"]
    print(f"\nKlaar. Transcript {transcription_id} weggeschreven.")
    doc.source["transcription_id"] = transcription_id
    save_transcript(doc, item_of(args))
    keep_raw(item_of(args), raw, doc)
    save_waves(item_of(args), prepared.get("peaks"))
    return {"title": asset.get("title"), "segments": written,
            "speakers": len(numbers), "pushed": True, "language": language}


def apply_word_list(doc):
    """De correctielijst (Instellingen › Woorden) op het nieuwe transcript, na de filters en voor het wegschrijven.
    Het aantal vervangingen komt in engine.replacements. Geeft het rauwe transcript als er iets veranderde (om als
    origineel te bewaren), anders None. Een lijst die niet te lezen is laat het transcript zoals het is."""
    try:
        rules = refine.WORDS.rules()
    except Exception as error:
        print(f"Correctielijst niet te lezen: {error}")
        return None
    if not rules:
        return None
    raw = tmodel.from_dict(tmodel.to_dict(doc))
    count = vocabulary.apply(doc, rules)
    if not count:
        return None
    doc.engine["replacements"] = count
    print(f"Correctielijst: {count} woord(en) vervangen")
    return raw


def keep_raw(item, raw, doc):
    """Het rauwe transcript als origineel, met dezelfde bron als de kopie op deze Mac."""
    if raw is not None:
        raw.source = dict(doc.source)
        raw.engine.pop("replacements", None)
        refine.keep_original(item, raw)


def write_existing(args, prepared):
    """Zet het transcript dat deze Mac al heeft bij de bron neer, zonder opnieuw te transcriberen."""
    item = item_of(args)
    try:
        doc = tmodel.from_dict(json.loads(items.path(base.TRANSCRIPTS_DIR, item, ".json").read_text()))
    except (OSError, ValueError, KeyError, TypeError):
        fail(L("Het transcript op deze Mac is niet te lezen.", "The transcript on this Mac cannot be read."))
    engine_info = {"name": base.REFINED_ENGINE if doc.source.get("refined") else (doc.engine.get("name") or ENGINE_NAME),
                   "version": doc.engine.get("version") or ""}
    tell("stage", name="schrijven")
    result = connectors.call(items.source(item), "write", info=prepared["info"], doc=tmodel.to_dict(doc),
                             engine_info=engine_info, from_queue=False)
    print("Bestaand transcript neergezet, niet opnieuw getranscribeerd.")
    title = prepared["asset"].get("title")
    return {"title": title, "segments": result["segments"], "speakers": len(doc.speakers), "pushed": True,
            "language": doc.language, "written_only": True}


def release_models():
    """Geeft het geheugen van de modellen vrij. Een volgende opdracht laadt ze opnieuw."""
    import gc
    release_speaker_model()
    for engine in engines.ENGINES.values():
        engine.release()
    gc.collect()
    for engine in engines.ENGINES.values():
        engine.clear_working_memory()
    empty_gpu_cache()
