"""Taal per zin (languages.py): de taal kiezen, afwijkende stukken opnieuw, per zin terugzetten zonder spraak te
verliezen, en het blok met een eigen taal in het transcript en in Premiere. Met een nagemaakte engine.

Draaien: uv run --no-project --with pynacl --with requests --with numpy --with huggingface_hub python -B tests/test_languages.py
"""
import sys
import tempfile
import types
from pathlib import Path

import numpy as np

sys.path.insert(0, "app")
_kr = types.ModuleType("keyring")
_kr.get_password = lambda *a: None
_kr.set_password = lambda *a: None
_kr.delete_password = lambda *a: None
sys.modules["keyring"] = _kr
for name in ("mlx", "mlx_whisper", "torch", "webview"):
    if name not in sys.modules:
        try:
            __import__(name)
        except Exception:
            sys.modules[name] = types.ModuleType(name)
import transcribe  # noqa: E402

transcribe.L = lambda nl, en: nl
transcribe.print = lambda *a, **k: None
tmp = Path(tempfile.mkdtemp())
transcribe.CONFIG_PATH = tmp / "support" / "config.json"

import languages  # noqa: E402
import premiere  # noqa: E402
import settings  # noqa: E402
import transcript as model  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    fails += not cond
    print(("OK   " if cond else "FOUT ") + name + (f"  [{detail}]" if detail and not cond else ""))


def w(text, start, end, p=0.9):
    return {"word": text, "start": start, "end": end, "probability": p}


RATE = 16000


class Engine:
    """Engels van 5 tot 12 s; daar geeft 'transcribe' met en echte Engelse woorden terug."""

    def __init__(self, english=(5.0, 12.0), redo=None):
        self.english, self.redo, self.calls, self.spans = english, redo, [], None

    def detect_languages(self, samples, model_, spans, candidates):
        self.spans = spans
        found = []
        for start, end in spans:
            middle = (start + end) / 2
            inside = self.english[0] <= middle <= self.english[1]
            found.append(("en", 0.95) if inside else ("nl", 0.97))
        return found

    def transcribe(self, samples, model_, language, prompt=None):
        self.calls.append((len(samples) / RATE, language))
        if self.redo is not None:
            return self.redo
        return {"segments": [{"words": [w(" Corn", 0.5, 1.2), w(" is", 1.2, 1.5), w(" great.", 1.5, 2.6),
                                        w(" Still", 3.8, 4.6), w(" here.", 4.6, 6.4)]}]}


def result():
    return {"language": "nl", "segments": [
        {"start": 0.0, "end": 3.3, "text": "", "words": [w(" Hallo", 0, 1), w(" daar.", 1, 2.5), w(" Ja.", 3, 3.3)]},
        {"start": 5.2, "end": 11.5, "text": "", "words": [w(" Korn", 5.2, 6), w(" is", 6, 7), w(" goed.", 7, 8),
                                                           w(" Stijl", 8.5, 9.5), w(" hier.", 9.5, 11.5)]},
        {"start": 13.0, "end": 16.0, "text": "", "words": [w(" Terug", 13, 14), w(" in", 14, 15), w(" NL.", 15, 16)]},
    ]}


samples = np.zeros(RATE * 20, np.float32)
settings.put("transcription.expected_languages", ["nl", "en"])

# --- de taal kiezen ---
check("kiezen: zeker genoeg houdt zijn eigen taal, ook kort",
      languages.choose([("nl", 0.9), ("en", 0.99), ("nl", 0.95)], "nl") == ["nl", "en", "nl"])
check("kiezen: twijfel tussen twee zekere Engelse zinnen wordt Engels",
      languages.choose([("en", 0.95), ("nl", 0.4), ("en", 0.9)], "nl") == ["en", "en", "en"])
check("kiezen: twijfel met maar aan één kant Engels blijft de taal van de clip",
      languages.choose([("en", 0.95), ("en", 0.4), ("nl", 0.9)], "nl") == ["en", "nl", "nl"])
check("kiezen: twijfel aan het begin blijft de taal van de clip",
      languages.choose([("en", 0.3), ("en", 0.95)], "nl") == ["nl", "en"])
check("kiezen: alles twijfel wordt de taal van de clip", languages.choose([("en", 0.5)], "nl") == ["nl"])
check("reeksen: aaneengesloten zinnen in dezelfde andere taal samen",
      languages.runs_of(["nl", "en", "en", "nl", "en", "de", "de"], "nl") == [("en", [1, 2]), ("en", [4]), ("de", [5, 6])])
