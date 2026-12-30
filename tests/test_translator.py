"""Vertalen en inkorten (app/translator.py, app/translate_mlx.py): de vragen aan het model, de controles op het
antwoord, het vullen van een taalversie, en de modellen (Qwen op deze Mac, een eigen server, Claude) zonder ze
echt aan te roepen.

Draaien: uv run --no-project --with pynacl --with requests --with numpy --with huggingface_hub python -B tests/test_translator.py
"""
import os
import re
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, "app")
_store = {}
_kr = types.ModuleType("keyring")
_kr.get_password = lambda service, account: _store.get(account)
_kr.set_password = lambda service, account, value: _store.__setitem__(account, value)
_kr.delete_password = lambda service, account: _store.pop(account, None)
sys.modules["keyring"] = _kr
import base  # noqa: E402

base.L = lambda nl, en: nl
tmp = Path(tempfile.mkdtemp())
os.environ["HF_HUB_CACHE"] = str(tmp / "hub")      # nooit de echte modellen op deze Mac aanraken
base.CONFIG_PATH = tmp / "config.json"
import settings  # noqa: E402
import transcript as model  # noqa: E402
import translator  # noqa: E402
import translate_mlx  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    fails += not cond
    print(("OK   " if cond else "FOUT ") + name + (f"  [{detail}]" if detail and not cond else ""))


# --- de instellingen ---
check("staat standaard uit, met Qwen als standaardkeuze", settings.get("refine.translate") is False
      and settings.get("refine.translate_with") == "qwen")
check("vier keuzes: Qwen 4B en 9B, een eigen server, Claude", settings.SCHEMA["refine.translate_with"].choices == ("qwen", "qwen9", "server", "claude"))
check("te kiezen zijn alleen de twee modellen op deze Mac", translator.OFFERED == ("qwen", "qwen9"))
for _own in ("server", "claude"):
    settings.put("refine.translate_with", _own)
    check(f"{_own} van een eerdere versie bewaard: dan het aanbevolen model, de tekst blijft op de Mac",
          translator.choice() == "qwen" and isinstance(translator.asker(), translate_mlx.Asker) and not translator.leaves_mac())
settings.put("refine.translate_with", "qwen")
translator.OFFERED = ("qwen", "qwen9", "server", "claude")   # de rest van deze test: ook wat nog niet te kiezen is
check("alleen Claude laat de tekst de Mac verlaten", not translator.leaves_mac())
settings.put("refine.translate_with", "claude")
check("Claude: de tekst verlaat de Mac", translator.leaves_mac())
settings.put("refine.translate_with", "qwen")

# --- het aanbevolen model: vast, op een revisie ---
check("Qwen 3.5 4B van mlx-community, vaste revisie (40 tekens)", translate_mlx.MODEL == "mlx-community/Qwen3.5-4B-MLX-4bit"
      and re.fullmatch(r"[0-9a-f]{40}", translate_mlx.REVISION))
check("licentie en herkomst staan erbij voor het venster", translate_mlx.LICENSE == "Apache 2.0" and translate_mlx.MAKER == "Alibaba")
check("alleen translate_mlx.py, whisper_mlx.py en voice_mlx.py importeren mlx",
      not [f.name for f in Path("app").glob("*.py") if f.name not in ("translate_mlx.py", "voice_mlx.py", "whisper_mlx.py")
           and re.search(r"^\s*(import mlx|from mlx)", f.read_text(), re.M)])
check("asker kiest Qwen standaard", isinstance(translator.asker(), translate_mlx.Asker))

# --- verwijderen: alleen onze taalmodellen, in een eigen lege cache ---
def leg_neer(naam, bytes_=1000):
    blobs = tmp / "hub" / f"models--{naam}" / "blobs"
    blobs.mkdir(parents=True, exist_ok=True)
    (blobs / "a").write_bytes(b"x" * bytes_)
    return blobs.parent


