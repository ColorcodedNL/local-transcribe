"""Een proxy (een kleine mp4 op een webadres) gebruiken alsof hij een bestand op deze Mac is, zonder hem helemaal op
te halen. Refine speelt er een opname mee af als het origineel niet bereikbaar is.

Hoe: een leeg bestand in de tijdelijke map, even groot als de proxy (het neemt pas ruimte in waar iets staat). Bij het
openen komt daar de kop in: de inhoudsopgave van de mp4. Wil iemand een stukje zien, dan zegt ffprobe met die
inhoudsopgave welke bytes dat zijn, en alleen die worden opgehaald. ffmpeg leest daarna het bestand alsof het
compleet is. ffmpeg zelf praat dus nooit met het netwerk (onze build kan dat ook niet), en het dataverkeer is
ongeveer wat iemand bekijkt.

Het adres is een ondertekende link die verloopt; `renew` vraagt dan een verse. Er gaat geen inlog mee naar dat adres.

Bewaren (de instelling iconik.keep_proxies, standaard uit): een proxy die helemaal binnen is, krijgt een plek in de
supportmap: `proxies/<bron>/<sleutel>.mp4` met een .json ernaast (welke proxy, en aan de datum wanneer hij het laatst
gebruikt is). Openen haalt dan niets meer op. Na KEEP_DAYS dagen niet gebruikt gaat hij weg.
"""
import atexit
import json
import os
import shutil
import struct
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import requests

import base
import items
from base import L

FIRST_BYTES = 256 * 1024          # de eerste vraag: meestal staat de kop vooraan en is dit er al een deel van
MAX_INDEX = 64 * 1024 * 1024      # een grotere inhoudsopgave is geen gewone proxy
PIECE = 4 * 1024 * 1024           # per keer bij alles ophalen, zodat de speler ertussen kan
MARGIN = 1.0                      # seconden extra aan beide kanten: ffmpeg begint op het sleutelbeeld ervoor
TIMEOUT = (10, 30)
TRIES, RETRY_WAIT = 3, 1.0        # per stuk bij alles ophalen
EXPIRED = (400, 401, 403)         # zo weigert opslag een verlopen link (Google geeft 400)
PREFIX = "local-transcribe-proxy-"
KEEP_DIR = base.SUPPORT_DIR / "proxies"
KEEP_DAYS = 30
KEEP_FREE = 5 * 1024 ** 3         # zoveel moet er vrij blijven op de schijf, anders niet bewaren

_folder = None
_folder_lock = threading.Lock()


class ProxyError(Exception):
    pass


def _failed():
    return ProxyError(L("De proxy kon niet worden opgehaald.", "The proxy could not be fetched."))


def _temp_folder():
    """De tijdelijke map van deze start. Wat een vorige start door een crash liet staan, gaat na een dag weg."""
    global _folder
    with _folder_lock:
        if _folder is None or not _folder.is_dir():
            for old in Path(tempfile.gettempdir()).glob(PREFIX + "*"):
                try:
                    if time.time() - old.stat().st_mtime > 86400:
                        shutil.rmtree(old, ignore_errors=True)
                except OSError:
                    pass
            _folder = Path(tempfile.mkdtemp(prefix=PREFIX))
            atexit.register(shutil.rmtree, _folder, True)
        return _folder


