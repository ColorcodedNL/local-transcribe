What is new in each version, in English. The app shows this after an update ("What's new"), and the section of a new
version is also the text of its release on GitHub (scripts/build_update.sh). Keep notes.nl.md the same in Dutch.
Each version starts with a line "# <version>", newest at the top. Under it: plain text, "## Heading" and "- " lines.
Text between <!-- github --> and <!-- /github --> only goes on GitHub, not in the app (for example "take the .dmg below").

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
