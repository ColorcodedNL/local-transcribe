# Releasing

Two kinds of release, depending on what changed.

## Code release (most of them)

Changes only in the files listed in `CODE_FILES` in `tools/make_manifest.py` (all in `app/`; that list is the source of truth, `python3 tools/make_manifest.py --list` prints it). A new file in `app/` that the app needs goes into `CODE_FILES` too, or the code update leaves it out.

1. Raise `APP_VERSION` in `app/transcribe.py` and the same `version` in `pyproject.toml` and in the `iconik-transcribe` block of `uv.lock` (a test compares them), and describe the changes in the release notes: a section `# <version>` at the top of both `app/notes.en.md` and `app/notes.nl.md` (same content, English and Dutch). The app shows that section once after an update (What's New), and `tests/test_notes.py` fails while one of the two is missing. You may write the section of the next version before raising `APP_VERSION`. The highlight block at the top of `README.md` only changes when a release changes what it says.
2. Do the checks below.
3. Commit.
4. `bash scripts/build_update.sh` runs all tests first, then makes `dist/code-<version>-shell<N>.zip` and `.sig`. It refuses to build when a test fails, and refuses to sign with a key that does not match `PUBLIC_KEY` in `app/app_shell.py`.
5. `build_update.sh` also writes `dist/notes-<version>.md`, the English section from `app/notes.en.md`; that is the text of the release on GitHub.
6. Build the dmg as well, so new users get the latest from the release page: `RELEASE=1 bash scripts/build_bundle.sh && bash scripts/build_dmg.sh`. `build_bundle.sh` signs with Developer ID (with `RELEASE=1` also with Apple's secure timestamp, which notarization requires); `build_dmg.sh` notarizes the app and the dmg (see Signing and notarization below) and ends with `source=Notarized Developer ID`. Start the app once from `build/` before publishing. The dmg comes out as `dist/Local Transcribe.dmg`; copy it to `dist/Local-Transcribe-<version>.dmg`. (Up to the rename of step 6g it was `Local Transcribe for Iconik.dmg`; the internal name in Application Support, Logs and the keychain stays `Local Transcribe for Iconik`.)
7. `bash scripts/build_appcast.sh` makes the files for full updates through Sparkle in `dist/release-<version>/`: `appcast.xml` and delta updates from up to three earlier versions. The full update is the notarized dmg itself. It signs with the EdDSA key in the keychain and stops when that key does not match `SPARKLE_PUBLIC_KEY` in `scripts/build_bundle.sh`, or when the dmg is not notarized. It keeps the dmgs of earlier versions, their notes and the appcast in `dist/sparkle/`: keep that folder, without it there are no deltas. Every release needs `appcast.xml`, because apps read the one of the newest release (`releases/latest/download/appcast.xml`).
8. `python3 scripts/build_sbom.py` writes `dist/sbom-<version>.cdx.json` (CycloneDX) from the built bundle. Update `docs/SBOM.md` when packages, ffmpeg or the bundled Python changed.
9. `gh release create v<version> --title "<version>" dist/Local-Transcribe-<version>.dmg dist/code-<version>-shell<N>.zip dist/code-<version>-shell<N>.zip.sig dist/sbom-<version>.cdx.json dist/release-<version>/* --notes-file dist/notes-<version>.md`. Keep `--title`: without it GitHub shows the last commit message as the release name. All files go up with the release in this one command: releases are immutable once published, so a forgotten appcast cannot be added afterwards.

The oldest macOS the app runs on is set in one place, `scripts/macos_min.sh`. The build scripts take packages and compile ffmpeg for that version, and `scripts/check_macos.py` stops the build when a part of the bundle needs a newer one. After raising it, rebuild both `build/python` and ffmpeg. The GitHub workflow `macos` builds the same Python on macOS 15 and 26 and runs Whisper and the speaker detection there, whenever the packages or these scripts change; it does not test the signed app or the window.

Installed apps offer the update within six hours, or at the next start.

## Full release

Needed when something outside the code zip changes: the bundled Python or packages, ffmpeg, the models, `scripts/launcher.c`, `app/main.py` or `app/app_shell.py`.

1. Do the steps above and also raise `SHELL_VERSION` in `app/app_shell.py`. Then the code zip is named `code-<version>-shell<N>.zip` and apps with an older shell are offered the dmg instead.
2. Say in the release notes that a code update does not carry packages, so older apps need the dmg.

Apps with a lower shell version get the full update: from 0.12 on, Install in the update bar opens Sparkle, which downloads the delta or the dmg, checks its EdDSA signature, replaces the app and restarts it. Apps before 0.12 have no Sparkle and only see a link to the release page. Raise `SHELL_VERSION` only when you must: every raise sends all users to the dmg.

Shell 5 checks an installed code update again at every start: `app_shell.load_code` verifies the signed zip that `updater.py` keeps next to the unpacked files (`package.zip`, `package.sig`), and the app then runs the code from memory, not from the folder. A code update installed by an older version has no kept zip; a shell 5 app ignores it and offers the update again.

`build_bundle.sh` checks the finished bundle for paths of the machine it is built on and stops when it finds one; `build_ffmpeg.sh` builds with a neutral prefix for the same reason.

## Signing and notarization

The app is signed with a Developer ID Application certificate and notarized by Apple, so Gatekeeper opens it without a warning. Nothing about the account is in the repository: the certificate is found in the keychain, and the Apple ID login is a notarytool keychain profile.

Once per Mac:

1. A Developer ID Application certificate (profile G2 Sub-CA) in the login keychain, made from a certificate signing request in Keychain Access. Without Xcode, also import Apple's intermediate certificate `https://www.apple.com/certificateauthority/DeveloperIDG2CA.cer`. Check with `security find-identity -v -p codesigning`.
2. An app-specific password for the Apple ID of the developer account, stored as a profile: `xcrun notarytool store-credentials "local-transcribe" --apple-id <address> --team-id <team>`. Check with `xcrun notarytool history --keychain-profile "local-transcribe"`.

What the scripts do:

- `build_bundle.sh` signs every Mach-O file in the bundle on its own (found by its first bytes) with the hardened runtime, then the bundle with `scripts/entitlements.plist`. The first time, macOS asks whether `codesign` may use the key: choose Always Allow. Only `RELEASE=1` adds Apple's secure timestamp to every signature: notarization needs it, but fetching it takes minutes and changes nothing in how the app behaves, so test builds leave it out and `build_dmg.sh` refuses to notarize an app without it. `SIGN_IDENTITY` picks a certificate when there are several; `SIGN_IDENTITY=-` forces ad hoc. Without a certificate it signs ad hoc, which runs but cannot be notarized.
- There are no entitlements since 0.15. Until 0.14 there was `allow-unsigned-executable-memory`, for numba, which made machine code at run time for the word timings; numba is no longer in the bundle. After adding a package, run a real job and a translation on the built app: a package that makes machine code stops it at once. Library validation stays on: every library carries the same team.
- `build_dmg.sh` submits the app to Apple, staples the ticket to it (so it opens without a warning even offline), builds the dmg from it, signs, submits and staples the dmg, and asks Gatekeeper with `spctl`. Each submission waits for Apple, usually a few minutes. On a rejection it prints Apple's log. `NOTARIZE=0` skips notarization; `NOTARY_PROFILE` picks another profile.
- Code updates go to Application Support, never into the bundle, so they do not break the signature. Their own Ed25519 check (`app_shell.py`) is what protects them.

Moving from ad hoc to Developer ID changes the app's identity for the keychain: the first start of a Developer ID build may ask once for access to the stored Iconik login. After that the identity stays the same across versions.

## Checks before every release

- Tests: `bash scripts/run_tests.sh`. `build_dmg.sh` and `build_update.sh` run it themselves and refuse to build when a test fails (`SKIP_TESTS=1` only in an emergency). GitHub Actions runs the same tests on every push.
- New behaviour in the window (a link, a button, a route) gets a step in `tests/test_e2e.py`, the browser test against a fake Iconik. The login bug of 0.3.1 to 0.3.4 slipped through because no test clicked the login link.
- Dependencies: `uv export --no-hashes --no-emit-project -o /tmp/req.txt && uvx pip-audit -r /tmp/req.txt --no-deps`, and upgrade what it finds with `uv lock --upgrade-package <name>`. pip-audit only covers PyPI advisories, not the bundled ffmpeg or the OpenSSL in the bundled Python.
- Whisper model: the app downloads `mlx-community/whisper-large-v3-mlx` pinned to the revision in `MODEL_REVISIONS` in `app/whisper_mlx.py` (since 0.4.1). Check for a newer one with `curl -s https://huggingface.co/api/models/mlx-community/whisper-large-v3-mlx | python3 -c "import json,sys; d=json.load(sys.stdin); print(d['sha'], d['lastModified'])"`. If it changed, look at what changed on the model page, test a few known files, then raise the revision in `MODEL_REVISIONS` and in `docs/SBOM.md`.
- certifi: the app uses its own CA list, so a browser blocking a CA does not protect it. After a CA incident, grep `cacert.pem` in the built bundle.
- ffmpeg: compare the bundled version with the newest tag, `git ls-remote --tags --refs https://git.ffmpeg.org/ffmpeg.git 'n9.*' | sed 's|.*refs/tags/||' | sort -V | tail -3`. A newer 9.x means raising `VERSION` and `SHA256` in `scripts/build_ffmpeg.sh`, rebuilding, and a full release. The build only contains what the app uses: a new extension in `base.MEDIA_EXTENSIONS`, a new filter or another output format may need a line in that script.
- dav1d (AV1 decoder inside ffmpeg): compare `DAV1D_VERSION` in `scripts/build_ffmpeg.sh` with the newest release on `https://downloads.videolan.org/pub/videolan/dav1d/`. A newer one means raising `DAV1D_VERSION` and `DAV1D_SHA256` (from the `.sha256` file next to the tarball), rebuilding with `rm -rf build/ffmpeg-out && bash scripts/build_ffmpeg.sh`, updating `docs/SBOM.md` and `docs/THIRD_PARTY_NOTICES.md`, and a full release.
- Sparkle (full updates): compare `VERSION` in `scripts/fetch_sparkle.sh` with the newest release on `https://github.com/sparkle-project/Sparkle/releases`. A newer one means raising `VERSION` and `SHA256` (the sha256 shown next to `Sparkle-<version>.tar.xz` on the release page), updating `docs/SBOM.md` and `docs/THIRD_PARTY_NOTICES.md`, and a full release. `build_bundle.sh` runs `fetch_sparkle.sh` itself.
- Guide: `docs/guide/en.html` and `nl.html` (shared `guide.css` and `guide.js`, screenshots per language in `docs/guide/images/`) are served by GitHub Pages from `docs/` at https://help.colorcoded.nl/guide/; Help › Local Transcribe Help in the app opens it. After changing the app, update both texts; a push to `main` publishes them.
- After building: version and SHELL_VERSION in the bundle, the packages that matter, the dmg checksum, and a quick start of the app from `build/`.

## Tests

`bash scripts/run_tests.sh` runs every `tests/test_*.py`. Once per Mac, for the browser test: `uv run --no-project --with playwright playwright install chromium`. A single test:

```
uv run --no-project --with pynacl --with requests --with numpy --with playwright python -B tests/test_e2e.py
```

`bash tools/sparkle_local_test.sh` tries a full update through Sparkle without publishing anything: it builds the current version and the same code as the next patch version (signed, not notarized), makes an appcast with a delta, serves it on 127.0.0.1 and points the test app at it with `defaults write nl.colorcoded.local-transcribe SUFeedURL …`, which it removes again at the end. It prints the size of the dmgs and the delta.

On a Mac, `uv run tools/local_update_test.py good|syntax|crash` installs a locally signed test update, so you can watch the app pick it, or fall back. `reset` removes installed updates.

## Update key

`tools/sign_update.py keygen` makes the key pair once. Keep the private key in a password manager. The public half is in `app/app_shell.py`. Losing the private key means shipping a new dmg with a new public key. If the private key leaks, do the same, and treat every update signed since as suspect.

Full updates through Sparkle have their own EdDSA key, made once with `build/sparkle/bin/generate_keys` (after `bash scripts/fetch_sparkle.sh`). The private key lives in the login keychain of the Mac that builds releases, with a backup in the password manager (`generate_keys -x <file>` writes it out, `generate_keys -f <file>` puts it back on another Mac). The public half is `SPARKLE_PUBLIC_KEY` in `scripts/build_bundle.sh` and ends up as `SUPublicEDKey` in `Info.plist`. Losing or leaking it has the same consequence as for the code update key: a new dmg with a new key, installed by hand.
