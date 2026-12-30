Wat er nieuw is per versie, in het Nederlands. De app toont dit na een update ("Wat is er nieuw"). Houd notes.en.md
gelijk in het Engels; het Engelse stuk van een nieuwe versie is ook de tekst van de release op GitHub.
Elke versie begint met een regel "# <versie>", nieuwste bovenaan. Daaronder: gewone tekst, "## Kopje" en regels met "- ".

# 0.16.0

De sprekerherkenning is vernieuwd: veel sneller, met minder geheugen, en de app is bijna de helft kleiner. Deze versie vraagt macOS 15 of nieuwer.

## Verbeterd
- **Snellere sprekerherkenning.** Uitzoeken wie wanneer spreekt duurt bij een opname van 45 minuten nu ongeveer 7 seconden, eerder was dat ruim een minuut (gemeten op een M3 Max). In onze metingen is het resultaat even goed als eerst.
- **Minder geheugen.** Die stap gebruikt bij dezelfde opname nog geen 3 GB, eerder ruim 7 GB.
- **Kleiner.** De app gaat van 1,2 GB naar ongeveer 670 MB op je schijf.
- **Een basis voor meer.** Met deze nieuwe sprekerherkenning bereiden we een volgende stap voor: dat de app terugkerende sprekers straks bij naam herkent.

## Goed om te weten
- **macOS 15 (Sequoia) of nieuwer is nodig.** Elke Mac met Apple Silicon kan daarnaar bijwerken.
- **Lukte transcriberen niet in 0.15.0?** Die versie was per ongeluk gebouwd voor macOS 27, waardoor transcriberen op een oudere macOS waarschijnlijk niet werkte. Alles in de app is nu gebouwd voor macOS 15 en nieuwer. We konden het nog niet op een oudere Mac proberen, dus werkt het bij jou niet, laat het dan weten.
- dav1d 1.6.0 (AV1-video) en Sparkle 2.11.2 (updates) zijn nieuw in deze versie. Daarom, en door de nieuwe sprekerherkenning, komt hij als volledige update.

# 0.15.0

Een onderhoudsversie: de download is bijna gehalveerd, Refine en de opdrachtenlijst zijn rustiger, en staat het origineel van een Iconik-clip niet binnen bereik, dan werk je met de proxy.

## Nieuw
- **Werken met de proxy uit Iconik.** Is het origineel niet bereikbaar, dan speelt Refine de proxy af en haalt alleen het stuk op dat je bekijkt. Start je zelf een transcriptie, dan vraagt de app per clip wat je wilt: **Proxy gebruiken** of **Map kiezen…**. Heeft de proxy de sporen los, dan wordt elk spoor apart beoordeeld, net als bij het origineel. Opdrachten op afstand en auto transcribe gebruiken de proxy niet, die blijven op het origineel.
- **Proxy's bewaren op deze Mac** (Instellingen › Integraties, staat uit): de volgende keer hoeft er niets opnieuw op en komen de golfvormen vanzelf. Een proxy die je 30 dagen niet opent, gaat weg.
- **Stop** bovenaan bij de lopende opdracht. Er wordt niets weggeschreven, een eerder transcript blijft staan en de volgende opdracht gaat door.
- **Clip resetten…** (rechtsklik op een opdracht) wist wat de app op deze Mac over een clip bewaart, maar laat hem in de lijst staan om opnieuw te beginnen.

## Verbeterd
- **Kleiner.** De download gaat van 521 naar ongeveer 270 MB, de app zelf van 1,6 naar 1,2 GB. Alles wat niet gebruikt werd, is eruit.
- **Rustiger in Refine.** De knoppen bij de tijdlijn en de ondertitels zijn symbolen. Naam, sneltoets en uitleg zie je als je de muis erop houdt.
- **Opdrachtenlijst.** Staan er clips uit Iconik en van je Mac door elkaar, dan staat de herkomst vooraan in een eigen kolom. Doe je een clip opnieuw, dan wordt de oude regel grijs: er is één transcript per clip.
- **Uit de opdrachtenlijst halen…** vraagt nu in één venster of ook de gegevens op deze Mac weg mogen. ⌫ haalt meteen alleen de regel weg, **⌘⌫** opent het venster met dat vinkje aan. Vertalingen gaan nu ook echt mee.
- **Opnieuw transcriberen** haalt een oude vertaling weg waar je nog niets aan had gedaan. Wat je zelf goedkeurde, typte of bewaarde, blijft.
- **Geen dubbele zinnetjes meer** bij een clip die van taal wisselt.
- **AI-suggesties** korten een ondertitel niet meer zo in dat de zin in de volgende ondertitel niet meer klopt.
- Lange clips zijn sneller klaar na het transcriberen, en zonder opdrachten of met het venster uit beeld doet de app vrijwel niets meer.
- Lukt het bij uitloggen niet om de inlog uit de sleutelhanger te halen, dan zegt de app dat nu.

