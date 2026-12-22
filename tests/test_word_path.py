"""De woordtijden zonder numba: whisper_mlx.word_path geeft precies hetzelfde pad als dtw_cpu van mlx_whisper 0.4.3,
en load_whisper zet hem op de goede plek zonder een lege numba achter te laten.

    uv run --no-project --with pynacl --with requests --with numpy python -B tests/test_word_path.py
"""
import os
import sys
import tempfile
import time
import types
from pathlib import Path

os.environ["HOME"] = tempfile.mkdtemp()
keyring = types.ModuleType("keyring")
keyring.get_password = lambda *a: None
sys.modules.setdefault("keyring", keyring)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import numpy as np  # noqa: E402
import transcribe  # noqa: E402,F401
import whisper_mlx  # noqa: E402

wrong = 0


def check(name, good, detail=""):
    global wrong
    wrong += not good
    print(("OK   " if good else "FOUT ") + name + (f"  [{detail}]" if detail and not good else ""))


def reference(x):
    """dtw_cpu en backtrace uit mlx_whisper/timing.py (0.4.3), vakje voor vakje."""
    rows, columns = x.shape
    cost = np.full((rows + 1, columns + 1), np.inf, np.float32)
    trace = -np.ones((rows + 1, columns + 1), np.float32)
    cost[0, 0] = 0
    for j in range(1, columns + 1):
        for i in range(1, rows + 1):
            c0, c1, c2 = cost[i - 1, j - 1], cost[i - 1, j], cost[i, j - 1]
            if c0 < c1 and c0 < c2:
                c, t = c0, 0
            elif c1 < c0 and c1 < c2:
                c, t = c1, 1
            else:
                c, t = c2, 2
            cost[i, j] = x[i - 1, j - 1] + c
            trace[i, j] = t
    trace[0, :] = 2
    trace[:, 0] = 1
    i, j, result = rows, columns, []
    while i > 0 or j > 0:
        result.append((i - 1, j - 1))
        if trace[i, j] == 0:
            i, j = i - 1, j - 1
        elif trace[i, j] == 1:
            i -= 1
        else:
            j -= 1
    return np.array(result)[::-1, :].T


pick = np.random.default_rng(22)
different = []
for number in range(150):
    shape = (int(pick.integers(1, 30)), int(pick.integers(1, 90)))
    table = -pick.random(shape).astype(np.float32 if number % 5 else np.float64)
    if number % 3 == 0:
        table = np.round(table * 4) / 4       # veel gelijke kosten: daar telt de volgorde van de vergelijkingen
    if not np.array_equal(reference(table), whisper_mlx.word_path(table)):
        different.append(shape)
for shape in ((1, 1), (1, 40), (12, 1), (40, 7)):
    table = -pick.random(shape).astype(np.float32)
    if not np.array_equal(reference(table), whisper_mlx.word_path(table)):
        different.append(shape)
check("zelfde pad als mlx_whisper, ook bij gelijke kosten en randgevallen", not different, different[:5])

table = -pick.random((130, 1500)).astype(np.float32)   # een vol venster van 30 seconden met veel tekst
began = time.perf_counter()
whisper_mlx.word_path(table)
check("een vol venster kost geen merkbare tijd", time.perf_counter() - began < 1.0, time.perf_counter() - began)

# load_whisper: een nagemaakt pakket dat numba bij het importeren vraagt, zoals het echte
folder = Path(tempfile.mkdtemp())
(folder / "mlx_whisper").mkdir()
(folder / "mlx_whisper" / "__init__.py").write_text("from . import timing\n")
(folder / "mlx_whisper" / "timing.py").write_text(
    "import numba\n@numba.jit(nopython=True, parallel=True)\ndef dtw_cpu(x):\n    return 'oud'\ndef dtw(x):\n    return dtw_cpu(x)\n")
sys.path.insert(0, str(folder))
for name in ("mlx_whisper", "mlx_whisper.timing", "numba"):
    sys.modules.pop(name, None)
package = whisper_mlx.load_whisper()
check("mlx_whisper laadt zonder numba en rekent met word_path",
      np.array_equal(package.timing.dtw(table[:5, :20]), reference(table[:5, :20])))
check("er blijft geen lege numba staan", "numba" not in sys.modules)
check("een tweede keer geeft hetzelfde pakket", whisper_mlx.load_whisper() is package)

print("ALLES OK" if not wrong else f"{wrong} FOUT(EN)")
sys.exit(1 if wrong else 0)
