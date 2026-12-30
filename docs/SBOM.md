# Software Bill of Materials

What is inside the app bundle of Local Transcribe, and the known vulnerabilities that affect it. This lists what actually ships in the macOS bundle, not everything in `uv.lock` (which also resolves CUDA, Linux and Windows packages that are never installed on a Mac).

- App version: 0.16.0 (shell as in `app/app_shell.py`), macOS 15.0 or later
- Built from: the tag `v0.16.0`
- Last updated: 2026-12-30
- Last vulnerability check: 2026-12-30

A machine-readable version (CycloneDX 1.6) is attached to every release from 0.4.0 on as `sbom-<version>.cdx.json`, made by `scripts/build_sbom.py`. Scan it with for example `grype sbom:sbom-0.4.0.cdx.json`.

Found something we missed? Open an issue, or for anything sensitive use a private security advisory on this repository.

## Native components

| Component | Version | Source | Notes |
| --- | --- | --- | --- |
| CPython | 3.12.16 | uv-managed Python, copied by `scripts/build_python.sh` | |
| OpenSSL | 3.5.10 | linked into CPython | TLS to the Iconik API, Hugging Face and GitHub (updates) |
| Expat | 2.11.0 | linked into CPython | |
| FFmpeg (ffmpeg, ffprobe) | 9.1 | built from the official tarball by `scripts/build_ffmpeg.sh`, sha256 checked | LGPL, no network, only the demuxers, filters and encoders the app uses (the full configure line is in `licenses/ffmpeg-README.txt` in the bundle). Runs as a separate process per file |
| dav1d | 1.6.0 | built from the official VideoLAN tarball by `scripts/build_ffmpeg.sh`, sha256 checked | AV1 decoder, statically linked into ffmpeg and ffprobe. Used when Refine plays an AV1 video |
| Sparkle | 2.11.2 | official release tarball, fetched by `scripts/fetch_sparkle.sh`, sha256 checked | Full updates of the app, in `Contents/Frameworks`. The XPC services (only for sandboxed apps) are left out |
| WebKit | system | macOS, through pywebview | updated with macOS, not by this app |

## Models

| Model | Revision | How | Notes |
| --- | --- | --- | --- |
| avencera/speakrs-models | `67f963b6a1d94fcd4678948237b3cc8bd69bf1d8` | bundled in `Resources/models/speakers`, fetched at build time by `scripts/fetch_speaker_models.py`, sha256 of every file checked (`scripts/speaker_models.sha256`) | pyannote segmentation-3.0 (MIT), speaker-diarization-community-1 parameters and WeSpeaker ResNet34 (both CC-BY-4.0), as CoreML and safetensors. Licenses in `docs/licenses/speaker-models.txt` |
| mlx-community/whisper-large-v3-mlx | `49e6aa286ad60c14352c404340ded53710378a11` | downloaded from Hugging Face on first use, at this revision (`MODEL_REVISIONS` in `app/whisper_mlx.py`) | pinned from 0.4.1 |
| mlx-community/Qwen3.5-4B-MLX-4bit | `32f3e8ecf65426fc3306969496342d504bfa13f3` | downloaded from Hugging Face only when someone turns on translating with the recommended model, at this revision (`REVISION` in `app/translate_mlx.py`) | Qwen 3.5 4B by Alibaba Cloud, Apache 2.0. Translations and shorter subtitles in Refine; never loaded together with Whisper |
| mlx-community/Qwen3.5-9B-MLX-4bit | `938d8919941c6e7efd3c7150eff7fe9d12afa631` | downloaded from Hugging Face only when someone chooses this larger model, at this revision (`LOCAL` in `app/translate_mlx.py`) | Qwen 3.5 9B by Alibaba Cloud, Apache 2.0. Same use as 4B; never loaded together with 4B or Whisper |

## Python packages (64)