## Goed om te weten
- FFmpeg 9.1 en PyObjC 13 zijn nieuw in deze versie, daarom komt hij als volledige update.
- De app heeft geen uitzonderingen op de beveiliging van macOS meer nodig.

# 0.14.0

Vertalen in Refine: een eigen transcript per taal, met voorstellen van een taalmodel op je Mac die je nakijkt. Plus AI-suggesties voor te snelle ondertitels, ondertitels per taal en een overzicht van de sneltoetsen.

## Nieuw
- **+ Vertaling in Refine.** Kies een taal, en de app maakt een eigen versie van het transcript in die taal. Wat al in die taal gezegd is, blijft zoals het is; de rest krijgt een voorstel van het taalmodel. Een tweetalige clip wordt zo één volledig Nederlands en, als je wilt, één volledig Engels transcript.
- **Over en weer vertalen.** Bij een tweetalige clip kies je bij + Vertaling voor over en weer (standaard) of één taal. Over en weer geeft twee complete transcripten: wat in het Engels gezegd is, wordt Nederlands, en andersom. De Vertaling-tab heeft dan een kolom per taal, links de taal van de clip.
- **Vertaling-tab.** Bij één richting links de gesproken tekst, rechts de vertaling. Een voorstel staat schuin tot je het goedkeurt: één klik op het voorstel keurt het goed, dubbelklik of Enter om eerst te bewerken, **⌘Enter** keurt goed en gaat naar het volgende, **V** en **⇧V** springen langs de voorstellen, **Tab** gaat naar hetzelfde blok in het transcript. Labels laten zien waar het gesproken blok later veranderde, waar een naam uit de namenlijst ontbreekt en wat het model niet vertaalde.
- **Een spoor per taal op de tijdlijn**: vertaal je naar een taal die ook gesproken wordt, dan staan het gesproken deel en de vertaling samen in één spoor, de vertaling gearceerd tot je hem goedkeurt. Met een oog vooraan kies je wat in beeld staat. Voorstellen verschijnen één voor één terwijl het model werkt, met de voortgang boven de lijst. In de Transcript-tab kies je bovenaan welke taal je ziet.
- **Een bestand per taal.** Opslaan zet elke taal in een eigen transcript: naast de media `clip.transcript.en.json` en voor Premiere `clip.premiere.en.json`, in Iconik een eigen transcript per taal.
- **Ondertitels per taal.** Bij **+ Ondertitels** kies je nu ook de taal: zoals gesproken, of een vertaalde versie. Elke taal heeft zijn eigen ondertitels en bestand (`clip.en.srt` naast `clip.srt`); via ≡ wissel je tussen de talen.
- **Het model kies je bij het aanzetten.** Aanbevolen is Qwen 3.5 4B (van Alibaba, licentie Apache 2.0): het wordt één keer gedownload (3 GB) en draait daarna op je Mac, zonder internet. Heb je 24 GB geheugen of meer, dan kun je Qwen 3.5 9B kiezen (6 GB): betere vertalingen, bijna twee keer zo langzaam. Heeft je Mac minder, dan waarschuwt de app. Vertalen staat uit tot je het in Refine bij **+ Vertaling** aanzet, en draait nooit tegelijk met een transcriptie. Zet je het uit in Instellingen, dan vraagt de app of de gedownloade modellen ook weg mogen; een model dat je niet meer gebruikt, kun je daar ook los verwijderen.
- **AI-suggesties** bij te snelle ondertitels, met een knop in de balk boven de lijst. Eerst verdeelt de app de woorden beter over de ondertitels eromheen, zonder een woord te veranderen en nooit over een pauze, een andere spreker of je eigen aanpassingen heen. Dan begint een ondertitel eerder als er stilte voor de zin is (hooguit een seconde). Wat dan nog te snel is, krijgt van het taalmodel een kortere versie als voorstel, schuin onder de ondertitel: klik om hem over te nemen, × om hem weg te laten, ⌘Z zet terug. Alleen voorstellen die passen en waar niets bij verzonnen is, komen erbij. Wat zo'n voorstel weglaat, staat doorgestreept. Een aangepaste ondertitel krijgt een label (**herverdeeld**, **eerder begonnen** of **ingekort**): een klik laat zien hoe het was, met een knop om terug te zetten. De labels verdwijnen als je bewaart. Voor één ondertitel: rechtsklik › Korter maken.
- **Het tekstpaneel breder of smaller maken** door de rand tussen video en tekst te verslepen; Refine onthoudt de breedte, dubbelklik zet hem terug.
- **Help › Sneltoetsen…** (⌥⌘K) opent een overzicht van alle sneltoetsen in Instellingen.
- **Local Transcribe verwijderen…** in het app-menu ruimt de app netjes op: ook de modellen, de instellingen en de inlog, naar keuze. Je transcripten en woordenlijsten blijven staan, tenzij je ze zelf aanvinkt; dan gaan ze naar de prullenmand.

