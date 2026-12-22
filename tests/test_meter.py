"""De geheugenmeter (base.memory_report): meet de piek tijdens een opdracht en houdt daarna op.

    uv run --no-project --with pynacl --with requests --with numpy python -B tests/test_meter.py
"""
import contextlib
import io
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
import transcribe  # noqa: E402,F401
import base  # noqa: E402

fails = 0
calls = []
base.system.process_footprint = lambda: calls.append(1) or 2e9


def check(name, good, detail=""):
    global fails
    fails += not good
    print(("OK   " if good else "FOUT ") + name + (f"  [{detail}]" if detail and not good else ""))


def report(*args, **options):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        base.memory_report(*args, **options)
    return out.getvalue()


def measured(seconds=0.9):
    before = len(calls)
    time.sleep(seconds)
    return len(calls) - before


for attempt in ("eerste", "volgende"):
    line = report("begin")
    check(f"{attempt} opdracht: een logregel, en de meter loopt", "piek 2.0 GB" in line and measured() >= 2, line)
    report("vrijgeven", last=True)
    time.sleep(0.3)
    check(f"na de {attempt} opdracht staat de meter stil", measured() == 0)
report("vrijgeven", last=True)
check("vrijgeven zonder opdracht start de meter niet", measured() == 0)

print("ALLES OK" if not fails else f"{fails} FOUT(EN)")
sys.exit(1 if fails else 0)