class Proxy:
    """Eén proxy. `path` is het bestand voor ffmpeg; roep eerst `need` aan voor de tijd die je gaat lezen."""

    def __init__(self, url, renew=None):
        self.url, self.renew = url, renew
        self.size, self.fetched = 0, 0
        self.closed = False
        self.on_full = None          # wordt aangeroepen als alles binnen is (bewaren)
        self._everything = threading.Lock()   # één keer tegelijk alles ophalen
        self._have = []               # opgehaalde stukken als (begin, eind), op volgorde en zonder overlap
        self._lock = threading.Lock()
        self._renewing = threading.Lock()
        handle, name = tempfile.mkstemp(suffix=".mp4", dir=_temp_folder())
        self.path, self._file = Path(name), handle
        try:
            self._start()
        except BaseException:
            self.close()
            raise

    def _start(self):
        self._read_index()
        self.need(0, 1)               # ffmpeg kijkt bij het openen altijd ook even naar het begin

    def close(self):
        with self._lock:
            if self.closed:
                return
            self.closed = True
            os.close(self._file)
        self.path.unlink(missing_ok=True)

    # --- ophalen ---

    def _request(self, start, end):
        """De bytes start tot end (end telt niet mee). Een verlopen link wordt één keer ververst."""
        for attempt in (1, 2):
            url = self.url
            try:
                with requests.get(url, headers={"Range": f"bytes={start}-{end - 1}", "Accept-Encoding": "identity"},
                                  timeout=TIMEOUT, stream=True) as response:
                    if response.status_code == 206:
                        total = int(response.headers.get("Content-Range", "").rpartition("/")[2])
                        body = response.content
                        if self.size and total != self.size:
                            raise ProxyError(L("De proxy is intussen veranderd. Open Refine opnieuw.",
                                               "The proxy has changed in the meantime. Open Refine again."))
                        if len(body) != min(end, total) - start:
                            raise _failed()
                        return body, total
                    status = response.status_code
            except (requests.RequestException, ValueError) as error:
                base.print(f"Proxy ophalen lukte niet ({type(error).__name__}).")   # nooit het adres zelf in het log
                raise _failed() from None
            if attempt == 1 and status in EXPIRED and self.renew:
                with self._renewing:
                    if self.url == url:
                        self.url = self.renew() or url
                continue
            base.print(f"Proxy ophalen lukte niet (HTTP {status}).")
            raise _failed()

    def _missing(self, start, end):
        gaps, at = [], start
        with self._lock:
            for a, b in self._have:
                if b <= at:
                    continue
                if a >= end:
                    break
                if a > at:
                    gaps.append((at, a))
                at = max(at, b)
        if at < end:
            gaps.append((at, end))
        return gaps

    def _put(self, start, body):
        with self._lock:
            if self.closed:
                raise _failed()
            done = 0
            while done < len(body):
                done += os.pwrite(self._file, body[done:], start + done)
            merged = []
            for a, b in sorted([*self._have, (start, start + len(body))]):
                if merged and a <= merged[-1][1]:
                    merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
                else:
                    merged.append((a, b))
            self._have = merged
            self.fetched = sum(b - a for a, b in merged)

    def _fill(self, start, end):
        for a, b in self._missing(max(start, 0), min(end, self.size)):
            self._put(a, self._request(a, b)[0])

    def _fill_patiently(self, start, end):
        """Zoals _fill, maar één hapering van het netwerk kost niet de hele proxy."""
        for attempt in range(1, TRIES + 1):
            try:
                return self._fill(start, end)
            except ProxyError:
                if attempt == TRIES or self.closed:
                    raise
                time.sleep(attempt * RETRY_WAIT)

    def _read(self, start, end):
        self._fill(start, end)
        return os.pread(self._file, end - start, start)

    # --- de mp4 ---

    def _read_index(self):
        """Haalt de kop op: de vakken ftyp en moov, waar die ook staan. Van de rest alleen de naam en de lengte."""
        body, total = self._request(0, FIRST_BYTES)
        self.size = total
        os.ftruncate(self._file, total)
        self._put(0, body)
        at, found = 0, False
        for _ in range(100):
            if at + 8 > total:
                break
            head = self._read(at, min(at + 16, total))
            length, kind = struct.unpack(">I4s", head[:8])
            if length == 1 and len(head) == 16:
                length = struct.unpack(">Q", head[8:16])[0]
            elif length == 0:
                length = total - at
            if length < 8 or at + length > total or (at == 0 and kind != b"ftyp") or kind == b"moof":
                break
            if kind in (b"ftyp", b"moov"):
                if length > MAX_INDEX:
                    break
                self._fill(at, at + length)
                found = found or kind == b"moov"
            at += length
        if not found:
            raise ProxyError(L("Deze proxy kan Refine niet afspelen.", "Refine cannot play this proxy."))

    def need(self, start, seconds):
        """Zorgt dat alles tussen start en start + seconds in het bestand staat."""
        first = max(start - MARGIN, 0)
        out = subprocess.run(["ffprobe", "-v", "error", "-read_intervals", f"{first:.3f}%{start + seconds + MARGIN:.3f}",
                              "-show_entries", "packet=pos,size", "-of", "json", str(self.path)],
                             capture_output=True, text=True, timeout=60).stdout
        try:
            packets = [(int(p["pos"]), int(p["size"])) for p in json.loads(out or "{}").get("packets", []) if "pos" in p]
        except ValueError:
            packets = []
        if not packets:
            raise _failed()
        self._fill(min(at for at, _ in packets), max(at + size for at, size in packets))

    def need_all(self, progress=None):
        """Haalt de rest ook op (voor de golfvormen, of om te bewaren). Is een andere draad daar al mee bezig, dan
        wacht deze daarop, met diens voortgang."""
        while not self._everything.acquire(timeout=0.5):
            if progress:
                progress(self.fetched / self.size)
        try:
            for at in range(0, self.size, PIECE):
                self._fill_patiently(at, at + PIECE)
                if progress:
                    progress(min((at + PIECE) / self.size, 1.0))
            if self.on_full:
                self.on_full()
        finally:
            self._everything.release()


class Kept(Proxy):
    """Een bewaarde proxy: alles is er al. Hij krijgt een eigen naam in de tijdelijke map (een link, geen kopie), zodat
    opruimen in Instellingen een clip die nu open staat niet onder de speler vandaan haalt."""

    def __init__(self, path):
        self._source = path
        super().__init__("")

    def _start(self):
        os.close(self._file)
        self.path.unlink()
        _link(self._source, self.path)
        self._file = os.open(self.path, os.O_RDONLY)
        self.size = self.fetched = os.fstat(self._file).st_size
        self._have = [(0, self.size)]


