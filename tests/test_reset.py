"""Clip resetten: de app vergeet de clip, de regel blijft staan en begint pas opnieuw na Transcribeer. Een in Refine
verbeterd transcript bij de bron houdt dat tegen, omdat een nieuwe opdracht dat nooit mag overschrijven.

Draaien: uv run --no-project --with pynacl --with requests --with numpy python -B tests/test_reset.py
"""
import json
import os
import sys
import tempfile
import types
from pathlib import Path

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

transcribe.L = lambda nl, en: nl
tmp = Path(tempfile.mkdtemp())
transcribe.CONFIG_PATH = tmp / "support" / "config.json"
transcribe.TRANSCRIPTS_DIR = tmp / "support" / "transcripts"
transcribe.WAVES_DIR = tmp / "support" / "waves"
transcribe.SIDECARS_FILE = tmp / "support" / "sidecars.json"
transcribe.LOCAL_INDEX = tmp / "support" / "local-files.json"

import jobs as job_list  # noqa: E402
import local_files  # noqa: E402
import refine  # noqa: E402
import serve  # noqa: E402

serve.jobs_path = lambda: tmp / "support" / "jobs.json"
serve.print = lambda *a, **k: None
fails = 0


def check(name, cond, detail=""):
    global fails
    fails += not cond
    print(("OK   " if cond else "FOUT ") + name + (f"  [{detail}]" if detail and not cond else ""))


def make(path, size=2000):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(os.urandom(size))
    return path


refine.DRAFTS_DIR = tmp / "support" / "refine"
serve.system.trash = lambda path: os.remove(path)
clip = make(tmp / "Kaart" / "clip.mov")
serve.add_local([str(clip)])
job = serve.jobs[-1]
item = job.item
check("wachtend: resetten kan niet", not serve.reset_job(job.n)["ok"] and job.status == "wachtend")
serve.work.get_nowait()


def finished(refined=False):
    """De opdracht klaar, met een kopie, een vertaling en een transcript naast de media."""
    job.set(status="klaar", result={"segments": 3, "speakers": 1}, tracks=[{"n": 1}], duration=9.0, language="nl", auto=True)
    copy = serve.items.path(transcribe.TRANSCRIPTS_DIR, item, ".json")
    copy.parent.mkdir(parents=True, exist_ok=True)
    copy.write_text(json.dumps({"source": {"refined": refined}}))
    refine._marks_cache.clear()
    version = refine._version_path(item, "en")
    version.parent.mkdir(parents=True, exist_ok=True)
    version.write_text("{}")
    raw = b"{}"
    (clip.parent / "clip.transcript.json").write_bytes(raw)
    local_files.subtitles.record(clip.parent / "clip.transcript.json", raw, transcribe.SIDECARS_FILE)
    return copy, version, clip.parent / "clip.transcript.json"


copy, version, beside = finished()
other = serve.jobs.append(job_list.Job(n=serve.jobs.next_number(), item=item, status="gestopt", path=str(clip)))
refused = serve.reset_job(other.n)
check("dubbele clip: op de gestopte regel kan resetten niet, er is niets weg", not refused["ok"] and copy.exists() and len(serve.jobs) == 2, refused)
result = serve.reset_job(job.n)
check("reset: transcript en vertaling van deze Mac weg, naast de media blijft", result["ok"] and not copy.exists()
      and not version.exists() and beside.exists(), result)
check("reset: de regel blijft, leeg, en een oudere regel van dezelfde clip gaat weg", list(serve.jobs) == [job]
      and (job.status, job.result, job.tracks, job.duration, job.auto) == ("gereset", None, [], None, False) and job.path == str(clip))
check("reset: er begint niets vanzelf, ook niet door een gevolgde map", serve.work.empty() and str(clip) in serve._active_paths())
serve.clear_finished()
check("reset: Wis afgeronde laat hem staan", list(serve.jobs) == [job])
serve.jobs.save(serve.jobs_path())
again = job_list.JobList()
again.load(serve.jobs_path())
check("reset: blijft zo na een herstart", [j.status for j in again] == ["gereset"])
check("Transcribeer: dezelfde regel in de rij", serve.start_reset(job.n)["ok"] and job.status == "wachtend"
      and serve.work.get_nowait() is job)
