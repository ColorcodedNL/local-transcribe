"""Wat is er nieuw: de release notes die met de app meekomen, in het Nederlands en het Engels.

notes.nl.md en notes.en.md staan in app/ en reizen mee in de code-update en de dmg, dus het venster toont ze
ook zonder internet. Elke versie is een kopje "# 0.11.0", nieuwste bovenaan; daaronder gewone tekst, "## Kopje"
en regels die met "- " beginnen. Wat boven het eerste versiekopje staat is uitleg voor wie de notes schrijft.

Het Engelse stuk van een versie is ook de tekst van de release op GitHub (scripts/build_update.sh). Wat tussen
<!-- github --> en <!-- /github --> staat (zoals "neem de dmg hieronder") komt alleen op GitHub, niet in de app:

    python3 app/notes.py en 0.11.0        het stuk van 0.11.0 zoals het in notes.en.md staat

Na een update toont het venster één keer alles wat nieuwer is dan de laatst getoonde versie. Die staat in
seen-version in de map van de app; een verse installatie krijgt geen venster, alleen dat bestand.
Dit deel importeert niets van de app zelf, zodat het script hierboven zonder de app draait.
"""
import html
import re
import sys
from pathlib import Path

FILES = {"nl": "notes.nl.md", "en": "notes.en.md"}
SEEN_NAME = "seen-version"
VERSION_LINE = re.compile(r"^# (\d+\.\d+\.\d+)\s*$")
VERSION = re.compile(r"^\d+\.\d+\.\d+$")
GITHUB_ONLY = re.compile(r"<!-- github -->(.*?)<!-- /github -->", re.S)


def for_app(markdown):
    """Zonder wat alleen voor GitHub is."""
    return GITHUB_ONLY.sub("", markdown)


def for_github(markdown):
    """Met wat alleen voor GitHub is, zonder de markeringen."""
    return GITHUB_ONLY.sub(lambda m: m.group(1), markdown)


def version_tuple(text):
    return tuple(int(n) for n in text.split("."))


def read(language):
    """De tekst van de notes in deze taal. Met shell 5 of hoger uit de gecontroleerde code-update in het geheugen,
    net als de pagina's van het venster; anders uit de map naast dit bestand."""
    name = FILES["nl" if language == "nl" else "en"]
    try:
        import app_shell
        reader = getattr(app_shell, "read_text", None)
    except ImportError:
        reader = None
    if reader:
        return reader(name)
    return Path(__file__).with_name(name).read_text(encoding="utf-8")


def sections(text):
    """[(versie, tekst)] in de volgorde van het bestand. De tekst is de markdown onder het kopje, zonder lege
    regels aan het begin en eind."""
    found, current, lines = [], None, []
    for line in text.splitlines():
        match = VERSION_LINE.match(line)
        if match:
            if current:
                found.append((current, "\n".join(lines).strip()))
            current, lines = match.group(1), []
        elif current:
            lines.append(line.rstrip())
    if current:
        found.append((current, "\n".join(lines).strip()))
    return found


def section(text, version):
    """De tekst van één versie, of None."""
    return next((body for found, body in sections(text) if found == version), None)


def _inline(text):
    """Eén regel: eerst alles escapen, dan **vet**, `code` en [tekst](link). Een link wordt gewone tekst: een klik
    zou het venster van de app naar die pagina sturen."""
    out = html.escape(text, quote=False)
    out = re.sub(r"\[([^\]]+)\]\([^)\s]+\)", r"\1", out)
    out = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", out)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    return out


def to_html(markdown):
    """Het kleine stukje markdown dat de notes gebruiken, als html voor het venster."""
    out, paragraph, items = [], [], []

    def flush():
        if paragraph:
            out.append("<p>" + " ".join(paragraph) + "</p>")
            paragraph.clear()
        if items:
            out.append("<ul>" + "".join(f"<li>{item}</li>" for item in items) + "</ul>")
            items.clear()

    for raw in markdown.splitlines():
        line = raw.strip()
        if not line:
            flush()
        elif line.startswith("#"):
            flush()
            out.append(f"<h3>{_inline(line.lstrip('#').strip())}</h3>")
        elif line.startswith(("- ", "* ")):
            if paragraph:
                flush()
            items.append(_inline(line[2:].strip()))
        elif items and raw[:1].isspace():
            items[-1] += " " + _inline(line)     # een ingesprongen vervolgregel hoort bij het vorige punt
        else:
            if items:
                flush()
            paragraph.append(_inline(line))
    flush()
    return "".join(out)


def news(language, current, since=None):
    """Wat het venster toont: de versies na `since` tot en met `current`, nieuwste eerst. Zonder `since` alleen
    `current`. Een versie zonder stuk in de notes slaat het over."""
    try:
        text = read(language)
    except OSError:
        text = ""
    now = version_tuple(current)
    after = version_tuple(since) if since and VERSION.match(since) else None
    shown = [{"version": version, "html": to_html(for_app(body))} for version, body in sections(text)
             if version_tuple(version) <= now and (version_tuple(version) > after if after else version == current)]
    shown.sort(key=lambda s: version_tuple(s["version"]), reverse=True)
    return {"version": current, "since": since if after else None, "sections": shown}


class Seen:
    """De laatst getoonde versie, in een bestand in de map van de app. `folder` is een map, of een functie die de
    map geeft: dan telt de plek van het moment (tests zetten de map van de app pas na het importeren)."""

    def __init__(self, folder):
        self.folder = folder
        self.pending, self.since = False, None

    @property
    def path(self):
        return Path(self.folder() if callable(self.folder) else self.folder) / SEEN_NAME

    def read(self):
        try:
            text = self.path.read_text().strip()
        except OSError:
            return None
        return text if VERSION.match(text) else None

    def write(self, version):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(version + "\n")
        except OSError as error:
            print(f"Wat is er nieuw: {SEEN_NAME} niet bewaard ({error})")

    def begin(self, current, used_before):
        """Bij de start. `used_before`: de app draaide al eerder op deze Mac (er was al een sleutel of config).
        Een verse installatie krijgt geen venster; een update van voor deze functie wel, zonder vorige versie."""
        seen = self.read()
        if seen is None and not used_before:
            self.write(current)
            self.pending, self.since = False, None
        elif seen is None:
            self.pending, self.since = True, None
        else:
            self.pending = version_tuple(seen) < version_tuple(current)
            self.since = seen if self.pending else None
        return self.pending

    def done(self, current):
        """Het venster is gesloten: deze versie is gezien."""
        self.write(current)
        self.pending, self.since = False, None


if __name__ == "__main__":
    # --app: zonder wat alleen voor GitHub is (de notes in het updatevenster van Sparkle, scripts/build_appcast.sh)
    in_app = "--app" in sys.argv[3:]
    if len(sys.argv) - in_app != 3 or sys.argv[1] not in FILES or not VERSION.match(sys.argv[2]):
        sys.exit("Gebruik: python3 app/notes.py en|nl <versie> [--app]")
    body = section(Path(__file__).with_name(FILES[sys.argv[1]]).read_text(encoding="utf-8"), sys.argv[2])
    if body is None:
        sys.exit(f"Geen stuk voor {sys.argv[2]} in {FILES[sys.argv[1]]}")
    print((for_app(body) if in_app else for_github(body)).strip())