## Verbeterd
- **De tijdlijn in Refine schuift mee** met de tekst die je kiest, tot het hele blok in beeld staat, ook als je de tijdlijn eerst zelf had verschoven.
- **Geen stukken tekst meer die stil wegvallen.** Whisper sluit een stuk van 30 seconden soms te vroeg af en slaat de rest dan over, vooral bij een andere taal of een zwaar accent. De app leest zo'n gat met geluid nu nog een keer en zet wat er gezegd wordt alsnog op zijn plek.

## Goed om te weten
- Deze versie heeft een nieuw onderdeel voor het taalmodel (mlx-lm) en komt daarom als volledige update.
- Vertalingen zijn voorstellen: kijk ze altijd na. Vooral vakjargon en losse korte zinnen gaan soms mis. Dat AI-modellen fouten maken en dat er geen garantie op is, staat nu ook in Over Local Transcribe.

# 0.13.0

Betere transcripties: taal per zin, minder verzinsels van Whisper, en een namenlijst zodat namen goed gespeld worden. Plus een menu Help met de vernieuwde handleiding.

## Nieuw
- **Taal per zin.** Spreekt iemand in een Nederlandse clip een stuk Engels, dan blijft dat Engels, in plaats van dat Whisper het naar (slecht) Nederlands vertaalt. Elke zin krijgt de taal van zijn eigen audio, gekozen uit **Instellingen › Transcriptie › Te verwachten talen** (standaard Nederlands en Engels). Een losse "yeah" of een kort twijfelgeval wisselt niet: de app wisselt pas bij genoeg zekere spraak.
- **Refine: een spoor per taal.** Heeft een transcript meer dan één taal, dan staat de tekst op de tijdlijn op een eigen spoor per taal. Het bestand dat je bewaart blijft één transcript.
- **Namenlijst** in **Instellingen › Woorden**: namen van mensen, merken en plaatsen zoals ze gespeld moeten worden. Hoort Whisper iets wat erop lijkt, dan doet hij alleen die zin nog een keer met die namen erbij, en houdt de nieuwe versie alleen als de naam er dan goed in staat. Importeren en exporteren gaat als CSV (naam en notitie), en de lijst deelt dezelfde map als de correctielijst.
- **Help › Handleiding Local Transcribe** (Cmd+?) opent de handleiding in je browser, in de taal van de app. De handleiding is vernieuwd: links de inhoud en een zoekveld, nieuwe screenshots in licht en donker, en een hoofdstuk over welke talen getest zijn. Het venster Over linkt er ook naar.

