"""Vertalen en inkorten met een taalmodel, voor de taalversies in Refine (transcript.language_version).

Welk model (Instellingen › Refine, refine.translate_with):
  qwen    het aanbevolen model op deze Mac, Qwen 3.5 4B via MLX (translate_mlx.py); de tekst blijft op de Mac
  qwen9   het grotere Qwen 3.5 9B, ook op deze Mac: beter Nederlands, twee keer zo groot en bijna zo veel langzamer
  server  een eigen model op een lokale server met een OpenAI-achtige API (LM Studio, Ollama): adres en modelnaam
  claude  een eigen model in de cloud (Claude van Anthropic), met een API-sleutel in de sleutelhanger; de tekst
          verlaat dan de Mac, en het venster zegt dat

Alleen wat in OFFERED staat is te kiezen. server en claude staan er nog niet in: ze zijn niet met een echte server
of sleutel getest. Voor Claude moet eerst ClaudeAsker aangepast worden: de nieuwe modellen weigeren temperature, en
ze denken eerst na, dus max_tokens moet ruimer.

Vertalen en inkorten staan standaard uit (refine.translate): aanzetten is een bewuste stap, met de modelkeuze.

Wat uit de proeven van december 2026 kwam (vertalen/voorstel.md in de projectbestanden):
- vertalen met de zinnen eromheen als achtergrond geeft betere woorden (vaten, zetmeel), maar soms geeft het model
  de achtergrond terug in plaats van alleen de vertaling: dan zonder achtergrond opnieuw (echoed);
- inkorten zonder achtergrond (met leende het model inhoud uit de buurzinnen), doel 80 tot 100 procent van het
  maximum, één tweede poging, en alleen als voorstel: zelfde taal, past, geen nieuwe woorden;
- een opdracht met regels (stopwoorden, geen ja of nee erbij, uitdrukkingen naar betekenis, "je") en temperatuur 0
  schelen missers zoals "Well" -> "Nee". Controles op spelling (macOS) en ontkenning met een tweede poging zijn
  gemeten en vervallen: vooral loos alarm, en opnieuw vertalen zonder achtergrond was soms slechter.
"""
import re

import requests

import base
import keychain
import settings
import transcript as tmodel

S = settings.Setting
for _setting in (
    S("refine.translate", "bool", False, ("Vertalen en inkorten", "Translate and shorten"),
      ("Voorstellen voor vertalingen en kortere ondertitels in Refine, gemaakt door een taalmodel. Aanzetten vraagt "
       "eerst welk model.",
       "Proposals for translations and shorter subtitles in Refine, made by a language model. Turning it on asks "
       "which model first."), advanced=True),
    S("refine.translate_with", "choice", "qwen", ("Model", "Model"),
      ("Qwen 3.5 4B (aanbevolen) of 9B, allebei op deze Mac.", "Qwen 3.5 4B (recommended) or 9B, both on this Mac."),
      choices=("qwen", "qwen9", "server", "claude"), advanced=True),
    S("refine.translate_server", "text", "http://localhost:1234", ("Adres van de server", "Server address"),
      ("LM Studio: http://localhost:1234, Ollama: http://localhost:11434.", "LM Studio: http://localhost:1234, Ollama: http://localhost:11434."),
      pattern=r"(https?://[^\s]+)?", max_length=300, advanced=True),
    S("refine.translate_server_model", "text", "", ("Model op de server", "Model on the server"),
      ("De naam zoals de server hem noemt.", "The name as the server calls it."), max_length=200, advanced=True),
    S("refine.translate_claude_model", "text", "claude-sonnet-5-5", ("Claude-model", "Claude model"),
      ("Bijvoorbeeld claude-sonnet-5-5 of claude-haiku-5-5.", "For example claude-sonnet-5-5 or claude-haiku-5-5."),
      pattern=r"[a-z0-9.-]+", max_length=100, advanced=True),
):
    settings.register(_setting)
del S

