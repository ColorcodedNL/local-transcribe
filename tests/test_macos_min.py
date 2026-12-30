"""De oudste macOS van de app: één plek (scripts/macos_min.sh), en de bouwscripts, README en gids zeggen hetzelfde.
Ook de controle die de bundel tegenhoudt als een onderdeel een nieuwere macOS vraagt (scripts/check_macos.py).

Draaien: python3 -B tests/test_macos_min.py
"""
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, "scripts")
import check_macos  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    fails += not cond
    print(("OK   " if cond else "FOUT ") + name + (f"  [{detail}]" if detail and not cond else ""))


minimum = re.search(r"^MACOS_MIN=([0-9.]+)$", Path("scripts/macos_min.sh").read_text(), re.M).group(1)
major = minimum.split(".")[0]
for script in ("build_python.sh", "build_ffmpeg.sh", "build_bundle.sh", "make_icon.sh"):
    text = Path("scripts", script).read_text()
    check(f"{script} leest de versie uit macos_min.sh", "scripts/macos_min.sh" in text and not re.search(r"version-min=\d|target \d", text))
check("bundel: Info.plist volgt", "<key>LSMinimumSystemVersion</key><string>$MACOS_MIN</string>" in Path("scripts/build_bundle.sh").read_text())
check("Python: uv kiest de wielen voor die macOS", "--python-platform aarch64-apple-darwin" in Path("scripts/build_python.sh").read_text())
for page in ("README.md", "docs/guide/en.html", "docs/guide/nl.html"):
    named = re.findall(r"macOS (\d+)(?: \(\w+\))? (?:or newer|of nieuwer)", Path(page).read_text())
    check(f"{page} noemt dezelfde versie", named == [major], named)


def macho(version, old=False):
    """Een Mach-O met een onschuldig eerste commando en daarna de macOS-versie."""
    number = version[0] << 16 | version[1] << 8
    command = struct.pack("<IIII", 0x24, 16, number, number) if old else struct.pack("<IIIIII", 0x32, 24, 1, number, number, 0)
    commands = struct.pack("<IIQ", 0x2A, 16, 0) + command
    return check_macos.THIN + struct.pack("<IIIIIII", check_macos.ARM64, 0, 6, 2, len(commands), 0, 0) + commands


with tempfile.TemporaryDirectory() as folder:
    folder = Path(folder)
    metal = b"MTLB" + bytes.fromhex("0180020008000081") + struct.pack("<HH", 27, 0) + bytes(8)
    thin = macho((26, 2))
    fat = check_macos.FAT + struct.pack(">I", 2) + struct.pack(">IIIII", 0x01000007, 3, 64, 8, 0) \
        + struct.pack(">IIIII", check_macos.ARM64, 0, 128, len(thin), 0)
    files = {"goed.dylib": macho((15, 0)), "oud.so": macho((11, 0), old=True), "nieuw.dylib": macho((27, 0)),
             "mlx.metallib": metal, "dubbel.so": fat.ljust(128, b"\0") + thin, "tekst.py": b"print()", "leeg": b""}
    for name, data in files.items():
        (folder / name).write_bytes(data)
    versions = {name: check_macos.needs(folder / name) for name in files}
    check("leest de versie van elk soort bestand", versions == {
        "goed.dylib": (15, 0), "oud.so": (11, 0), "nieuw.dylib": (27, 0), "mlx.metallib": (27, 0), "dubbel.so": (26, 2),
        "tekst.py": None, "leeg": None}, versions)
    seen, wrong = check_macos.too_new((15, 0), [str(folder)])
    check("wijst precies de te nieuwe onderdelen aan", seen == 5
          and sorted(Path(path).name for _, path in wrong) == ["dubbel.so", "mlx.metallib", "nieuw.dylib"], wrong)

    def run(*places):
        return subprocess.run([sys.executable, "-I", "-B", "scripts/check_macos.py", "15.0", *map(str, places)], capture_output=True, text=True)

    check("de build stopt erop", run(folder).returncode == 1 and "nieuw.dylib" in run(folder).stdout)
    check("goede onderdelen gaan door", run(folder / "goed.dylib", folder / "oud.so").returncode == 0)
    check("niets gevonden telt niet als goed", run(folder / "tekst.py").returncode != 0)

print("ALLES OK" if not fails else f"{fails} FOUT")
sys.exit(1 if fails else 0)
