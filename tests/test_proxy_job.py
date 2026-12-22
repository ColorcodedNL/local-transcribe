"""Transcriberen op de proxy uit Iconik als het origineel niet bereikbaar is: de vraag per opdracht, alleen de
aangeklikte haalt iets op, Map kiezen, en wat er in het transcript komt. Met de echte werkrij en de echte pipeline;
de engine en Iconik zijn nagemaakt.

Draaien: uv run --no-project --with pynacl --with requests --with numpy python -B tests/test_proxy_job.py
Vraagt ffmpeg en ffprobe op het pad.
"""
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
for name in ("mlx", "mlx_whisper", "webview"):   # torch niet: de pipeline kijkt zelf of die geladen is
    if name not in sys.modules:
        try:
            __import__(name)
        except Exception:
            sys.modules[name] = types.ModuleType(name)
import transcribe  # noqa: E402
import connectors  # noqa: E402
import engine as engines  # noqa: E402
import items  # noqa: E402
import proxy  # noqa: E402
import refine  # noqa: E402
import serve  # noqa: E402
import settings  # noqa: E402

fails = 0
log = []


def check(name, cond, detail=""):
    global fails
    fails += not cond
    print(("OK   " if cond else "FOUT ") + name + (f"  [{detail}]" if detail and not cond else ""))


tmp = Path(tempfile.mkdtemp())
transcribe.print = lambda *a, **k: log.append(" ".join(map(str, a)))
transcribe.L = lambda nl, en: nl
transcribe.CONFIG_PATH = tmp / "config.json"
transcribe.TRANSCRIPTS_DIR = tmp / "transcripts"
transcribe.WAVES_DIR = tmp / "waves"
refine.DRAFTS_DIR = tmp / "refine"
proxy.KEEP_DIR = tmp / "proxies"
proxy.KEEP_FREE = 0
proxy.RETRY_WAIT = 0.01
serve.JOBS_FILE = tmp / "jobs.json"
serve.save_jobs = serve.touch_jobs = lambda *a: None
serve.settings.update(key="k", hf_token=None, model="m", language="nl", mount=None, idle_exit=False)
serve.client = lambda *a: types.SimpleNamespace(uses_login=False)
serve.start_prefetch = lambda: None
serve.release_models_now = lambda: None
serve.check_actions = lambda *a, **k: None
transcribe.speaker_model_available = lambda *a: False
transcribe.LISTENER = serve.listen
SOURCE = items.iconik_source(create=True)

# --- vier kanalen; spoor 2 is stil ---
SECONDS = 20
# Ruis in stukjes, op elk spoor op een ander moment: een vaste toon herkent de app als testtoon en slaat hij over.
def burst(level, every, at):
    return f"{level}*(random({at})-0.5)*lt(mod(t+{at}\\,{every})\\,1.2)*sin(2*PI*{300 * (at + 1)}*t)"


tones = "|".join((burst(1.5, 3, 0), "0", burst(0.8, 4, 1), burst(0.4, 5, 2)))
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc=size=320x180:rate=25:duration={SECONDS}", "-f", "lavfi", "-i",
                f"aevalsrc={tones}:d={SECONDS}:s=48000:c=4.0", "-c:v", "mpeg4", "-c:a", "aac", "-movflags", "+faststart",
                str(tmp / "quad.mp4")], check=True)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tmp / "quad.mp4"), "-c:v", "copy", "-c:a", "aac", "-ac", "2",
                str(tmp / "stereo.mp4")], check=True)
sent, hiccups, broken = {}, [0], [False]


