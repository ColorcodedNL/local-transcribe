#!/usr/bin/env python3
"""Make a CycloneDX 1.6 SBOM of the built app bundle.

Reads what really ships in the bundle: the Python packages (their dist-info),
the bundled Python with the OpenSSL and Expat linked into it, FFmpeg and the
bundled speaker model. Writes dist/sbom-<version>.cdx.json for the release page,
where scanners such as Grype or Dependency-Track can read it.

    python3 scripts/build_sbom.py [path/to/Local Transcribe.app]

Standard library only, so it runs with any Python 3.8 or later.
"""
import datetime
import email.parser
import json
import plistlib
import re
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "build" / "Local Transcribe.app"
RES = APP / "Contents" / "Resources"
REPO = "ColorcodedNL/local-transcribe"


def search(path, pattern):
    """First group of pattern in a file, or stop with a clear message."""
    match = re.search(pattern, path.read_bytes())
    if not match:
        sys.exit(f"build_sbom: no version found in {path} ({pattern!r})")
    return match.group(1).decode()


def search_any(paths, pattern):
    """Like search, over several files: the first one that has it."""
    for path in paths:
        match = re.search(pattern, path.read_bytes())
        if match:
            return match.group(1).decode()
    sys.exit(f"build_sbom: no version found in {', '.join(map(str, paths))} ({pattern!r})")


def one(pattern):
    found = sorted(RES.glob(pattern))
    if len(found) != 1:
        sys.exit(f"build_sbom: expected one match for {pattern}, found {len(found)}")
    return found[0]