check("schijf: zonder modellen niets", translate_mlx.on_disk() == {}, translate_mlx.on_disk())
_4b, _9b = leg_neer("mlx-community--Qwen3.5-4B-MLX-4bit", 3000), leg_neer("mlx-community--Qwen3.5-9B-MLX-4bit", 6000)
_whisper, _ander = leg_neer("mlx-community--whisper-large-v3-mlx"), leg_neer("mlx-community--Qwen3.5-4B-MLX-8bit")
check("schijf: per model hoeveel het inneemt", translate_mlx.on_disk() == {"qwen": 3000, "qwen9": 6000}, translate_mlx.on_disk())
translate_mlx.remove(("qwen",))
check("verwijderen: één model, het andere blijft", not _4b.exists() and _9b.exists() and translate_mlx.on_disk() == {"qwen9": 6000})
translate_mlx.remove()
check("verwijderen: allebei weg, Whisper en andere modellen blijven", not _9b.exists() and _whisper.exists() and _ander.exists()
      and translate_mlx.on_disk() == {})
translate_mlx.remove()    # nog een keer: geen fout

settings.put("refine.translate_with", "qwen9")
check("Qwen 9B: eigen model en vaste revisie, ook in het bestand", translator.asker().name == "mlx-community/Qwen3.5-9B-MLX-4bit" == translator.model_title()
      and re.fullmatch(r"[0-9a-f]{40}", translator.asker().revision) and translator.asker().revision != translate_mlx.REVISION and not translator.leaves_mac())
settings.put("refine.translate_with", "qwen")
_memory = translate_mlx.system.total_memory
for gb, warn in ((16, True), (24, False), (64, False), (None, False)):
    translate_mlx.system.total_memory = lambda gb=gb: gb and gb * 2 ** 30
    check(f"geheugen {gb} GB: {'wel' if warn else 'geen'} waarschuwing bij 9B, nooit bij 4B",
          translate_mlx.describe("qwen9")["tight"] is warn and not translate_mlx.describe("qwen")["tight"])
translate_mlx.system.total_memory = _memory
_mlx, _loads = types.ModuleType("mlx_lm"), []
_mlx.load = lambda path: (_loads.append((path, dict(translate_mlx._loaded))), ("model " + path, "tok"))[1]
sys.modules["mlx_lm"] = _mlx
_ensure, translate_mlx.ensure_model = translate_mlx.ensure_model, lambda progress=None, which="qwen": which
translate_mlx.Asker("qwen")._load()
translate_mlx.Asker("qwen")._load()
got = translate_mlx.Asker("qwen9")._load()
check("wisselen van model: het vorige gaat eerst uit het geheugen, hetzelfde laadt niet opnieuw",
      [l[0] for l in _loads] == ["qwen", "qwen9"] and _loads[1][1] == {} and got[0] == "model qwen9", _loads)
translate_mlx.release()
translate_mlx.ensure_model = _ensure
del sys.modules["mlx_lm"]

# --- vragen ---
prompt = translator.translate_prompt("Hallo Wil", "en", "Eerst dit.", "Dan dat.", ["Wil"])
check("vertalen: doeltaal voluit, achtergrond en de tekst apart", "spoken English" in prompt and "[Background]" in prompt
      and prompt.endswith("[Text to translate]\nHallo Wil"))
check("vertalen: namen uit de lijst blijven zoals ze zijn", "Keep these names exactly as written: Wil." in prompt)
check("vertalen: regels voor stopwoorden en ontkenning, je-vorm alleen in het Nederlands", "never add yes or no" in prompt
      and "je, not u" not in prompt and "je, not u" in translator.translate_prompt("Hello", "nl"))
_temps = []
translator.translate_one(lambda p, max_tokens=300, temperature=0.3: _temps.append(temperature) or "Hoi", "Hello", "nl")
check("vertalen: zonder toeval (temperatuur 0)", _temps == [0])
check("vertalen: zonder achtergrond geen kopjes", "[Background]" not in translator.translate_prompt("Hallo", "en"))
check("antwoord schoongemaakt: aanhalingstekens, denken en kopjes eruit",
      translator.clean('<think>x</think> [Translation] "Good morning"\n') == "Good morning")

# --- controles ---
check("echo: een hele alinea uit de achtergrond", translator.echoed(
    "Open up. Now you're gonna nose it, see what the barrel did to it.", "Open up", "", "Now you're gonna nose it, see what the barrel did to it."))