check("Transcribeer: niet nog een keer", not serve.start_reset(job.n)["ok"] and serve.work.empty())

copy, version, beside = finished(refined=True)
result = serve.reset_job(job.n)
check("correcties uit Refine naast de media: alleen met dat transcript erbij", not result["ok"] and "Refine" in result["error"]
      and copy.exists() and job.status == "klaar", result)
check("het venster: het vinkje is er voor wat er staat", serve.beside_media(job.n) == ["clip.transcript.json"], serve.beside_media(job.n))
result = serve.reset_job(job.n, sidecars=True)
check("met het vinkje: alles weg, het mediabestand blijft", result["ok"] and not beside.exists() and not copy.exists() and clip.exists(), result)

check("het venster: niets meer naast de media, geen vinkje", serve.beside_media(job.n) == [])
copy, version, beside = finished(refined=True)
beside.write_text("iemand anders")
check("het venster: een bestand van iemand anders krijgt geen vinkje", serve.beside_media(job.n) == [] and not serve.reset_job(job.n)["ok"])
beside.unlink()
real_there, serve._volume_there = serve._volume_there, lambda path: False
check("correcties, en de opslag is even weg: niet resetten", not serve.reset_job(job.n)["ok"] and copy.exists())
serve._volume_there = real_there
check("correcties, maar het transcript naast de media is al weg: resetten kan gewoon", serve.reset_job(job.n)["ok"] and not copy.exists())

real_can_write = local_files.can_write
local_files.can_write = lambda directory: "denied"
serve.start_reset(job.n)
check("Transcribeer op een plek zonder schrijfrechten: wacht op een plek", job.status == serve.PLACE and serve.work.empty(), job.status)
local_files.can_write = real_can_write
job.set(status="gereset")
serve.add_local([str(clip)])
check("nog eens gesleept: de geresette regel maakt plaats", [j.status for j in serve.jobs] == ["wachtend"])
serve.work.get_nowait()
job = serve.jobs[-1]
job.set(status="gereset")
clip.unlink()
check("bestand weg: Transcribeer zegt het", "niet te vinden" in serve.start_reset(job.n).get("error", "") and serve.work.empty())

def allowed(*rows):
    rows = [{"n": n, "item": item, "status": status, "path": path, "finished": None} for n, item, status, path in rows]
    return serve.reset_rows(rows, serve.replaced_rows(rows))


check("resetten: bij een dubbele clip alleen de geldige klare regel", allowed(
    (3, "a", "klaar", ""), (2, "a", "afgebroken", ""), (1, "a", "klaar", "")) == {3})
check("resetten: ook als de gestopte regel nieuwer is", allowed((2, "a", "gestopt", ""), (1, "a", "klaar", "")) == {1})
check("resetten: zonder klare regel alleen de nieuwste, een andere clip telt apart", allowed(
    (3, "a", "gestopt", ""), (2, "a", "fout", ""), (1, "b", "gestopt", "")) == {3, 1})
check("resetten: niet als dezelfde clip al wacht", allowed((2, "a", "wachtend", ""), (1, "a", "gestopt", "")) == set())

far = "iconik-abcdef:asset-1"
copy = serve.items.path(transcribe.TRANSCRIPTS_DIR, far, ".json")
copy.parent.mkdir(parents=True, exist_ok=True)
copy.write_text(json.dumps({"source": {"refined": True}}))
cloud = serve.jobs.append(job_list.Job(n=serve.jobs.next_number(), item=far, status="klaar", remote=2, proxy={"use": True}))
result = serve.reset_job(cloud.n)
check("correcties uit Refine in Iconik: resetten kan niet, er is niets weg", not result["ok"] and copy.exists() and cloud.status == "klaar")
copy.write_text(json.dumps({"source": {}}))
refine._marks_cache.clear()
check("Iconik: reset, en de vraag over de proxy komt opnieuw", serve.reset_job(cloud.n)["ok"] and cloud.proxy is None and cloud.remote == 0)

print("ALLES OK" if not fails else f"{fails} FOUT")
sys.exit(1 if fails else 0)