def normalize(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def native(name, version, cpe, description, license_id=None, supplier=None):
    component = {
        "type": "library",
        "bom-ref": f"native:{name.lower()}@{version}",
        "name": name,
        "version": version,
        "cpe": cpe,
        "description": description,
    }
    if license_id:
        component["licenses"] = [{"expression": license_id}]
    if supplier:
        component["supplier"] = {"name": supplier}
    return component


def python_packages():
    components = []
    for metadata in sorted(RES.glob("python/lib/python3.*/site-packages/*.dist-info/METADATA")):
        headers = email.parser.Parser().parsestr(metadata.read_text(errors="replace"), headersonly=True)
        name, version = headers["Name"], headers["Version"]
        purl = f"pkg:pypi/{normalize(name)}@{version}"
        component = {"type": "library", "bom-ref": purl, "name": name, "version": version, "purl": purl}
        if headers["License-Expression"]:
            component["licenses"] = [{"expression": headers["License-Expression"].strip()}]
        components.append(component)
    if not components:
        sys.exit(f"build_sbom: no Python packages found in {RES}")
    return components


def native_components():
    libpython = one("python/lib/libpython3.*.dylib")
    python = search(one("python/include/python3.*/patchlevel.h"), rb'#define PY_VERSION\s+"([^"]+)"')
    openssl = search(libpython, rb"OpenSSL (\d+\.\d+\.\d+)")
    # Expat sits in libpython in some Python builds, in the pyexpat module in others
    pyexpat = sorted(RES.glob("python/lib/python3.*/lib-dynload/pyexpat.*.so"))
    expat = search_any([libpython, *pyexpat], rb"expat_(\d+\.\d+\.\d+)")
    ffmpeg = search(RES / "licenses" / "ffmpeg-README.txt", rb"FFmpeg (\d+\.\d+(?:\.\d+)?)")
    dav1d = search(RES / "licenses" / "ffmpeg-README.txt", rb"dav1d (\d+\.\d+\.\d+)")
    sparkle = search(RES / "licenses" / "sparkle-VERSION.txt", rb"Sparkle (\d+\.\d+\.\d+)")
    return [
        native("CPython", python, f"cpe:2.3:a:python:python:{python}:*:*:*:*:*:*:*",
               "Bundled Python runtime", "PSF-2.0", "Python Software Foundation"),
        native("OpenSSL", openssl, f"cpe:2.3:a:openssl:openssl:{openssl}:*:*:*:*:*:*:*",
               "Linked into the bundled Python", "Apache-2.0", "OpenSSL Foundation"),
        native("libexpat", expat, f"cpe:2.3:a:libexpat_project:libexpat:{expat}:*:*:*:*:*:*:*",
               "Part of the bundled Python (pyexpat)", "MIT"),
        native("FFmpeg", ffmpeg, f"cpe:2.3:a:ffmpeg:ffmpeg:{ffmpeg}:*:*:*:*:*:*:*",
               "ffmpeg and ffprobe, built by scripts/build_ffmpeg.sh with --disable-network "
               "--disable-autodetect --disable-gpl --disable-nonfree --enable-zlib --enable-libdav1d",
               "LGPL-2.1-or-later", "FFmpeg"),
        native("dav1d", dav1d, f"cpe:2.3:a:videolan:dav1d:{dav1d}:*:*:*:*:*:*:*",
               "AV1 decoder, statically linked into ffmpeg and ffprobe", "BSD-2-Clause", "VideoLAN"),
        native("Sparkle", sparkle, f"cpe:2.3:a:sparkle-project:sparkle:{sparkle}:*:*:*:*:*:*:*",
               "Full updates of the app, official release from scripts/fetch_sparkle.sh in Contents/Frameworks",
               "MIT", "Sparkle Project"),
    ]


def models():
    found = []
    # De sprekermodellen zitten in de bundel; welke revisie dat is, staat in scripts/fetch_speaker_models.py.
    fetch = (ROOT / "scripts" / "fetch_speaker_models.py").read_text()
    repo, revision = re.search(r'REPO, REVISION = "([^"]+)", "([0-9a-f]{40})"', fetch).groups()
    if (RES / "models" / "speakers").is_dir():
        found.append({
            "type": "machine-learning-model",
            "bom-ref": f"model:{repo}@{revision}",
            "name": repo,
            "version": revision,
            "description": "Speaker models, bundled: pyannote segmentation-3.0 (MIT) and speaker-diarization-community-1 "
                           "(CC-BY-4.0) and WeSpeaker ResNet34 (CC-BY-4.0), converted to CoreML and safetensors",
            "licenses": [{"expression": "CC-BY-4.0 AND MIT"}],
            "externalReferences": [{"type": "distribution", "url": f"https://huggingface.co/{repo}/tree/{revision}"}],
        })
    # Het Whisper-model zit niet in de bundel: de app haalt het bij het eerste gebruik op, op de vaste
    # revisie uit MODEL_REVISIONS in whisper_mlx.py. Die revisie hoort er dus wel in.
    source = (RES / "app" / "whisper_mlx.py").read_text()
    for repo, revision in re.findall(r'"([\w.-]+/[\w.-]+)":\s*"([0-9a-f]{40})"', source):
        found.append({
            "type": "machine-learning-model",
            "bom-ref": f"model:{repo}@{revision}",
            "name": repo,
            "version": revision,
            "description": "Speech model, downloaded from Hugging Face on first use at this pinned revision",
            "licenses": [{"expression": "MIT"}],
            "externalReferences": [{"type": "distribution", "url": f"https://huggingface.co/{repo}/tree/{revision}"}],
        })
    # De vertaalmodellen: MODEL met REVISION, en de andere keuzes in LOCAL.
    source = (RES / "app" / "translate_mlx.py").read_text()
    translation = re.findall(r'^MODEL = "([^"]+)"\nREVISION = "([0-9a-f]{40})"', source, re.M)
    translation += re.findall(r'"model": "([^"]+)", "revision": "([0-9a-f]{40})"', source)
    if len(translation) != 2:
        sys.exit(f"build_sbom: expected two translation models in translate_mlx.py, found {len(translation)}")
    for repo, revision in translation:
        found.append({
            "type": "machine-learning-model",
            "bom-ref": f"model:{repo}@{revision}",
            "name": repo,
            "version": revision,
            "description": "Language model for translating, downloaded from Hugging Face at this pinned revision only "
                           "when someone turns translating on and chooses it",
            "licenses": [{"expression": "Apache-2.0"}],
            "externalReferences": [{"type": "distribution", "url": f"https://huggingface.co/{repo}/tree/{revision}"}],
        })
    return found


def main():
    info = plistlib.loads((APP / "Contents" / "Info.plist").read_bytes())
    version = info["CFBundleShortVersionString"]
    app_ref = f"pkg:github/{REPO}@v{version}"
    components = native_components() + python_packages() + models()
    bom = {
        "$schema": "http://cyclonedx.org/schema/bom-1.6.schema.json",
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "serialNumber": f"urn:uuid:{uuid.uuid4()}",
        "version": 1,
        "metadata": {
            "timestamp": datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat(),
            "tools": {"components": [{"type": "application", "name": "scripts/build_sbom.py"}]},
            "component": {
                "type": "application",
                "bom-ref": app_ref,
                "name": "Local Transcribe",
                "version": version,
                "purl": app_ref,
                "licenses": [{"expression": "MIT"}],
                "externalReferences": [{"type": "vcs", "url": f"https://github.com/{REPO}"}],
            },
        },
        "components": components,
        "dependencies": [{"ref": app_ref, "dependsOn": [c["bom-ref"] for c in components]}],
    }
    out = ROOT / "dist" / f"sbom-{version}.cdx.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(bom, indent=2) + "\n")
    natives = ", ".join(f"{c['name']} {c['version']}" for c in components if "cpe" in c)
    packages = sum(1 for c in components if "purl" in c)
    models_found = sum(1 for c in components if c["type"] == "machine-learning-model")
    print(f"{out.relative_to(ROOT)}: {natives}, {packages} Python packages, {models_found} model(s)")


if __name__ == "__main__":
    main()
