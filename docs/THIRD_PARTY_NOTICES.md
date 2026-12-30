# Third-party notices

The source code in this repository is MIT licensed (see `LICENSE`). The app bundle and the `.dmg` in Releases also contain the following third-party software and models, each under its own license.

| Component | Used for | License |
| --- | --- | --- |
| [Whisper large-v3](https://github.com/openai/whisper) (OpenAI), MLX conversion by [mlx-community](https://huggingface.co/mlx-community/whisper-large-v3-mlx) | Speech recognition (downloaded on first use) | MIT |
| [MLX](https://github.com/ml-explore/mlx) and [mlx-whisper](https://github.com/ml-explore/mlx-examples) (Apple) | Running Whisper on Apple Silicon | MIT |
| [Qwen 3.5 4B](https://huggingface.co/Qwen/Qwen3.5-4B) (Alibaba Cloud), MLX conversion by [mlx-community](https://huggingface.co/mlx-community/Qwen3.5-4B-MLX-4bit) | Translations and shorter subtitles in Refine (downloaded only when someone turns translating on with this model) | Apache-2.0 |
| [Qwen 3.5 9B](https://huggingface.co/Qwen/Qwen3.5-9B) (Alibaba Cloud), MLX conversion by [mlx-community](https://huggingface.co/mlx-community/Qwen3.5-9B-MLX-4bit) | Translations and shorter subtitles in Refine (downloaded only when someone turns translating on with this larger model) | Apache-2.0 |
| [mlx-lm](https://github.com/ml-explore/mlx-lm) (Apple), [Transformers](https://github.com/huggingface/transformers) and [Tokenizers](https://github.com/huggingface/tokenizers) (Hugging Face) | Running the language model for translating | MIT, Apache-2.0, Apache-2.0 |
| [speakrs](https://github.com/avencera/speakrs) | Speaker detection | Apache-2.0 |
| [pyannote segmentation-3.0](https://huggingface.co/pyannote/segmentation-3.0) | Speaker detection model, bundled | MIT, Copyright (c) CNRS |
| [pyannote speaker-diarization-community-1](https://huggingface.co/pyannote/speaker-diarization-community-1) (pyannoteAI) | Parameters for grouping the voices, bundled | CC-BY-4.0 |
| [WeSpeaker ResNet34](https://huggingface.co/pyannote/wespeaker-voxceleb-resnet34-LM) (WeSpeaker, packaged by pyannote) | Voice model, bundled | CC-BY-4.0 |
| [FFmpeg](https://ffmpeg.org) 9.1 (ffmpeg, ffprobe) | Reading audio tracks, the video in Refine | LGPL 2.1 or later. Built unmodified from the official source with `scripts/build_ffmpeg.sh`; license text in `licenses/` (next to this file) |
| [dav1d](https://code.videolan.org/videolan/dav1d) 1.5.5 (VideoLAN) | Decoding AV1 video in Refine, statically linked into ffmpeg and ffprobe | BSD-2-Clause. License text in the bundle under `Contents/Resources/licenses/dav1d-COPYING.txt` |
| [Sparkle](https://sparkle-project.org) 2.10.1 | Full updates of the app (download, check the signature, replace, restart) | MIT. Official release, in the bundle under `Contents/Frameworks`; license text under `Contents/Resources/licenses/sparkle-LICENSE.txt` |
| [pywebview](https://pywebview.flowrl.com) | The app window | BSD-3-Clause |
| [PyObjC](https://github.com/ronaldoussoren/pyobjc) | macOS integration | MIT |
| [keyring](https://github.com/jaraco/keyring) | Storing the Iconik sign-in in the macOS keychain | MIT |
| [Requests](https://requests.readthedocs.io) | Iconik API | Apache-2.0 |
| [Python](https://www.python.org) 3.12 | Runtime | PSF License |

Other Python packages in the bundle are dependencies of the above; their license files are included in the bundle under `Contents/Resources/python/lib/python3.12/site-packages/*.dist-info`.

The speaker models come from [speakrs-models](https://huggingface.co/avencera/speakrs-models), which converted them to Core ML and safetensors. The app shows the attribution in Settings, and the full notices are in the bundle under `Contents/Resources/licenses/speaker-models.txt`.
