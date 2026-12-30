What is new in each version, in English. The app shows this after an update ("What's new"), and the section of a new
version is also the text of its release on GitHub (scripts/build_update.sh). Keep notes.nl.md the same in Dutch.
Each version starts with a line "# <version>", newest at the top. Under it: plain text, "## Heading" and "- " lines.
Text between <!-- github --> and <!-- /github --> only goes on GitHub, not in the app (for example "take the .dmg below").

# 0.16.0

Speaker detection is new: much faster, with less memory, and the app is almost half the size. This version needs macOS 15 or newer.<!-- github --> This is a full release: apps on 0.12.0 or later install it from the app (**Install** in the update bar, or **Local Transcribe › Check for Updates…**). Older apps take the `.dmg` below.<!-- /github -->

## Improved
- **Faster speaker detection.** Finding out who speaks when now takes about 7 seconds for a 45-minute recording; it used to take just over a minute (measured on an M3 Max). In our measurements the result is as good as before.
- **Less memory.** For the same recording this step uses less than 3 GB, where it used to take over 7 GB.
- **Smaller.** The app goes from 1.2 GB to about 670 MB on your disk.
- **A base for more.** This new speaker detection prepares the next step: the app recognising recurring speakers by name.

## Good to know
- **macOS 15 (Sequoia) or newer is required.** Every Mac with Apple Silicon can update to it.
- **Did transcribing fail in 0.15.0?** That version was built for macOS 27 by mistake, so transcribing probably did not work on an older macOS. Everything in the app is now built for macOS 15 and newer. We could not try it on an older Mac yet, so if it does not work for you, please let us know.
- dav1d 1.6.0 (AV1 video) and Sparkle 2.11.2 (updates) are new in this version. Because of that, and the new speaker detection, it comes as a full update.

# 0.15.0

A maintenance release: the download is almost half the size, Refine and the job list are calmer, and when the original of an Iconik clip is out of reach you work with the proxy.<!-- github --> This is a full release: apps on 0.12.0 or later install it from the app (**Install** in the update bar, or **Local Transcribe › Check for Updates…**). Older apps take the `.dmg` below.<!-- /github -->

## New
- **Working with the Iconik proxy.** When the original cannot be reached, Refine plays the proxy and fetches only the part you watch. When you start a transcription yourself, the app asks per clip what you want: **Use proxy** or **Choose folder…**. If the proxy has separate tracks, each track is judged on its own, as with the original. Remote jobs and auto transcribe do not use the proxy: they stay on the original.
- **Keep proxies on this Mac** (Settings › Integrations, off by default): nothing is downloaded again next time and the waveforms come by themselves. A proxy you do not open for 30 days is removed.
- **Stop** at the top of the running job. Nothing is written, an earlier transcript stays and the next job goes on.
- **Reset clip…** (right-click a job) removes what the app keeps about a clip on this Mac, but leaves it in the list for a fresh start.

## Improved
- **Smaller.** The download goes from 521 to about 270 MB, the app itself from 1.6 to 1.2 GB. Everything that was not used is out.
- **Calmer in Refine.** The buttons at the timeline and the subtitles are symbols. Hold the mouse over one for its name, shortcut and explanation.
- **Job list.** With clips from Iconik and from your Mac in one list, a column in front shows where each comes from. When you do a clip again, the old row turns grey: there is one transcript per clip.
- **Remove from job list…** now asks in one window whether the data on this Mac can go too. ⌫ removes just the row right away, **⌘⌫** opens the window with that box ticked. Translations now really go along.
- **Transcribing again** removes an old translation you had not worked on yet. What you approved, typed or saved stays.
- **No more doubled short sentences** in a clip that changes language.
- **AI suggestions** no longer shorten a subtitle in a way that breaks the sentence in the next one.
- Long clips finish faster after transcribing, and with no jobs or the window out of sight the app does next to nothing.
- When logging out cannot remove the login from the keychain, the app now says so.

## Good to know
- FFmpeg 9.1 and PyObjC 13 are new in this version, so it comes as a full update.
- The app no longer needs any exception to the security of macOS.

# 0.14.0

Translating in Refine: a transcript of its own per language, with proposals from a language model on your Mac for you to check. Plus AI suggestions for subtitles that are too fast, subtitles per language and an overview of the keyboard shortcuts.<!-- github --> This is a full release: apps on 0.12.0 or later install it from the app (**Install** in the update bar, or **Local Transcribe › Check for Updates…**). Older apps take the `.dmg` below.<!-- /github -->