```
annotated-doc==0.0.7
annotated-types==0.8.0
anyio==4.16.0
bottle==0.13.5
certifi==2026.11.20
cffi==2.1.1
charset-normalizer==3.5.3
click==8.5.1
filelock==4.6.1
fsspec==2026.9.0
h11==0.16.0
hf-xet==1.8.2
httpcore2==2.18.4
httpx2==2.18.4
huggingface-hub==2.8.0
idna==3.22
jaraco-classes==3.4.0
jaraco-context==6.1.2
jaraco-functools==4.6.0
jinja2==3.1.6
kernels==0.19.3
keyring==25.7.0
markdown-it-py==4.4.0
markupsafe==3.0.4
mdurl==0.1.2
mlx==0.32.5
mlx-lm==0.32.2
mlx-metal==0.32.5
mlx-whisper==0.4.3
more-itertools==11.2.1
numpy==2.5.5
packaging==26.4
protobuf==7.37.0
proxy-tools==0.1.0
pycparser==3.12
pydantic==2.14.4
pydantic-core==2.50.5
pynacl==1.6.2
pyobjc-core==13.1
pyobjc-framework-cocoa==13.1
pyobjc-framework-quartz==13.1
pyobjc-framework-security==13.1
pyobjc-framework-uniformtypeidentifiers==13.1
pyobjc-framework-webkit==13.1
pywebview==6.2.1
pyyaml==6.0.5
regex==2026.12.10
requests==2.34.2
rich==15.0.0
safetensors==0.8.0
scipy==1.18.1
sentencepiece==0.2.3
shellingham==1.5.4
speakrs==0.8.1
tiktoken==0.14.0
tokenizers==0.23.3
tomlkit==0.15.3
tqdm==4.70.2
transformers==5.27.1
truststore==0.10.5
typer==0.29.5
typing-extensions==4.16.0
typing-inspection==0.4.5
urllib3==2.8.1
```

Left out of the bundle on purpose (`LEAVE_OUT` in `scripts/build_python.sh`): torch and what only comes with it (sympy, mpmath, networkx, setuptools), which mlx-whisper names but only needs to convert models; pygments; numba and llvmlite (the app calculates the word timings itself, `whisper_mlx.word_path`). From transformers only the code of the models the app uses stays (`scripts/slim_transformers.py`).

## Exposure

Where a vulnerability matters for this app, most relevant first:

1. **FFmpeg**: parses media files from the archive. Demuxer and decoder bugs apply. Network protocols, libssh and other external libraries are not built in.
2. **Network clients**: requests, urllib3, certifi, OpenSSL, huggingface-hub (with httpx2), hf-xet. Outgoing only, to Iconik, Hugging Face and GitHub.
3. **Local web server** (`app/serve.py`, bottle through pywebview): listens on 127.0.0.1 only and checks the Host header against DNS rebinding. Every route except the OAuth callback and the keyed link from Iconik needs a session: a cookie only the app's own window receives at start, or the listener key for the app itself. Routes that change something are POST only and need a header a foreign page cannot send.
4. **Updates**: signed with Ed25519 (pynacl), see `docs/RELEASING.md`.
5. **Model loading**: MLX and safetensors for Whisper and the voice model, speakrs (Rust, CoreML and its own CPU path) for the bundled speaker models, whose files are pinned by hash; for translating also mlx-lm, transformers and tokenizers (the tokenizer and chat template of the pinned Qwen revision).

Vulnerabilities in CUDA and Windows or Linux only issues do not apply.

## Vulnerability status

