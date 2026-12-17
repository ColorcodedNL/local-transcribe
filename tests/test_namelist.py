"""De namenlijst (names.py) en Whisper sturen met namen (languages.with_names): bewaren, samenvoegen met de gedeelde
map, CSV, welke namen op een stuk tekst lijken, en een zin opnieuw met namen die alleen blijft als het beter is.
Met een nagemaakte engine. (tests/test_names.py gaat over de namen van de app zelf.)

Draaien: uv run --no-project --with pynacl --with requests --with numpy --with huggingface_hub python -B tests/test_namelist.py
"""
import json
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
import names  # noqa: E402

languages.print = lambda *a, **k: None

fails = 0


def check(name, cond, detail=""):
    global fails
    fails += not cond
    print(("OK   " if cond else "FOUT ") + name + (f"  [{detail}]" if detail and not cond else ""))


# --- bewaren en samenvoegen ---

folder = {"path": ""}
store = names.Store(tmp / "names.json", lambda: folder["path"], lambda: "Deze Mac")
check("leeg begin", store.names() == [] and store.status == "local")
first = store.save({"name": "  Anna   de Vries ", "note": "presentator"})
check("bewaren maakt spaties gewoon", first is not None and store.names() == ["Anna de Vries"], store.names())
check("lege naam wordt niet bewaard", store.save({"name": "   "}) is None and len(store.names()) == 1)
check("te lange naam wordt niet bewaard", store.save({"name": "x" * 101}) is None)
again = store.save({"name": "anna de vries", "note": "nieuw"})
check("dezelfde naam (hoofdletters) verandert de bestaande", again.id == first.id and len(store.names()) == 1
      and store.entries()[0].note == "nieuw")
check("door wie", store.entries()[0].by == "Deze Mac")
check("verwijderen", store.delete(first.id) and store.names() == [])
check("verwijderen is een grafsteen", len(store.entries()) == 1 and store.entries()[0].deleted)
check("onbekend id verwijdert niets", not store.delete("bestaat-niet"))
store.save({"name": "Anna de Vries", "note": "terug"})
check("terugzetten na verwijderen", store.names() == ["Anna de Vries"])

shared = tmp / "Gedeeld"
shared.mkdir()
(shared / names.SHARED_NAME).write_text(json.dumps({"format": names.FORMAT, "version": 1, "entries": [
    {"id": "andere-mac", "name": "Piet Pieterse", "note": "", "modified": names.now_ms(), "by": "Mac Mini"}]}))
folder["path"] = str(shared)
check("gedeelde map: samengevoegd", sorted(store.names()) == ["Anna de Vries", "Piet Pieterse"] and store.status == "shared",
      store.names())
on_disk = json.loads((shared / names.SHARED_NAME).read_text())
check("gedeelde map: namen van deze Mac staan erin", {e["name"] for e in on_disk["entries"] if not e["deleted"]}
      == {"Anna de Vries", "Piet Pieterse"}, on_disk)
folder["path"] = str(tmp / "weg")
check("map onbereikbaar: lijst van deze Mac blijft", len(store.names()) == 2 and store.status == "offline")
folder["path"] = ""

# Nieuwste wint per id.
old = names.Name("Oud", "", "x", 1, "", False)
new = names.Name("Nieuw", "", "x", 2, "", False)
check("samenvoegen: nieuwste wint", [e.name for e in names.merge([old], [new])] == ["Nieuw"]
      and [e.name for e in names.merge([new], [old])] == ["Nieuw"])

# --- CSV ---

rows, skipped = names.from_csv("\ufeffnaam;notitie\nKees Kok;verslaggever\n;leeg\nBakkerij Smit\n\n")
check("CSV lezen: kopregel, puntkomma, lege naam overgeslagen", [r["name"] for r in rows] == ["Kees Kok", "Bakkerij Smit"]
      and rows[0]["note"] == "verslaggever" and skipped == [3], (rows, skipped))