OFFERED = ("qwen", "qwen9")   # wat te kiezen is; zie de uitleg bovenaan
KEY_INSTANCE = "app-000000"   # de app zelf, geen koppeling: de sleutel voor Claude staat onder app-000000:claude
KEY_NAME = "claude"
CLAUDE_URL = "https://api.anthropic.com/v1/messages"
TIMEOUT = 120

LANGUAGE_NAMES = {"nl": "Dutch", "en": "English", "de": "German", "fr": "French", "es": "Spanish", "it": "Italian",
                  "sv": "Swedish", "pt": "Portuguese", "da": "Danish", "no": "Norwegian", "nb": "Norwegian", "fi": "Finnish", "pl": "Polish",
                  "tr": "Turkish", "ar": "Arabic", "uk": "Ukrainian", "zh": "Chinese", "ja": "Japanese"}


class TranslateError(Exception):
    """Een vertaling die niet kon: geen model, geen verbinding, geen sleutel. De tekst is voor de gebruiker."""


def language_name(code):
    return LANGUAGE_NAMES.get(code, code)


def enabled():
    return bool(settings.get("refine.translate"))


def choice():
    """Het gekozen model; een bewaarde keuze die niet (meer) te kiezen is, telt als het aanbevolen model."""
    which = settings.get("refine.translate_with")
    return which if which in OFFERED else "qwen"


def leaves_mac():
    """Gaat de tekst bij vertalen naar buiten deze Mac?"""
    return choice() == "claude"


# --- de modellen ---

class ServerAsker:
    """Een eigen model op een server met een OpenAI-achtige API (/v1/chat/completions): LM Studio, Ollama."""
    revision = ""

    def __init__(self, url, model):
        self.url, self.name = url.rstrip("/"), model

    def ask(self, prompt, max_tokens=300, temperature=0.3):
        try:
            reply = requests.post(f"{self.url}/v1/chat/completions", timeout=TIMEOUT, json={
                "model": self.name, "messages": [{"role": "user", "content": prompt}],
                "temperature": temperature, "max_tokens": max_tokens, "stream": False})
            reply.raise_for_status()
            return reply.json()["choices"][0]["message"]["content"] or ""
        except (requests.RequestException, KeyError, IndexError, ValueError) as error:
            raise TranslateError(base.L(f"De server op {self.url} gaf geen antwoord ({type(error).__name__}).",
                                        f"The server at {self.url} gave no answer ({type(error).__name__}).")) from error

    def release(self):
        pass


class ClaudeAsker:
    """Claude via de API van Anthropic. De tekst verlaat de Mac."""
    revision = ""

    def __init__(self, key, model):
        self.key, self.name = key, model

    def ask(self, prompt, max_tokens=300, temperature=0.3):
        try:
            reply = requests.post(CLAUDE_URL, timeout=TIMEOUT, headers={
                "x-api-key": self.key, "anthropic-version": "2023-06-01", "content-type": "application/json"}, json={
                "model": self.name, "max_tokens": max_tokens, "temperature": temperature,
                "messages": [{"role": "user", "content": prompt}]})
            if reply.status_code == 401:
                raise TranslateError(base.L("Claude weigert de API-sleutel.", "Claude refuses the API key."))
            reply.raise_for_status()
            return "".join(part.get("text", "") for part in reply.json().get("content") or [] if part.get("type") == "text")
        except (requests.RequestException, ValueError) as error:
            raise TranslateError(base.L(f"Claude gaf geen antwoord ({type(error).__name__}).",
                                        f"Claude gave no answer ({type(error).__name__}).")) from error

    def release(self):
        pass


def claude_key():
    return keychain.get(KEY_INSTANCE, KEY_NAME) or ""


def save_claude_key(value):
    if value:
        keychain.put(KEY_INSTANCE, KEY_NAME, value)
    else:
        keychain.delete(KEY_INSTANCE, KEY_NAME)


