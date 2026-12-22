"""De proxy uit Iconik in Refine als het origineel niet bereikbaar is (app/proxy.py): alleen ophalen wat iemand bekijkt,
hetzelfde beeld en geluid als uit het hele bestand, sporen los of als mix, een verlopen link, en de golfvormen pas
op verzoek. Tegen een eigen kleine webserver die delen van een bestand geeft, zoals de opslag van Iconik.

Draaien: uv run --no-project --with pynacl --with requests --with numpy python -B tests/test_proxy.py
Vraagt ffmpeg en ffprobe op het pad.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import types
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

os.environ["NO_PROXY"] = "127.0.0.1"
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
import transcript as model  # noqa: E402
import connectors  # noqa: E402
import iconik  # noqa: E402
import items  # noqa: E402
import proxy  # noqa: E402
import refine  # noqa: E402
import settings  # noqa: E402

log = []
transcribe.print = lambda *a, **k: log.append(" ".join(map(str, a)))
transcribe.L = lambda nl, en: nl
fails = 0


def check(name, cond, detail=""):
    global fails
    fails += not cond
    print(("OK   " if cond else "FOUT ") + name + (f"  [{detail}]" if detail and not cond else ""))


tmp = Path(tempfile.mkdtemp())
transcribe.TRANSCRIPTS_DIR = tmp / "transcripts"
transcribe.WAVES_DIR = tmp / "waves"
refine.DRAFTS_DIR = tmp / "refine"
proxy.KEEP_DIR = tmp / "proxies"
transcribe.CONFIG_PATH = tmp / "config.json"
SOURCE = items.iconik_source(create=True)

# --- proefproxy's: 60 s, vier kanalen in één spoor (elk een eigen toon), en een stereo mix met de kop achteraan ---
SECONDS = 60
video = ["-f", "lavfi", "-i", f"testsrc=size=640x360:rate=25:duration={SECONDS}"]
tones = "|".join(f"0.2*sin(2*PI*{f}*t)" for f in (300, 600, 900, 1200))
x264 = ["-c:v", "mpeg4", "-b:v", "600k", "-g", "50", "-c:a", "aac"]
subprocess.run(["ffmpeg", "-v", "error", "-y", *video, "-f", "lavfi", "-i", f"aevalsrc={tones}:d={SECONDS}:s=48000:c=4.0",
                *x264, "-movflags", "+faststart", str(tmp / "quad.mp4")], check=True)
subprocess.run(["ffmpeg", "-v", "error", "-y", *video, "-f", "lavfi", "-i", f"sine=440:d={SECONDS}", *x264, "-ac", "2",
                str(tmp / "stereo.mp4")], check=True)
(tmp / "kapot.mp4").write_bytes(b"\0" * 5000)

served, refuse = [], set()


class Storage(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        served.append((self.path, dict(self.headers)))
        name, _, ticket = self.path.lstrip("/").partition("?")
        if ticket in refuse:
            return self.send_error(400)      # zo weigert Google een verlopen link
        data = (tmp / name).read_bytes()
        a, b = map(int, re.fullmatch(r"bytes=(\d+)-(\d+)", self.headers["Range"]).groups())
        body = data[a:b + 1]
        sent[0] += len(body)
        self.send_response(206)
        self.send_header("Content-Range", f"bytes {a}-{a + len(body) - 1}/{len(data)}")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


sent = [0]
server = ThreadingHTTPServer(("127.0.0.1", 0), Storage)
threading.Thread(target=server.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{server.server_address[1]}"

# --- wat de connector van Iconik teruggeeft ---
answer = {"objects": [
    {"id": "p1", "status": "CLOSED", "url": "https://x.example/a?sig=GEHEIM", "size": 10, "audio_channels": None, "is_multichannel": False, "name": "clip"},
    {"id": "p2", "status": "CLOSED", "url": "https://x.example/b", "size": 20, "audio_channels": 4, "is_multichannel": True},
    {"id": "p3", "status": "OPEN", "url": "https://x.example/c"}, {"id": "p4", "status": "CLOSED", "url": None},
    {"id": "p5", "status": "CLOSED", "url": "http://x.example/d"}]}
asked = []
iconik.client = lambda instance: types.SimpleNamespace(get=lambda path: asked.append(path) or answer)
found = connectors.call(SOURCE, "proxies", key="A1")
check("connector: alleen klare proxy's met een https-link", [p["id"] for p in found] == ["p1", "p2"]
      and asked == ["files/v1/assets/A1/proxies/"], (found, asked))
check("connector: kanalen en soort", found[1]["channels"] == 4 and found[1]["multichannel"] and found[0]["channels"] == 0)
iconik.client = lambda instance: None
check("connector: niet ingelogd geeft geen proxy's", connectors.call(SOURCE, "proxies", key="A1") == [])

check("keuze: evenveel kanalen als sporen, dan per spoor", proxy.choose(found, 4) == (found[1], True))
check("keuze: ander aantal sporen, dan de gewone mix", proxy.choose(found, 2) == (found[0], False))
check("keuze: alleen een meerkanaals proxy die niet past, is een mix", proxy.choose(found[1:], 2) == (found[1], False))
check("keuze: stereo telt niet als twee losse sporen", proxy.choose([dict(found[0], channels=2)], 2)[1] is False)
check("keuze: geen proxy", proxy.choose([], 4) == (None, False))


# --- Refine ---
def add(key, tracks):
    pieces = [(0, [{"word": " Hallo", "start": 20.0, "end": 20.5, "probability": 0.9}])]
    doc = model.from_pieces(pieces, "nl", "Spreker", tracks=[model.Track(n, "", n in (1, 3), -12.0) for n in range(1, tracks + 1)],
                            source={"connector": "iconik", "asset_id": key, "title": key, "media": str(tmp / "weg" / f"{key}.mxf")})
    item = items.make(SOURCE, key)
    path = items.path(transcribe.TRANSCRIPTS_DIR, item, ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(model.to_dict(doc)))
    return item


proxies = {"quad": {"id": "q", "file": "quad.mp4", "channels": 4, "multichannel": True},
           "stereo": {"id": "s", "file": "stereo.mp4", "channels": 0, "multichannel": False},
           "kapot": {"id": "k", "file": "kapot.mp4", "channels": 0, "multichannel": False}}
offered, ticket = {}, ["1"]
real_call = connectors.call


def call(instance, function, **params):
    if function == "proxies":
        if offered.get(params["key"]) is None:
            raise OSError("Iconik niet bereikbaar")
        return [{"id": p["id"], "url": f"{BASE}/{p['file']}?{ticket[0]}", "size": 1, "channels": p["channels"], "multichannel": p["multichannel"]}
                for p in (proxies[n] for n in offered.get(params["key"], ()))]
    return real_call(instance, function, **params)


connectors.call = call


def digest(data):
    """Beeld en geluid van een stukje, per frame."""
    return subprocess.run(["ffmpeg", "-v", "error", "-i", "-", "-f", "framemd5", "-"], input=data, capture_output=True).stdout


def from_whole(name, start, seconds, solo, used, mixed=None):
    path = tmp / name
    s = {"tracks": transcribe.list_tracks(path), "used": used, "mixed": mixed}
    args, _ = refine._audio_args(s, solo)
    return subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{start:.3f}", "-i", str(path), "-t", f"{seconds:.3f}", "-map", "0:v:0",
                           "-vf", f"scale={refine.CHUNK_WIDTH}:-2", "-c:v", "mpeg4", "-q:v", "4", "-g", "25", *args, "-f", "mp4", "-movflags",
                           "frag_keyframe+empty_moov+default_base_moof", "pipe:1"], capture_output=True).stdout


Q = add("Q1", 4)
offered["Q1"] = ("stereo", "quad")
size = (tmp / "quad.mp4").stat().st_size
view = refine.view(Q)
check("openen: proxy per spoor, en nog steeds offline", view["proxy"] == {"per_track": True, "size": size} and view["offline"], view["proxy"])
check("openen: duur en beeld van de proxy", abs(view["duration"] - SECONDS) < 0.2 and view["fps"] == 25.0 and view["video"], view["duration"])
check("openen: de sporen van het origineel", [t["n"] for t in view["tracks"]] == [1, 2, 3, 4] and view["media_name"] == "Q1.mxf")
check("openen: haalt een klein deel op", sent[0] < size / 5, (sent[0], size))
check("openen: geen inlog mee naar de opslag", not any({"authorization", "auth-token", "app-id"} & {k.lower() for k in h} for _, h in served))
for start, solo in ((40.52, 0), (40.52, 2), (20.0, 4), (0, 0), (57.0, 1)):
    seconds = min(6, SECONDS - start)
    same = digest(refine.chunk(Q, start, seconds, solo)) == digest(from_whole("quad.mp4", start, seconds, solo, [1, 3]))
    check(f"stukje op {start} s, spoor {solo or 'mix'}: gelijk aan het hele bestand", same)
check("stukjes: niet alles opgehaald", sent[0] < size * 0.75, (sent[0], size))
before = sent[0]
refine.chunk(Q, 40.52, 6, 3)
refine.view(Q)
refine.chunk(Q, 40.52, 6, 0)
check("al opgehaald: een ander spoor of opnieuw openen haalt niets opnieuw op", sent[0] == before, sent[0] - before)
check("voorbij het eind geeft het laatste stukje", refine.chunk(Q, 999, 6)[4:8] == b"ftyp")

# --- de link verloopt ---
refuse.add("1")
ticket[0] = "2"
check("verlopen link: een verse gevraagd en doorgegaan", refine.chunk(Q, 30.0, 4)[4:8] == b"ftyp")
refuse.add("2")
try:
    refine.chunk(Q, 10.0, 2)
    check("ook de verse link geweigerd: een leesbare fout", False)
except refine.RefineError as error:
    check("ook de verse link geweigerd: een leesbare fout", "proxy" in str(error), error)
check("het adres staat nooit in het log", not any("127.0.0.1" in line or "?" in line for line in log), log)
refuse.clear()

# --- golfvormen pas op verzoek ---
ask = refine.waves_size(Q)
check("golfvormen: eerst vragen, met wat er nog op te halen is", ask and 0 < ask < size and Q not in refine._wave_jobs, ask)
refine.waves(Q)
check("golfvormen: daarna niet meer vragen", refine.waves_size(Q) is None)
for _ in range(200):
    body, fraction = refine.waves(Q)
    if body is not None:
        break
    time.sleep(0.05)
peaks = transcribe.read_waves(items.path(transcribe.WAVES_DIR, Q, ".waves"))
check("golfvormen: vier sporen, de hele duur", peaks and sorted(peaks) == [1, 2, 3, 4] and abs(len(peaks[1]) - SECONDS * 50) < 10,
      peaks and {n: len(p) for n, p in peaks.items()})
check("golfvormen: de hele proxy is nu binnen", refine._proxies[Q].fetched == size)

# --- een mix, met de kop achteraan ---
M = add("M1", 2)
offered["M1"] = ("stereo",)
view = refine.view(M)
check("mix: geen losse sporen", view["proxy"]["per_track"] is False and len(view["tracks"]) == 2, view["proxy"])
check("mix: gelijk aan het hele bestand", digest(refine.chunk(M, 33.0, 6)) == digest(from_whole("stereo.mp4", 33.0, 6, 0, [1], mixed=[1])))
check("mix: geen golfvormen per spoor aangeboden", refine.waves_size(M) is None)
try:
    refine.waves(M)
    check("mix: golfvormen geeft een leesbare fout", False)
except refine.RefineError:
    check("mix: golfvormen geeft een leesbare fout", True)

# --- geen bruikbare proxy: alleen tekst, zoals het was ---
for key, names_ in (("G1", ()), ("K1", ("kapot",))):
    item = add(key, 2)
    offered[key] = names_
    view = refine.view(item)
    check(f"{'geen' if not names_ else 'kapotte'} proxy: alleen tekst", view["offline"] and view["proxy"] is None and not view["video"], view["proxy"])

# --- opruimen ---
first = refine._proxies[Q].path
for n in range(refine.PROXIES_OPEN):
    offered[f"X{n}"] = ("stereo",)
    refine.view(add(f"X{n}", 2))
check("niet meer dan een paar open, het oudste bestand is weg", len(refine._proxies) == refine.PROXIES_OPEN and Q not in refine._proxies
      and not first.exists(), list(refine._proxies))
check("een gesloten item opent vanzelf opnieuw", refine.chunk(Q, 5.0, 2)[4:8] == b"ftyp")
old = Path(tempfile.gettempdir()) / (proxy.PREFIX + "oud")
old.mkdir(exist_ok=True)
os.utime(old, (time.time() - 2 * 86400,) * 2)
proxy._folder = None
proxy._temp_folder()
check("wat een vorige start liet staan, gaat na een dag weg", not old.exists())

# --- bewaren op deze Mac (de instelling, standaard uit) ---
def wait(test):
    for _ in range(300):
        if test():
            return True
        time.sleep(0.05)
    return False


check("bewaren: standaard uit, en dan staat er ook na het hele bestand niets", proxy.usage(SOURCE) == {"count": 0, "bytes": 0})
settings.put("iconik.keep_proxies", True, SOURCE)
proxy.KEEP_FREE = 1024 ** 5
B1 = add("B1", 4)
offered["B1"] = ("stereo", "quad")
refine.view(B1)
check("bewaren: te weinig ruimte op de schijf, dan zoals zonder de instelling", refine._proxies[B1].on_full is None
      and refine.waves_size(B1) > 0)
proxy.KEEP_FREE = 0
refine.view(B1)
check("bewaren: geen vraag voor de golfvormen", refine.waves_size(B1) is None)
check("bewaren: de hele proxy op de achtergrond", wait(lambda: proxy.kept(B1)) and proxy.usage(SOURCE) == {"count": 1, "bytes": size})
movie, note = proxy._kept_paths(B1)
check("bewaren: gelijk aan het hele bestand", movie.read_bytes() == (tmp / "quad.mp4").read_bytes())
check("bewaren: de link staat nergens op de schijf", "http" not in note.read_text(), note.read_text())
check("bewaren: de golfvormen komen vanzelf", wait(lambda: refine.waves(B1)[0] is not None))


def reopen(item):
    refine._proxies.pop(item).close()
    refine._sessions.pop(item, None)
    sent[0] = 0
    return refine.view(item)


os.utime(note, (time.time() - 20 * 86400,) * 2)
view = reopen(B1)
same = digest(refine.chunk(B1, 40.52, 6)) == digest(from_whole("quad.mp4", 40.52, 6, 0, [1, 3]))
check("bewaard: opnieuw openen haalt niets op en speelt hetzelfde", sent[0] == 0 and same and view["proxy"]["per_track"], sent[0])
check("bewaard: openen telt als gebruikt", time.time() - note.stat().st_mtime < 60)
offered["B1"] = None
check("bewaard: werkt ook als Iconik niet bereikbaar is", reopen(B1)["proxy"] == {"per_track": True, "size": size} and sent[0] == 0)
proxy.clear("iconik-ffffff")
check("legen: alleen van de gevraagde Iconik", proxy.kept(B1))
proxy.clear(SOURCE)
check("legen: weg van deze Mac, wat open staat speelt door", proxy.usage(SOURCE)["count"] == 0 and not note.exists()
      and refine.chunk(B1, 10.0, 2)[4:8] == b"ftyp")

offered["B1"] = ("quad",)
reopen(B1)
wait(lambda: proxy.kept(B1))
proxies["quad"]["id"] = "nieuw"
reopen(B1)
check("bewaard: een andere proxy in Iconik wordt opnieuw opgehaald", sent[0] > 0
      and wait(lambda: (proxy.kept(B1) or {}).get("id") == "nieuw"))
proxy.clean(time.time() + 29 * 86400)
check("opruimen: binnen 30 dagen blijft hij", proxy.kept(B1))
proxy.clean(time.time() + 31 * 86400)
check("opruimen: na 30 dagen niet geopend weg", proxy.kept(B1) is None and not movie.exists())

offered["B2"] = ("stereo",)
B2 = add("B2", 2)
refine.view(B2)
check("bewaren: ook een proxy met alleen een mix", wait(lambda: proxy.kept(B2)))
refine.forget_item(B2)
check("verwijder ook van deze Mac: de bewaarde proxy mee", proxy.kept(B2) is None and not proxy._kept_paths(B2)[0].exists())
reopen(B1)
wait(lambda: proxy.kept(B1))
alone = refine._version_path(B2, "en")
alone.parent.mkdir(parents=True, exist_ok=True)
alone.write_text("{}")
refine.forget_source(SOURCE)
check("koppeling weg: ook een losse vertaling zonder transcript", not alone.exists())
check("koppeling weg: de bewaarde proxy's mee, ook de map", not (proxy.KEEP_DIR / SOURCE).exists())

print("ALLES OK" if not fails else f"{fails} FOUT")
sys.exit(1 if fails else 0)
