"""Opschonen na Whisper (filters.py): koppeltekens in samenstellingen.

Draaien: uv run --no-project --with pynacl --with requests --with numpy --with huggingface_hub python -B tests/test_filters.py
"""
import sys
import types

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

import filters  # noqa: E402

filters.print = lambda *a, **k: None

fails = 0


def check(name, cond, detail=""):
    global fails
    fails += not cond
    print(("OK   " if cond else "FOUT ") + name + (f"  [{detail}]" if detail and not cond else ""))


def segment(*texts):
    words = [{"word": t, "start": i, "end": i + 1, "probability": 0.9} for i, t in enumerate(texts)]
    return {"text": "".join(texts), "words": words, "start": 0, "end": len(texts)}


def joined(segments):
    return "".join(s["text"] for s in segments)


# Gezien in gecontroleerde ondertitels: "IP -adres", "ICT -bedrijf", "Rotterdam -Zuid", "Oud -Limburg".
s = [segment(" Het", " IP", " -adres", " klopt.")]
check("koppelteken: IP -adres wordt IP-adres", filters.join_hyphens(s) == 1 and joined(s) == " Het IP-adres klopt.", joined(s))
check("koppelteken: de woorden zelf ook", [w["word"] for w in s[0]["words"]] == [" Het", " IP", "-adres", " klopt."])

s = [segment(" Rotterdam", " -", "Zuid.")]
filters.join_hyphens(s)
check("koppelteken: los streepje vlak voor het woord", joined(s) == " Rotterdam-Zuid.", joined(s))

s = [segment(" In", " Rotterdam"), segment(" -Zuid", " dus.")]
filters.join_hyphens(s)
check("koppelteken: ook over de grens van een segment", joined(s) == " In Rotterdam-Zuid dus.", joined(s))

s = [segment(" Ja", " -", " nee.")]
check("gedachtestreepje: blijft staan", filters.join_hyphens(s) == 0 and joined(s) == " Ja - nee.", joined(s))

s = [segment(" Zei", " hij.", " -Nee")]
check("na een leesteken: blijft staan", filters.join_hyphens(s) == 0 and joined(s) == " Zei hij. -Nee", joined(s))

s = [segment(" -Nee", " hoor.")]
check("aan het begin: blijft staan", filters.join_hyphens(s) == 0 and joined(s) == " -Nee hoor.", joined(s))

# --- lussen: nog één keer door Whisper, anders weg ---
import numpy as np  # noqa: E402

RATE = filters.SAMPLE_RATE
samples = np.zeros(RATE * 60, np.float32)


def seg(text, start, end, ratio=1.6):
    words = [{"word": " " + t, "start": start, "end": end, "probability": 0.9} for t in text.split()]
    return {"text": " " + text, "words": words, "start": start, "end": end, "compression_ratio": ratio, "temperature": 0.0}


class Engine:
    def __init__(self, answer):
        self.answer, self.calls = answer, []

    def transcribe(self, piece, model, language, prompt=None):
        self.calls.append((len(piece) / RATE, language))
        return self.answer


def looped():
    return {"language": "nl", "segments": [seg("Goedemorgen allemaal.", 0, 10)]
            + [seg("En dat is het.", 20 + i * 0.1, 20 + i * 0.1, 9.0) for i in range(12)]
            + [seg("Tot ziens.", 40, 45)]}


good = Engine({"segments": [seg("Hier speelt de fanfare.", 2, 6, 1.5)]})
out = filters.redo_loops(looped(), samples, good, "model", "nl")
check("lus: het stuk tussen de gewone buren opnieuw", good.calls == [(30.0, "nl")], good.calls)
check("lus: de nieuwe tekst op zijn plek", [s["text"].strip() for s in out["segments"]]
      == ["Goedemorgen allemaal.", "Hier speelt de fanfare.", "Tot ziens."] and out["segments"][1]["start"] == 12
      and out["segments"][1]["words"][0]["start"] == 12, [(s["text"], s["start"]) for s in out["segments"]])