rows2, _ = names.from_csv("Kees Kok,verslaggever\nJan Jansen,\n")
check("CSV lezen: zonder kopregel, komma", [r["name"] for r in rows2] == ["Kees Kok", "Jan Jansen"], rows2)
check("importeren telt", store.add_many(rows) == (2, 0, 0))
check("nog eens importeren: niets nieuws", store.add_many(rows) == (0, 0, 2))
check("importeren met andere notitie verandert", store.add_many([{"name": "kees kok", "note": "presentator"}]) == (0, 1, 0)
      and len(store.names()) == 4)
text = names.to_csv(store.entries())
check("CSV schrijven", text.splitlines()[0] == "name,note" and len(text.splitlines()) == 5, text)
back, _ = names.from_csv(text)
check("CSV heen en terug", sorted(r["name"] for r in back) == sorted(store.names()))

# --- lijkt een stuk tekst op een naam? ---

wanted = ["Gökmen", "Wendell", "Bijdorp", "Marjen Lamphuis", "Korbeek", "Chiel", "Bergsma", "Anna de Vries", "Waalstad Ziekenhuis", "Bakkerij Smit"]
cases = [
    ("Ik sprak Marjan Lampuis gisteren.", ["Marjen Lamphuis"]),
    ("Volgens Corbeke is dat zo.", ["Korbeek"]),
    ("Giel komt ook.", ["Chiel"]),
    ("Dat zei Bergsmann.", ["Bergsma"]),
    ("Naar het Waalstratsziekenhuis gebracht.", ["Waalstad Ziekenhuis"]),
    ("Marjen Lamphuis staat er al goed.", []),
    ("We willen graag dat het goed gaat.", []),
    ("Ik ga morgen naar de winkel en dan naar huis.", []),
    ("We zijn in openbare archieven gedoken.", []),
    ("Niet wetende dat dat het zaad was.", []),
    ("Dat was medisch centrum Bijen Dorp.", ["Bijdorp"]),
]
for sentence, expected in cases:
    found = names.candidates(sentence.split(), wanted)
    check(f"lijkt op: {sentence}", found == expected, found)
check("te korte naam doet niet mee", names.candidates(["Jan"], ["Jan"]) == [] and names.candidates(["Jen"], ["Jan"]) == [])
check("hooguit 5 namen", len(names.candidates("Anna Anne Annie Anno Anni Anny".split(),
                                              ["Annabel", "Annabol", "Annabil", "Annabul", "Annabal", "Annabyl"])) <= 5)
check("present: hele woorden", names.present(" Ik zag Chiel.", "Chiel") and not names.present(" Chielsma.", "Chiel"))
check("present: spaties en hoofdletters", names.present("MARJEN  LAMPHUIS zei", "Marjen Lamphuis"))

# --- Whisper sturen met namen ---

RATE = 16000


def w(text, start, end, p=0.9):
    return {"word": text, "start": start, "end": end, "probability": p}


class Engine:
    def __init__(self, words):
        self.words, self.calls = words, []

    def transcribe(self, samples, model_, language, prompt=None):
        self.calls.append((len(samples) / RATE, language, prompt))
        return {"segments": [{"words": self.words, "compression_ratio": 1.5}]} if self.words is not None else {"segments": []}


def result():
    return {"language": "nl", "segments": [
        {"start": 0.0, "end": 2.0, "text": "", "words": [w(" Hallo", 0, 1), w(" daar.", 1, 2)]},
        {"start": 3.0, "end": 6.0, "text": "", "words": [w(" Ik", 3, 3.5), w(" sprak", 3.5, 4), w(" Marjan", 4, 4.6),
                                                          w(" Lampuis.", 4.6, 6)]},
    ]}


samples = np.zeros(10 * RATE, dtype=np.float32)
good = [w(" Ik", 0.5, 1), w(" sprak", 1, 1.5), w(" Marjen", 1.5, 2.1), w(" Lamphuis.", 2.1, 3.5)]

engine = Engine(good)
out = languages.with_names(result(), samples, engine, None, "nl", ["Marjen Lamphuis"])
text = "".join(w_["word"] for s in out["segments"] for w_ in s["words"])
check("met naam: zin verbeterd", text == " Hallo daar. Ik sprak Marjen Lamphuis.", text)
check("met naam: alleen die zin opnieuw, met de naam als prompt", len(engine.calls) == 1
      and engine.calls[0][1] == "nl" and engine.calls[0][2] == "Marjen Lamphuis.", engine.calls)
