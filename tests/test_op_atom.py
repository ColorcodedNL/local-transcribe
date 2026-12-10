"""OP-Atom: beeld en elk geluidsspoor in een eigen MXF-bestand (P2-kaarten, Avid MediaFiles). De opname is het
beeldbestand; het geluid komt uit de losse audiobestanden (audio.atom_clip, audio.inputs). Met nagemaakte bestanden
van ffmpeg (-f mxf_opatom): een P2-kaart (herkend aan mappen en namen) en een Avid-map (herkend aan de UMID van het
material package, die ffmpeg per bestand anders maakt en die de test daarom gelijk zet).

Draaien: uv run --no-project --with pynacl --with requests --with numpy python -B tests/test_op_atom.py
Vraagt ffmpeg en ffprobe op het pad.
"""
import json
import shutil
import subprocess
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
import numpy as np  # noqa: E402
import transcribe  # noqa: E402
import transcript as model  # noqa: E402
import audio  # noqa: E402
import refine  # noqa: E402
import local_files  # noqa: E402

transcribe.print = lambda *a, **k: None
transcribe.tell = lambda *a, **k: None
fails = 0


def check(name, cond, detail=""):
    global fails
    fails += not cond
    print(("OK   " if cond else "FOUT ") + name + (f"  [{detail}]" if detail and not cond else ""))


if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
    print("OVERGESLAGEN  geen ffmpeg op dit systeem")
    print("ALLES OK")
    sys.exit(0)

tmp = Path(tempfile.mkdtemp())
transcribe.TRANSCRIPTS_DIR = tmp / "transcripts"
transcribe.WAVES_DIR = tmp / "waves"
refine.DRAFTS_DIR = tmp / "refine"
transcribe.CONFIG_PATH = tmp / "config.json"


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


def video(path, seconds=8):
    ffmpeg("-f", "lavfi", "-i", f"testsrc=size=640x480:rate=25:duration={seconds}", "-c:v", "mpeg2video",
           "-b:v", "8M", "-f", "mxf_opatom", str(path))


def tone(path, freq, seconds=8):
    """Een mono audiobestand: geluid (freq is dan het zaad van de ruis) of stilte (0)."""
    # Geen vaste toon (die valt af als testtoon) maar aanzwellend en wegebbend geluid, zoals spraak.
    source = (f"anoisesrc=color=pink:amplitude=0.3:sample_rate=48000:duration={seconds}:seed={freq},"
              "volume='0.2+abs(sin(2*PI*0.7*t))*gt(sin(2*PI*0.4*t),-0.3)':eval=frame"
              if freq else f"anullsrc=r=48000:cl=mono:d={seconds}")
    ffmpeg("-f", "lavfi", "-i", source, "-t", str(seconds), "-c:a", "pcm_s24le", "-ar", "48000",
           "-f", "mxf_opatom", str(path))


def umid(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format_tags=material_package_umid",
                          "-of", "json", str(path)], capture_output=True, text=True).stdout
    return json.loads(out)["format"]["tags"]["material_package_umid"]


def same_clip(source, target):
    """Zet de UMID van het material package van `target` gelijk aan die van `source`, zoals bij een echte clip."""
    old, new = bytes.fromhex(umid(target)[2:]), bytes.fromhex(umid(source)[2:])
    data = target.read_bytes()
    check(f"proef: UMID staat in {target.name}", old in data)
    target.write_bytes(data.replace(old, new))


# --- een P2-kaart: CONTENTS/VIDEO/0001AB.MXF met CONTENTS/AUDIO/0001AB00.MXF en 01 ---
card = tmp / "kaart" / "CONTENTS"
(card / "VIDEO").mkdir(parents=True)
(card / "AUDIO").mkdir()
(card / "CLIP").mkdir()
p2_video = card / "VIDEO" / "0001AB.MXF"
video(p2_video)
tone(card / "AUDIO" / "0001AB00.MXF", 440)
tone(card / "AUDIO" / "0001AB01.MXF", 0)
video(card / "VIDEO" / "0002CD.MXF")            # een clip zonder geluid op dezelfde kaart

clip = audio.atom_clip(p2_video)
check("P2: beeld en twee audiobestanden zijn één opname", clip is not None and clip["main"] == str(p2_video)
      and [Path(f).name for f in clip["audio"]] == ["0001AB00.MXF", "0001AB01.MXF"], clip)
check("P2: een audiobestand hoort bij het beeldbestand",
      audio.belongs_to(card / "AUDIO" / "0001AB01.MXF") == str(p2_video))
check("P2: het beeldbestand hoort bij niets anders", audio.belongs_to(p2_video) is None)
check("P2: clip zonder audiobestanden blijft gewoon", audio.atom_clip(card / "VIDEO" / "0002CD.MXF") is None)
try:
    audio.load_audio_tracks(card / "VIDEO" / "0002CD.MXF")
    check("P2: beeld zonder audiobestanden zegt waar de audio hoort", False)
except transcribe.Problem as error:
    check("P2: beeld zonder audiobestanden zegt waar de audio hoort",
          getattr(error, "skip", False) and "CONTENTS/AUDIO" in str(error), error)
tracks = audio.list_tracks(p2_video)
check("P2: twee sporen, elk uit een eigen bestand", tracks == [(0, 0, 1), (1, 0, 1)], tracks)
args, ref = audio.inputs(p2_video, seek=2.0)
check("P2: invoer is beeld, dan audio, met de sprong voor elke invoer",
      args.count("-i") == 3 and args.count("-ss") == 3 and [ref(0), ref(1)] == ["1:a:0", "2:a:0"], args)