class Storage(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        key, name = self.path.strip("/").split("/")
        data = (tmp / name).read_bytes()
        a, b = map(int, re.fullmatch(r"bytes=(\d+)-(\d+)", self.headers["Range"]).groups())
        if broken[0] or (hiccups[0] and a > 0):
            hiccups[0] -= 1
            return self.send_error(503)
        body = data[a:b + 1]
        sent[key] = sent.get(key, 0) + len(body)
        self.send_response(206)
        self.send_header("Content-Range", f"bytes {a}-{a + len(body) - 1}/{len(data)}")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


server = ThreadingHTTPServer(("127.0.0.1", 0), Storage)
threading.Thread(target=server.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{server.server_address[1]}"
size = (tmp / "quad.mp4").stat().st_size

# --- Iconik ---
offered, mounted, panels, written = {}, set(), [], {}
unset = {"on": True}       # de map van de opslag is nog niet ingesteld


def offer(key, *names):
    offered[key] = [{"id": n, "url": f"{BASE}/{key}/{n}.mp4", "size": (tmp / f"{n}.mp4").stat().st_size,
                     "channels": 4 if n == "quad" else 0, "multichannel": n == "quad"} for n in names]


def call(instance, function, **params):
    if function == "open":
        return {"asset": {"title": f"Clip {params['key']}"}, "version_id": "V", "own": [], "asset_id": params["key"]}
    if function == "find_media":
        key = params["info"]["asset_id"]
        if key == "TEKST":
            transcribe.fail("Geen audio of video op dit asset (.txt).", skip=True)
        if key in mounted:
            return [str(tmp / "quad.mp4")]
        if params.get("interactive"):
            panels.append((key, params.get("ask_mount")))
            if len(panels) == 1:
                transcribe.fail("Geen mount point gekozen voor ISG Archief.", local=True)
            mounted.update(("K1", "K2"))
            return [str(tmp / "quad.mp4")]
        if unset["on"]:
            raise transcribe.NeedsFolder("Archief")
        transcribe.fail("De map /opslag is niet bereikbaar.", local=True)
    if function == "proxies":
        return offered.get(params["key"], [])
    if function == "write":
        written[params["info"]["asset_id"]] = params["doc"]
        return {"id": "T", "segments": len(params["doc"]["segments"])}
    raise AssertionError(function)


connectors.call = call
connectors.can = lambda source, what: what == "proxy"
connectors.instances = lambda what: []

heard = []


def transcribe_it(samples, model, language, prompt=None):
    heard.append(samples)
    return {"language": "nl", "segments": [{"start": 1.0, "end": 19.0, "text": " Hallo allemaal", "no_speech_prob": 0.0, "avg_logprob": -0.1,
            "compression_ratio": 1.0, "words": [{"word": " Hallo", "start": 1.0, "end": 9.0, "probability": 0.9},
                                                {"word": " allemaal", "start": 9.0, "end": 19.0, "probability": 0.9}]}]}


engines.ENGINES[engines.DEFAULT] = types.SimpleNamespace(
    DEFAULT_MODEL="m", ensure_model=lambda m: m, start=lambda p: None, transcribe=transcribe_it, clear_working_memory=lambda: None,
    release=lambda: None, info=lambda m: {"name": "mlx-whisper", "model": m, "version": "1"}, revision=lambda m: None)

threading.Thread(target=serve.worker, daemon=True).start()


def wait(test):
    for _ in range(400):
        if test():
            return True
        time.sleep(0.05)
    return False


def settled():
    return wait(lambda: serve.current[0] is None and serve.work.empty() and not any(j.active for j in serve.jobs))


def job_of(key):
    return next(j for j in serve.jobs if j.asset_id == key)


# --- drie clips tegelijk: ze vragen alle drie, er wordt niets opgehaald ---
for key in ("A1", "A2", "A3"):
    offer(key, "stereo", "quad")
    serve.add_job(key)
settled()
rows = [job_of(k) for k in ("A1", "A2", "A3")]
check("vraag: elke clip wacht op een keuze, met titel", [(j.status, j.title) for j in rows] == [("proxy", f"Clip {k}") for k in ("A1", "A2", "A3")],
      [(j.status, j.message) for j in rows])
check("vraag: de meerkanaals proxy, met kanalen en grootte", rows[0].proxy == {"channels": 4, "size": size}, rows[0].proxy)
check("vraag: waarom het origineel er niet is", "ISG Archief" in rows[0].message, rows[0].message)
check("vraag: niets opgehaald en geen mapvenster", not sent and not panels, (sent, panels))
check("venster: krijgt de proxy mee", serve.app_state()["jobs"][0]["proxy"] == {"channels": 4, "size": size})

# --- één aangeklikt: alleen die ---
hiccups[0] = 2
check("Proxy gebruiken: gaat de rij in", serve.use_proxy(rows[1].n) == {"ok": True})
settled()
check("Proxy gebruiken: klaar, ook na een hapering van het netwerk", rows[1].status == "klaar" and rows[1].result.get("proxy"), (rows[1].status, rows[1].message))
check("Proxy gebruiken: de andere clips wachten nog, niets van opgehaald", [rows[0].status, rows[2].status] == ["proxy", "proxy"]
      and set(sent) == {"A2"} and sent["A2"] >= size, sent)
check("Proxy gebruiken: twee keer klikken doet niets", serve.use_proxy(rows[1].n) == {"ok": False})
doc = written["A2"]
check("transcript: vier sporen, elk apart beoordeeld", [t["number"] for t in doc["tracks"]] == [1, 2, 3, 4] and not doc["tracks"][1]["used"], doc["tracks"])
check("transcript: gemaakt op de proxy, zonder het tijdelijke pad", doc["source"]["proxy"] == "tracks" and doc["source"]["media"] == "", doc["source"])
check("golfvormen: meteen bewaard, voor alle vier", sorted(transcribe.read_waves(items.path(transcribe.WAVES_DIR, rows[1].item, ".waves"))) == [1, 2, 3, 4])
check("tijdelijk bestand weg", not list(proxy._temp_folder().iterdir()), list(proxy._temp_folder().iterdir()))
check("bewaren staat uit: niets blijft op deze Mac", proxy.usage(SOURCE)["count"] == 0)
check("log: het adres staat er nooit in", not any("127.0.0.1" in line for line in log))

# --- hetzelfde geluid als het bestand zelf ---
mounted.add("O1")
serve.add_job("O1")
settled()
check("origineel bereikbaar: geen vraag", job_of("O1").status == "klaar" and "proxy" not in written["O1"]["source"], job_of("O1").message)
check("zelfde geluid naar de engine als van het bestand zelf", (heard[-1] == heard[0]).all() and len(heard[-1]) == len(heard[0]))

# --- Refine opent hem met de proxy per spoor ---
view = refine.view(rows[1].item)
check("Refine: naam van de clip, sporen los", view["media_name"] == "Clip A2" and view["proxy"]["per_track"]
      and [t["used"] for t in view["tracks"]] == [t["used"] for t in doc["tracks"]], (view["media_name"], view["proxy"]))

# --- alleen een mix ---
offer("M1", "stereo")
serve.add_job("M1")
settled()
check("mix: de vraag zegt dat het een mix is", job_of("M1").proxy["channels"] == 0)
serve.use_proxy(job_of("M1").n)
settled()
check("mix: getranscribeerd en gemerkt", job_of("M1").status == "klaar" and written["M1"]["source"]["proxy"] == "mix", job_of("M1").message)
mounted.add("M1")
refine.drop_session(job_of("M1").item)
view = refine.view(job_of("M1").item)
check("mix: later met het origineel klinken alle sporen", len(view["tracks"]) == 4 and all(t["used"] for t in view["tracks"]), view["tracks"])

# --- bewaren aan: de proxy blijft, en wordt daarna gebruikt ---
settings.put("iconik.keep_proxies", True, SOURCE)
serve.use_proxy(rows[2].n)
settled()
check("bewaren aan: na het transcriberen staat de proxy er", rows[2].status == "klaar" and proxy.kept(rows[2].item)["id"] == "quad")
sent.clear()
serve.add_job("A3")
settled()
serve.use_proxy(serve.jobs[-1].n)
settled()
check("bewaren aan: opnieuw transcriberen haalt niets op", serve.jobs[-1].status == "klaar" and not sent, sent)
settings.put("iconik.keep_proxies", False, SOURCE)

# --- Map kiezen ---
unset["on"] = False
for key in ("K1", "K2"):
    offer(key, "quad")
    serve.add_job(key)
settled()
k1, k2 = job_of("K1"), job_of("K2")
check("onbereikbare opslag: ook de vraag, met de reden", k1.status == k2.status == "proxy" and "niet bereikbaar" in k1.message, k1.message)
result = serve.choose_original(k1.n)
check("Map kiezen: geannuleerd, de vraag blijft staan", not result["ok"] and "Geen mount point" in result["error"] and k1.status == "proxy", result)
check("Map kiezen: bij een bekende opslag vraagt hij een andere map", panels == [("K1", True)], panels)
before = dict(sent)
check("Map kiezen: gelukt", serve.choose_original(k1.n) == {"ok": True})
settled()
check("Map kiezen: alle clips van die opslag gaan verder op hun origineel", k1.status == k2.status == "klaar"
      and "proxy" not in written["K2"]["source"], (k1.message, k2.message))
check("Map kiezen: wat dan nog ontbreekt vraagt opnieuw, en er is niets opgehaald", rows[0].status == "proxy" and sent == before, rows[0].status)
mounted.add("A1")
count = len(panels)
check("Map kiezen: staat het origineel er intussen, dan zonder venster", serve.choose_original(rows[0].n)["ok"] and len(panels) == count)
settled()

# --- wie krijgt de vraag niet ---
offer("R1", "quad")
serve.fill_titles = lambda *a: None
serve.report_remote = lambda job: None
serve.add_job("R1", remote=1)
settled()
check("van op afstand: geen vraag, zoals het was", job_of("R1").status in ("fout", "klaar") and not job_of("R1").proxy, job_of("R1").status)
offer("U1", "quad")
serve.add_job("U1", auto=True)
settled()
check("auto transcribe: geen vraag", not job_of("U1").proxy)
offer("TEKST", "quad")
serve.add_job("TEKST")
settled()
check("geen audio of video: overgeslagen, geen vraag", job_of("TEKST").status == "overgeslagen", job_of("TEKST").status)
count = len(panels)
unset["on"] = True
serve.add_job("GEEN")
settled()
check("geen proxy: de vraag om de map, zoals het was", len(panels) == count + 1 and panels[-1][0] == "GEEN", panels)

# --- het ophalen mislukt ---
offer("F1", "quad")
serve.add_job("F1")
settled()
broken[0] = True
serve.use_proxy(job_of("F1").n)
settled()
check("ophalen mislukt: een leesbare fout, geen half bestand", job_of("F1").status == "fout" and "proxy" in job_of("F1").message and "HTTP" not in job_of("F1").message
      and "F1" not in written, job_of("F1").message)
broken[0] = False

# --- de lijst ---
serve.add_job("F1")
settled()
asked = serve.jobs[-1]
total = len(serve.jobs)
serve.jobs.clear_finished()
check("Wis afgeronde: de vraag blijft staan", [j.n for j in serve.jobs] == [asked.n])
serve.add_job("F1")
settled()
check("nog eens gestart: één vraag, niet twee", len(serve.jobs) == 1 and serve.jobs[0].status == "proxy" and serve.jobs[0].n > asked.n, list(serve.jobs))
serve.jobs.save(tmp / "jobs.json")
again = serve.job_list.JobList()
again.load(tmp / "jobs.json")
check("na een herstart: de vraag staat er nog", again[0].status == "proxy" and again[0].proxy == {"channels": 4, "size": size}, again[0].proxy)
check("weghalen kan", serve.jobs.remove(serve.jobs[0].n)[0] and not len(serve.jobs))

print("ALLES OK" if not fails else f"{fails} FOUT")
sys.exit(1 if fails else 0)