## New
- **+ Translation in Refine.** Pick a language and the app makes a version of the transcript in that language. What was already said in that language stays as it is; the rest gets a proposal from the language model. A bilingual clip becomes one complete Dutch and, if you want, one complete English transcript.
- **Translate both ways.** For a bilingual clip, + Translation offers both ways (the default) or one language. Both ways gives two complete transcripts: what was said in English becomes Dutch, and the other way round. The Translation tab then has a column per language, the language of the clip on the left.
- **Translation tab.** For one direction the spoken text on the left, the translation on the right. A proposal is slanted until you approve it: one click on the proposal approves it, double-click or Enter to edit first, **⌘Enter** approves and moves to the next, **V** and **⇧V** walk the proposals, **Tab** goes to the same block in the transcript. Labels show where the spoken block changed later, where a name from the names list is missing and what the model did not translate.
- **A track per language on the timeline**: when you translate into a language that is also spoken, the spoken part and the translation share one track, the translation hatched until you approve it. An eye in front chooses what is on screen. Proposals appear one by one while the model works, with the progress above the list. In the Transcript tab you choose at the top which language you see.
- **A file per language.** Save puts every language in a transcript of its own: next to the media `clip.transcript.en.json` and for Premiere `clip.premiere.en.json`, in Iconik a transcript per language.
- **Subtitles per language.** **+ Subtitles** now also asks for the language: as spoken, or a translated version. Every language has its own subtitles and file (`clip.en.srt` next to `clip.srt`); ≡ switches between the languages.
- **You choose the model when you turn it on.** Recommended is Qwen 3.5 4B (by Alibaba, Apache 2.0 license): it is downloaded once (3 GB) and then runs on your Mac, without the internet. With 24 GB of memory or more you can choose Qwen 3.5 9B (6 GB): better translations, almost twice as slow. The app warns when your Mac has less. Translating is off until you turn it on in Refine under **+ Translation**, and never runs at the same time as a transcription. When you turn it off in Settings, the app asks whether the downloaded models can go too; a model you no longer use can be removed there as well.
- **AI suggestions** for subtitles that are too fast, with a button in the bar above the list. First the app divides the words better over the subtitles around it, without changing a word and never across a pause, another speaker or your own changes. Then a subtitle starts earlier when there is silence before the sentence (at most a second). What is still too fast then gets a shorter version from the language model as a proposal, slanted under the subtitle: click to use it, × to leave it out, ⌘Z puts it back. Only proposals that fit and add nothing made up are shown. What such a proposal leaves out is struck through. A changed subtitle gets a label (**divided again**, **starts earlier** or **shortened**): a click shows how it was, with a button to put it back. The labels go when you save. For one subtitle: right-click › Make shorter.
- **Make the text panel wider or narrower** by dragging the edge between the video and the text; Refine remembers the width, a double-click puts it back.
- **Help › Keyboard Shortcuts…** (⌥⌘K) opens an overview of all shortcuts in Settings.
- **Uninstall Local Transcribe…** in the app menu cleans up properly: the models, the settings and the login too, as you choose. Your transcripts and word lists stay unless you tick them yourself; then they move to the Trash.

## Improved
- **The timeline in Refine moves along** with the text you choose, until the whole block is in view, also after you moved the timeline yourself.
- **No more stretches of text that silently drop out.** Whisper sometimes closes a 30-second stretch too early and skips the rest of it, especially with another language or a heavy accent. The app now reads such a gap with sound once more and puts what was said in its place.

## Good to know
- This version adds a part for the language model (mlx-lm), so it comes as a full update.
- Translations are proposals: always check them. Jargon and short loose sentences in particular sometimes go wrong. About Local Transcribe now also says that AI models make mistakes and that there is no guarantee.

# 0.13.0

Better transcripts: language per sentence, fewer things Whisper makes up, and a names list so names are spelled right. Plus a Help menu with the renewed guide.<!-- github --> This is a full release: apps on 0.12.0 install it from the app (**Install** in the update bar, or **Local Transcribe › Check for Updates…**). Older apps take the `.dmg` below.<!-- /github -->

