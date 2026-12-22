"""De tekst dat AI-modellen fouten maken is overal dezelfde: Over, + Vertaling, de gids en de README."""
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
bad = 0


def check(name, ok):
    global bad
    print(("OK   " if ok else "FOUT ") + name)
    bad += not ok


def plain(text):
    return " ".join(re.sub(r"<[^>]+>|\*\*", "", text).split())


source = (ROOT / "app/app_main.py").read_text(encoding="utf-8")
dutch, english = next(ast.literal_eval(node.value) for node in ast.parse(source).body
                      if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "AI_NOTICE")
refine = (ROOT / "app/refine.html").read_text(encoding="utf-8")
check("Refine: Nederlands en Engels", f'trCare: "{dutch}"' in refine and f'trCare: "{english}"' in refine)
check("gids: Nederlands", dutch in plain((ROOT / "docs/guide/nl.html").read_text(encoding="utf-8")))
check("gids: Engels", english in plain((ROOT / "docs/guide/en.html").read_text(encoding="utf-8")))
check("README: Engels", english in plain((ROOT / "README.md").read_text(encoding="utf-8")))
check("Over: de tekst staat in about_credits", "L(*AI_NOTICE)" in source)
print("ALLES OK" if not bad else f"{bad} FOUT")
sys.exit(1 if bad else 0)
