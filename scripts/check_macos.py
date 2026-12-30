"""Vraagt een programma, bibliotheek of Metal-bibliotheek in deze mappen een nieuwere macOS dan de app belooft?
Dan stopt de build. Zo'n onderdeel werkt op de Mac die bouwt en pas bij een gebruiker met een oudere macOS niet.

    python3 scripts/check_macos.py 15.0 <map of bestand> ...
"""
import os
import struct
import sys

THIN, FAT, FAT64, METAL = b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe", b"\xca\xfe\xba\xbf", b"MTLB"
ARM64 = 0x0100000C
LC_VERSION_MIN_MACOSX, LC_BUILD_VERSION = 0x24, 0x32


def _thin(handle, start):
    """De macOS-versie uit de kop van één Mach-O-deel, of None als die er niet in staat."""
    handle.seek(start)
    head = handle.read(32)
    if head[:4] != THIN:
        return None
    count, size = struct.unpack("<II", head[16:24])
    commands, at = handle.read(size), 0
    for _ in range(count):
        kind, length = struct.unpack_from("<II", commands, at)
        if kind in (LC_BUILD_VERSION, LC_VERSION_MIN_MACOSX):
            version = struct.unpack_from("<I", commands, at + (12 if kind == LC_BUILD_VERSION else 8))[0]
            return version >> 16, version >> 8 & 0xFF
        at += length
    return None


def needs(path):
    """De macOS die dit bestand minstens vraagt als (groot, klein), of None als het geen programma is."""
    with open(path, "rb") as handle:
        head = handle.read(16)
        if head[:4] == THIN:
            return _thin(handle, 0)
        if head[:4] == METAL and len(head) == 16:
            return struct.unpack_from("<HH", head, 12)
        if head[:4] in (FAT, FAT64):
            entry = ">IIQQII" if head[:4] == FAT64 else ">IIIII"
            handle.seek(8)
            table = handle.read(struct.calcsize(entry) * min(struct.unpack(">I", head[4:8])[0], 16))
            for part in struct.iter_unpack(entry, table):
                if part[0] == ARM64:   # alleen het deel dat op Apple Silicon draait
                    return _thin(handle, part[2])
    return None


def too_new(limit, places):
    """(aantal bekeken, [(versie, pad)] van wat een nieuwere macOS vraagt dan limit)."""
    seen, wrong = 0, []
    for place in places:
        found = [place] if os.path.isfile(place) else [os.path.join(root, name) for root, _, names in os.walk(place)
                                                       for name in names]
        for path in sorted(found):
            version = None if os.path.islink(path) else needs(path)
            if version:
                seen += 1
                if version > limit:
                    wrong.append((version, path))
    return seen, wrong


def main(args):
    limit = tuple(int(part) for part in args[0].split("."))
    seen, wrong = too_new(limit, args[1:])
    if not seen:
        sys.exit(f"STOP: geen enkel programma gevonden in {', '.join(args[1:])}")
    if wrong:
        print(f"STOP: de app belooft macOS {args[0]}, maar {len(wrong)} van {seen} onderdelen vragen een nieuwere:")
        for version, path in wrong[:20]:
            print(f"  macOS {version[0]}.{version[1]}  {path}")
        print("Python-pakketten: rm -rf build/python && bash scripts/build_python.sh. ffmpeg: bash scripts/build_ffmpeg.sh")
        sys.exit(1)
    print(f"Alle {seen} onderdelen draaien vanaf macOS {args[0]}")


if __name__ == "__main__":
    main(sys.argv[1:])