| Date | Advisory | Component | Status | Reason |
| --- | --- | --- | --- | --- |
| 2026-10-23 | pip-audit, all 104 packages | Python packages | Not affected | No known vulnerabilities |
| 2026-10-23 | OpenSSL advisory of 29 Sep 2026 | OpenSSL 3.5.9 | Fixed | 3.5.9 is the fixed release |
| 2026-10-23 | Python 3.12.15 security release | CPython 3.12.15 | Fixed | Latest 3.12 security release |
| 2026-11-14 | Python 3.12.16 | CPython 3.12.16 | Fixed in 0.5.1 | Newest 3.12 release at build time, picked up by `uv python upgrade` in `scripts/build_python.sh`. OpenSSL stays 3.5.9 |
| 2026-10-23 | libexpat 2.9.0 security release | Expat 2.9.0 | Fixed | 2.9.0 is the fixed release |
| 2026-11-14 | libexpat 2.10.0 | Expat 2.10.0 | Fixed in 0.5.1 | Came with CPython 3.12.16 |
| 2026-10-23 | CVE-2026-8461 and others fixed in 9.0 | FFmpeg 9.0.2 | Fixed | Fixed in 9.0 |
| 2026-10-23 | CVE-2026-107678 | FFmpeg 9.0.2, MOV demuxer | Affected, no fix released | A crafted MP4 crashes ffprobe. One file fails, the app keeps running. Update to 9.0.3 when released |
| 2026-10-23 | CVE-2026-107677 | FFmpeg 9.0.2 | Under investigation | Denial of service, component not yet clear. Update to 9.0.3 when released |
| 2026-10-23 | CVE-2026-107676 | FFmpeg 9.0.2, HDR10+ serializer | Low | Applies to remuxing HDR metadata. The app only extracts audio |
| 2026-10-23 | CVE-2026-107696 | FFmpeg 9.0.2, RTSP/RTP | Not affected | Built with `--disable-network` |
| 2026-10-23 | CVE-2026-107675 | FFmpeg 9.0.2, libssh | Not affected | libssh not linked |
| 2026-11-14 | pip-audit: 13 advisories for filelock 4.0.12 (CVE-2026-112907 and others), CVE-2026-126360 for opentelemetry-api 1.45.1, GHSA-xmj3-9gf7-h52w for setuptools 84.0.0 | Python packages | Fixed in 0.5.1 | Upgraded to filelock 4.2.10, opentelemetry-api and -sdk 1.45.2, setuptools 84.2.1. pip-audit clean after the upgrade |
| 2026-11-14 | FFmpeg 9.0.3 | FFmpeg 9.0.2 | Not released yet | Newest tag is still n9.0.2; CVE-2026-107678 and -107677 stay open |
| 2026-11-14 | Code updates trusted after download; local receiver readable by other local processes | App | Fixed in 0.5.1 | Signed zip verified at every start and run from memory (shell 5), session on the receiver |
| 2026-11-26 | pip-audit, all packages in `uv.lock` | Python packages | Not affected | No known vulnerabilities |
| 2026-11-26 | OpenSSL advisories of 10 and 17 Nov 2026 (CVE-2026-88822, -88823, -95691, -95692, -35190, -124709, -107493 and others), all Low | OpenSSL 3.5.9 | Low, fix not released yet | QUIC, AES-GCM-SIV, CMS and the TLS 1.3 Suite B flag are not used by CPython's TLS client; the PEM reader only reads the bundled CA list. Fix in 3.5.10, scheduled for 1 Dec 2026; take it with the next CPython build |
| 2026-11-26 | Python 3.12 | CPython 3.12.16 | Not affected | 3.12.16 is still the newest 3.12 release |
| 2026-11-26 | FFmpeg 9.0.3 | FFmpeg 9.0.2 | Not released yet | Newest tag is still n9.0.2; CVE-2026-107678 and -107677 stay open. The planned FFmpeg rebuild replaces waiting for 9.0.3 |
| 2026-12-01 | pip-audit, all 148 packages in `uv.lock` | Python packages | Not affected | No known vulnerabilities |
| 2026-12-01 | FFmpeg 9.0.3 | FFmpeg 9.0.3 | Fixed in 0.7.1 | CVE-2026-107678 (stack exhaustion in the MOV demuxer) is fixed in 9.0.3. Whether 9.0.3 also fixes CVE-2026-107677 is not confirmed yet |
| 2026-12-01 | libexpat 2.11.0 | Expat 2.11.0 | Fixed in 0.7.1 | Came with the rebuilt CPython 3.12.16 from uv; newer than 2.10.0 |
| 2026-12-01 | OpenSSL 3.5.10 | OpenSSL 3.5.9 | Low, fix released | 3.5.10 was tagged on 1 Dec 2026. All fixes are Low and do not touch CPython's TLS client (see 2026-11-26). OpenSSL comes with uv's CPython build; taken when that build ships 3.5.10 |
| 2026-12-09 | 30 advisories for filelock 4.2.10 (CVE-2026-144333 to -144405) | Python packages | Fixed in 0.9.1 | Mostly need another local account with write access to a shared lock directory, or are Windows/Linux only; lock directories are in the user's home. Upgraded to filelock 4.4.1, which has no known vulnerabilities |
| 2026-12-09 | CVE-2026-107677 | FFmpeg 9.0.3, DASH demuxer | Not affected | Infinite loop on a crafted .mpd manifest. The DASH demuxer needs libxml2, which is not built in (`--disable-autodetect`) |
| 2026-12-09 | OpenSSL advisory of 24 Nov 2026 (CVE-2026-84786, -84785, -107494, -121482), all Low | OpenSSL 3.5.9 | Not affected | DANE, QUIC and CMS CRL checking are not used by CPython's TLS client. Fixed in 3.5.10 with the rest |
| 2026-12-09 | OpenSSL 3.5.10 | OpenSSL 3.5.10 | Fixed in 0.9.1 | uv's CPython 3.12.16 build now ships 3.5.10; closes the advisories of 10, 17 and 24 Nov 2026 |
| 2026-12-17 | PyPI advisories, all 147 packages in `uv.lock`; OpenSSL, CPython, Expat, FFmpeg, dav1d and Sparkle | All | Not affected | No known vulnerabilities in the shipped versions; all native components are the newest fixed releases. Patch and minor updates taken in 0.13 anyway (numpy 2.5.5, mlx 0.32.5, cryptography 51.0.1, certifi, urllib3, huggingface-hub 2.8.0 and others); torch, pyannote and pyobjc wait for a release that measures them |
| 2026-12-19 | PyPI advisories for the packages that come with mlx-lm (mlx-lm 0.32.2, transformers 5.27.1, tokenizers 0.23.3, sentencepiece 0.2.3, pydantic 2.14.4, pydantic-core 2.50.5, kernels 0.19.3, typer 0.29.5 and their small helpers) | Python packages | Not affected | No known vulnerabilities |
| 2026-12-19 | Supply chain | Qwen 3.5 4B model | Pinned | Revision `32f3e8e` (`REVISION` in `app/translate_mlx.py`), license checked on the model page (Apache 2.0, unchanged) |
| 2026-12-22 | Supply chain | Qwen 3.5 9B model | Pinned | Revision `938d891` (`LOCAL` in `app/translate_mlx.py`), LICENSE file of Qwen/Qwen3.5-9B checked (Apache 2.0, unchanged) |
| 2026-12-22 | PyPI advisories, all 115 packages in the bundle | Python packages | Not affected, except Pillow (next line) | No other known vulnerabilities |
| 2026-12-22 | CVE-2026-137940 | Pillow 13.0.0, ImageMath | Not affected | Integer division crash in ImageMath, which the app does not use. No fixed release yet (13.0.0 is the newest) |
| 2026-12-22 | FFmpeg 9.1: the CVEs fixed in 9.1 (CVE-2026-135706 to -135743) | FFmpeg 9.1 | Fixed in 0.15.0 | 9.1 is the fixed release |
| 2026-12-22 | FFmpeg "through 9.1", filters: CVE-2026-151018 to -151045, CVE-2026-156395 to -156418, CVE-2026-135733 | FFmpeg 9.1 | Not affected, except hflip (next line) | Filters the app does not build in since 0.15 (see `FILTERS` in `scripts/build_ffmpeg.sh`) |
| 2026-12-22 | CVE-2026-151033 | FFmpeg 9.1, hflip filter | Low, no fix released | Only with raw Bayer video one pixel wide: ffmpeg can crash on that file. FFmpeg runs as a separate process, the app keeps running |
| 2026-12-22 | CVE-2026-150003 | FFmpeg 9.1, libswscale | Low, no fix released | A crafted file with unassigned color values can crash ffmpeg while making the picture for Refine. Separate process, the app keeps running. Take the next FFmpeg release |
| 2026-12-22 | CVE-2026-150646 | FFmpeg 9.1, libswscale | Not affected | Needs control over the parameters of the scaler, which the app sets itself |
| 2026-12-22 | OpenSSL 3.5.10, CPython 3.12.16, Sparkle 2.10.1 (CVE-2026-47121, -47122 and -115568 are fixed in 2.9.2 to 2.9.5) | Native components | Not affected | Newest fixed releases |
| 2026-12-30 | CVE-2026-147464, CVE-2026-161138 | httpx2 2.18.1 and httpcore2 2.18.1 (through huggingface-hub), Medium | Fixed in 0.16.0 | Upgraded both to 2.18.4 |
| 2026-12-30 | PyPI advisories, all packages in `uv.lock` (pip-audit) | Python packages | Not affected | No known vulnerabilities after the upgrade |
| 2026-12-30 | CVE-2026-137940 | Pillow 13.0.0 | Gone in 0.16.0 | Pillow only came with pyannote and is no longer in the bundle, like torch and the other packages around it |
| 2026-12-30 | Sparkle 2.11.2 | Sparkle 2.10.1 | Updated in 0.16.0 | 2.11.1 fixes possible overflows in reading delta updates; the app only reads a delta after its signature is checked |
| 2026-12-30 | Supply chain | Speaker models | Pinned | Revision `67f963b` (`scripts/fetch_speaker_models.py`), sha256 per file |
| 2026-10-23 | Supply chain | Whisper model | Fixed in 0.4.1 | Pinned to revision `49e6aa2` (`MODEL_REVISIONS` in `app/whisper_mlx.py`). Every release checks for a newer revision and ships it after testing |

## Updating this file

After building the bundle, `python3 scripts/build_sbom.py` prints the versions it finds. By hand:

```
cd "build/Local Transcribe.app/Contents/Resources"
find . -maxdepth 7 -type d -name "*.dist-info" | sed 's#.*/##; s/\.dist-info$//' | sort
strings python/lib/libpython3.12.dylib | grep -m1 -E "OpenSSL [0-9]"
bin/ffmpeg -version | head -1
```

Python packages: `uvx pip-audit -r <list> --no-deps --disable-pip`. Native components: ffmpeg.org/security.html, the Debian security tracker for ffmpeg, python.org release notes, openssl-library.org/news/vulnerabilities and oss-security for Expat.