## New
- **Language per sentence.** When someone speaks a stretch of English in a Dutch clip, it stays English, instead of Whisper translating it into (poor) Dutch. Every sentence gets the language of its own audio, chosen from **Settings › Transcription › Expected languages** (Dutch and English by default). A lone "yeah" or a short doubtful case does not switch: the app only switches on enough certain speech.
- **Refine: a lane per language.** When a transcript has more than one language, the text on the timeline sits on a lane of its own per language. The file you save stays one transcript.
- **Names list** in **Settings › Words**: names of people, brands and places as they should be spelled. When Whisper hears something that looks like one, it does only that sentence again with those names added, and keeps the new version only if the name is then spelled right. Import and export as CSV (name and note); the list shares the folder of the correction list.
- **Help › Local Transcribe Help** (Cmd+?) opens the guide in your browser, in the language of the app. The guide is renewed: contents and search on the left, new screenshots in light and dark, and a chapter on which languages are tested. The About window links to it too.

## Improved
- Whisper sometimes keeps repeating one sentence, mostly over music. The app now does such a stretch once more, and if it still repeats, leaves it out. Text in another script (for example Chinese characters in a Dutch transcript) is left out too.
- Compounds with a hyphen that Whisper splits ("IP -adres") are one word again ("IP-adres").
- The menu bar menu follows a language change right away, without a restart.
- The update bar calls the app by its current name.
- All components updated to their newest minor versions, and an extra safety check in the local receiver.

# 0.12.0

A new icon, updates of the whole app from inside the app, and if you like, updates that install themselves.<!-- github --> This is a full release: install the `.dmg` below. From 0.12 on the app updates itself, also for full releases.<!-- /github -->

## New
- Full updates now install from inside the app. **Install** in the update bar, or **Local Transcribe › Check for Updates…**, shows what is new, downloads the update (often only the changed part, a few hundred KB instead of the whole app), checks its signature, replaces the app and starts it again. Updates are signed with a key of our own, on top of Apple's notarization.
- **Settings › General › Install updates automatically** (off by default). The app then installs an update by itself as soon as no job is running and the queue is empty, and starts again. The checkbox in the update window is the same setting.
- A new app icon. On macOS 26 and later it follows the system look (Liquid Glass), also in dark and tinted mode.

## Changed
- The main window has no bar of its own at the top any more: the settings gear is next to **Clear finished**, and when you are not logged in to Iconik the status strip at the bottom says so.
- With no jobs the drop area fills the whole window, with the same margin all around.

## Good to know
- This version still comes through the `.dmg`. From the next version on, updates go through the app itself.

# 0.11.0

AV1 video now plays in Refine, P2 cards and Avid MediaFiles are transcribed as one recording, and the app tells you what is new after an update.<!-- github --> This is a full release: install the `.dmg` below, a code update cannot carry the new ffmpeg.<!-- /github -->

## New
- AV1 video (for example downloads from YouTube) now plays in Refine.
- P2 cards and Avid MediaFiles (OP-Atom): the picture file and its separate audio files are transcribed as one recording. The transcript goes next to the picture file. Experimental: tested with files made for the purpose, not yet with a real P2 card or Avid folder. Willing to share a test clip? The address is under **Local Transcribe › About Local Transcribe**.
- After an update the app shows once what is new. **Local Transcribe › What's New…** shows it again, and the About window links to all release notes.

# 0.10.0

Connect to Iconik with a service account, for organisations where the browser login (single sign-on) gets in the way.<!-- github --> This is a code update: apps on 0.7.1 or newer offer it with one click. Apps on 0.7.0 or older take the `.dmg` below.<!-- /github -->

## Service account
- **Settings › Integrations › Or connect with a service account…** connects an Iconik integration with the App ID and token of an Iconik application of the kind **Service account**, instead of logging in through the browser. The app keeps them in the keychain and only after Iconik accepts them.
- Logging in through the browser with your own account stays the preferred way. With a service account everything the app does happens as the chosen user, with all of that user's rights, so preferably pick a user without admin rights. The token does not expire by itself, and Iconik bills an active token as a power user.
- Switching back is one click: **Disconnect**, then log in through the browser.
- The queue and the buttons work with several Macs as before, also when some use a service account.

## Fixes
- When the storage (ISG) was not mounted at the first job of a new integration, the app gave "No mount point chosen" without ever showing the folder panel. It now asks with its own panel.

## Guides
- A chapter on the service account, with when to use it and how to create the token, in English and Dutch.

Thanks to Joris van Rossum, Video Application Engineer at DPG Media, for suggesting the service account.