def asker():
    """Het model zoals het nu is ingesteld. Gooit TranslateError als het niet te gebruiken is."""
    which = choice()
    if which == "server":
        model = settings.get("refine.translate_server_model").strip()
        if not model:
            raise TranslateError(base.L("Vul in Instellingen de naam van het model op de server in.",
                                        "Fill in the name of the model on the server in Settings."))
        return ServerAsker(settings.get("refine.translate_server"), model)
    if which == "claude":
        key = claude_key()
        if not key:
            raise TranslateError(base.L("Er is geen API-sleutel voor Claude.", "There is no API key for Claude."))
        return ClaudeAsker(key, settings.get("refine.translate_claude_model"))
    import translate_mlx
    return translate_mlx.Asker(which)


def model_title():
    """Wat het venster en het bestand (translation.model) noemen."""
    which = choice()
    if which == "server":
        return settings.get("refine.translate_server_model").strip() or "server"
    if which == "claude":
        return settings.get("refine.translate_claude_model")
    import translate_mlx
    return translate_mlx.LOCAL[which]["model"]


# --- vertalen ---

def translate_prompt(text, target, before="", after="", keep=()):
    goal = language_name(target)
    rules = (f"Translate the text into natural, correctly spelled spoken {goal}, for subtitles. Keep the exact meaning: "
             f"never turn a statement into its opposite and never add yes or no. Translate filler words such as "
             f"\"well\" or \"nou\" with a natural filler, or leave them out. Translate idioms and exclamations by what they "
             f"mean, not word for word. Use correct articles and grammar"
             + (", and address people informally (in Dutch: je, not u)" if target == "nl" else "")
             + ". Keep numbers, names and product words as they are."
             + (f" Keep these names exactly as written: {', '.join(keep)}." if keep else "")
             + " Output only the translation.")
    background = " ".join(part for part in (before, after) if part)
    if background:
        return f"{rules}\n\n[Background]\n{background}\n\n[Text to translate]\n{text}"
    return f"{rules}\n\n{text}"


def clean(output):
    """Het antwoord zonder aanhalingstekens, kopjes die het model soms herhaalt, en witruimte."""
    text = re.sub(r"<think>.*?</think>", "", str(output or ""), flags=re.S)
    text = re.sub(r"^\s*\[(?:Text to translate|Translation|Translated text)\]\s*", "", text, flags=re.I)
    return " ".join(text.split()).strip().strip('"“”„').strip()


def echoed(result, text, before="", after=""):
    """Gaf het model (een deel van) de achtergrond terug in plaats van alleen de vertaling? In de proef van
    19 december gaf "Open up" een hele alinea. Dan zonder achtergrond opnieuw."""
    if not result:
        return False
    if "[Background]" in result or "[Text to translate]" in result:
        return True
    if len(result) > 2.5 * len(text) + 40:
        return True
    for sentence in re.split(r"(?<=[.!?])\s+", f"{before} {after}"):
        sentence = sentence.strip()
        if len(sentence) >= 20 and sentence.casefold() in result.casefold():
            return True
    return False


def missing_names(text, result, wanted):
    """Namen uit de namenlijst die in de bron staan maar niet in de vertaling ("naam mist")."""
    import names
    return [name for name in wanted if names.present(text, name) and not names.present(result, name)]


def translate_one(ask, text, target, before="", after="", wanted=()):
    """Eén blok vertalen. Geeft (vertaling, notities): notities zijn labels voor Refine ("names", "same")."""
    import names
    keep = [name for name in wanted if names.present(text, name)]
    result = clean(ask(translate_prompt(text, target, before, after, keep), temperature=0))
    if echoed(result, text, before, after):
        result = clean(ask(translate_prompt(text, target, keep=keep), temperature=0))
    notes = []
    if missing_names(text, result, keep):
        notes.append("names")
    if result.casefold() == text.casefold():
        notes.append("same")    # al in de doeltaal (de taal per zin zat er mogelijk naast), of onvertaald
    return result, notes


def context(spoken, index, size=2):
    """De gesproken zinnen voor en na een blok, als achtergrond."""
    texts = [s.display_text() for s in spoken.segments]
    return " ".join(texts[max(0, index - size):index]), " ".join(texts[index + 1:index + 1 + size])


