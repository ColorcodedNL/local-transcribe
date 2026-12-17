Wat er nieuw is per versie, in het Nederlands. De app toont dit na een update ("Wat is er nieuw"). Houd notes.en.md
gelijk in het Engels; het Engelse stuk van een nieuwe versie is ook de tekst van de release op GitHub.
Elke versie begint met een regel "# <versie>", nieuwste bovenaan. Daaronder: gewone tekst, "## Kopje" en regels met "- ".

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
