"""De app verwijderen (uninstall.py en het venster in Instellingen): alleen wat aangevinkt is, alleen vaste namen, je
werk naar de prullenmand en nooit weg, en bij een fout blijft de rest staan. Alles in een tijdelijke map.

Draaien: uv run --no-project --with pynacl --with requests --with numpy --with huggingface_hub --with playwright python -B tests/test_uninstall.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
from http.server import ThreadingHTTPServer
from pathlib import Path

os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(Path.home() / ("Library/Caches" if sys.platform == "darwin" else ".cache") / "ms-playwright"))
tmp = Path(tempfile.mkdtemp())
os.environ["HOME"] = str(tmp)   # vóór de imports: supportmap, logs en LaunchAgent volgen dit
os.environ["HF_HUB_CACHE"] = str(tmp / "hub")
sys.path.insert(0, "app")


class PasswordDeleteError(Exception):
    pass


secrets, refuse = {}, [False]


def delete_password(service, account):
    if refuse[0]:
        raise RuntimeError("geweigerd")
    if account not in secrets:
        raise PasswordDeleteError(account)
    del secrets[account]


_kr = types.ModuleType("keyring")
_kr.get_password = lambda service, account: secrets.get(account)
_kr.set_password = lambda service, account, value: secrets.__setitem__(account, value)
_kr.delete_password = delete_password
sys.modules["keyring"] = _kr
for name in ("mlx", "mlx_whisper", "torch", "webview"):
    sys.modules[name] = types.ModuleType(name)
import base, platform_mac, serve, settings, system, transcribe, uninstall  # noqa: E402,E401

transcribe.L = uninstall.L = lambda nl, en: nl
fails = 0


def check(name, cond, detail=""):
    global fails
    fails += not cond
    print(("OK   " if cond else "FOUT ") + name + (f"  [{detail}]" if detail and not cond else ""))


support, logs, hub = base.SUPPORT_DIR, system.logs_dir(base.INTERNAL_NAME), tmp / "hub"
check("alles staat in de tijdelijke map", all(str(p).startswith(str(tmp)) for p in (support, logs, platform_mac.LOGIN_PLIST)))
bin_, later, trash_fails = tmp / "Prullenmand", [], set()
WHISPER, QWEN = "models--mlx-community--whisper-large-v3-mlx", "models--mlx-community--Qwen3.5-4B-MLX-4bit"


def fake_trash(path):
    if Path(path).name in trash_fails:
        return "geen toegang"
    bin_.mkdir(exist_ok=True)
    shutil.move(str(path), str(bin_ / Path(path).name))


system.trash = fake_trash
system.remove_after_exit = lambda pid, paths, folder: later.append((pid, paths, folder))
real_after_exit = platform_mac.remove_after_exit


def fill():
    """Een Mac waarop de app gebruikt is."""
    shutil.rmtree(tmp, ignore_errors=True)
    later.clear(), trash_fails.clear(), secrets.clear()
    refuse[0] = False
    for name in ("transcripts/local/a.json", "transcripts/iconik-aaaaaa/b.json", "refine/local/a.json", "words.json", "names.json",
                 "local-files.json", "sidecars.json", "jobs.json", "key", "waves/local/a.json", "code/x.py", "webview/cookie",
                 "models/speaker/config.yaml"):
        (support / name).parent.mkdir(parents=True, exist_ok=True)
        (support / name).write_text("{}")
    base.save_config({"client_id": "12345678-1234-1234-1234-123456789abc", "app_language": "nl"})
    for model in (WHISPER, QWEN, "models--iemand-anders--model"):
        (hub / model / "blobs").mkdir(parents=True)
        (hub / model / "blobs" / "x").write_bytes(b"x" * 2_000_000)
    logs.mkdir(parents=True)
    platform_mac.LOGIN_PLIST.parent.mkdir(parents=True)
    platform_mac.LOGIN_PLIST.write_text("plist")
    app = tmp / "Applications" / "Local Transcribe.app"
    (app / "Contents").mkdir(parents=True)
    (tmp / "media").mkdir()
    (tmp / "media" / "clip.transcript.json").write_text("{}")
    secrets.update({f"{settings.instances('iconik')[0]}:login": "x", "app-000000:claude": "y", "login": "z", "iets-anders": "blijft"})
    return app


# --- alles behalve je werk (de standaard) ---
app = fill()
found = uninstall.inventory()
check("het venster weet wat er staat", found["whisper"] == 2_000_000 and found["translate"] == 2_000_000 and found["transcripts"] == 2
      and found["work"] and found["folder"] == "~/Library/Application Support/Local Transcribe for Iconik", found)
gone = uninstall.run(["whisper", "translate", "settings"], app, support / "login-start", 42)
check("de app ligt in de prullenmand", gone and not app.exists() and (bin_ / app.name).is_dir())
check("alleen onze modellen zijn weg", [p.name for p in hub.iterdir()] == ["models--iemand-anders--model"])
check("onze inlogs zijn weg, een ander item blijft", secrets == {"iets-anders": "blijft"}, secrets)
check("opstarten bij inloggen is uit", not platform_mac.LOGIN_PLIST.exists())
check("je werk staat er nog", all((support / name).exists() for name in uninstall.WORK))
pid, paths, folder = later[0]
check("instellingen, logs en webweergave gaan weg na het stoppen", pid == 42 and folder == support
      and {support / n for n in ("config.json", "jobs.json", "key", "waves", "code", "webview")} | {logs} <= set(paths))
check("in die lijst staat nooit je werk, het sprekermodel of de supportmap zelf",
      not {support, support / "models"} & set(paths) and not {support / n for n in uninstall.WORK} & set(paths))
check("in die lijst staan alleen eigen namen", all(p.parent in (support, logs.parent) or platform_mac.BUNDLE_ID in p.name for p in paths), paths)
check("naast de media blijft alles staan", (tmp / "media" / "clip.transcript.json").is_file())

# --- na het stoppen: het echte opruimproces ---
running = subprocess.Popen(["sleep", "1.2"])
(support / ".DS_Store").write_text("")
real_after_exit(running.pid, paths, support, "nl.colorcoded.test-uninstall")
time.sleep(0.5)
waits = (support / "config.json").exists()
running.wait()
end = time.time() + 10
while time.time() < end and any(p.exists() for p in paths):
    time.sleep(0.1)
time.sleep(0.3)
check("het opruimen wacht tot de app gestopt is", waits)
check("daarna is alleen je werk en het sprekermodel over", {p.name for p in support.iterdir()} == {*uninstall.WORK, "models"},
      sorted(p.name for p in support.iterdir()))
only = tmp / "leeg map"
only.mkdir()
(only / "config.json").write_text("")
gone_pid = subprocess.Popen(["true"])
gone_pid.wait()
real_after_exit(gone_pid.pid, [only / "config.json"], only, "nl.colorcoded.test-uninstall")
end = time.time() + 10
while time.time() < end and only.exists():
    time.sleep(0.1)
check("een lege supportmap gaat zelf ook weg", not only.exists())
try:
    real_after_exit(1, ["los"], support, "x")
    check("alleen volledige paden", False)
except ValueError:
    check("alleen volledige paden", True)

# --- met je werk, en niets ---
app = fill()
uninstall.run(["work"], app, support / "login-start", 42)
check("je werk gaat naar de prullenmand", all((bin_ / name).exists() and not (support / name).exists() for name in uninstall.WORK))
check("niet aangevinkt: modellen, instellingen en inlog blijven", (hub / WHISPER).is_dir() and (support / "config.json").exists()
      and len(secrets) == 4 and not later)
app = fill()
uninstall.run([], app, support / "login-start", 42)
check("niets aangevinkt: alleen de app en het opstarten", not app.exists() and not platform_mac.LOGIN_PLIST.exists() and (hub / QWEN).is_dir()
      and all((support / name).exists() for name in uninstall.WORK) and not later)

# --- fouten: wat nog moest, blijft staan ---
app = fill()
trash_fails.add("transcripts")
try:
    uninstall.run(list(uninstall.PARTS), app, support / "login-start", 42)
    check("prullenmand weigert je werk: melding", False)
except uninstall.Failed as error:
    check("prullenmand weigert je werk: niets anders is weg", "Je werk" in str(error) and app.exists() and (hub / WHISPER).is_dir()
          and len(secrets) == 4 and not later and (support / "transcripts").is_dir())
app = fill()
refuse[0] = True
try:
    uninstall.run(["settings"], app, support / "login-start", 42)
    check("sleutelhanger weigert: melding", False)
except uninstall.Failed:
    check("sleutelhanger weigert: de app en de instellingen blijven", app.exists() and not later)
app = fill()
trash_fails.add(app.name)
check("de app kan niet weg: dat zegt hij", uninstall.run([], app, support / "login-start", 42) is False and app.exists())
check("geen echte app (ontwikkeling): niets te slepen", uninstall.run([], None, support / "login-start", 42) is False)
try:
    uninstall.run(["alles"], app, support / "login-start", 42)
    check("een onbekend onderdeel wordt geweigerd", False)
except ValueError:
    check("een onbekend onderdeel wordt geweigerd", True)
build = Path("scripts/build_bundle.sh").read_text()
check("de bundel-ID is die van de build", f"<key>CFBundleIdentifier</key><string>{platform_mac.BUNDLE_ID}</string>" in build)
menu = Path("app/app_main.py").read_text()
check("het staat in het app-menu", "uninstallApp_" in menu and "verwijderen…" in menu and "open_settings(uninstall=True)" in menu)

# --- het venster ---
try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("(venster overgeslagen: geen playwright)")
else:
    app = fill()
    serve.settings.update(key="k", hf_token=None, model="m", language=None, mount=None, idle_exit=False)
    serve.client = lambda *a, **k: None
    serve.bundle_path = lambda: app
    quits, is_busy = [], [True]
    serve.quit_hook = lambda: quits.append(1)
    serve.busy = lambda: is_busy[0]
    server = ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    host = f"http://127.0.0.1:{server.server_address[1]}"
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("LT_CHROMIUM") or None)
        context = browser.new_context(viewport={"width": 820, "height": 600}, device_scale_factor=2, locale="nl-NL")
        context.add_cookies([{"name": serve.SESSION_COOKIE, "value": serve.SESSION, "url": host}])
        page = context.new_page()
        problems = []
        page.on("pageerror", lambda e: problems.append(str(e)))
        page.goto(host + "/settings-window?tab=general&uninstall=1")
        page.wait_for_selector("#unGo")
        ticked = {b.get_attribute("data-un"): b.is_checked() for b in page.query_selector_all("[data-un]")}
        check("standaard: modellen en instellingen aan, je werk uit",
              ticked == {"whisper": True, "translate": True, "settings": True, "work": False}, ticked)
        check("het venster zegt waar je werk blijft", "Application Support" in page.inner_text(".sheet") and "2 transcripten" in page.inner_text(".sheet"))
        if os.environ.get("SHOT"):
            page.screenshot(path=os.environ["SHOT"])
        page.click("#unGo")
        page.wait_for_function("document.getElementById('unErr').textContent")
        check("tijdens werk: melding, en niets is weg", "nog bezig" in page.inner_text("#unErr") and app.exists() and (hub / WHISPER).is_dir()
              and page.is_enabled("#unGo"))
        page.evaluate("fetch('/uninstall/quit', {method: 'POST', headers: HDR})")
        time.sleep(0.8)
        check("stoppen kan alleen na het verwijderen", not quits)
        page.click("#unCancel")
        check("Annuleer sluit het", page.is_hidden("#sheet") and app.exists())
        is_busy[0] = False
        page.goto(host + "/settings-window?tab=general&uninstall=1")
        page.wait_for_selector("#unGo")
        page.uncheck('[data-un="translate"]')
        page.click("#unGo")
        page.wait_for_selector("#unNote")
        check("verwijderd wat aangevinkt was", not app.exists() and not (hub / WHISPER).exists() and (hub / QWEN).is_dir()
              and (support / "transcripts").is_dir() and len(later) == 1)
        check("daarna begint er geen werk meer", serve.translating.is_set())
        page.wait_for_timeout(3500)
        check("de app sluit zichzelf", len(quits) == 1, quits)
        check("geen fouten in de pagina", not problems, problems)
        browser.close()
    server.shutdown()

shutil.rmtree(tmp, ignore_errors=True)
print("ALLES OK" if not fails else f"{fails} FOUT")
sys.exit(1 if fails else 0)