again = Engine({"segments": [seg("La la la la la la la la la.", 0, 20, 12.0)]})
out = filters.redo_loops(looped(), samples, again, "model", "nl")
check("lus: blijft het een lus, dan weg", [s["text"].strip() for s in out["segments"]]
      == ["Goedemorgen allemaal.", "Tot ziens."], [s["text"] for s in out["segments"]])

repeat = Engine({"segments": [seg("Ja dat klopt.", i, i + 1) for i in range(5)]})
out = filters.redo_loops(looped(), samples, repeat, "model", "nl")
check("lus: dezelfde zin steeds weer telt ook als lus", len(out["segments"]) == 2, [s["text"] for s in out["segments"]])

plain = {"language": "nl", "segments": [seg("Gewoon praten.", 0, 3)]}
quiet = Engine({"segments": []})
check("lus: zonder lus niets opnieuw, hetzelfde resultaat",
      filters.redo_loops(plain, samples, quiet, "model", "nl") is plain and not quiet.calls)

# --- gaten: Whisper sloot een venster te vroeg af ---
loud = np.zeros(RATE * 60, np.float32)
loud[RATE * 10: RATE * 34] = 0.1 * np.sin(np.arange(RATE * 24) / 7.0)    # geluid van 10 tot 34 s
cut = {"language": "nl", "segments": [seg("Een van de oudste meesters.", 0, 6.5), seg("Maar het moet nog in dat vat.", 34, 39)]}
english = Engine({"language": "en", "segments": [seg("Over in here is where we age the barrels.", 0, 3),
                                                  seg("The warehouse holds 24,000 barrels.", 3.2, 6.3)]})
out = filters.fill_gaps(cut, loud, english, "model", "nl")
check("gat: alleen het gat met geluid opnieuw (6,5 tot 34 s), het stille einde niet", english.calls == [(27.5, "nl")], english.calls)
check("gat: de nieuwe zinnen op hun plek, tussen de buren", [s["text"].strip() for s in out["segments"]]
      == ["Een van de oudste meesters.", "Over in here is where we age the barrels.", "The warehouse holds 24,000 barrels.",
          "Maar het moet nog in dat vat."] and out["segments"][1]["start"] == 6.5 and out["segments"][1]["words"][0]["start"] == 6.5,
      [(s["text"], s["start"]) for s in out["segments"]])
silent = Engine({"segments": [seg("Bedankt voor het kijken.", 0, 2)]})
check("gat: stilte gaat niet opnieuw door Whisper", filters.fill_gaps(cut, samples, silent, "model", "nl") is cut and not silent.calls)
for name, answer in (("een verzinsel", [seg("Bedankt voor het kijken.", 0, 2)]), ("een lus", [seg("La la la.", 0, 20, 12.0)]),
                     ("gegok (lage woordzekerheid)", [dict(seg("Iets heel vaags hier.", 0, 3), words=[dict(w, probability=0.2) for w in seg("Iets heel vaags hier.", 0, 3)["words"]])]),
                     ("niets", [])):
    engine = Engine({"segments": answer})
    check(f"gat: {name} komt er niet in", filters.fill_gaps(cut, loud, engine, "model", "nl") is cut and engine.calls)
short = {"language": "nl", "segments": [seg("Ja.", 0, 10), seg("Nee.", 13, 60)]}
none = Engine({"segments": []})
check("gat: korter dan 4 s, niets opnieuw", filters.fill_gaps(short, loud, none, "model", "nl") is short and not none.calls)

# --- letters uit een ander schrift ---
check("schrift: Chinees teken in een Nederlandse zin", filters.is_hallucination(seg("Twitter & Master rap很 Batman", 0, 2), None, "nl")
      == "letters uit een ander schrift")
check("schrift: accenten en ø tellen als Latijns", filters.is_hallucination(seg("Café in Bodø, één keer", 0, 2), None, "nl") is None)
check("schrift: in een Japanse clip geldt het niet", filters.foreign_script("こんにちは", "ja") is False)

print("ALLES OK" if not fails else f"{fails} FOUT")
sys.exit(1 if fails else 0)
