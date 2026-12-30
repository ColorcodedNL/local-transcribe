"""Een stemafdruk van een stukje geluid, op MLX: hoe klinkt deze stem, als rij van 256 getallen. Twee stukken van
dezelfde persoon lijken op elkaar, ook met andere woorden (speakers.refine_speakers gebruikt dat per zin).

Het model is WeSpeaker ResNet34, hetzelfde stemmodel als in pyannote community-1. De gewichten komen uit
speakrs-models (scripts/fetch_speaker_models.py); daarin is elke normalisatie al in de laag ervoor verrekend, dus het
netwerk bestaat alleen uit convoluties. Vergeleken met pyannote zelf op 30 december 2026: gelijk op afronding na.
Met whisper_mlx.py en translate_mlx.py het enige dat MLX aanraakt; het hoort niet bij de delen van transcribe.py.
"""
import numpy as np

SAMPLE_RATE = 16000
WEIGHTS = "wespeaker-multimask-tail.safetensors"
MINIMUM = "wespeaker-voxceleb-resnet34.min_num_samples.txt"   # korter dan dit aantal samples kan het model niet aan
WINDOW, STEP, FFT, MELS = 400, 160, 512, 80
STAGES = ((3, 1), (4, 2), (6, 2), (3, 2))   # per groep: aantal blokken, stap van het eerste blok


def _mel_bank():
    """Tachtig driehoeken op de mel-schaal van 20 tot 8000 Hz, zoals Kaldi ze maakt."""
    def mel(hertz):
        return 1127 * np.log(1 + np.asarray(hertz, float) / 700)
    edges = np.linspace(mel(20), mel(SAMPLE_RATE / 2), MELS + 2)
    bins = mel(np.arange(FFT // 2) * SAMPLE_RATE / FFT)
    bank = [np.maximum(0, np.minimum((bins - low) / (top - low), (high - bins) / (high - top)))
            for low, top, high in zip(edges, edges[1:], edges[2:])]
    return np.pad(np.stack(bank), ((0, 0), (0, 1)))   # de hoogste frequentie telt niet mee


_HAMMING = 0.54 - 0.46 * np.cos(2 * np.pi * np.arange(WINDOW) / (WINDOW - 1))
_BANK = _mel_bank()


def features(samples):
    """Wat het netwerk hoort: per 10 ms tachtig toonhoogtebanden (tijd, band), zonder het gemiddelde van het stuk."""
    frames = np.lib.stride_tricks.sliding_window_view(samples.astype(np.float64) * 32768, WINDOW)[::STEP]
    frames = frames - frames.mean(1, keepdims=True)
    frames = np.concatenate([frames[:, :1] * (1 - 0.97), frames[:, 1:] - 0.97 * frames[:, :-1]], 1) * _HAMMING
    power = np.abs(np.fft.rfft(frames, FFT)) ** 2
    bands = np.log(np.maximum(power @ _BANK.T, np.finfo(np.float32).eps)).astype(np.float32)
    return bands - bands.mean(0)


class Voice:
    """Het geladen stemmodel; `voice(samples)` geeft de stemafdruk (256 getallen, niet genormaliseerd)."""

    def __init__(self, folder):
        import mlx.core as mx
        self.minimum = max(int((folder / MINIMUM).read_text()), WINDOW)
        # MLX rekent met het kanaal achteraan, het bestand heeft het vooraan
        self.weights = {name: mx.transpose(value, (0, 2, 3, 1)) if value.ndim == 4 else value
                        for name, value in mx.load(str(folder / WEIGHTS)).items()}

    def _layer(self, x, name, step=1, pad=1):
        import mlx.core as mx
        return mx.conv2d(x, self.weights[f"resnet.{name}.weight"], step, pad) + self.weights[f"resnet.{name}.weight_bias"]

    def __call__(self, samples):
        import mlx.core as mx
        x = mx.array(features(samples).T)[None, :, :, None]
        x = mx.maximum(self._layer(x, "conv1"), 0)
        for stage, (blocks, first) in enumerate(STAGES, 1):
            for block in range(blocks):
                name, step = f"layer{stage}.{block}", first if block == 0 else 1
                y = mx.maximum(self._layer(x, f"{name}.conv1", step), 0)
                y = self._layer(y, f"{name}.conv2")
                if f"resnet.{name}.shortcut.0.weight" in self.weights:
                    x = self._layer(x, f"{name}.shortcut.0", step, 0)
                x = mx.maximum(x + y, 0)
        x = mx.transpose(x[0], (2, 0, 1)).reshape(-1, x.shape[2])   # (kanaal x band, tijd)
        x = mx.concatenate([x.mean(1), mx.sqrt(x.var(1, ddof=1))])
        return np.array(self.weights["resnet.seg_1.weight"] @ x + self.weights["resnet.seg_1.bias"])


def clear_cache():
    """Geeft het werkgeheugen terug dat MLX voor hergebruik vasthoudt."""
    import mlx.core as mx
    mx.clear_cache()
