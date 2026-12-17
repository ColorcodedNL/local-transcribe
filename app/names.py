"""De namenlijst: namen van mensen, merken en plaatsen zoals ze gespeld moeten worden, bijvoorbeeld de naam van een
presentator. Anders dan de correctielijst (vocabulary.py) staat er geen foute kant bij: na het gewone transcriberen
zoekt de app per zin naar iets dat op een naam lijkt, en alleen zo'n zin gaat nog een keer door Whisper met die
paar namen als prompt (languages.with_names). Gemeten 17 december: een prompt over de hele opname helpt soms, maar
kan een clip met een muziekintro helemaal leeg ("MUZIEK") maken; per zin en met terugval kan dat niet.

Opslag zoals de correctielijst: names.json in de supportmap, en in de gedeelde map van refine.words_folder als
local-transcribe-names.json. Een eigen bestand, zodat een oudere versie van de app, die alleen de correctielijst
kent, de namen niet weggooit. Per regel een id, een tijd en de Mac die hem veranderde; verwijderen laat een
grafsteen achter; samenvoegen per regel, de nieuwste wint.

Alleen de standaardbibliotheek.
"""
import csv
import difflib
import io
import json
import os
import re
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, field

FORMAT = "local-transcribe-names"
VERSION = 1
SHARED_NAME = "local-transcribe-names.json"
MAX_TEXT = 100
MAX_ENTRIES = 5000
TOMBSTONE_DAYS = 180

MIN_LENGTH = 4          # kortere namen lijken op te veel gewone woorden
MIN_LIKENESS = 0.75     # hoe sterk een stuk tekst op een naam moet lijken (na gelijkmaken van de klank); een zin
                        # die ten onrechte lijkt, kost alleen een extra ronde: de nieuwe versie telt alleen met de naam erin
SHORT_LIKENESS = 0.85   # voor een naam van hooguit 5 klanken: anders lijkt "willen" al op "Willie"
LOWER_LIKENESS = 0.9    # voor een stuk in kleine letters midden in een zin: Whisper schrijft een naam vrijwel altijd met
                        # een hoofdletter, ook verkeerd gespeld ("Carbate"); anders leek "gedoken" al op "Gökmen" (17 dec)
MAX_PER_SENTENCE = 5    # zoveel namen hooguit in één prompt


@dataclass
class Name:
    name: str
    note: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    modified: int = 0
    by: str = ""
    deleted: bool = False


def _spaces(text):
    return re.sub(r"\s+", " ", str(text or "")).strip()


def now_ms():
    return int(time.time() * 1000)


def key(entry):
    return _spaces(entry.name).casefold()


def to_dict(entry):
    return {"id": entry.id, "name": entry.name, "note": entry.note, "modified": entry.modified, "by": entry.by,
            "deleted": entry.deleted}


def from_dict(data):
    """Een regel uit een bestand of van het venster, of None als hij niet deugt."""
    if not isinstance(data, dict):
        return None
    name, note = data.get("name", ""), data.get("note", "")
    if not isinstance(name, str) or not isinstance(note, str):
        return None
    name, note = _spaces(name), _spaces(note)
    deleted = data.get("deleted") is True
    if (not name and not deleted) or len(name) > MAX_TEXT or len(note) > MAX_TEXT:
        return None
    ident = data.get("id")
    if not isinstance(ident, str) or not re.fullmatch(r"[0-9A-Za-z_-]{1,64}", ident):
        ident = uuid.uuid4().hex
    modified = data.get("modified")
    modified = int(modified) if isinstance(modified, (int, float)) and not isinstance(modified, bool) and modified > 0 else 0
    by = data.get("by") if isinstance(data.get("by"), str) else ""
    return Name(name, note, ident, modified, by[:100], deleted)


def newer(a, b):
    return max(a, b, key=lambda e: (e.modified, e.deleted, e.by, e.name, e.note))


def merge(*lists):
    out = {}
    for entries in lists:
        for entry in entries or ():
            have = out.get(entry.id)
            out[entry.id] = entry if have is None else newer(have, entry)
    cutoff = now_ms() - TOMBSTONE_DAYS * 86400000
    return sorted((e for e in out.values() if not (e.deleted and e.modified < cutoff)), key=lambda e: e.id)