check("echo: een gewone vertaling niet", not translator.echoed("Doe open", "Open up", "Eerst dit.", "Dan dat."))
check("echo: veel langer dan de bron", translator.echoed("x" * 200, "Open up"))
check("naam mist: Wil in de bron, niet in de vertaling", translator.missing_names("Welkom in mijn wereld, Wil", "Welcome to my world", ["Wil"]) == ["Wil"])
check("naam mist: niet als hij er staat", translator.missing_names("Hallo Wil", "Hello Wil", ["Wil"]) == [])

# --- een taalversie vullen ---
W = model.Word
spoken = model.Transcript(language="nl", speakers=[model.Speaker("1", "Spreker 1")], segments=[
    model.Segment(0, 2000, "1", [W("Goedemorgen", 0, 900, 0.9)]),
    model.Segment(2000, 4000, "1", [W("Open", 2000, 2400, 0.9), W("up.", 2400, 3000, 0.9)], language="en"),
    model.Segment(4000, 6000, "1", [W("Tot", 4000, 4500, 0.9), W("ziens,", 4500, 5000, 0.9), W("Wil.", 5000, 5500, 0.9)])])
asked = []


def fake(prompt, max_tokens=300, **_):
    asked.append(prompt)
    text = prompt.rsplit("\n", 1)[-1]
    return {"Goedemorgen": '"Good morning"', "Tot ziens, Wil.": "Goodbye."}.get(text, text)


english = model.language_version(spoken, "en", "clip.transcript.json")
seen = []
result = translator.fill(english, spoken, fake, ["Wil"], progress=seen.append)
check("vullen: twee Nederlandse blokken vertaald, het Engelse blok niet gevraagd", result["done"] == 2 and len(asked) == 2
      and english.segments[1].origin == "spoken")
check("vullen: vertaling als woorden over het blok, nog een voorstel",
      english.segments[0].display_text() == "Good morning" and not english.segments[0].approved
      and english.segments[0].words[-1].end == 2000)
check("vullen: achtergrond uit de buurzinnen", "[Background]" in asked[0] and "Open up." in asked[0])
check("vullen: naam mist als label", result["notes"] == {2: ["names"]}, result["notes"])
check("vullen: voortgang tot 1", seen[-1] == 1.0)
asked.clear()
check("vullen: wat al gevuld is, wordt niet opnieuw gevraagd", translator.fill(english, spoken, fake)["done"] == 0 and not asked)

echo_answers = iter(["Open up. Now you're gonna nose it and see what the barrel did.", "Doe open."])
spoken2 = model.Transcript(language="en", speakers=spoken.speakers, segments=[
    model.Segment(0, 1000, "1", [W("Open", 0, 300, 0.9), W("up.", 300, 600, 0.9)]),
    model.Segment(1000, 3000, "1", [W(w, 1000, 1100, 0.9) for w in "Now you're gonna nose it and see what the barrel did.".split()])])
dutch = model.language_version(spoken2, "nl")
translator.fill(dutch, spoken2, lambda prompt, max_tokens=300, **_: next(echo_answers) if "Open up" in prompt.rsplit("\n", 1)[-1] else "Nu ruik je eraan.")
check("vullen: echo van de achtergrond, dan zonder achtergrond opnieuw", dutch.segments[0].display_text() == "Doe open.")

rules = [types.SimpleNamespace()]   # de correctielijst wordt toegepast via vocabulary.apply_segment
import vocabulary  # noqa: E402
called = []
original = vocabulary.apply_segment
vocabulary.apply_segment = lambda segment, entries: called.append(segment.display_text()) or 0
german = model.language_version(spoken, "de")
translator.fill(german, spoken, lambda prompt, max_tokens=300, **_: "Guten Morgen", rules=rules)
vocabulary.apply_segment = original
check("vullen: daarna de correctielijst op elke vertaling", called == ["Guten Morgen"] * 3, called)