sentences = [{"start": 0, "end": 2}, {"start": 4, "end": 6}]
check("plaatsen: de grens ligt halverwege de pauze",
      [len(p) for p in languages.place(sentences, [w(" a", 0.5, 1), w(" b", 2.5, 2.9), w(" c", 3.2, 3.6)])] == [2, 1])

# --- per zin: het Engelse stuk opnieuw ---
engine = Engine()
out = languages.per_sentence(result(), samples, engine, "model", "nl")
check("opnieuw: één stuk, als Engels", [c[1] for c in engine.calls] == ["en"], engine.calls)
check("opnieuw: alleen het stuk met wat ruimte eromheen", abs(engine.calls[0][0] - (11.8 - 4.9)) < 0.01, engine.calls)
check("taal bepalen: met wat geluid rond elke zin", engine.spans[0] == (-0.2, 2.7), engine.spans[:1])
middle = out["segments"][1]
check("opnieuw: de nieuwe woorden op hun plek in de media", middle["words"][0]["start"] == 4.9 + 0.5
      and middle["text"].strip() == "Corn is great. Still here.", middle["text"])
check("opnieuw: het segment krijgt de taal", middle.get("language") == "en")
check("opnieuw: de rest blijft zoals het was", out["segments"][0] == result()["segments"][0]
      and out["segments"][2] == result()["segments"][2])
check("opnieuw: het origineel is niet aangeraakt", "language" not in result()["segments"][1])
run = languages.last_runs[0] if len(languages.last_runs) == 1 else {}
check("meting: de wissel met kans per zin, oude en nieuwe tekst",
      run.get("taal") == "en" and run.get("zekerheid") == [("en", 0.95), ("en", 0.95)]
      and run.get("oud") == "Korn is goed. Stijl hier." and run.get("nieuw") == "Corn is great. Still here.", run)

# --- nooit spraak kwijt: een zin waar de nieuwe ronde niets heeft, blijft ---
half = Engine(redo={"segments": [{"words": [w(" Corn", 0.5, 1.2), w(" is", 1.2, 1.5), w(" great.", 1.5, 2.6)]}]})
out = languages.per_sentence(result(), samples, half, "model", "nl")
texts = [(s["text"].strip(), s.get("language")) for s in out["segments"]]
check("geen verlies: de zin zonder nieuwe woorden houdt de oude tekst, als eigen segment zonder taal",
      texts[1:3] == [("Corn is great.", "en"), ("Stijl hier.", None)] and len(texts) == 4, texts)

# --- geen dubbele zin: Whisper gaf de herhaling geen duur, de nieuwe woorden kwamen bij de zin ervoor ---
twice = result()
twice["segments"][1]["words"] = [w(" Even", 5.2, 7), w(" better.", 7, 9), w(" Even", 8.9, 8.9), w(" better.", 8.9, 8.9),
                                 w(" Kijk", 10, 10.5), w(" nou.", 10.5, 11.5)]
again = Engine(redo={"segments": [{"words": [w(" Even", 0.3, 2.0), w(" better.", 2.0, 4.05), w(" Look", 5.1, 5.6), w(" now.", 5.6, 6.6)]}]})
out = languages.per_sentence(twice, samples, again, "model", "nl")
said = " ".join(s["text"].strip() for s in out["segments"][1:-1])
check("dubbel: de oude zin zonder duur staat er niet nog eens", said == "Even better. Look now.", said)
twice["segments"][1]["words"][2:4] = [w(" Even", 9.2, 9.4), w(" better.", 9.4, 9.6)]
out = languages.per_sentence(twice, samples, again, "model", "nl")
said = " ".join(s["text"].strip() for s in out["segments"][1:-1])
check("dubbel: wie het echt twee keer na elkaar zegt, houdt beide", said == "Even better. Even better. Look now.", said)

# --- de blokken volgen de nieuwe ronde: een zin die Whisper eerst over twee segmenten verdeelde, wordt één ---
split = {"language": "nl", "segments": [
    {"start": 5.2, "end": 6.0, "text": " Korn", "words": [w(" Korn", 5.2, 6)]},
    {"start": 6.0, "end": 8.5, "text": " is goed.", "words": [w(" is", 6, 7), w(" goed.", 7, 8.5)]},
    {"start": 13.0, "end": 16.0, "text": "", "words": [w(" Terug", 13, 14), w(" in", 14, 15), w(" NL.", 15, 16)]}]}