def active(entries):
    """De namen die gelden, op alfabet; twee keer dezelfde naam (op twee Macs tegelijk): de nieuwste."""
    best = {}
    for entry in entries:
        if entry.deleted or not _spaces(entry.name):
            continue
        k = key(entry)
        best[k] = entry if k not in best else newer(best[k], entry)
    return sorted(best.values(), key=lambda e: (key(e), e.name, e.id))


class Unreadable(Exception):
    """Het bestand bestaat maar is geen namenlijst."""


def read_file(path):
    try:
        raw = open(path, "rb").read()
    except FileNotFoundError:
        return []
    except OSError as error:
        raise Unreadable(str(error)) from error
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as error:
        raise Unreadable("geen JSON") from error
    if not isinstance(data, dict) or data.get("format") != FORMAT or not isinstance(data.get("entries"), list):
        raise Unreadable("geen namenlijst")
    if not isinstance(data.get("version"), int) or data["version"] > VERSION:
        raise Unreadable(f"versie {data.get('version')!r}")
    return [e for e in (from_dict(d) for d in data["entries"][:MAX_ENTRIES * 2]) if e is not None]


def write_file(path, entries):
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    body = json.dumps({"format": FORMAT, "version": VERSION, "entries": [to_dict(e) for e in entries]},
                      ensure_ascii=False, indent=1).encode("utf-8")
    fd, tmp = tempfile.mkstemp(prefix=".names-", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(body)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class Store:
    """De namen van deze Mac, en zo nodig het bestand in de gedeelde map. Werkt zoals vocabulary.Store."""

    def __init__(self, local_path, folder=lambda: "", who=lambda: ""):
        self.local_path, self.folder, self.who = str(local_path), folder, who
        self.lock = threading.Lock()
        self.status = "local"

    def shared_path(self):
        folder = (self.folder() or "").strip()
        return os.path.join(folder, SHARED_NAME) if folder else ""

    def _sync(self, change=None):
        try:
            local = read_file(self.local_path)
        except Unreadable:
            local = []
        shared_path, shared, status = self.shared_path(), None, "local"
        if shared_path:
            if not os.path.isdir(os.path.dirname(shared_path)):
                status = "offline"
            else:
                try:
                    shared, status = read_file(shared_path), "shared"
                except Unreadable:
                    status = "unreadable"
        merged = merge(local, shared or [])
        if change is not None:
            merged = merge(merged, change(merged))
        if len(merged) > MAX_ENTRIES:
            raise ValueError("te veel namen")
        if [to_dict(e) for e in merged] != [to_dict(e) for e in merge(local)]:
            write_file(self.local_path, merged)
        if status == "shared" and [to_dict(e) for e in merged] != [to_dict(e) for e in merge(shared)]:
            try:
                write_file(shared_path, merged)
            except OSError:
                status = "offline"
        self.status = status
        return merged

    def entries(self):
        with self.lock:
            return self._sync()

    def names(self):
        """De namen die gelden, als tekst."""
        return [e.name for e in active(self.entries())]

    def save(self, data):
        """Een naam toevoegen of veranderen (name, note, eventueel id). Dezelfde naam bestaat al: die verandert."""
        entry = from_dict({**(data if isinstance(data, dict) else {}), "deleted": False})
        if entry is None:
            return None
        given = isinstance(data.get("id"), str) and data["id"] == entry.id

        def change(entries):
            if not given:
                same = next((e for e in active(entries) if key(e) == key(entry)), None)
                if same is not None:
                    entry.id = same.id
            entry.modified = max(now_ms(), 1 + max((e.modified for e in entries if e.id == entry.id), default=0))
            entry.by = self.who()
            return [entry]
        with self.lock:
            self._sync(change)
        return entry

    def delete(self, ident):
        found = []

        def change(entries):
            for e in entries:
                if e.id == ident and not e.deleted:
                    found.append(e)
                    return [Name(e.name, e.note, e.id, max(now_ms(), e.modified + 1), self.who(), True)]
            return []
        with self.lock:
            self._sync(change)
        return bool(found)

    def add_many(self, rows):
        """Namen uit een import. Geeft (toegevoegd, veranderd, ongewijzigd)."""
        counts = [0, 0, 0]

        def change(entries):
            by_key = {key(e): e for e in active(entries)}
            out, stamp = [], now_ms()
            for row in rows:
                entry = from_dict(row)
                if entry is None:
                    continue
                same = by_key.get(key(entry))
                if same is not None and (same.name, same.note) == (entry.name, entry.note or same.note):
                    counts[2] += 1
                    continue
                if same is not None:
                    entry.id = same.id
                    entry.note = entry.note or same.note
                    stamp = max(stamp, same.modified + 1)
                counts[0 if same is None else 1] += 1
                entry.modified, entry.by = stamp, self.who()
                by_key[key(entry)] = entry
                out.append(entry)
            return out
        with self.lock:
            self._sync(change)
        return tuple(counts)


# --- CSV ---

CSV_FIELDS = ("name", "note")


def to_csv(entries):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(CSV_FIELDS)
    for e in active(entries):
        writer.writerow((e.name, e.note))
    return out.getvalue()


def from_csv(text):
    """Namen uit CSV-tekst: een kolom naam en eventueel een notitie. Een kopregel mag; komma, puntkomma of tab.
    Geeft (regels, overgeslagen regelnummers)."""
    text = text.lstrip("\ufeff")
    # Het scheidingsteken uit de eerste regels die er een hebben: de notitie mag ontbreken, dus de Sniffer van csv
    # raakt de weg kwijt als de meeste regels alleen een naam zijn.
    lines = [line for line in text.splitlines()[:50] if line.strip()]
    delimiter = max(";\t,", key=lambda d: sum(d in line for line in lines)) if lines else ","
    if not any(delimiter in line for line in lines):
        delimiter = ","
    rows, skipped = [], []
    for n, row in enumerate(csv.reader(io.StringIO(text), delimiter=delimiter), 1):
        cells = [c.strip() for c in row]
        if not any(cells):
            continue
        if n == 1 and cells[0].casefold() in ("name", "naam", "names", "namen"):
            continue
        row = {"name": cells[0], "note": cells[1] if len(cells) > 1 else ""}
        if from_dict(row) is None:
            skipped.append(n)
            continue
        rows.append(row)
    return rows, skipped


# --- lijkt een stuk tekst op een naam? ---

def sound(text):
    """Een naam of stuk tekst zoals het klinkt, ruw: kleine letters zonder accenten en leestekens, en klanken die
    Whisper door elkaar haalt gelijk (c/k, ch/g, th/t, ij/y, z/s, dubbele letters)."""
    import unicodedata
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if c.isalnum())
    for a, b in (("ch", "g"), ("th", "t"), ("ck", "k"), ("c", "k"), ("ij", "y"), ("ei", "y"), ("z", "s"),
                 ("dt", "t"), ("ph", "f")):
        text = text.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", text)