def fill(version, spoken, ask, wanted=(), rules=(), progress=None, stop=None, each=None):
    """Vult de lege voorstellen van een taalversie (transcript.language_version) met vertalingen. `ask(prompt)` is
    het model; `wanted` de namenlijst; `rules` de correctielijst (vocabulary), daarna toegepast. Geeft
    {"done", "notes": {index: [labels]}}. `stop()` waar: ophouden na het blok dat loopt. `each(segment, klaar)`
    hoort elk blok voor (klaar False) en na het vertalen (klaar True), zodat het venster kan meekijken."""
    import vocabulary
    places = {(s.start, s.end): i for i, s in enumerate(spoken.segments)}
    todo = [i for i, s in enumerate(version.segments)
            if s.origin == "translated" and not s.approved and not s.display_text().strip() and s.source_text.strip()]
    notes, done = {}, 0
    for count, i in enumerate(todo):
        if stop and stop():
            break
        segment = version.segments[i]
        at = places.get((segment.start, segment.end))
        if each:
            each(segment, False)
        before, after = context(spoken, at) if at is not None else ("", "")
        text, labels = translate_one(ask, segment.source_text, version.language, before, after, wanted)
        segment.words = tmodel.spread_words(text, segment.start, segment.end)
        segment.text = ""
        if rules:
            vocabulary.apply_segment(segment, rules)
            if not segment.words:
                segment.words = tmodel.spread_words(text, segment.start, segment.end)
        if labels:
            notes[i] = labels
        done += 1
        if each:
            each(segment, True)
        if progress:
            progress((count + 1) / len(todo))
    return {"done": done, "notes": notes}


# --- inkorten ---

def _last_word(text):
    return (re.findall(r"[^\W_]+(?:['’-][^\W_]+)*", text) or [""])[-1]


def runs_on(text):
    """Het laatste woord van een ondertitel waarvan de zin in de volgende doorloopt, of "". Zonder dat woord klopt het
    vervolg niet meer ("hebben we gezien" / "welke ingrediënten ...")."""
    text = text.strip().rstrip("\"'”’»)")
    return "" if text.endswith((".", "!", "?", "…")) else _last_word(text)


def shorten_prompt(text, language, maximum):
    name, last = language_name(language), runs_on(text)
    unfinished = f"The sentence goes on in the next subtitle, so end with the word '{last}'. " if last else ""
    return (f"You are a professional subtitler. Shorten this {name} subtitle to between {int(maximum * 0.8)} and "
            f"{maximum} characters (it is now {len(text)}). Write in {name} only. Keep the exact meaning, names and "
            f"technical terms. Write a normal, natural sentence, not telegram style. Do not add anything that is not "
            f"in the subtitle. {unfinished}Output only the new subtitle.\n\n{text}")


def _words(text):
    return {w for w in re.findall(r"[^\W\d_]+", text.casefold()) if len(w) > 3}


def new_words(text, shorter):
    """Inhoudswoorden die er bij het inkorten bij kwamen (langer dan drie letters, niet in de bron, en geen
    verbuiging van een bronwoord): een teken dat het model iets verzon."""
    source = _words(text)
    return sorted(w for w in _words(shorter) - source if not any(w[:4] == s[:4] for s in source))


def shorten(ask, text, language, maximum):
    """Een kortere versie van een te snelle ondertitel. Geeft (tekst, reden): reden leeg als het een bruikbaar
    voorstel is, anders "long" (past niet), "words" (nieuwe woorden), "broken" (de zin loopt door in de volgende
    ondertitel en het laatste woord is weg) of "empty"."""
    last = runs_on(text)
    result = clean(ask(shorten_prompt(text, language, maximum), 120))
    if len(result) > maximum:
        result = clean(ask(f"This {language_name(language)} subtitle has {len(result)} characters and may have at most "
                           f"{maximum}. Make it shorter, in {language_name(language)}, with the same meaning. "
                           + (f"End with the word '{last}'. " if last else "") + f"Output only the subtitle.\n\n{result}", 120))
    if not result:
        return "", "empty"
    if len(result) > maximum:
        return result, "long"
    if new_words(text, result):
        return result, "words"
    if last and _last_word(result).casefold() != last.casefold():
        return result, "broken"
    return result, ""