check("met naam: tijden terug op de klok van de clip",
      abs(out["segments"][-1]["words"][2]["start"] - (max(3.0 - languages.REDO_MARGIN, 0.0) + 1.5)) < 1e-6,
      out["segments"][-1]["words"])
check("met naam: eerste zin onaangeroerd", out["segments"][0] == result()["segments"][0])
check("met naam: geen hulpvelden in de woorden", all("_group" not in w_ for s in out["segments"] for w_ in s["words"]))

untouched = result()
check("zonder lijst: niets", languages.with_names(untouched, samples, Engine(good), None, "nl", []) is untouched)
nothing = Engine(good)
check("niets dat erop lijkt: geen nieuwe ronde",
      languages.with_names(result(), samples, nothing, None, "nl", ["Bakkerij Smit"]) == result() and not nothing.calls)

still_wrong = [w(" Ik", 0.5, 1), w(" sprak", 1, 1.5), w(" Marjan", 1.5, 2.1), w(" Lampuis.", 2.1, 3.5)]
check("naam staat er nog steeds niet: oude zin blijft",
      languages.with_names(result(), samples, Engine(still_wrong), None, "nl", ["Marjen Lamphuis"]) == result())
check("minder dan de helft van de woorden over: oude zin blijft",
      languages.with_names(result(), samples, Engine([w(" Marjen", 1.5, 2.1)]), None, "nl", ["Marjen Lamphuis"]) == result())
looping = [w(" Marjen", 0.5 + i * 0.1, 0.6 + i * 0.1) for i in range(20)] + [w(" Lamphuis.", 2.6, 3.0)]
check("veel meer woorden (lus): oude zin blijft",
      languages.with_names(result(), samples, Engine(looping), None, "nl", ["Marjen Lamphuis"]) == result())
check("lege nieuwe ronde: oude zin blijft",
      languages.with_names(result(), samples, Engine(None), None, "nl", ["Marjen Lamphuis"]) == result())


class LoopEngine(Engine):
    def transcribe(self, samples, model_, language, prompt=None):
        return {"segments": [{"words": good, "compression_ratio": 3.1}]}


check("nieuwe ronde is een lus (compressie): oude zin blijft",
      languages.with_names(result(), samples, LoopEngine(good), None, "nl", ["Marjen Lamphuis"]) == result())

two = ["Marjen Lamphuis", "Marjan Lampuys"]
found = names.candidates([" Ik", " sprak", " Marjan", " Lampuis."], two)
echoed = [w(" " + found[0].split()[0], 0.5, 1), w(" " + found[0].split()[1] + ",", 1, 1.5),
          w(" " + found[1].split()[0], 1.5, 2), w(" " + found[1].split()[1] + ".", 2, 2.5)]
check("prompt letterlijk teruggegeven: oude zin blijft",
      len(found) == 2 and languages.with_names(result(), samples, Engine(echoed), None, "nl", two) == result(), found)

english = result()
for w_ in english["segments"][1]["words"]:
    w_["language"] = "en"
english["segments"][1]["language"] = "en"
engine = Engine(good)
out = languages.with_names(english, samples, engine, None, "nl", ["Marjen Lamphuis"])
check("zin in een andere taal: opnieuw in die taal, taal blijft", engine.calls[0][1] == "en"
      and out["segments"][-1].get("language") == "en"
      and all(w_.get("language") == "en" for w_ in out["segments"][-1]["words"]), (engine.calls, out["segments"][-1]))

said = []
languages.print = lambda *a, **k: said.append(" ".join(str(x) for x in a))
languages.with_names(result(), samples, Engine(still_wrong), None, "nl", ["Marjen Lamphuis"])
check("log: waarom niet gehouden, met wat Whisper schreef", any("niet gehouden, naam niet terug: 1x" in line for line in said)
      and any("Marjen Lamphuis" in line and "Marjan Lampuis" in line for line in said), said)
languages.print = lambda *a, **k: None

print("ALLES OK" if not fails else f"{fails} FOUT")
sys.exit(1 if fails else 0)
