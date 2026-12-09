# Installing unsigned builds

Releases are not yet code-signed, so your OS will warn you the first time.

**macOS:** unzip, drag *Throughline.app* to Applications, then right-click it →
**Open** → **Open**. (Or: System Settings → Privacy & Security → "Open Anyway".)
Allow the microphone when asked; for hotkeys and key following also allow it
under Privacy & Security → **Accessibility**; for slide sync allow it to control
Keynote/PowerPoint under **Automation**.

**Windows:** unzip and run `Throughline.exe`. If SmartScreen appears, choose
**More info** → **Run anyway**.

**Linux:** extract and run `Throughline/Throughline`.

## Signing (for maintainers)

- **macOS:** with an Apple Developer ID certificate, sign the bundle with
  `codesign --deep --force --options runtime --entitlements packaging/entitlements.plist --sign "Developer ID Application: NAME (TEAMID)" dist/Throughline.app`,
  then notarize with `xcrun notarytool submit Throughline.zip --keychain-profile PROFILE --wait`
  and `xcrun stapler staple dist/Throughline.app`.
  The hardened runtime needs the `com.apple.security.device.audio-input` and
  `com.apple.security.automation.apple-events` entitlements.
- **Windows:** sign `Throughline.exe` with an Authenticode certificate:
  `signtool sign /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 /f cert.pfx /p PASSWORD dist\Throughline\Throughline.exe`.
- Store certificates as GitHub Actions secrets and add the steps to
  `.github/workflows/release.yml` after the Build step.