# --- inkorten ---
answers = iter(["Dit is veel te lang voor de ondertitel nog steeds", "Kort en goed."])
text, reason = translator.shorten(lambda p, m=120: next(answers), "Dit is een veel te lange ondertitel, kort en goed.", "nl", 20)
check("inkorten: tweede poging als de eerste te lang is", text == "Kort en goed." and reason == "", (text, reason))
text, reason = translator.shorten(lambda p, m=120: "Snuif en proef zonder water.", "Ruik eraan en proef het daarna.", "nl", 40)
check("inkorten: nieuwe woorden zijn geen voorstel", reason == "words", (text, reason))
line = "We zijn al een heel eind op weg. In de vorige afleveringen hebben we gezien"
text, reason = translator.shorten(lambda p, m=120: "We zijn al een heel eind op weg. In de vorige afleveringen hebben we", line, "nl", 72)
check("inkorten: de zin loopt door, zonder het laatste woord is geen voorstel", reason == "broken", (text, reason))
text, reason = translator.shorten(lambda p, m=120: "We zijn al ver op weg. In de vorige afleveringen hebben we gezien", line, "nl", 72)
check("inkorten: met het laatste woord wel", reason == "", (text, reason))
check("inkorten: de vraag noemt het laatste woord alleen als de zin doorloopt", "end with the word 'gezien'" in translator.shorten_prompt(line, "nl", 72)
      and "end with" not in translator.shorten_prompt("Kort en goed.", "nl", 72))
text, reason = translator.shorten(lambda p, m=120: "x" * 60, "y" * 70, "nl", 40)
check("inkorten: past nog steeds niet", reason == "long")
check("inkorten: vraag legt taal en doel vast", "Write in Dutch only" in translator.shorten_prompt("Tekst", "nl", 30)
      and "between 24 and 30 characters" in translator.shorten_prompt("Tekst", "nl", 30))
check("nieuwe woorden: verbuigingen tellen niet", translator.new_words("De vaten rijpen lang", "Vat rijpt lang") == [])

# --- een eigen server en Claude, zonder netwerk ---
sent = {}


class Reply:
    def __init__(self, status, data):
        self.status_code, self._data = status, data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise translator.requests.HTTPError(str(self.status_code))

    def json(self):
        return self._data


def fake_post(url, timeout=None, json=None, headers=None):
    sent.update(url=url, json=json, headers=headers or {})
    if "anthropic" in url:
        return Reply(401 if headers.get("x-api-key") == "fout" else 200, {"content": [{"type": "text", "text": "Hello"}]})
    return Reply(200, {"choices": [{"message": {"content": "Hello"}}]})


translator.requests.post = fake_post
check("server: OpenAI-achtige vraag aan /v1/chat/completions", translator.ServerAsker("http://localhost:1234/", "qwen").ask("x") == "Hello"
      and sent["url"] == "http://localhost:1234/v1/chat/completions" and sent["json"]["model"] == "qwen")
check("claude: Messages API met sleutel en versie", translator.ClaudeAsker("sk-1", "claude-sonnet-5-5").ask("x") == "Hello"
      and sent["headers"]["x-api-key"] == "sk-1" and sent["headers"]["anthropic-version"] == "2023-06-01"
      and sent["json"]["model"] == "claude-sonnet-5-5")
try:
    translator.ClaudeAsker("fout", "m").ask("x")
    check("claude: een geweigerde sleutel geeft een leesbare fout", False)
except translator.TranslateError as error:
    check("claude: een geweigerde sleutel geeft een leesbare fout", "sleutel" in str(error))
settings.put("refine.translate_with", "server")
try:
    translator.asker()
    check("server zonder modelnaam: leesbare fout", False)
except translator.TranslateError:
    check("server zonder modelnaam: leesbare fout", True)
settings.put("refine.translate_with", "claude")
translator.save_claude_key("sk-test")
check("claude: sleutel in de sleutelhanger van de app, niet in config.json",
      isinstance(translator.asker(), translator.ClaudeAsker) and "sk-test" not in base.CONFIG_PATH.read_text()
      and "app-000000:claude" in _store)
translator.save_claude_key("")
check("claude: sleutel weghalen", translator.claude_key() == "")

print("ALLES OK" if not fails else f"{fails} FOUT")
sys.exit(1 if fails else 0)
