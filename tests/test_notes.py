"""Wat is er nieuw: de notes in de app (notes.nl.md, notes.en.md), het venster na een update en het stuk voor GitHub.

Draaien: python3 -B tests/test_notes.py
"""
import ast
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, "app")
import notes  # noqa: E402

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("OK   " if ok else "FOUT ") + name + ("" if ok else f"  {detail}"))
    fails += 0 if ok else 1


APP_VERSION = re.search(r'^APP_VERSION = "(\d+\.\d+\.\d+)"', Path("app/transcribe.py").read_text(), re.M).group(1)
CODE_FILES = ast.literal_eval(re.search(r"^CODE_FILES = (\[.*?\])", Path("tools/make_manifest.py").read_text(), re.M).group(1))

# --- de bestanden zelf
texts = {lang: Path("app", name).read_text(encoding="utf-8") for lang, name in notes.FILES.items()}
versions = {lang: [v for v, _ in notes.sections(text)] for lang, text in texts.items()}
check("notes.py en beide notes in CODE_FILES (anders laat een code-update ze weg)",
      {"notes.py", *notes.FILES.values()} <= set(CODE_FILES))
check(f"beide talen hebben een stuk voor de huidige versie {APP_VERSION} (anders bouwt build_update.sh niet)",
      all(APP_VERSION in v for v in versions.values()), versions)
check("beide talen hebben dezelfde versies in dezelfde volgorde", versions["nl"] == versions["en"], versions)
check("nieuwste bovenaan", all(v == sorted(v, key=notes.version_tuple, reverse=True) for v in versions.values()), versions)
check("geen leeg stuk", all(body for text in texts.values() for _, body in notes.sections(text)))
check("hooguit één versie hoger dan de app (de notes van de volgende release, alvast geschreven)",
      all(len([v for v in vs if notes.version_tuple(v) > notes.version_tuple(APP_VERSION)]) <= 1
          for vs in versions.values()), versions)

# --- lezen en omzetten
SAMPLE = """Uitleg voor wie schrijft, wordt overgeslagen.

# 0.12.0

Inleiding op
twee regels.<!-- github --> Neem de dmg hieronder.<!-- /github -->

## Nieuw
- **Vet** en `code` <script>alert(1)</script>
  met een vervolgregel
- Een [link](https://example.com/x) wordt tekst

# 0.11.0
- Ouder punt

# 0.9.0
- Heel oud
"""
check("stukken per versie, uitleg erboven weg", [v for v, _ in notes.sections(SAMPLE)] == ["0.12.0", "0.11.0", "0.9.0"])
check("section geeft één stuk, None als het er niet is",
      notes.section(SAMPLE, "0.11.0") == "- Ouder punt" and notes.section(SAMPLE, "0.10.0") is None)
html = notes.to_html(notes.for_app(notes.section(SAMPLE, "0.12.0")))
check("html: alinea, kopje, lijst", html.startswith("<p>Inleiding op twee regels.</p><h3>Nieuw</h3><ul><li>"), html)
check("html: escapet alles, ook binnen vet", "<script>" not in html and "&lt;script&gt;" in html, html)
check("html: wat alleen voor GitHub is staat niet in de app", "dmg" not in html and "github" not in html, html)
check("GitHub: de zin staat erin, zonder markeringen",
      notes.for_github(notes.section(SAMPLE, "0.12.0")).startswith("Inleiding op\ntwee regels. Neem de dmg hieronder.\n"))
check("html: vet en code", "<b>Vet</b>" in html and "<code>code</code>" in html, html)
check("html: vervolgregel hoort bij het punt", "</script>alert" not in html and "met een vervolgregel</li>" in html, html)
check("html: een link wordt gewone tekst (geen klik die het venster wegstuurt)", "<a" not in html and "link wordt tekst" in html, html)

real_read = notes.read
notes.read = lambda language: SAMPLE
n = notes.news("nl", "0.12.0", "0.9.0")
check("na een update: alles na de vorige versie, nieuwste eerst", [s["version"] for s in n["sections"]] == ["0.12.0", "0.11.0"], n)
check("na een update: de vorige versie gaat mee", n["since"] == "0.9.0" and n["version"] == "0.12.0")
n = notes.news("nl", "0.12.0")
check("vanuit het menu: alleen deze versie", [s["version"] for s in n["sections"]] == ["0.12.0"] and n["since"] is None, n)
n = notes.news("nl", "0.11.0", "0.9.0")
check("een stuk voor een nieuwere versie (terugval naar een oudere update) blijft weg",
      [s["version"] for s in n["sections"]] == ["0.11.0"], n)
check("een versie zonder stuk: een lege lijst, geen fout", notes.news("nl", "0.13.0")["sections"] == [])
notes.read = lambda language: (_ for _ in ()).throw(OSError("weg"))
check("notes onleesbaar: een lege lijst, geen fout", notes.news("en", "0.12.0")["sections"] == [])
notes.read = real_read
check("read zonder code-update leest uit app/", notes.read("en") == texts["en"] and notes.read("nl") == texts["nl"])

# --- de laatst getoonde versie
folder = Path(tempfile.mkdtemp())
seen = notes.Seen(lambda: folder)
check("verse installatie: geen venster, wel de versie onthouden",
      seen.begin("0.11.0", used_before=False) is False and seen.read() == "0.11.0")
check("zelfde versie opnieuw gestart: geen venster", seen.begin("0.11.0", used_before=True) is False)
check("update: venster, met de vorige versie", seen.begin("0.12.0", used_before=True) is True and seen.since == "0.11.0")
check("nog niet gesloten: bij de volgende start weer", notes.Seen(folder).begin("0.12.0", True) is True)
seen.done("0.12.0")
check("gesloten: gezien, ook na een herstart", not seen.pending and notes.Seen(folder).begin("0.12.0", True) is False)
check("terugval naar een oudere versie: geen venster", notes.Seen(folder).begin("0.11.0", True) is False)
other = Path(tempfile.mkdtemp())
check("update van voor deze functie (de app draaide al, geen bestand): venster zonder vorige versie",
      notes.Seen(other).begin("0.12.0", used_before=True) is True and notes.Seen(other).since is None)
(other / notes.SEEN_NAME).write_text("onzin")
check("onleesbaar bestand telt als geen bestand", notes.Seen(other).read() is None)

# --- het stuk voor GitHub
out = subprocess.run([sys.executable, "-B", "app/notes.py", "en", APP_VERSION], capture_output=True, text=True)
check("notes.py en <versie> geeft het Engelse stuk voor GitHub, zonder markeringen", out.returncode == 0
      and out.stdout.strip() == notes.for_github(notes.section(texts["en"], APP_VERSION)).strip()
      and "<!--" not in out.stdout and ".dmg" in out.stdout, out.stderr)
out = subprocess.run([sys.executable, "-B", "app/notes.py", "en", APP_VERSION, "--app"], capture_output=True, text=True)
check("notes.py en <versie> --app geeft het stuk zonder wat alleen voor GitHub is (Sparkle)", out.returncode == 0
      and out.stdout.strip() == notes.for_app(notes.section(texts["en"], APP_VERSION)).strip()
      and "<!--" not in out.stdout, out.stderr)
out = subprocess.run([sys.executable, "-B", "app/notes.py", "en", "0.0.1"], capture_output=True, text=True)
check("notes.py met een versie zonder stuk faalt", out.returncode != 0)

print("ALLES OK" if not fails else f"{fails} FOUT")
sys.exit(1 if fails else 0)