samples = audio.read_track(p2_video, tracks[0])
level = float(np.sqrt((samples ** 2).mean()))
check("P2: spoor 1 lezen geeft het geluid", abs(len(samples) / 16000 - 8) < 0.2 and level > 0.03, (len(samples), level))
samples, _ = audio.load_audio_tracks(p2_video)
check("P2: alle sporen bekeken, het stille valt af, het geluid blijft", len(samples) > 16000 * 7, len(samples))
try:
    audio.load_audio_tracks(card / "AUDIO" / "0001AB00.MXF")
    check("P2: een los audiobestand wordt overgeslagen", False)
except transcribe.Problem as error:
    check("P2: een los audiobestand wordt overgeslagen, met de naam van de opname",
          getattr(error, "skip", False) and "0001AB.MXF" in str(error), error)

found = [p.name for p in local_files.media_in(tmp / "kaart")]
check("P2: een map neerzetten geeft alleen de beeldbestanden", found == ["0001AB.MXF", "0002CD.MXF"], found)

# --- Refine: beeld uit het beeldbestand, geluid uit de audiobestanden ---
import items  # noqa: E402
SOURCE = items.iconik_source(create=True)
ITEM = items.make(SOURCE, "P2")
doc = model.from_pieces([(0, [{"word": " Hallo", "start": 1.0, "end": 1.5, "probability": 0.9}])], "nl", "Spreker",
                        tracks=[model.Track(1, "geluid", True, -12.0), model.Track(2, "stil", False, -90.0)],
                        source={"connector": "iconik", "asset_id": "P2", "title": "Kaart", "media": str(p2_video)})
(transcribe.TRANSCRIPTS_DIR / SOURCE).mkdir(parents=True)
items.path(transcribe.TRANSCRIPTS_DIR, ITEM, ".json").write_text(json.dumps(model.to_dict(doc)))
view = refine.view(ITEM)
check("Refine: beeld en twee sporen", view["video"] and len(view["tracks"]) == 2, view.get("tracks"))
piece = refine.chunk(ITEM, 2.0, 3)
probe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type:format=duration", "-of", "json",
                        "-"], input=piece, capture_output=True).stdout
info = json.loads(probe or b"{}")
kinds = {s["codec_type"] for s in info.get("streams", [])}
check("Refine: stukje met beeld en geluid", piece[4:8] == b"ftyp" and {"audio", "video"} <= kinds, info)
solo = refine.chunk(ITEM, 0, 2, solo=2)
check("Refine: één spoor apart afspelen", len(solo) > 1000)
waves, progress = refine.waves(ITEM)
for _ in range(100):
    if waves is not None:
        break
    import time
    time.sleep(0.1)
    waves, progress = refine.waves(ITEM)
check("Refine: golfvormen voor beide sporen", waves is not None)

# --- Avid MediaFiles: alles in één map, bij elkaar via de UMID ---
avid = tmp / "Avid MediaFiles" / "MXF" / "1"
avid.mkdir(parents=True)
v1 = avid / "Interview.V1A1B2C3.mxf"
a1 = avid / "Interview.A1A1B2C4.mxf"
a2 = avid / "Interview.A2A1B2C5.mxf"
other = avid / "Overig.A1D4E5F6.mxf"
video(v1)
tone(a1, 0)
tone(a2, 660)
tone(other, 330)
same_clip(v1, a1)
same_clip(v1, a2)
clip = audio.atom_clip(a2)
check("Avid: dezelfde UMID maakt één opname met het beeld als opname",
      clip is not None and clip["main"] == str(v1) and [Path(f).name for f in clip["audio"]]
      == [a1.name, a2.name], clip)
check("Avid: een bestand van een andere clip hoort er niet bij", audio.atom_clip(other) is None)
found = [p.name for p in local_files.media_in(tmp / "Avid MediaFiles")]
check("Avid: een map neerzetten laat de audiobestanden van een clip met beeld weg", found == [v1.name, other.name],
      found)
short = audio.read_track(v1, audio.list_tracks(v1)[1], seconds=2)
check("Avid: met een maximale duur geldt die voor alle invoer", abs(len(short) / 16000 - 2) < 0.1, len(short))
tracks = audio.list_tracks(v1)
check("Avid: twee sporen", len(tracks) == 2, tracks)
samples, _ = audio.load_audio_tracks(v1)
check("Avid: het stille spoor valt af, het geluid blijft", len(samples) > 16000 * 7, len(samples))

# --- gewone bestanden veranderen niet ---
op1a = tmp / "gewoon.mxf"
ffmpeg("-f", "lavfi", "-i", "testsrc=size=320x240:rate=25:duration=2", "-f", "lavfi", "-i", "sine=duration=2",
       "-c:v", "mpeg2video", "-c:a", "pcm_s16le", "-ar", "48000", str(op1a))
check("OP1a: geen OP-Atom", audio.atom_clip(op1a) is None)
args, ref = audio.inputs(op1a)
check("OP1a: invoer en verwijzing zoals altijd", args == ["-i", str(op1a)] and ref(1) == "0:a:1", args)
check("mov: niet eens gekeken", audio.atom_clip(tmp / "clip.mov") is None)

print("ALLES OK" if not fails else f"{fails} FOUT(EN)")
sys.exit(1 if fails else 0)
