"""De knop Stop bij de lopende opdracht: elke stap stopt snel, er wordt niets weggeschreven, een stap die gewone
fouten opvangt houdt Stop niet tegen, en de volgende opdracht gaat door. Met de echte werkrij en de echte pipeline;
de engine en Iconik zijn nagemaakt.

Draaien: uv run --no-project --with pynacl --with requests --with numpy python -B tests/test_stop.py
Vraagt ffmpeg en ffprobe op het pad.
"""
import subprocess
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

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
import audio  # noqa: E402
import base  # noqa: E402
import connectors  # noqa: E402
import engine as engines  # noqa: E402
import items  # noqa: E402
import refine  # noqa: E402
import serve  # noqa: E402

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
serve.JOBS_FILE = tmp / "jobs.json"
serve.save_jobs = serve.touch_jobs = lambda *a: None
serve.settings.update(key="k", hf_token=None, model="m", language="nl", mount=None, idle_exit=False)
serve.client = lambda *a: types.SimpleNamespace(uses_login=False)
prefetch = serve.start_prefetch
serve.start_prefetch = lambda: None
serve.release_models_now = lambda: None
serve.check_actions = lambda *a, **k: None
transcribe.speaker_model_available = lambda *a: False
transcribe.LISTENER = serve.listen
items.iconik_source(create=True)
reported = []
serve.report_remote = lambda job: reported.append((job.asset_id, job.status, job.message))

media = tmp / "clip.wav"
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                "aevalsrc=1.5*(random(0)-0.5)*lt(mod(t\\,3)\\,1.2):d=20:s=48000", str(media)], check=True)
written, writing, may_write = {}, threading.Event(), threading.Event()
may_write.set()


def call(instance, function, **params):
    if function == "open":
        return {"asset": {"title": f"Clip {params['key']}"}, "version_id": "V", "own": [], "asset_id": params["key"]}
    if function == "find_media":
        return [str(media)]
    if function == "write":
        writing.set()
        may_write.wait(10)
        written[params["info"]["asset_id"]] = params["doc"]
        return {"id": "T", "segments": len(params["doc"]["segments"])}
    raise AssertionError(function)


connectors.call = call
connectors.can = lambda source, what: False
connectors.instances = lambda what: []

# --- de engine: loopt in stapjes zolang `slow` aan staat, en meldt voortgang zoals Whisper ---
slow, begun, progress = [False], threading.Event(), [None]


def transcribe_it(samples, model, language, prompt=None):
    begun.set()
    for step in range(200 if slow[0] else 1):
        progress[0](step / 200)
        time.sleep(0.02)
    return {"language": "nl", "segments": [{"start": 1.0, "end": 19.0, "text": " Hallo allemaal", "no_speech_prob": 0.0, "avg_logprob": -0.1,
            "compression_ratio": 1.0, "words": [{"word": " Hallo", "start": 1.0, "end": 9.0, "probability": 0.9},
                                                {"word": " allemaal", "start": 9.0, "end": 19.0, "probability": 0.9}]}]}


engines.ENGINES[engines.DEFAULT] = types.SimpleNamespace(
    DEFAULT_MODEL="m", ensure_model=lambda m: m, start=lambda p: progress.__setitem__(0, p), transcribe=transcribe_it,
    clear_working_memory=lambda: None, release=lambda: None, info=lambda m: {"name": "mlx-whisper", "model": m, "version": "1"},
    revision=lambda m: None)
threading.Thread(target=serve.worker, daemon=True).start()


def wait(test, seconds=20):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if test():
            return True
        time.sleep(0.02)
    return False


def job_of(key):
    return next(j for j in serve.jobs if j.asset_id == key)


def settled():
    return wait(lambda: serve.current[0] is None and serve.work.empty() and not any(j.active for j in serve.jobs))


