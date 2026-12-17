"""Opschonen na Whisper (filters.py): koppeltekens in samenstellingen.

Draaien: uv run --no-project --with pynacl --with requests --with numpy --with huggingface_hub python -B tests/test_filters.py
"""
import sys
import types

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

import filters  # noqa: E402

fails = 0


def check(name, cond, detail=""):
    global fails
    fails += not cond
    print(("OK   " if cond else "FOUT ") + name + (f"  [{detail}]" if detail and not cond else ""))


def segment(*texts):
    words = [{"word": t, "start": i, "end": i + 1, "probability": 0.9} for i, t in enumerate(texts)]
    return {"text": "".join(texts), "words": words, "start": 0, "end": len(texts)}


def joined(segments):
    return "".join(s["text"] for s in segments)


# Gezien in gecontroleerde ondertitels: "IP -adres", "ICT -bedrijf", "Rotterdam -Zuid", "Oud -Limburg".
s = [segment(" Het", " IP", " -adres", " klopt.")]
check("koppelteken: IP -adres wordt IP-adres", filters.join_hyphens(s) == 1 and joined(s) == " Het IP-adres klopt.", joined(s))
check("koppelteken: de woorden zelf ook", [w["word"] for w in s[0]["words"]] == [" Het", " IP", "-adres", " klopt."])

s = [segment(" Rotterdam", " -", "Zuid.")]
filters.join_hyphens(s)
check("koppelteken: los streepje vlak voor het woord", joined(s) == " Rotterdam-Zuid.", joined(s))

s = [segment(" In", " Rotterdam"), segment(" -Zuid", " dus.")]
filters.join_hyphens(s)
check("koppelteken: ook over de grens van een segment", joined(s) == " In Rotterdam-Zuid dus.", joined(s))

s = [segment(" Ja", " -", " nee.")]
check("gedachtestreepje: blijft staan", filters.join_hyphens(s) == 0 and joined(s) == " Ja - nee.", joined(s))

s = [segment(" Zei", " hij.", " -Nee")]
check("na een leesteken: blijft staan", filters.join_hyphens(s) == 0 and joined(s) == " Zei hij. -Nee", joined(s))

s = [segment(" -Nee", " hoor.")]
check("aan het begin: blijft staan", filters.join_hyphens(s) == 0 and joined(s) == " -Nee hoor.", joined(s))

print("ALLES OK" if not fails else f"{fails} FOUT")
sys.exit(1 if fails else 0)
