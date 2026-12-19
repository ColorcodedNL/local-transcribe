"""Vertalen en inkorten (app/translator.py, app/translate_mlx.py): de vragen aan het model, de controles op het
antwoord, het vullen van een taalversie, en de modellen (Qwen op deze Mac, een eigen server, Claude) zonder ze
echt aan te roepen.

Draaien: uv run --no-project --with pynacl --with requests --with numpy --with huggingface_hub python -B tests/test_translator.py
"""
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
check("drie keuzes: Qwen, een eigen server, Claude", settings.SCHEMA["refine.translate_with"].choices == ("qwen", "server", "claude"))
check("alleen Claude laat de tekst de Mac verlaten", not translator.leaves_mac())
settings.put("refine.translate_with", "claude")
check("Claude: de tekst verlaat de Mac", translator.leaves_mac())
settings.put("refine.translate_with", "qwen")

# --- het aanbevolen model: vast, op een revisie ---
check("Qwen 3.5 4B van mlx-community, vaste revisie (40 tekens)", translate_mlx.MODEL == "mlx-community/Qwen3.5-4B-MLX-4bit"
      and re.fullmatch(r"[0-9a-f]{40}", translate_mlx.REVISION))
check("licentie en herkomst staan erbij voor het venster", translate_mlx.LICENSE == "Apache 2.0" and translate_mlx.MAKER == "Alibaba")
check("alleen translate_mlx.py en whisper_mlx.py importeren mlx",
      not [f.name for f in Path("app").glob("*.py") if f.name not in ("translate_mlx.py", "whisper_mlx.py")
           and re.search(r"^\s*(import mlx|from mlx)", f.read_text(), re.M)])
check("asker kiest Qwen standaard", isinstance(translator.asker(), translate_mlx.Asker))

# --- vragen ---
prompt = translator.translate_prompt("Hallo Wil", "en", "Eerst dit.", "Dan dat.", ["Wil"])
check("vertalen: doeltaal voluit, achtergrond en de tekst apart", "into English" in prompt and "[Background]" in prompt
      and prompt.endswith("[Text to translate]\nHallo Wil"))
check("vertalen: namen uit de lijst blijven zoals ze zijn", "Keep these names exactly as written: Wil." in prompt)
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


def fake(prompt, max_tokens=300):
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
translator.fill(dutch, spoken2, lambda prompt, max_tokens=300: next(echo_answers) if "Open up" in prompt.rsplit("\n", 1)[-1] else "Nu ruik je eraan.")
check("vullen: echo van de achtergrond, dan zonder achtergrond opnieuw", dutch.segments[0].display_text() == "Doe open.")

rules = [types.SimpleNamespace()]   # de correctielijst wordt toegepast via vocabulary.apply_segment
import vocabulary  # noqa: E402
called = []
original = vocabulary.apply_segment
vocabulary.apply_segment = lambda segment, entries: called.append(segment.display_text()) or 0
german = model.language_version(spoken, "de")
translator.fill(german, spoken, lambda prompt, max_tokens=300: "Guten Morgen", rules=rules)
vocabulary.apply_segment = original
check("vullen: daarna de correctielijst op elke vertaling", called == ["Guten Morgen"] * 3, called)

# --- inkorten ---
answers = iter(["Dit is veel te lang voor de ondertitel nog steeds", "Kort en goed."])
text, reason = translator.shorten(lambda p, m=120: next(answers), "Dit is een veel te lange ondertitel, kort en goed.", "nl", 20)
check("inkorten: tweede poging als de eerste te lang is", text == "Kort en goed." and reason == "", (text, reason))
text, reason = translator.shorten(lambda p, m=120: "Snuif en proef zonder water.", "Ruik eraan en proef het daarna.", "nl", 40)
check("inkorten: nieuwe woorden zijn geen voorstel", reason == "words", (text, reason))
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
