"""De app van deze Mac verwijderen (menu Local Transcribe › Local Transcribe verwijderen…).

Alleen de app slepen laat de modellen (samen tot 12 GB), de instellingen en de inlog achter. Dit haalt weg wat iemand
aanvinkt, en raakt alleen vaste, bekende namen: nooit een map die hier niet genoemd is, nooit iets naast de media,
nooit iets in Iconik en nooit de gedeelde map van de woordenlijsten.

- whisper, translate: de modellen in de gewone Hugging Face-cache, alleen onze eigen mappen daar.
- settings: instellingen, logs, tijdelijke bestanden en de inlog. De bestanden gaan pas weg als de app gestopt is
  (system.remove_after_exit): zo schrijft hij ze niet terwijl hij stopt opnieuw, en blijft een code-update bruikbaar.
- work: transcripten, correcties en woordenlijsten, naar de prullenmand en nooit definitief.
Het starten bij inloggen gaat altijd uit, want daarna is er niets meer om te starten. Het sprekermodel in de supportmap
(`models`) staat er alleen op een Mac waar de app zelf gebouwd wordt, en blijft staan.
"""
import shutil
from pathlib import Path

import base
import system
from base import L, print

PARTS = ("whisper", "translate", "settings", "work")
WORK = ("transcripts", "refine", "words.json", "names.json", "local-files.json", "sidecars.json")
SETTINGS = ("config.json", "config.json.tmp", "config-0.6.json", "jobs.json", "jobs.json.tmp", "key", "seen-version",
            "login-start", "old-app-kept", "waves", "code", "webview")


class Failed(Exception):
    """Een stap lukte niet; de tekst is voor de gebruiker. Wat nog moest gebeuren, is niet gedaan."""


def _whisper_folder():
    from huggingface_hub import constants
    import whisper_mlx
    return Path(constants.HF_HUB_CACHE) / ("models--" + whisper_mlx.DEFAULT_MODEL.replace("/", "--"))


def _size(folder):
    try:
        return sum(f.stat().st_size for f in folder.rglob("*") if f.is_file() and not f.is_symlink())
    except OSError:
        return 0


def inventory():
    """Wat er staat, voor het venster: bytes per model, en het aantal transcripten."""
    import translate_mlx
    return {"whisper": _size(_whisper_folder()), "translate": sum(translate_mlx.on_disk().values()),
            "transcripts": sum(1 for _ in (base.SUPPORT_DIR / "transcripts").glob("*/*.json")),
            "work": any((base.SUPPORT_DIR / name).exists() for name in WORK),
            "folder": str(base.SUPPORT_DIR).replace(str(Path.home()), "~", 1)}


def _trash(path, what):
    reason = system.trash(path)
    if reason:
        print(f"Verwijderen: {path.name} naar de prullenmand lukte niet ({reason})")
        raise Failed(L(f"{what} kon niet naar de prullenmand. De rest is niet verwijderd.",
                       f"{what} could not be moved to the Trash. The rest was not removed."))


def _forget_logins():
    import iconik_api
    import keychain
    import settings
    import translator
    done = [keychain.delete(instance, iconik_api.LOGIN) for instance in settings.instances("iconik")]
    done.append(keychain.delete(translator.KEY_INSTANCE, translator.KEY_NAME))
    iconik_api._delete_legacy()
    if not all(done):
        raise Failed(L("De inlog kon niet uit de sleutelhanger worden gehaald. De instellingen en de app staan er nog.",
                       "The login could not be removed from the keychain. The settings and the app are still there."))


def run(chosen, bundle, marker, pid):
    """Verwijdert de aangevinkte delen en dan de app zelf. Het werk gaat eerst: lukt de prullenmand niet, dan is er
    nog niets weg. Geeft True als de app in de prullenmand ligt, False als iemand hem zelf moet slepen."""
    chosen = set(chosen)
    if not chosen <= set(PARTS):
        raise ValueError(f"onbekend onderdeel: {sorted(chosen - set(PARTS))}")
    if "work" in chosen:
        for name in WORK:
            if (base.SUPPORT_DIR / name).exists():
                _trash(base.SUPPORT_DIR / name, L("Je werk", "Your work"))
    try:
        if "whisper" in chosen and _whisper_folder().is_dir():
            shutil.rmtree(_whisper_folder())
        if "translate" in chosen:
            import translate_mlx
            translate_mlx.remove()
    except OSError as error:
        print(f"Verwijderen: model weghalen lukte niet ({error})")
        raise Failed(L("Een model kon niet worden verwijderd. De instellingen en de app staan er nog.",
                       "A model could not be removed. The settings and the app are still there.")) from error
    if "settings" in chosen:
        _forget_logins()
    try:
        system.set_login_item(False, bundle, marker)
    except OSError as error:
        raise Failed(L("Opstarten bij inloggen kon niet uit. De instellingen en de app staan er nog.",
                       "Open at login could not be turned off. The settings and the app are still there.")) from error
    gone = bundle is not None and bundle.suffix == ".app" and system.trash(bundle) is None
    print(f"Verwijderen: {', '.join(p for p in PARTS if p in chosen) or 'alleen de app'}; "
          f"app {'in de prullenmand' if gone else 'niet verplaatst'}")
    if "settings" in chosen:
        system.remove_after_exit(pid, [base.SUPPORT_DIR / name for name in SETTINGS]
                                 + [system.logs_dir(base.INTERNAL_NAME)] + system.app_leftovers(), base.SUPPORT_DIR)
    return gone