def open_item(item, found, offers):
    """Opent `found` (uit de lijst van de connector) voor een item: de bewaarde als die er is, anders via het adres.
    `offers()` geeft de lijst opnieuw, voor een vers adres."""
    def renew():
        return next((p["url"] for p in offers() if p["id"] == found["id"]), None)
    return open_kept(item, found) or Proxy(found["url"], renew)


# --- bewaren op deze Mac ---

def _link(source, target):
    try:
        os.link(source, target)
    except OSError:                   # een andere schijf, of een schijf zonder harde links
        shutil.copyfile(source, target)


def _kept_paths(item):
    return items.path(KEEP_DIR, item, ".mp4"), items.path(KEEP_DIR, item, ".json")


def _same(a, b):
    return a.get("id") == b.get("id") and a.get("size") == b.get("size")


def kept(item):
    """De bewaarde proxy van dit item zoals de connector hem gaf (zonder adres), of None."""
    movie, note = _kept_paths(item)
    try:
        data = json.loads(note.read_text())
        return data["proxy"] if movie.stat().st_size == data["bytes"] else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def open_kept(item, found=None):
    """Opent de bewaarde proxy, of geeft None: er is er geen, of `found` (wat Iconik nu heeft) is een andere."""
    have = kept(item)
    if have is None or (found is not None and not _same(have, found)):
        return None
    movie, note = _kept_paths(item)
    opened = Kept(movie)
    os.utime(note)                    # weer gebruikt: de dagen tellen opnieuw
    return opened


def keep(item, opened, found):
    """Bewaart een proxy die helemaal binnen is. Lukt dat niet, dan werkt alles nog, alleen is er de volgende keer
    weer iets op te halen."""
    movie, note = _kept_paths(item)
    have = kept(item)
    if opened.fetched != opened.size or (have is not None and _same(have, found)):
        return
    temp = movie.with_name(movie.name + ".tmp")
    try:
        movie.parent.mkdir(parents=True, exist_ok=True)
        temp.unlink(missing_ok=True)
        note.unlink(missing_ok=True)   # eerst weg: een halve wissel mag nooit voor de oude proxy doorgaan
        _link(opened.path, temp)
        os.replace(temp, movie)
        data = {"proxy": {k: v for k, v in found.items() if k != "url"}, "bytes": opened.size}
        note_temp = note.with_name(note.name + ".tmp")
        note_temp.write_text(json.dumps(data))
        os.replace(note_temp, note)
    except OSError as error:
        base.print(f"Proxy bewaren lukte niet ({error.strerror or type(error).__name__}).")


def room(size):
    """Of er plaats is om een proxy van deze grootte te bewaren."""
    try:
        return shutil.disk_usage(base.SUPPORT_DIR).free - size > KEEP_FREE
    except OSError:
        return False


def drop(item):
    """De bewaarde proxy van één item weg. Geeft de namen van wat weg is."""
    gone = []
    for path in _kept_paths(item):
        try:
            path.unlink()
            gone.append(path.name)
        except FileNotFoundError:
            pass
    return gone


def usage(source):
    """Hoeveel proxy's er van deze bron staan en hoeveel ruimte ze innemen, voor Instellingen."""
    sizes = [f.stat().st_size for item, f in items.files(KEEP_DIR, ".mp4") if items.source(item) == source]
    return {"count": len(sizes), "bytes": sum(sizes)}


def clear(source):
    for item, _ in items.files(KEEP_DIR, ".mp4"):
        if items.source(item) == source:
            drop(item)


def clean(now=None):
    """Haalt weg wat KEEP_DAYS dagen niet gebruikt is, en wat half bewaard bleef (een film zonder .json)."""
    limit = (time.time() if now is None else now) - KEEP_DAYS * 86400
    for item, movie in items.files(KEEP_DIR, ".mp4"):
        try:
            note = _kept_paths(item)[1]
            if (note if note.is_file() else movie).stat().st_mtime < limit:
                drop(item)
        except OSError as error:
            base.print(f"Bewaarde proxy opruimen lukte niet ({error.strerror}).")


def best(found):
    """De proxy om op te transcriberen: die met de meeste losse kanalen, zodat elk spoor apart beoordeeld wordt zoals
    bij het origineel. Zijn er alleen mixen, dan de eerste. None als er geen is."""
    loose = [p for p in found if p.get("multichannel")]
    return max(loose, key=lambda p: p.get("channels") or 0) if loose else found[0] if found else None


def choose(found, tracks):
    """Welke proxy uit de lijst van de connector: (proxy, per spoor). Per spoor is waar als hij evenveel kanalen heeft
    als het origineel sporen; dan is spoor n kanaal n. Anders is het een mix. Zonder bruikbare proxy (None, False)."""
    exact = [p for p in found if p.get("multichannel") and tracks and p.get("channels") == tracks]
    if exact:
        return exact[0], True
    mixed = [p for p in found if not p.get("multichannel")]
    return ((mixed or found)[0], False) if found else (None, False)