## Verbeterd
- Whisper blijft soms één zin herhalen, vooral bij muziek. Zo'n stuk doet de app nu één keer opnieuw, en blijft het herhalen, dan gaat het eruit. Tekst in een ander schrift (bijvoorbeeld Chinese tekens in een Nederlands transcript) gaat er ook uit.
- Samenstellingen met een koppelteken die Whisper uit elkaar haalt ("IP -adres") worden weer één woord ("IP-adres").
- Het menu in de menubalk volgt een taalwissel meteen, zonder herstart.
- De updatebalk noemt de app bij zijn huidige naam.
- Alle onderdelen bijgewerkt naar de nieuwste kleine versies, en een extra veiligheidscontrole bij de lokale ontvanger.

# 0.12.0

Een nieuw icoon, updates van de hele app vanuit de app zelf, en als je wilt updates die zichzelf installeren.

## Nieuw
- Volledige updates installeer je nu vanuit de app. **Installeren** in de updatebalk, of **Local Transcribe › Zoek naar updates…**, laat zien wat er nieuw is, downloadt de update (vaak alleen het gewijzigde deel, een paar honderd KB in plaats van de hele app), controleert de handtekening, vervangt de app en start hem opnieuw. Updates zijn ondertekend met een eigen sleutel, bovenop de notarisatie van Apple.
- **Instellingen › Algemeen › Updates automatisch installeren** (standaard uit). De app installeert een update dan zelf zodra er geen opdracht loopt en de rij leeg is, en start opnieuw. Het vinkje in het updatevenster is dezelfde instelling.
- Een nieuw app-icoon. Op macOS 26 en nieuwer volgt het de stijl van het systeem (Liquid Glass), ook in donkere en getinte modus.

## Veranderd
- Het hoofdvenster heeft bovenaan geen eigen balk meer: het tandwiel voor de instellingen staat naast **Wis afgeronde**, en als je niet bij Iconik bent ingelogd, staat dat in de statusstrook onderaan.
- Zonder opdrachten vult het sleepvlak het hele venster, met rondom dezelfde marge.

## Goed om te weten
- Deze versie komt nog via de `.dmg`. Vanaf de volgende versie gaan updates via de app zelf.

# 0.11.0

AV1-video speelt nu af in Refine, P2-kaarten en Avid MediaFiles worden als één opname getranscribeerd, en de app laat na een update zien wat er nieuw is.

## Nieuw
- AV1-video (bijvoorbeeld downloads van YouTube) speelt nu af in Refine.
- P2-kaarten en Avid MediaFiles (OP-Atom): het beeldbestand en de losse audiobestanden worden als één opname getranscribeerd. Het transcript komt naast het beeldbestand. Experimenteel: getest met daarvoor gemaakte bestanden, nog niet met een echte P2-kaart of Avid-map. Wil je een testclip delen? Het adres staat onder **Local Transcribe › Over Local Transcribe**.
- Na een update toont de app één keer wat er nieuw is. **Local Transcribe › Wat is er nieuw…** toont het opnieuw, en het venster Over linkt naar alle release notes.

# 0.10.0

Koppel Iconik met een serviceaccount, voor organisaties waar inloggen via de browser (single sign-on) in de weg zit.

## Serviceaccount
- **Instellingen › Koppelingen › Of koppel met een serviceaccount…** koppelt Iconik met de App-ID en het token van een Iconik-applicatie van het soort **Service account**, in plaats van inloggen via de browser. De app bewaart ze in de sleutelhanger, en pas nadat Iconik ze accepteert.
- Inloggen via de browser met je eigen account blijft de voorkeur. Met een serviceaccount doet de app alles als de gekozen gebruiker, met al diens rechten; kies dus liefst een gebruiker zonder beheerrechten. Het token verloopt niet vanzelf, en Iconik rekent een actief token als power user.
- Terug is één klik: **Ontkoppel**, en log daarna in via de browser.
- De wachtrij en de knoppen werken met meerdere Macs zoals voorheen, ook als een deel een serviceaccount gebruikt.

## Opgelost
- Was de opslag (ISG) niet gekoppeld bij de eerste opdracht van een nieuwe koppeling, dan gaf de app "Geen mount point gekozen" zonder ooit het mapvenster te tonen. Nu vraagt hij het met zijn eigen venster.

## Handleidingen
- Een hoofdstuk over het serviceaccount: wanneer je het gebruikt en hoe je het token maakt, in het Nederlands en het Engels.

Met dank aan Joris van Rossum, Video Application Engineer bij DPG Media, voor het idee van het serviceaccount.
