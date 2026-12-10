Wat er nieuw is per versie, in het Nederlands. De app toont dit na een update ("Wat is er nieuw"). Houd notes.en.md
gelijk in het Engels; het Engelse stuk van een nieuwe versie is ook de tekst van de release op GitHub.
Elke versie begint met een regel "# <versie>", nieuwste bovenaan. Daaronder: gewone tekst, "## Kopje" en regels met "- ".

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