# --- tijdens het transcriberen; de volgende in de rij gaat gewoon door ---
slow[0] = True
serve.add_job("A1")
serve.add_job("A2")
begun.wait(10)
check("stop: een wachtende opdracht heeft geen Stop", serve.stop_job(job_of("A2").n) == {"ok": False})
slow[0] = False
start = time.monotonic()
check("stop: aangenomen", serve.stop_job(job_of("A1").n) == {"ok": True})
wait(lambda: job_of("A1").status == "afgebroken")
check("stop: binnen een seconde klaar", time.monotonic() - start < 1, time.monotonic() - start)
settled()
first = job_of("A1")
check("stop: status en melding", (first.status, first.message) == ("afgebroken", "Gestopt, er is niets weggeschreven."), (first.status, first.message))
check("stop: geen transcript in Iconik en ook niet op deze Mac", "A1" not in written and not list(tmp.glob("transcripts/**/A1*")))
check("stop: de volgende gaat door", job_of("A2").status == "klaar" and "A2" in written, (job_of("A2").status, job_of("A2").message))
check("stop: de rij toont geen stoppen… meer", not first.stopping)
check("stop: de knop zelf gaat niet mee naar het venster of het bestand", "stop" not in first.view())
check("stop: klaar is klaar", serve.stop_job(first.n) == {"ok": False})

# --- tijdens het lezen van een schijf die niets meer geeft: ffmpeg wordt beëindigd ---
real_load, reading = transcribe.load_audio_tracks, threading.Event()


def stuck(path, track=None):
    reading.set()
    data, code, message = audio.read_pcm(["sleep", "30"], 1)
    raise AssertionError("verder gegaan met een half bestand")


transcribe.load_audio_tracks = stuck
serve.add_job("B1")
reading.wait(10)
time.sleep(0.2)
start = time.monotonic()
serve.stop_job(job_of("B1").n)
settled()
check("lezen: stopt meteen, ook als de schijf niets geeft", job_of("B1").status == "afgebroken" and time.monotonic() - start < 2,
      (job_of("B1").status, job_of("B1").message, time.monotonic() - start))

# --- Stop vlak voordat ffmpeg start ---
button = base.Stop()
button.ask()
late = subprocess.Popen(["sleep", "30"])
button.watch(late)
check("lezen: ffmpeg die net na Stop start, gaat ook weg", late.wait(5) != 0)
transcribe.load_audio_tracks = real_load

# --- een stap die gewone fouten opvangt, houdt Stop niet tegen ---
base._local.stop = button
caught = []
try:
    try:
        base.tell("progress", fraction=0.5)
    except Exception:
        caught.append("Exception")
except base.Stopped:
    caught.append("Stopped")
base._local.stop = None
check("Stopped is geen gewone fout", caught == ["Stopped"], caught)
base.tell("alive")
check("zonder stopknop loopt alles door", True)

# --- tijdens het wegschrijven kan het niet meer ---
writing.clear()
may_write.clear()
serve.add_job("C1")
writing.wait(10)
answer = serve.stop_job(job_of("C1").n)
may_write.set()
settled()
check("wegschrijven: Stop wordt geweigerd, met uitleg", answer["ok"] is False and "weggeschreven" in answer["error"], answer)
check("wegschrijven: het transcript is er helemaal", job_of("C1").status == "klaar" and "C1" in written, job_of("C1").message)

# --- het vooruit lezen van de volgende opdracht is nog bezig als die aan de beurt komt ---
serve.start_prefetch = prefetch
reading.clear()


def stuck_ahead(path, track=None):
    if job_of("D2").prefetch is not None or serve.current[0] is job_of("D2"):
        return stuck(path, track)
    return real_load(path, track)


transcribe.load_audio_tracks = stuck_ahead
with serve.jobs_lock:     # allebei in de rij voordat de eerste begint
    serve.add_job("D1")
    serve.add_job("D2")
wait(lambda: serve.current[0] is job_of("D2"))
check("vooruit lezen: loopt nog", reading.wait(5) and job_of("D1").status == "klaar", job_of("D1").message)
start = time.monotonic()
serve.stop_job(job_of("D2").n)
settled()
check("vooruit lezen: Stop beëindigt ook dat", job_of("D2").status == "afgebroken" and time.monotonic() - start < 2,
      (job_of("D2").status, time.monotonic() - start))
transcribe.load_audio_tracks = real_load
serve.start_prefetch = lambda: None

# --- een opdracht uit de rij in Iconik wordt teruggemeld ---
begun.clear()
slow[0] = True
serve.add_job("E1")
job_of("E1").remote = 1
begun.wait(10)
serve.stop_job(job_of("E1").n)
settled()
check("rij in Iconik: teruggemeld, zodat hij daar niet op bezig blijft staan",
      reported == [("E1", "afgebroken", "Gestopt, er is niets weggeschreven.")], reported)

print("\nALLES OK" if not fails else f"\n{fails} FOUT")
sys.exit(1 if fails else 0)