def candidates(words, wanted):
    """De namen uit `wanted` waar een stuk van `words` (de woorden van één zin, als tekst) op lijkt maar die er niet
    al goed staan. Een naam van n woorden wordt vergeleken met n-1, n en n+1 woorden achter elkaar."""
    plain = [re.sub(r"^\W+|\W+$", "", w) for w in words]
    plain = [w for w in plain if w]
    text = " ".join(plain).casefold()
    found = []
    for name in wanted:
        parts = name.split()
        target = sound(name)
        if len(target) < MIN_LENGTH:
            continue
        if re.search(rf"(?<![^\W_]){re.escape(name.casefold())}(?![^\W_])", text):
            continue   # staat er al goed
        need = MIN_LIKENESS if len(target) > 5 else SHORT_LIKENESS
        capital = name[:1] != name[:1].lower()
        best = 0.0
        for size in {max(len(parts) - 1, 1), len(parts), len(parts) + 1}:
            for start in range(0, max(len(plain) - size + 1, 0)):
                piece = sound("".join(plain[start:start + size]))
                if not piece:
                    continue
                likeness = difflib.SequenceMatcher(None, piece, target).ratio()
                likeness = likeness if piece[0] == target[0] else likeness - 0.1   # de eerste klank telt zwaar
                lower = start > 0 and all(w[:1] == w[:1].lower() for w in plain[start:start + size])
                if capital and lower and likeness < LOWER_LIKENESS:
                    continue
                best = max(best, likeness)
        if best >= need:
            found.append((best, name))
    return [name for _, name in sorted(found, key=lambda f: -f[0])[:MAX_PER_SENTENCE]]


def present(text, name):
    """Staat de naam (als hele woorden, hoofdletters maken niet uit) in de tekst?"""
    return re.search(rf"(?<![^\W_]){re.escape(_spaces(name).casefold())}(?![^\W_])", _spaces(text).casefold()) is not None
