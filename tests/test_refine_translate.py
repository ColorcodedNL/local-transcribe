"""Vertalen in Refine, in een echte browser tegen de echte ontvanger: + Vertaling met de modelkeuze bij de eerste
keer, de voortgang, de Vertaling-tab met twee kolommen, voorstellen nakijken (⌘Enter, V, bewerken), Tab naar het
transcript, "origineel gewijzigd", losgekoppeld en Koppel weer, het oog op de tijdlijn, één kolom via de taalkeuze,
zelf typen en weghalen.

Het taalmodel is hier nep (een vaste vertaling): wat het echte model doet staat in tests/test_translator.py.

Draaien: uv run --no-project --with pynacl --with requests --with numpy --with playwright python -B tests/test_refine_translate.py
"""
import json
import os
import sys
import tempfile
import threading
import types
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(Path.home() / ("Library/Caches" if sys.platform == "darwin" else ".cache") / "ms-playwright"))
TMP = Path(tempfile.mkdtemp(prefix="lt-translate-"))
os.environ["HOME"] = str(TMP)
os.environ["HF_HUB_CACHE"] = str(TMP / "hub")      # nooit de echte modellen op deze Mac aanraken
sys.path.insert(0, "app")
kr = types.ModuleType("keyring")
kr.get_password = lambda *a: None
kr.set_password = lambda *a: None
kr.delete_password = lambda *a: None
sys.modules["keyring"] = kr
for name in ("mlx", "mlx_whisper", "torch", "webview"):
    if name not in sys.modules:
        try:
            __import__(name)
        except Exception:
            sys.modules[name] = types.ModuleType(name)
import transcribe, serve, refine, translator  # noqa: E402,E401
import transcript as model  # noqa: E402
import items  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

transcribe.print = lambda *a, **k: None
fails = 0


def check(name, cond, detail=""):
    global fails
    fails += not cond
    print(("OK   " if cond else "FOUT ") + name + (f"  [{detail}]" if detail and not cond else ""))


# Een tweetalig gesprek: het tweede blok is Engels, de rest Nederlands.
TEXTS = [
    (0, 1.0, 0.30, "Dus toen we daar aankwamen was de hele ploeg al vertrokken."),
    (1, 6.0, 0.30, "Really? That is hard to believe."),
    (0, 9.0, 0.30, "Nee, en dat was het begin van een vreemd seizoen."),
]
pieces = []
for speaker, start, per, text in TEXTS:
    words, at = [], start
    for part in text.split():
        words.append({"word": " " + part, "start": at, "end": at + per * 0.9, "probability": 0.9, **({"language": "en"} if start == 6.0 else {})})
        at += per
    pieces.append((speaker, words))
doc = model.from_pieces(pieces, "nl", "Spreker", tracks=[model.Track(1, "eigen microfoon", True, -12.0)],
                        source={"connector": "iconik", "asset_id": "A1", "title": "Tweetalig gesprek", "media": str(TMP / "weg" / "clip.mov")})
transcribe.save_config({"app_language": "nl"})
A1 = items.iconik("A1")
items.path(transcribe.TRANSCRIPTS_DIR, A1, ".json").parent.mkdir(parents=True, exist_ok=True)
items.path(transcribe.TRANSCRIPTS_DIR, A1, ".json").write_text(json.dumps(model.to_dict(doc)))

asked = []
asked_save = []