whole = Engine(redo={"segments": [{"words": [w(" Corn", 0.3, 1.0), w(" is", 1.0, 1.8), w(" great.", 1.8, 3.0)]}]})
out = languages.per_sentence(split, samples, whole, "model", "nl")
check("indeling: één segment uit de nieuwe ronde, de rest onaangeroerd",
      [s["text"].strip() for s in out["segments"]] == ["Corn is great.", ""]
      and out["segments"][1] is split["segments"][2] and "_group" not in out["segments"][0]["words"][0],
      [s["text"] for s in out["segments"]])
empty = Engine(redo={"segments": []})
check("geen verlies: niets terug is alles houden", languages.per_sentence(result(), samples, empty, "model", "nl") == result())

# --- te weinig zekere spraak: een los "ja" gaat niet opnieuw ---
short = {"language": "nl", "segments": [
    {"start": 0.0, "end": 2.0, "text": "", "words": [w(" Hallo", 0, 1), w(" daar.", 1, 2)]},
    {"start": 6.0, "end": 6.4, "text": " Ja.", "words": [w(" Ja.", 6, 6.4)]},
    {"start": 13.0, "end": 16.0, "text": "", "words": [w(" Terug", 13, 14), w(" in", 14, 15), w(" NL.", 15, 16)]}]}
brief = Engine()
check("kort: een los ja wordt niet opnieuw gedaan", languages.per_sentence(short, samples, brief, "model", "nl") == short
      and not brief.calls, brief.calls)
check("kort: de meting noemt hem overgeslagen", languages.last_runs and languages.last_runs[0].get("overgeslagen")
      and languages.last_runs[0]["zeker_s"] < languages.MIN_SPEECH, languages.last_runs)

# --- minder dan de helft van de woorden terug: de oude zin blijft ---
thin = Engine(redo={"segments": [{"words": [w(" Corn", 0.5, 1.2), w(" is", 1.2, 1.5), w(" great.", 1.5, 2.6),
                                            w(" Bye.", 4.0, 4.5)]}]})
longer = result()
longer["segments"][1]["words"][3:] = [w(" Stijl", 8.5, 9.5), w(" hier", 9.5, 10.5), w(" nog.", 10.5, 11.5)]
out = languages.per_sentence(longer, samples, thin, "model", "nl")
check("dun: 'Stijl hier nog.' wordt geen 'Bye.'", [s["text"].strip() for s in out["segments"]][1:3]
      == ["Corn is great.", "Stijl hier nog."], [s["text"] for s in out["segments"]])

# --- wanneer het niets doet ---
none = Engine(english=(99, 100))
check("één taal: niets opnieuw en hetzelfde resultaat",
      languages.per_sentence(result(), samples, none, "model", "nl") == result() and not none.calls)
settings.put("transcription.expected_languages", ["nl"])
one = Engine()
check("één te verwachten taal: niets", languages.per_sentence(result(), samples, one, "model", "nl") == result()
      and one.spans is None)
settings.put("transcription.expected_languages", ["nl", "en"])
check("clip in een onverwachte taal: niets", languages.per_sentence(result(), samples, Engine(), "model", "ko") == result())
check("engine zonder detect_languages: niets",
      languages.per_sentence(result(), samples, types.SimpleNamespace(), "model", "nl") == result())

# --- in het transcript: een blok per taal ---
out = languages.per_sentence(result(), samples, Engine(), "model", "nl")
words = [x for s in out["segments"] for x in s["words"]]
doc = model.from_pieces([(0, words)], "nl", "Spreker")
check("transcript: geknipt op elke taalwissel", [s.language for s in doc.segments] == ["", "en", ""],
      [(s.language, s.display_text()) for s in doc.segments])
check("transcript: het Engelse blok", doc.segments[1].display_text() == "Corn is great. Still here.")
data = model.to_dict(doc)
check("transcript: language alleen bij het afwijkende blok",
      [("language" in s) for s in data["segments"]] == [False, True, False] and data["minor"] == model.MINOR >= 2)
check("transcript: heen en terug", model.to_dict(model.from_dict(data)) == data)
glued = model.from_pieces([(0, [w(" Hi", 0, 1), dict(w("ya", 1, 1.2), language="en")])], "nl", "Spreker")
check("transcript: een stuk zonder spatie blijft bij zijn woord", len(glued.segments) == 1
      and glued.segments[0].words[0].text == "Hiya")

# --- Premiere: taal per blok ---
converted = premiere.convert(data)
check("premiere: het Engelse blok is en-us, de rest nl-nl",
      [s["language"] for s in converted["segments"]] == ["nl-nl", "en-us", "nl-nl"] and converted["language"] == "nl-nl")

print("ALLES OK" if not fails else f"{fails} FOUT")
sys.exit(1 if fails else 0)
