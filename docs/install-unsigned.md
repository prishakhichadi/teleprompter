# Installing unsigned builds

Releases are not yet code-signed, so your OS will warn you the first time.

**macOS** (14.4 Sonoma or later, on Apple silicon):

1. Open *Throughline-…-macOS-….dmg* and drag **Throughline** onto
   **Applications**. Eject the disk image.
2. Open Throughline from Applications. macOS says it can't check the app for
   malicious software; choose **Done** (not *Move to Bin*).
3. Open **System Settings → Privacy & Security**, scroll to the message about
   Throughline and choose **Open Anyway**, then confirm with your password or
   Touch ID. On macOS 14 and earlier, right-clicking the app and choosing
   **Open** does the same.

macOS remembers this, so the warning comes back only for a new version. Then
allow the microphone when asked. The first time you present with Keynote or
PowerPoint playing, macOS asks whether Throughline may control it: choose
**Allow** so the overlay follows your slides. (If you chose Don't Allow, the
Live page says so; turn it on under Privacy & Security → **Automation**.) For
global hotkeys and key following, also allow Throughline under Privacy &
Security → **Accessibility**.

Because the app isn't signed, macOS treats each new version as a different app:
after updating, it may ask for these permissions again, and an Accessibility
switch left on from the old version can stop working until you turn it off and
on again.

**Windows** (10 or 11, 64-bit):

1. Run *Throughline-Windows-Setup.exe*. If SmartScreen says "Windows protected
   your PC", choose **More info** → **Run anyway**. This appears because the
   installer isn't signed yet.
2. The installer needs no administrator rights: it installs for you only, adds
   Throughline to the Start menu, and can add a desktop shortcut.
3. Open Throughline and allow the microphone if Windows asks. If it doesn't
   hear you, turn on **Settings → Privacy & security → Microphone → Let
   desktop apps access your microphone**.

Slide sync with PowerPoint needs no extra permission on Windows. To remove
Throughline, use **Settings → Apps → Installed apps**; this deletes the
downloaded speech models but keeps your settings, decks and reports.

**Linux:** extract and run `Throughline/Throughline`.

## Signing (for maintainers)

- **macOS:** with an Apple Developer ID certificate, sign the bundle with
  `codesign --deep --force --options runtime --entitlements packaging/entitlements.plist --sign "Developer ID Application: NAME (TEAMID)" dist/Throughline.app`,
  build the DMG with `bash scripts/build_dmg.sh`, then notarize it with
  `xcrun notarytool submit dist/Throughline-*.dmg --keychain-profile PROFILE --wait`
  and `xcrun stapler staple dist/Throughline-*.dmg`.
  The hardened runtime needs the `com.apple.security.device.audio-input` and
  `com.apple.security.automation.apple-events` entitlements.
- **Windows:** sign `Throughline.exe` with an Authenticode certificate before
  building the installer, then sign the installer too:
  `signtool sign /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 /f cert.pfx /p PASSWORD dist\Throughline\Throughline.exe`
  (and the same for `dist\Throughline-Windows-Setup.exe` after
  `bash scripts/build_windows_installer.sh`).
- Store certificates as GitHub Actions secrets and add the steps to
  `.github/workflows/release.yml` after the Build step.