class FakeModel:
    revision = ""

    def ask(self, prompt, max_tokens=200, temperature=0.3):
        asked.append(prompt)
        if prompt.startswith("You are a professional subtitler"):   # inkorten: de eerste helft van de zin
            words = prompt.rsplit("\n\n", 1)[1].split()
            return " ".join(words[:max(2, len(words) // 2)])
        return "Echt? Dat is moeilijk te geloven."


translator.asker = lambda: FakeModel()
app = ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
BASE = f"http://localhost:{app.server_address[1]}"
serve.settings.update(key="sleutel", hf_token=None, model="m", language=None, mount=None, idle_exit=False)
threading.Thread(target=app.serve_forever, daemon=True).start()
version_file = lambda: json.loads(refine._version_path(A1, "nl").read_text())   # noqa: E731

errors, console = [], []
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=os.environ.get("LT_CHROMIUM") or None)
    try:
        page = browser.new_page(viewport={"width": 1400, "height": 900})
        page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.url.startswith(BASE) and r.status >= 400 else None)
        page.on("pageerror", lambda e: console.append(str(e)))
        ev = page.evaluate
        page.goto(f"{BASE}/window/open?t={serve.SESSION}")
        page.goto(f"{BASE}/refine?item={quote(A1)}")
        page.wait_for_function("D && blocks.length === 3", timeout=15000)

        # 0. Een eigen model (server, Claude) is nog niet te kiezen; de rest van deze test zet het wel aan.
        page.click("#verAdd")
        page.wait_for_selector("#trBack:not([hidden])", timeout=4000)
        check("+ Vertaling: alleen de twee modellen op deze Mac, geen eigen model",
              page.locator('input[name="trWith"]:visible').count() == 2 and not page.locator("#trOwnLine").is_visible()
              and not page.locator("#trOwnBox").is_visible() and "Claude" not in page.locator("#trBox").inner_text())
        for which in ("server", "claude"):
            got = page.evaluate("w => Promise.all(['/translate/setup', '/translate/test'].map(u => call(u, {with: w, server_model: 'x', key: 'x'}).then(() => 'gelukt', e => e.message)))", which)
            check(f"{which}: de app weigert hem ook buiten het venster om", got == ["Dit model is niet te kiezen."] * 2
                  and not translator.enabled() and not translator.claude_key(), got)
        offered, translator.OFFERED = translator.OFFERED, ("qwen", "qwen9", "server", "claude")
        page.reload()
        page.wait_for_function("D && blocks.length === 3", timeout=15000)

        # 1. Nog geen vertaling: + Vertaling staat er, de tab niet.
        check("start: + Vertaling, geen Vertaling-tab", page.locator("#verAdd").is_visible() and not page.locator("#modeV").is_visible())
        page.click("#verAdd")
        page.wait_for_selector("#trBack:not([hidden])", timeout=4000)
        check("+ Vertaling: venster met taal en (eerste keer) de modelkeuze",
              page.locator("#trBack").is_visible() and page.locator("#trSetup").is_visible()
              and "Qwen 3.5 4B (aanbevolen)" in page.locator("#trBox").inner_text())
        check("+ Vertaling: bij de modelkeuze staat dat AI-modellen fouten maken, zonder garantie",
              "geen garantie" in page.locator("#trCare").inner_text())
        page.evaluate("D.translate.larger.tight = false; D.translate.larger.mac_gb = 16")
        page.check('input[name="trWith"][value="qwen9"]')
        check("+ Vertaling: Qwen 9B te kiezen, met genoeg geheugen geen waarschuwing",
              ev("trWith()") == "qwen9" and not page.locator("#trTight").is_visible() and not page.locator("#trTest").is_visible())
        page.evaluate("D.translate.larger.tight = true; $('trTight').textContent = T.trTight(16, 24); trUi()")
        check("+ Vertaling: te weinig geheugen voor 9B, dan een waarschuwing", "16 GB geheugen" in page.locator("#trTight").inner_text())
        if os.environ.get("SHOT"):
            page.screenshot(path=os.environ["SHOT"])
        page.check('input[name="trWith"][value="qwen"]')
        check("+ Vertaling: bij 4B geen waarschuwing", not page.locator("#trTight").is_visible())
        check("+ Vertaling: tweetalig, dus eerst de taal van het transcript (de Engelse stukken erin vertalen)",
              page.locator("#trLang").input_value() == "nl")
        check("+ Vertaling: Qwen staat standaard gekozen, Test alleen bij een eigen model",
              ev("trWith()") == "qwen" and not page.locator("#trTest").is_visible())
        check("+ Vertaling: tweetalig, dus de keuze over en weer (standaard) of één taal",
              page.locator("#trDirBox").is_visible() and ev("trCodes()") == ["nl", "en"] and not page.locator("#trLangLine").is_visible()
              and "⇄" in page.locator("#trBoth").inner_text())
        page.check('input[name="trDir"][value="one"]')
        check("+ Vertaling: één taal, dan de taalkeuze", page.locator("#trLangLine").is_visible() and ev("trCodes()") == ["nl"])
        page.check('input[name="trWith"][value="own"]')
        check("eigen model: lokale server of Claude", page.locator("#trServerBox").is_visible() and page.locator("#trTest").is_visible())
        page.check('input[name="trOwnKind"][value="claude"]')
        check("Claude: melding dat de tekst de Mac verlaat", page.locator("#trLeaves").is_visible() and "verlaat" in page.locator("#trLeaves").inner_text())
        page.check('input[name="trOwnKind"][value="server"]')
        page.fill("#trUrl", "http://localhost:1234")
        page.fill("#trSm", "proefmodel")
        page.click("#trGo")
        page.wait_for_function("job === null && mode === 'translation' && openCount() === 1", timeout=20000)
        check("aanzetten: de keuze staat in de instellingen",
              translator.enabled() and translator.choice() == "server" and serve.setting.get("refine.translate_server_model") == "proefmodel")
        check("vertalen: alleen het Engelse blok ging naar het model", len(asked) == 1 and "Really?" in asked[0], asked)
        check("vertalen: Vertaling-tab met twee kolommen",
              page.locator("#modeV").is_visible() and "NL" in page.locator("#modeV").inner_text() and ev("document.body.classList.contains('two')")
              and page.locator(".blk.two").count() == 3)
        check("vertalen: het voorstel schuin, de rest zoals gesproken",
              page.locator(".blk.prop").count() == 1 and ev("blocks[1].origin") == "translated" and not ev("blocks[1].approved")
              and ev("blocks[0].origin") == "spoken" and page.locator(".src.same").count() == 2)
        check("vertalen: links de gesproken tekst bij het voorstel", "Really?" in page.locator("#b1 .src").inner_text())
        check("teller: 1 voorstel over", "1 voorstel over" in page.locator("#count").inner_text())
        labels = page.locator("#labels").inner_text()
        check("tijdlijn: NL gesproken en vertaald in één spoor, EN eronder, met een oog per spoor",
              ev("laneTops().merged") == "nl" and ev("laneTops().ver") == 20 and ev("laneTops().text") == 20
              and ev("laneTops().spk") == 20 + 2 * 46 and page.locator("#labels .eye").count() == 2
              and "Vertaling · NL" in labels and "Transcript · EN" in labels and "Transcript · NL" not in labels, labels)

        # 2. Nakijken: V naar het voorstel, ⌘Enter keurt goed.
        ev("pick(0, false)")
        page.keyboard.press("v")
        check("V: naar het volgende voorstel", ev("picked") == 1)
        page.keyboard.press("Meta+Enter" if sys.platform == "darwin" else "Control+Enter")
        check("⌘Enter: goedgekeurd, rechte tekst, niets meer over",
              ev("blocks[1].approved") and page.locator(".blk.prop").count() == 0 and "alles nagekeken" in page.locator("#count").inner_text())
        page.wait_for_function("saveTimer === null && saving === 0", timeout=4000)
        seg = version_file()["transcript"]["segments"][1]
        check("concept: goedgekeurd en de vertaling bewaard op deze Mac",
              "approved" not in seg and seg["origin"] == "translated" and seg["source_text"].startswith("Really?"), seg)
        check("Opslaan staat aan (de taalversie is gewijzigd)", not page.locator("#save").is_disabled())
        # Eén klik op een schuin voorstel keurt het goed; een klik elders in de rij kiest alleen.
        ev("undo()")
        check("ongedaan maken: weer een voorstel", not ev("blocks[1].approved") and page.locator(".blk.prop").count() == 1)
        page.click("#b1 .meta")
        check("klik op de rij (niet de tekst): alleen gekozen", ev("picked") == 1 and not ev("blocks[1].approved"))
        page.click("#b1 .txt")
        check("klik op het voorstel: goedgekeurd", ev("blocks[1].approved") and page.locator(".blk.prop").count() == 0 and ev("picked") == 1)
        page.keyboard.press("Meta+z" if sys.platform == "darwin" else "Control+z")
        check("⌘Z zet een te snelle klik terug", not ev("blocks[1].approved"))
        page.click("#b1 .txt")

        # 3. Tab: hetzelfde blok in het transcript, en terug.
        ev("pick(1, false)")
        page.keyboard.press("Tab")
        page.wait_for_function("mode === 'transcript' && !switching", timeout=4000)
        check("Tab: naar het transcript, hetzelfde blok", ev("mode") == "transcript" and ev("picked") == 1)
        # Het gesproken blok veranderen: de vertaling krijgt "origineel gewijzigd".
        ev("change(() => { blocks[1].words[0].text = 'Truly?'; blocks[1].text = ''; }, blocks[1])")
        page.keyboard.press("Tab")
        page.wait_for_function("mode === 'translation' && !switching", timeout=4000)
        check("origineel gewijzigd: label bij de vertaling", page.locator("#b1 .lbl.chg").count() == 1 and "Truly?" in page.locator("#b1 .src").inner_text())
        page.dblclick("#b1 .txt")
        page.keyboard.press("Enter")
        check("bewerken en Enter: weer goedgekeurd tegen de nieuwe tekst", page.locator("#b1 .lbl.chg").count() == 0 and ev("blocks[1].source_text").startswith("Truly?"))
        check("in de vertaling: niet splitsen (S geeft een melding)",
              (page.keyboard.press("s"), ev("blocks.length"))[1] == 3 and "transcript" in page.locator("#status").inner_text())

        # 4. Losgekoppeld en Koppel weer.
        ev("change(() => { blocks[1].start += 0.4; blocks[1].unlinked = true; }, blocks[1])")
        check("losgekoppeld: gele rand en Koppel weer", page.locator("#b1.loose").count() == 1 and page.locator("#b1 [data-relink]").is_visible())
        page.click("#b1 [data-relink]")
        check("Koppel weer: de tijden van het gesproken blok", not ev("blocks[1].unlinked") and abs(ev("blocks[1].start") - 6.0) < 0.01)

        # 5. Het oog: welk spoor in beeld staat.
        page.click('#labels [data-eye="spoken"]')
        check("oog: het transcript in beeld", ev("shownLane()") == "spoken" and page.locator('#labels [data-eye="spoken"]').get_attribute("aria-pressed") == "true")
        # 6. Transcript-tab met een taal gekozen: de vertaling in één kolom.
        page.click("#modeT")
        page.select_option("#showLang", "nl")
        page.wait_for_function("mode === 'translation' && oneCol", timeout=4000)
        check("taalkeuze: één kolom, Transcript-tab blijft gekozen, het oog volgt",
              page.locator(".blk.two").count() == 0 and page.locator("#modeT").get_attribute("aria-selected") == "true" and ev("shownLane()") == "ver")
        page.select_option("#showLang", "")
        page.wait_for_function("mode === 'transcript'", timeout=4000)
        check("taalkeuze terug naar gesproken", ev("shownLane()") == "spoken")

        # 7. Opslaan: het transcript (via Iconik, hier niet bereikbaar) laten we rusten; de proef van save_versions staat in test_local.

        # 8. Weghalen en opnieuw, nu zelf typen.
        page.click("#modeV")
        page.click("#verMore")
        page.click('#subMenu [data-vact="delete"]')
        page.click('#subMenu [data-vact="delete"]')
        page.wait_for_function("vlang === '' && mode === 'transcript'", timeout=4000)
        check("weghalen: geen tab, geen spoor, + Vertaling terug",
              not page.locator("#modeV").is_visible() and ev("laneTops().ver") is None and page.locator("#verAdd").is_visible()
              and not refine._version_path(A1, "nl").exists())
        page.click("#verAdd")
        page.wait_for_selector("#trBack:not([hidden])", timeout=4000)
        check("tweede keer: geen modelkeuze meer", not page.locator("#trSetup").is_visible() and "Vertaalt met proefmodel" in page.locator("#trIntro").inner_text())
        check("tweede keer: alleen de korte regel", page.locator("#trCare").inner_text() == "Voorstellen kunnen fouten bevatten, kijk ze na.")
        page.check('input[name="trDir"][value="one"]')
        page.select_option("#trLang", "en")
        page.click("#trTyped")
        page.wait_for_function("mode === 'translation' && vlang === 'en'", timeout=4000)
        check("zelf typen: lege voorstellen, het Engelse blok zoals gesproken",
              ev("blocks.filter(b => b.origin === 'translated' && !b.display).length") == 2 and ev("blocks[1].origin") == "spoken"
              and page.locator(".blk.prop").count() == 2)
        page.dblclick("#b0 .txt")
        page.keyboard.type("So when we got there the whole team had left.")
        page.keyboard.press("Enter")
        check("zelf getypt: origin typed, goedgekeurd", ev("blocks[0].origin") == "typed" and ev("blocks[0].approved") and page.locator(".blk.prop").count() == 1)
        # De voortgang in de tellerregel en voorstellen die binnenkomen terwijl het model nog werkt.
        ev("job = {language: vlang, applied: 0, total: 1}; jobStatus({state: 'download', fraction: 0.4, size: 1.2e9, total: 2.9e9})")
        check("voortgang: downloaden in GB, met balk en Stop in de tellerregel",
              "1,2 van 2,9 GB" in page.locator("#count").inner_text() and page.locator("#count .trbar").count() == 1
              and page.locator("#count #trStop").is_visible())
        ev("jobStatus({state: 'running', fraction: 0, filled: [], now: [blocks[2].start, blocks[2].end]})")
        check("voortgang: het blok dat nu vertaald wordt, zegt dat",
              "Vertalen naar EN… 0 van 1" in page.locator("#count").inner_text() and page.locator("#b2 .txt.trnow").count() == 1
              and "wordt vertaald" in page.locator("#b2 .txt").get_attribute("data-empty"))
        ev("jobStatus({state: 'running', fraction: 1, filled: [{start: blocks[2].start, end: blocks[2].end, text: 'No, and that was the start.'}], now: null})")
        check("voortgang: het voorstel staat er meteen, schuin", "1 van 1" in page.locator("#count").inner_text()
              and page.locator("#b2 .txt").inner_text() == "No, and that was the start." and page.locator("#b2.prop").count() == 1
              and page.locator(".txt.trnow").count() == 0)
        ev("job = null; updated(false)")
        check("na afloop weer de teller", "voorstel over" in page.locator("#count").inner_text())
        page.dblclick("#b2 .txt")
        check("dubbelklik op een voorstel: bewerken (de eerste klik keurde al goed)",
              ev("document.activeElement === $('b2')?.querySelector('.txt') && document.activeElement.isContentEditable"))
        page.keyboard.press("Escape")
        # De sleepgreep tussen video en tekst: breder slepen, onthouden, dubbelklik terug.
        before = ev("$('right').getBoundingClientRect().width")
        box = page.locator("#split").bounding_box()
        page.mouse.move(box["x"] + 5, box["y"] + 200)
        page.mouse.down()
        page.mouse.move(box["x"] - 120, box["y"] + 200, steps=4)
        page.mouse.up()
        after = ev("$('right').getBoundingClientRect().width")
        check("sleepgreep: het tekstpaneel wordt breder en dat wordt onthouden",
              after > before + 100 and abs(ev("+localStorage.getItem('lt.refine.width.two')") - after) < 2, (before, after))
        page.dblclick("#split")
        check("sleepgreep: dubbelklik zet de breedte terug", abs(ev("$('right').getBoundingClientRect().width") - before) < 2
              and ev("localStorage.getItem('lt.refine.width.two')") is None)
        # 8b. Over en weer: twee transcripten, een kolom per taal (links de taal van de clip).
        page.click("#verMore")
        page.click('#subMenu [data-vact="delete"]')
        page.click('#subMenu [data-vact="delete"]')
        page.wait_for_function("vlang === '' && mode === 'transcript'", timeout=4000)
        page.click("#verAdd")
        page.wait_for_selector("#trBack:not([hidden])", timeout=4000)
        check("over en weer: standaard gekozen bij een tweetalige clip", ev("trCodes()") == ["nl", "en"])
        page.click("#trGo")
        page.wait_for_function("job === null && mode === 'translation' && D.versions.en && D.versions.nl"
                               " && versionBlocks(pairLang()).concat(blocks).every(b => b.display.trim())", timeout=30000)
        head = page.locator(".colhead").inner_text()
        check("over en weer: kop met de talen, links de taal van de clip",
              ev("vlang") == "nl" and ev("pairLang()") == "en" and "Nederlands" in head and "Engels" in head
              and "taal van de clip" in head and head.index("Nederlands") < head.index("Engels"), head)
        check("over en weer: NL gesproken recht links, rechts een Engels voorstel",
              page.locator("#b0.prop").count() == 0 and page.locator("#b0 .oth.prop").count() == 1 and page.locator("#b0.flip").count() == 1)
        check("over en weer: EN gesproken recht rechts, links een Nederlands voorstel",
              page.locator("#b1.prop").count() == 1 and page.locator("#b1 .oth.prop").count() == 0)
        check("over en weer: teller over beide kolommen", "3 voorstellen over" in page.locator("#count").inner_text(), page.locator("#count").inner_text())
        start, box = ev("picked"), page.locator('#count [data-prop="1"]').bounding_box()
        page.click('#count [data-prop="1"]')
        verder = ev("picked")
        page.click('#count [data-prop="-1"]')
        check("teller: de pijlen zijn echte knoppen met een rand, en een klik op de pijl zelf werkt",
              box["width"] >= 24 and box["height"] >= 18 and verder != start and ev("picked") != verder
              and ev("getComputedStyle(document.querySelector('#count [data-prop]')).borderTopWidth") == "1px", (start, verder, ev("picked"), box))
        if os.environ.get("SHOT3"):
            page.screenshot(path=os.environ["SHOT3"])
        check("over en weer: tab en sporen per taal", "NL ⇄ EN" in page.locator("#modeV").inner_text()
              and ev("laneTops().verLangs") == ["nl", "en"] and "Vertaling · EN" in page.locator("#labels").inner_text())
        page.click("#b0 .oth")
        page.wait_for_function("vlang === 'en'", timeout=4000)
        check("klik op het voorstel in de andere kolom: daarheen en goedgekeurd",
              ev("blocks[0].approved") and ev("picked") == 0 and "2 voorstellen over" in page.locator("#count").inner_text()
              and page.locator("#b0:not(.flip) .txt").count() == 1)
        page.keyboard.press("Tab")
        page.wait_for_function("vlang === 'nl'", timeout=4000)
        check("Tab: dezelfde rij in de andere kolom", ev("picked") == 0)
        page.keyboard.press("v")
        page.wait_for_function("picked === 1", timeout=4000)
        check("V: het volgende voorstel, hier in de NL-kolom", ev("vlang") == "nl" and ev("picked") == 1)
        page.keyboard.press("v")
        page.wait_for_function("vlang === 'en' && picked === 2", timeout=4000)
        check("V: daarna het voorstel in de EN-kolom", True)
        page.keyboard.press("Tab")
        page.wait_for_function("vlang === 'nl'", timeout=4000)
        page.keyboard.press("Tab")
        page.wait_for_function("vlang === 'en'", timeout=4000)
        page.keyboard.press("Meta+z" if sys.platform == "darwin" else "Control+z")
        check("⌘Z per taal: de goedkeuring in de EN-kolom gaat terug", not ev("blocks[0].approved"))
        page.wait_for_function("saveTimer === null && saving === 0", timeout=4000)
        check("over en weer: beide talen als concept op deze Mac", refine._version_path(A1, "nl").exists() and refine._version_path(A1, "en").exists())

        # 8c. Ondertitels per taal: taalkeuze in het maakvenster, een laag per taal, wisselen via ⋯.
        out = TMP / "uit"
        out.mkdir(exist_ok=True)
        answer = {"path": str(out / "clip.en.srt")}
        serve.save_hook = lambda folder, name: (asked_save.append(name), answer["path"])[1]
        page.click("#subAdd")
        page.wait_for_selector("#makeBack:not([hidden])", timeout=4000)
        langs = page.eval_on_selector_all('input[name="mkLang"]', "els => els.map(e => e.value)")
        check("maakvenster: taalkeuze zoals gesproken, EN en NL, de taal van de kolom gekozen",
              page.locator("#mkLangRow").is_visible() and langs == ["", "en", "nl"] and page.is_checked('input[name="mkLang"][value="en"]'), langs)
        page.click("#mkGo")
        page.wait_for_function("mode === 'subtitles' && !busy", timeout=8000)
        check("ondertitels EN: eigen laag en tab, bestand uit de Engelse versie",
              ev("slang") == "en" and page.locator("#modeS").inner_text() == "Ondertitels · EN" and asked_save[-1] == "clip.en.srt"
              and (out / "clip.en.srt").is_file() and refine.load_subtitles(A1, "en") is not None and refine.load_subtitles(A1) is None, asked_save)
        answer["path"] = str(out / "clip.srt")
        page.click("#subMore")
        page.click('#subMenu button[data-act="again"]')
        page.wait_for_selector("#makeBack:not([hidden])", timeout=4000)
        page.check('input[name="mkLang"][value=""]')
        check("maakvenster: een andere taal is nieuw maken, geen opnieuw", page.locator("#mkTitle").inner_text() != "" and page.is_checked('input[name="mkHow"][value="new"]'))
        page.click("#mkGo")
        page.wait_for_function("slang === '' && !busy", timeout=8000)
        check("ondertitels zoals gesproken ernaast, de EN-laag blijft", refine.load_subtitles(A1) is not None and refine.load_subtitles(A1, "en") is not None
              and page.locator("#modeS").inner_text() == "Ondertitels" and (out / "clip.srt").is_file())
        page.click("#subMore")
        page.click('#subMenu button[data-act="show"][data-lang="en"]')
        page.wait_for_function("slang === 'en' && !busy", timeout=8000)
        check("⋯: wisselen naar de EN-ondertitels", page.locator("#modeS").inner_text() == "Ondertitels · EN" and ev("blocks.length") >= 1)
        page.click("#subMore")
        page.click('#subMenu button[data-act="delete"]')
        page.click('#subMenu button[data-act="delete"]')
        page.wait_for_function("slang === '' && !busy", timeout=8000)
        check("EN-ondertitels verwijderd: de gesproken blijven en staan in beeld",
              refine.load_subtitles(A1, "en") is None and refine.load_subtitles(A1) is not None and (out / "clip.en.srt").is_file())

        # 8d. AI-suggesties in de tellerbalk: eerst herverdelen en eerder beginnen, dan een kortere versie als voorstel; klik neemt hem over.
        page.evaluate("R.cps = 8; updated(false)")       # strengere leessnelheid: dan zijn er te snelle ondertitels
        page.wait_for_selector("#sugBtn", timeout=4000)
        first = ev("blocks[0].start")
        check("AI-suggesties: knop in de tellerbalk bij te snelle ondertitels, vóór Volgende",
              page.locator("#sugBtn svg").count() == 1 and page.locator("#sugBtn").inner_text().strip() == "" and page.locator("#sugBtn").get_attribute("aria-label") == "AI-suggesties" and ev("document.getElementById('sugBtn').nextElementSibling.id") == "warnNext")
        check("AI-suggesties: rechts in de balk, en die wordt er niet hoger van", ev("(() => { const c = document.getElementById('count').getBoundingClientRect(),"
              " n = document.getElementById('warnNext').getBoundingClientRect(); return c.right - n.right < 14 && c.height < 36; })()"))
        page.click("#sugBtn")
        page.wait_for_function("sugRun === null && blocks.some(b => b.sug)", timeout=8000)
        check("AI-suggesties: eerst eerder beginnen in de stilte ervoor (hooguit 1 s)", abs(ev("blocks[0].start") - max(0, first - 1.0)) < 0.01, ev("blocks[0].start"))
        sug = ev("blocks.find(b => b.sug).sug")
        i = ev("blocks.findIndex(b => b.sug)")
        check("AI-suggesties: schuin onder de ondertitel, met een teller in de balk",
              page.locator(f"#b{i} .sug").is_visible() and "suggestie" in page.locator("#count").inner_text() and sug.startswith("Dus") is not None, sug)
        check("voorstel: de woorden die wegvallen staan doorgestreept, de rest niet",
              ev(f"[...document.querySelectorAll('#b{i} .w:not(.cut)')].every(w => dropped([w.textContent], blocks[{i}].sug).size === 0)")
              and page.locator(f"#b{i} .w.cut").count() == ev(f"dropped(blocks[{i}].words.map(w => w.text), blocks[{i}].sug).size") > 0)
        check("labels: elke aangepaste ondertitel heeft er een, met de tijden van daarvoor",
              ev("blocks.filter(aiOf).length") == page.locator(".blk:has(.lbl.ai)").count() > 0 and ev("blocks.filter(aiOf).every(b => b.ai.old.length > 0)"))
        check("doorstrepen: volgorde telt, hoofdletters en leestekens niet",
              ev("[...dropped(['Ja,', 'dus', 'we', 'gaan', 'we', 'nu.'], 'We gaan nu')].join()") == "0,1,4")
        was = ev(f"blocks[{i}].display")
        page.click(f"#b{i} .sug > span")
        page.wait_for_function(f"!blocks[{i}].sug", timeout=4000)
        check("klik op de suggestie: overgenomen in de ondertitel", ev(f"blocks[{i}].display") == sug and "Overgenomen" in page.locator("#status").inner_text(), ev(f"blocks[{i}].display"))
        check("overgenomen: label ingekort en de teller in de balk",
              "ingekort" in page.locator(f"#b{i} .meta").inner_text() and "aangepast" in page.locator("#count").inner_text())
        page.locator(f"#b{i} .lbl.ai").last.click()
        check("klik op het label: hoe het was, met de weggevallen woorden doorgestreept",
              page.locator(f"#b{i} .was").is_visible() and page.locator(f"#b{i} .was s").count() > 0, page.locator(f"#b{i}").inner_text())
        if os.environ.get("SHOT5"):
            page.screenshot(path=os.environ["SHOT5"])
        page.click(f"#b{i} [data-aiback]")
        check("Zet terug: de oude tekst zonder label", ev(f"blocks[{i}].display") == was and not ev(f"!!aiOf(blocks[{i}])"), ev(f"blocks[{i}].display"))
        page.keyboard.press("Meta+z" if sys.platform == "darwin" else "Control+z")
        check("⌘Z na Zet terug: ingekort en het label terug", ev(f"blocks[{i}].display") == sug and ev(f"!!aiOf(blocks[{i}])"))
        page.keyboard.press("Meta+z" if sys.platform == "darwin" else "Control+z")
        check("⌘Z: de oude tekst en de suggestie terug", ev(f"blocks[{i}].display") != sug and ev(f"blocks[{i}].sug") == sug)
        page.click(f"#b{i} .sugx")
        check("× laat de suggestie weg", ev(f"blocks[{i}].sug") is None and page.locator(f"#b{i} .sug").count() == 0)

        # 8d-2. Uitgezet in Instellingen terwijl Refine openstaat: elke knop die het model nodig heeft, meldt dat eerst.
        import translate_mlx
        _downloaded, translate_mlx.downloaded = translate_mlx.downloaded, lambda which="qwen": True
        _with, asked_before = serve.setting.get("refine.translate_with"), len(asked)
        serve.setting.put("refine.translate_with", "qwen9")

        def meldt(label, act):
            serve.setting.put("refine.translate", False)
            act()
            page.wait_for_selector("#trBack:not([hidden])", timeout=4000)
            box = page.locator("#trBox").inner_text()
            check(f"uitgezet, dan {label}: melding dat het uit staat, het oude model gekozen en nog op deze Mac",
                  "vertalen en inkorten staat uit" in box.lower() and "Qwen 3.5 9B staat nog op deze Mac" in box and ev("trWith()") == "qwen9"
                  and len(asked) == asked_before and not translator.enabled(), box)

        meldt("AI-suggesties", lambda: page.click("#sugBtn"))
        check("uitgezet: geen taalkeuze bij AI-suggesties, de knop heet Aanzetten",
              not page.locator("#trLangLine").is_visible() and page.locator("#trGo").inner_text() == "Aanzetten")
        check("bij AI-suggesties: 9B is alleen zinvol als je ook vertaalt, niets over betere vertalingen",
              "alleen zinvol als je ook vertaalt" in page.locator("#trQwen9").inner_text() and "nauwelijks beter dan 4B" in page.locator("#trQwen9Info").inner_text())
        if os.environ.get("SHOT3"):
            page.screenshot(path=os.environ["SHOT3"])
        page.click("#trCancel")
        check("uitgezet: annuleren laat het uit", not translator.enabled() and len(asked) == asked_before)
        meldt("+ Vertaling", lambda: ev("$('verAdd').onclick()"))
        check("uitgezet: bij + Vertaling staat de taalkeuze er gewoon bij", page.locator("#trTitle").inner_text() == "Vertaling maken"
              and "betere vertalingen" in page.locator("#trQwen9").inner_text())
        page.click("#trCancel")
        i = ev("blocks.findIndex(b => !b.sug && b.end - b.start > 1.0)")
        others = ev("blocks.filter(b => b.sug).length")
        meldt("Korter maken", lambda: page.evaluate("i => shorten(i)", i))
        page.click("#trGo")
        page.wait_for_function(f"blocks[{i}].sug", timeout=8000)
        check("weer aangezet: het gaat meteen verder met die ene ondertitel", translator.enabled() and translator.choice() == "qwen9"
              and ev("blocks.filter(b => b.sug).length") == others + 1 and len(asked) > asked_before,
              (translator.choice(), others, ev("blocks.filter(b => b.sug).length"), len(asked) - asked_before))
        page.click(f"#b{i} .sugx")
        serve.setting.put("refine.translate_with", _with)
        translate_mlx.downloaded = _downloaded
        page.evaluate("R.cps = 17; updated(false)")

        # 8e. Herverdelen (stap 1 van de knop), op losse ondertitels: [spreker, begin, tijd per woord, tekst].
        page.evaluate("""window.maak = rijen => rijen.map(([speaker, start, per, text, hand]) => {
          const words = text.split(" ").map((t, k) => ({text: t, start: start + k * per, end: start + (k + 1) * per, score: 1}));
          const b = {start, end: words[words.length - 1].end, speaker, text: "", language: "", words, display: text};
          b.o = hand ? "" : sig(b); return b; });
          window.verdeel = rijen => { const oud = maak(rijen); audit(oud); const nieuw = redistribute(oud);
            return {oud: oud.map(b => b.display), nieuw: nieuw.map(b => b.display), snelOud: oud.filter(tooFast).length, snelNieuw: nieuw.filter(tooFast).length,
              netjes: nieuw.every((b, i) => !nieuw[i + 1] || nieuw[i + 1].start >= b.end), hand: nieuw.some(isTouched), tijden: nieuw.map(b => [b.start, b.end])}; }; true""")
        SLOW, FAST = ["1", 0, 0.6, "Toen we daar gisteren aankwamen,"], ["1", 3.0, 0.2, "bleek de hele ploeg alweer vertrokken naar huis."]
        got = page.evaluate("r => verdeel(r)", [SLOW, FAST])
        check("herverdelen: een snelle naast een rustige: niets meer te snel, dezelfde woorden op volgorde, geen overlap",
              got["snelOud"] == 1 and got["snelNieuw"] == 0 and " ".join(got["nieuw"]) == " ".join(got["oud"]) and got["netjes"] and not got["hand"], got)
        got = page.evaluate("r => verdeel(r)", [SLOW, ["1", 5.0, *FAST[2:]]])
        check("herverdelen: nooit over een lange pauze heen", got["nieuw"][0] == SLOW[3] and got["tijden"][1][0] == 5.0, got)
        got = page.evaluate("r => verdeel(r)", [SLOW, ["2", *FAST[1:]]])
        check("herverdelen: nooit over een andere spreker heen", got["nieuw"][0] == SLOW[3], got)
        got = page.evaluate("r => verdeel(r)", [[*SLOW, True], FAST])
        check("herverdelen: met de hand aangepast blijft staan", got["nieuw"][0] == SLOW[3], got)
        got = page.evaluate("r => verdeel(r)", [["1", 0, 0.5, "Dit gaat rustig genoeg."], ["1", 2.0, 0.5, "En dit ook, vind ik."]])
        check("herverdelen: zonder te snelle ondertitels verandert er niets", got["nieuw"] == got["oud"], got)
        got = page.evaluate("""() => { let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647, res = {fout: [], voor: 0, na: 0, n: 0};
          const taal = "dus toen we daar aankwamen bleek dat de hele ploeg al vertrokken was naar een ander heel groot stadion".split(" ");
          const t0 = performance.now();
          for (let ronde = 0; ronde < 60; ronde++) {
            const oud = []; let at = 0;
            for (let k = 0; k < 25; k++) {
              const words = [], count = 2 + Math.floor(rnd() * 11), per = 0.15 + rnd() * 0.3;
              for (let w = 0; w < count; w++) { const einde = w === count - 1 ? (rnd() < 0.6 ? "." : ",") : ""; words.push({text: taal[Math.floor(rnd() * taal.length)] + einde, start: at, end: at + per, score: 1}); at += per; }
              const b = {start: words[0].start, end: at, speaker: rnd() < 0.8 ? "1" : "2", text: "", language: "", words}; b.display = words.map(w => w.text).join(" "); b.o = sig(b); oud.push(b);
              at += rnd() < 0.3 ? 0.6 + rnd() * 3 : 0.1;
            }
            audit(oud); const nieuw = redistribute(oud), alle = l => l.map(b => b.display).join(" ");
            res.n += oud.length; res.voor += oud.filter(tooFast).length; res.na += nieuw.filter(tooFast).length;
            if (alle(oud) !== alle(nieuw)) res.fout.push("woorden");
            if (nieuw.some((b, i) => nieuw[i + 1] && nieuw[i + 1].start < b.end - 0.001)) res.fout.push("overlap");
            if (nieuw.some(b => b.words.some((w, i) => i && w.start - b.words[i - 1].end > pauseLimit() + 0.001))) res.fout.push("pauze");
            if (troubles(nieuw) > troubles(oud)) res.fout.push("slechter");
          }
          res.ms = Math.round(performance.now() - t0); return res; }""")
        check("herverdelen: 60 willekeurige gesprekken: geen woord kwijt, geen overlap, nooit over een pauze, nooit slechter",
              not got["fout"] and got["na"] < got["voor"], got)
        same = page.evaluate("""r => { const oud = JSON.stringify(blocks), voor = history.length; blocks = maak(r); audit(blocks); const begin = JSON.stringify(blocks.map(b => b.display));
          const res = rearrange(), stappen = history.length - voor, anders = JSON.stringify(blocks.map(b => b.display)) !== begin; undo();
          const terug = JSON.stringify(blocks.map(b => b.display)) === begin; blocks = JSON.parse(oud); updated(false); return {res, stappen, anders, terug}; }""", [SLOW, FAST])
        check("herverdelen en eerder beginnen: samen één stap terug met ⌘Z, geteld als opgelost",
              same["res"]["divided"] == 1 and same["stappen"] == 1 and same["anders"] and same["terug"], same)

        same = page.evaluate("""r => { const oud = JSON.stringify(blocks), tekst = () => JSON.stringify(blocks.map(b => [b.start, b.end, b.display])), res = {};
          blocks = maak(r); updated(false); const begin = tekst(); rearrange();
          const groep = blocks.filter(aiOf); res.samen = groep.length > 1 && groep.every(b => b.ai.n === groep.length && b.ai.kinds[0] === "divided");
          showAi(blocks.indexOf(groep[0])); res.knop = document.querySelector("[data-aiback]").textContent; aiBack(blocks.indexOf(groep[0])); res.terug = tekst() === begin;
          undo(); const b = blocks.find(aiOf), i = blocks.indexOf(b); change(() => { b.words[0].text = "Zelf"; }, b); res.eigen = !aiOf(b);
          const rest = blocks.findIndex(aiOf); showAi(rest); res.deel = !document.querySelector("[data-aiback]") && document.querySelector(".was").textContent.includes("⌘Z");
          blocks = JSON.parse(oud); updated(false); return res; }""", [["1", 0, 0.5, "Toen we daar gisteren met zijn allen heel laat aankwamen,"],
            ["1", 5.1, 0.2, "bleek de hele ploeg alweer vertrokken naar het andere stadion aan de rand van de stad."]])
        check("herverdeeld: de groep gaat samen terug naar precies hoe het was; zelf aangepast is geen AI-label meer",
              same["samen"] and same["terug"] and "terug" in same["knop"] and same["eigen"] and same["deel"], same)
        page.evaluate("() => { const b = blocks[0]; aiNote(b, 'earlier', {old: [aiCopy(b)]}); updated(false); }")
        had = page.locator(".lbl.ai").count()
        page.click("#writeBtn")
        page.wait_for_function("!busy && !blocks.some(b => b.ai)", timeout=8000)
        check("Bewaren: de labels zijn weg en staan niet in het concept of het bestand",
              had > 0 and page.locator(".lbl.ai").count() == 0 and "kinds" not in json.dumps(refine.load_subtitles(A1), default=str))

        # 9. Instellingen: vertalen staat aan met het gekozen model, uitzetten kan daar; het spiekbriefje met sneltoetsen.
        page.goto(f"{BASE}/settings-window?tab=translate")
        page.wait_for_selector("#trWithSel", timeout=8000)
        check("Instellingen: Vertalen heeft een eigen tab, niet meer onder Transcriptie",
              page.get_by_role("tab", name="Vertalen").get_attribute("aria-selected") == "true" and page.title() == "Vertalen")
        page.set_viewport_size({"width": 640, "height": 400})
        check("Instellingen: zeven tabs passen op de kleinste breedte", page.evaluate(
            "document.documentElement.scrollWidth <= 640 && [...document.querySelectorAll('nav button')].every(b => b.getBoundingClientRect().right <= 640 && b.scrollWidth <= b.clientWidth + 1)"))
        page.set_viewport_size({"width": 820, "height": 600})
        everything, translator.OFFERED = translator.OFFERED, offered
        page.reload()
        page.wait_for_selector("#trWithSel", timeout=8000)
        check("Instellingen: alleen 4B en 9B te kiezen; een bewaarde server telt als 4B, zonder velden",
              page.locator("#trWithSel option").count() == 2 and page.locator("#trWithSel").input_value() == "qwen"
              and page.locator("#f-refine-translate_server").count() == 0 and page.locator("#trTest").count() == 0)
        translator.OFFERED = everything
        page.reload()
        page.wait_for_selector("#trWithSel", timeout=8000)
        check("Instellingen: vertalen aan, model eigen server met de velden",
              page.locator("#trWithSel").input_value() == "server" and page.locator("#f-refine-translate_server_model").input_value() == "proefmodel")
        panel = page.locator("[data-panel=translate]")
        # Een eigen model: eerst de velden, pas bij Gebruik dit model in gebruik (Claude was zonder sleutel niet te kiezen).
        page.select_option("#trWithSel", "claude")
        check("Instellingen: Claude zonder sleutel toont de velden, het oude model blijft in gebruik",
              page.locator("#trKeyIn").is_visible() and "verlaat deze Mac" in panel.inner_text() and translator.choice() == "server")
        page.click("#trPickUse")
        page.wait_for_function("document.querySelector('[data-panel=translate]').innerText.includes('Vul de API-sleutel in')", timeout=8000)
        check("Instellingen: Claude zonder sleutel bewaren kan niet, de velden blijven staan",
              page.locator("#trKeyIn").is_visible() and page.locator("#trWithSel").input_value() == "claude" and translator.choice() == "server")
        page.fill("#trKeyIn", "sk-proef")
        page.evaluate("load(current)")
        page.wait_for_timeout(300)
        check("Instellingen: een verversing wist de sleutel in wording niet", page.locator("#trKeyIn").input_value() == "sk-proef")
        if os.environ.get("SHOT2"):
            page.screenshot(path=os.environ["SHOT2"])
        page.click("#trPickUse")
        page.wait_for_function("data.extra.translate.with === 'claude' && !document.getElementById('trPickUse')", timeout=8000)
        check("Instellingen: met sleutel is Claude in gebruik, de sleutel staat niet in de pagina",
              translator.choice() == "claude" and translator.claude_key() == "sk-proef" and page.locator("#trKeyIn").input_value() == "")
        page.select_option("#trWithSel", "server")
        page.fill("#f-refine-translate_server_model", "")
        page.click("#trPickUse")
        page.wait_for_function("document.querySelector('[data-panel=translate]').innerText.includes('Vul de naam van het model')", timeout=8000)
        check("Instellingen: een server zonder modelnaam wordt niet gekozen", translator.choice() == "claude")
        page.fill("#f-refine-translate_server_model", "ander model")
        real, translator.ServerAsker.ask = translator.ServerAsker.ask, lambda self, *a, **k: f"Good morning ({self.name})"
        page.click("#trTest")
        page.wait_for_function("document.getElementById('trTestMsg').textContent.startsWith('Werkt:')", timeout=8000)
        check("Instellingen: Test probeert wat er is ingevuld, zonder het te bewaren",
              "ander model" in page.locator("#trTestMsg").inner_text() and translator.choice() == "claude")
        translator.ServerAsker.ask = real
        page.click("#trPickUse")
        page.wait_for_function("data.extra.translate.with === 'server' && !document.getElementById('trPickUse')", timeout=8000)
        check("Instellingen: server met modelnaam in gebruik", serve.setting.get("refine.translate_server_model") == "ander model")
        page.evaluate("data.extra.translate.larger.tight = true; data.extra.translate.larger.mac_gb = 16")
        page.select_option("#trWithSel", "qwen9")
        check("Instellingen: 9B met te weinig geheugen vraagt eerst, er is nog niets gekozen",
              page.locator("#trPickUse").is_visible() and "16 GB geheugen" in panel.inner_text() and translator.choice() == "server")
        page.click("#trPickNo")
        check("Instellingen: annuleren houdt het oude model", page.locator("#trWithSel").input_value() == "server" and not page.locator("#trPickUse").is_visible())
        serve.start_download, _start = (lambda: None), serve.start_download
        page.evaluate("data.extra.translate.larger.tight = true")
        page.select_option("#trWithSel", "qwen9")
        page.click("#trPickUse")
        page.wait_for_function("data.extra.translate.with === 'qwen9' && !document.getElementById('trPickUse')", timeout=8000)
        check("Instellingen: toch gebruiken kiest 9B", translator.choice() == "qwen9")
        serve.start_download = _start
        # Het ongebruikte model los verwijderen, en de vraag bij Zet uit.
        def leg_neer():
            for naam, groot in (("4B", 3_000_000_000), ("9B", 6_000_000_000)):
                blobs = TMP / "hub" / f"models--mlx-community--Qwen3.5-{naam}-MLX-4bit" / "blobs"
                blobs.mkdir(parents=True, exist_ok=True)
                with open(blobs / "a", "wb") as f:
                    f.truncate(groot)       # een leeg bestand met die lengte: neemt geen ruimte in
        translate_mlx.downloaded = lambda which="qwen": False
        leg_neer()
        page.reload()
        page.wait_for_selector("#trWithSel", timeout=8000)
        check("Instellingen: het nieuwe model is nog niet binnen, dan geen Verwijder bij het oude", page.locator("[data-tr-remove]").count() == 0)
        translate_mlx.downloaded = lambda which="qwen": which in translate_mlx.on_disk()
        page.reload()
        page.wait_for_selector("[data-tr-remove]", timeout=8000)
        check("Instellingen: 9B in gebruik, 4B los te verwijderen", page.locator("[data-tr-remove]").count() == 1
              and "Qwen 3.5 4B is niet in gebruik en neemt 3,0 GB in" in panel.inner_text(), panel.inner_text())
        got = page.evaluate("post('/translate/remove', {with: 'qwen9'})")
        check("verwijderen: het model in gebruik wordt geweigerd", not got["ok"] and set(translate_mlx.on_disk()) == {"qwen", "qwen9"}, got)
        serve.translating.set()
        page.click("[data-tr-remove]")
        page.wait_for_function("document.querySelector('[data-panel=translate]').innerText.includes('nog bezig')", timeout=8000)
        check("verwijderen: niet midden in vertaalwerk", set(translate_mlx.on_disk()) == {"qwen", "qwen9"})
        serve.translating.clear()
        page.click("[data-tr-remove]")
        page.wait_for_function("!document.querySelector('[data-tr-remove]')", timeout=8000)
        check("Instellingen: 4B weg, 9B blijft in gebruik", set(translate_mlx.on_disk()) == {"qwen9"} and translator.enabled() and translator.choice() == "qwen9")
        leg_neer()
        page.reload()
        page.wait_for_selector("#trOff", timeout=8000)
        page.click("#trOff")
        check("Zet uit: eerst de vraag, met het aantal GB; er is nog niets gebeurd", "9,0 GB" in panel.inner_text() and translator.enabled())
        if os.environ.get("SHOT4"):
            page.screenshot(path=os.environ["SHOT4"])
        page.click("#trOffNo")
        check("Zet uit: annuleren laat alles staan", translator.enabled() and page.locator("#trOff").is_visible() and len(translate_mlx.on_disk()) == 2)
        page.click("#trOff")
        page.click("#trOffOnly")
        page.wait_for_selector("#trOffRemove", timeout=8000)
        page.wait_for_function("!document.getElementById('trWithSel')", timeout=8000)
        check("Alleen uitzetten: de modellen blijven en zijn later nog te verwijderen", not translator.enabled()
              and len(translate_mlx.on_disk()) == 2 and "9,0 GB" in panel.inner_text(), panel.inner_text())
        serve.setting.put("refine.translate", True)
        page.reload()
        page.click("#trOff")
        page.click("#trOffRemove")
        page.wait_for_function("!document.getElementById('trWithSel') && !document.getElementById('trOffRemove')", timeout=8000)
        check("Uitzetten en verwijderen: uit, en de modellen zijn weg", not translator.enabled() and translate_mlx.on_disk() == {})
        serve.setting.put("refine.translate", True)
        page.reload()
        page.wait_for_selector("#trOff", timeout=8000)
        page.click("#trOff")
        page.wait_for_function("!document.getElementById('trWithSel')", timeout=8000)
        check("Instellingen: uitgezet", not translator.enabled() and "Uit." in page.locator("[data-panel=translate]").inner_text())
        page.goto(f"{BASE}/settings-window?tab=shortcuts")
        page.wait_for_selector("kbd", timeout=8000)
        text = page.locator("[data-panel=shortcuts]").inner_text()
        check("Sneltoetsen: spiekbriefje met de vertaling", "⌥⌘K" in text and "Goedkeuren en door" in text and "Volgende waarschuwing" in text)
        check("geen fouten in de pagina", not console, console)
        check("geen mislukte verzoeken", not errors, errors)
    finally:
        browser.close()

print("ALLES OK" if not fails else f"{fails} FOUT")
sys.exit(1 if fails else 0)
