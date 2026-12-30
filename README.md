# Local Transcribe

**Transcripts, translations and subtitles for video and audio, made on your own Mac.** Drop in a clip, a folder or a whole archive and get text with word timing and speakers, ready to check, translate, subtitle or edit with. Nothing goes to a cloud service, nothing is billed per minute.

**[Download the latest version](../../releases/latest)** · **[Guide](https://help.colorcoded.nl/guide/en.html)** ([Nederlands](https://help.colorcoded.nl/guide/nl.html)) · [Release notes](../../releases)

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/guide/images/en/app-jobs-dark.webp"><img src="docs/guide/images/en/app-jobs.webp" alt="The job list: a dropped folder as a group, a watch folder and finished jobs"></picture></p>

## Why Local Transcribe

- **Private by design.** Whisper large-v3 and pyannote run on Apple Silicon. Audio, transcripts and file names stay on your Mac.
- **Made for real footage.** Camera files with many audio tracks, P2 cards, network storage, whole folders at once. The app picks the tracks with speech, skips silence and timecode, and reads who speaks from the loudest microphone.
- **Fix it, don't fight it.** Refine shows the transcript next to the picture and every audio track. Correct a word and it keeps its timing; a correction list fixes recurring mistakes in every new transcript, and a names list helps with the spelling of people, brands and places.
- **More than one language in a clip.** A stretch of English in a Dutch conversation stays English: the app checks the language per sentence.
- **Translate next to the picture.** Refine can make a second transcript in another language, with a proposal per block from a language model on your Mac. It stays a proposal until you approve or edit it, and a bilingual clip can be translated both ways.
- **Subtitles that are readable.** Made from the transcript by rules for reading speed and line length, with warnings for what is still too fast and suggestions to fix it. Saved per language as `.srt` or `.vtt`.
- **Fits your workflow.** Transcripts go next to the media in an [open format](docs/format/), as a file Premiere imports into its Text panel, or straight into [Iconik](https://www.iconik.io) as native transcriptions.
- **Runs by itself if you like.** Watch folders, or a queue in Iconik that several Macs share in the background, only when a Mac has room to spare.
- **Keeps itself up to date.** Signed and notarized by Apple. Updates install with one click, or automatically when nothing is running.

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/guide/images/en/refine-dark.webp"><img src="docs/guide/images/en/refine.webp" alt="Refine: the original, the transcript blocks with their speakers, and a timeline with every audio track"></picture></p>

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/guide/images/en/refine-translation-dark.webp"><img src="docs/guide/images/en/refine-translation.webp" alt="Translating a bilingual clip in Refine: a column for Dutch and one for English, with proposals in italics and a track per language on the timeline"></picture><br><sub>A bilingual clip translated both ways: text in italics is a proposal that still has to be approved (example text)</sub></p>

## Getting started

1. Download the `.dmg` from the [latest release](../../releases/latest) and drag **Local Transcribe** to Applications.
2. Open the app and drop a file on the window. The Whisper model (about 3 GB) downloads once on the first job.

You need a Mac with Apple Silicon and macOS 15 (Sequoia) or newer. A job uses about 9 GB of memory at its peak, whatever its length: 16 GB is enough for jobs you start yourself, 32 GB or more is better for watch folders and background jobs on a Mac people also work on. On an M3 Max the app transcribes at about 9 to 12 times realtime.

Everything else is in the **[guide](https://help.colorcoded.nl/guide/en.html)**: the Help menu in the app (Cmd+?) opens it too.

## What it does

| | |
| --- | --- |
| **[Local files](https://help.colorcoded.nl/guide/en.html#local-files)** | Drop files or folders, or watch a folder. The transcript goes next to the media or into one folder of your choice. A copied or renamed file is recognised by its content and not transcribed twice. |
| **[Refine](https://help.colorcoded.nl/guide/en.html#refine-checking-a-transcript)** | Check and correct with picture, sound and a timeline. Edit text, split and merge blocks, rename and reassign speakers, find and replace. A track per language on the timeline. Drafts with undo; the original always stays. |
| **[Translating](https://help.colorcoded.nl/guide/en.html#translating)** | A complete transcript per language, next to the spoken one. Off until you turn it on and choose a model: Qwen 3.5 4B (3 GB) is recommended, 9B (6 GB) translates better but slower and is meant for Macs with 24 GB of memory or more. |
| **[Subtitles](https://help.colorcoded.nl/guide/en.html#subtitles)** | From the transcript, with presets for online and television, in Refine or automatically with every transcription. Also from a translation, with a file per language. For subtitles that are too fast, the app first divides the words better or starts earlier; only then does the language model propose a shorter text. |
| **[Premiere](https://help.colorcoded.nl/guide/en.html#premiere)** | Every transcript also as a file in Adobe's transcript format, for Text-Based Editing and captions. |
| **[Iconik](https://help.colorcoded.nl/guide/en.html#part-2-iconik)** | Buttons in Iconik start a job or open Refine. Transcripts are written back as native Iconik transcriptions with speakers and word timing. Optional remote jobs and auto transcribe let several Macs work through a queue. |
| **[Languages](https://help.colorcoded.nl/guide/en.html#languages)** | The language is detected per sentence, from the languages you expect (Dutch and English by default). Transcribing is tested in Dutch and English; Whisper knows about a hundred more languages. Test material for other languages is welcome. |

<table>
<tr>
<td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/guide/images/en/subtitles-dark.webp"><img src="docs/guide/images/en/subtitles.webp" alt="Subtitles in Refine, with warnings for subtitles that are too fast"></picture><br><sub>Subtitles with a warning for every line that is too fast to read</sub></td>
<td width="50%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/guide/images/en/settings-words-dark.webp"><img src="docs/guide/images/en/settings-words.webp" alt="The correction list in Settings"></picture><br><sub>A correction list, shared between Macs</sub></td>
</tr>
<tr>
<td><picture><source media="(prefers-color-scheme: dark)" srcset="docs/guide/images/en/settings-iconik-dark.webp"><img src="docs/guide/images/en/settings-iconik.webp" alt="An Iconik environment in Settings"></picture><br><sub>Iconik and Premiere as integrations</sub></td>
<td><picture><source media="(prefers-color-scheme: dark)" srcset="docs/guide/images/en/app-update-dark.webp"><img src="docs/guide/images/en/app-update.webp" alt="The update bar in the job window"></picture><br><sub>Updates in one click, or automatically</sub></td>
</tr>
</table>

Safe by default: the app never overwrites a transcript from another source, a file it did not write, or a correction made in Refine.

## Privacy and security

The app connects to Iconik (as the signed-in user) when you use it, to Hugging Face to download a model once (Whisper, and a language model if you turn on translating), and to GitHub for updates. Translating happens on your Mac too, not at a translation service. Audio, transcripts, translations and file names never leave your Mac, except as the transcripts written to your own Iconik environment. Telemetry of the bundled libraries is switched off. The local receiver only answers on 127.0.0.1, and only to the app itself.

The log (`~/Library/Logs/Local Transcribe for Iconik/serve.log`) holds file names and asset titles and is rotated weekly. The transcript next to the media holds the media's file name, never its path.

Code updates are small signed zips: the app checks an Ed25519 signature and a checksum per file, keeps them in Application Support so the notarized bundle never changes, and falls back to the bundled code if one fails to start. Full updates go through Sparkle with an EdDSA-signed appcast.

The buttons in Iconik open the app through an `iconiktranscribe://` link. macOS does not tell an app which page opened such a link, so a web page that knows asset IDs from your environment could start jobs for them. The worst outcome is a new transcript replacing an earlier one from this app; other transcripts and corrections are never touched, and browsers ask before a site opens an app.

## How it works

```
Files and folders          Iconik (browser)
(drop, choose, watch)      --Custom Action--> iconiktranscribe:// link
        |                                |
        v                                v
         Local Transcribe (one app, one process)
         - receiver on 127.0.0.1:8765 and the job queue
         - connectors: local files, Iconik (one or more environments)
         - ffmpeg: reads and analyses all audio tracks
         - Whisper large-v3 (MLX) + pyannote (PyTorch, Metal)
         - Qwen 3.5 (MLX), optional: translations and shorter subtitles
         - Refine: player, timeline and editor in the app window
        |                                |
        v                                v
clip.transcript.json        Iconik transcription API
(+ .srt / .vtt)             (properties + segments)
```

The app is Python with a small native launcher, so it runs as one Mac app with its own name and icon. The window is a WebKit view (pywebview) on the local receiver. Everything macOS-specific sits behind one layer (`system.py`), and the engine behind one interface (`engine.py`), so other platforms and engines are additions, not rewrites.

## Building from source

```
bash scripts/build_python.sh    # Python 3.12 with the packages from uv.lock, hash-checked (needs uv)
bash scripts/build_ffmpeg.sh    # LGPL build of ffmpeg and ffprobe, with dav1d for AV1
bash scripts/build_bundle.sh    # build/Local Transcribe.app
bash scripts/build_dmg.sh       # dist/Local Transcribe.dmg, signed and notarized
bash scripts/build_update.sh    # signed code update in dist/
bash scripts/run_tests.sh       # all tests, also run by the two build scripts above and on GitHub
```

`build_bundle.sh` expects the pyannote speaker model in `~/Library/Application Support/Local Transcribe for Iconik/models/speaker-diarization-community-1` (from [Hugging Face](https://huggingface.co/pyannote/speaker-diarization-community-1), after accepting its terms). Releasing is described in [`docs/RELEASING.md`](docs/RELEASING.md).

| Path | Purpose |
| --- | --- |
| `app/main.py`, `app_shell.py` | Boot layer: picks the bundled code or a verified update, shell version and public update key |
| `app/app_main.py` | The app: window, menu bar, links from Iconik, dropping files, quitting |
| `app/serve.py` | Local receiver, job queue, watch folders, sign-in, Custom Actions |
| `app/transcribe.py` | Entrance to the engine parts and the command line; holds the version number |
| `app/base.py`, `settings.py` | Shared basics (paths, log, language) and every setting in one schema |
| `app/system.py`, `platform_mac.py` | What differs per operating system, with the Mac as the one implementation |
| `app/items.py`, `jobs.py`, `pipeline.py` | The identity of a file or asset, the job list, and one job from start to end |
| `app/audio.py`, `speakers.py`, `filters.py`, `engine.py`, `whisper_mlx.py` | The engine: audio tracks, speakers, filters, the engine interface and Whisper on MLX |
| `app/connectors.py`, `local_files.py`, `iconik.py` | The form of a connector, and the two connectors: local files and Iconik |
| `app/iconik_api.py`, `iconik_queue.py`, `worker.py`, `keychain.py` | Iconik sign-in and client, the queue in Iconik, remote jobs, the login in the keychain |
| `app/languages.py`, `names.py`, `vocabulary.py` | Language per sentence, the names list and the correction list |
| `app/translator.py`, `translate_mlx.py` | Translating and shortening, and the language model on MLX |
| `app/transcript.py` | The app's own transcript model and file format |
| `app/refine.py`, `refine.html` | Refine: player pieces, waveforms, drafts, saving and restoring |
| `app/subtitles.py` | Subtitles: dividing a transcript by rules, fitting, warnings, reading and writing `.srt` and `.vtt` |
| `app/resources.py`, `updater.py` | The room check, and code updates |
| `app/ui.html`, `settings.html` | The job window and the Settings window, in English and Dutch |
| `docs/format/` | The transcript format: explanation, JSON Schema, examples |
| `scripts/`, `tools/` | Build scripts, the native launcher, measuring and probe scripts, update signing |
| `tests/` | Tests for every part above, and a browser test of the window against a fake Iconik |

Logs: `~/Library/Logs/Local Transcribe for Iconik/serve.log`.

## Roadmap

- An extension for Premiere: load the transcripts of a whole bin at once, and refine Premiere's own transcripts in Refine
- Learn from corrections: better results per language and dialect, so users can improve untested languages themselves
- A word list per project or collection, to help Whisper with names and jargon
- A public roadmap
- Test P2 cards and Avid MediaFiles (OP-Atom) with real material
- Test the shared queue with more than two Macs and with separate Iconik accounts
- A one-click button in Iconik for remote jobs (needs an endpoint Iconik can reach)

## Good to know

**Made with AI models.** Transcripts, translations, speakers and suggestions can contain mistakes, also when they sound right. Check them before you publish or pass them on. There is no guarantee that they are correct or complete.

## Credits and licenses

This project is released under the [MIT license](LICENSE). It builds on Whisper (OpenAI), MLX, mlx-whisper and mlx-lm (Apple), pyannote (pyannoteAI), Qwen (Alibaba), PyTorch, ffmpeg and pywebview. See [THIRD_PARTY_NOTICES.md](docs/THIRD_PARTY_NOTICES.md).

Not affiliated with or endorsed by Iconik, Backlight or Adobe. Iconik is a trademark of its owner; Adobe and Premiere are trademarks of Adobe.

Made by [Bastiaan van Oorde](https://github.com/ColorcodedNL), developed with AI assistance.
