# Installing unsigned builds

Releases are not yet code-signed, so your OS will warn you the first time.

**macOS** (14.4 Sonoma or later; Apple silicon and Intel builds):

1. Open *Throughline-…-macOS-….dmg* and drag **Throughline** onto
   **Applications**. Eject the disk image.
2. Open Throughline from Applications. macOS says it can't check the app for
   malicious software; choose **Done** (not *Move to Bin*).
3. Open **System Settings → Privacy & Security**, scroll to the message about
   Throughline and choose **Open Anyway**, then confirm with your password or
   Touch ID. On macOS 14 and earlier, right-clicking the app and choosing
   **Open** does the same.

macOS remembers this, so the warning comes back only for a new version. Then
allow the microphone when asked. For hotkeys and key following, also allow
Throughline under Privacy & Security → **Accessibility**; for slide sync, allow
it to control Keynote or PowerPoint under **Automation**.

**Windows:** unzip and run `Throughline.exe`. If SmartScreen appears, choose
**More info** → **Run anyway**.

**Linux:** extract and run `Throughline/Throughline`.

## Signing (for maintainers)

- **macOS:** with an Apple Developer ID certificate, sign the bundle with
  `codesign --deep --force --options runtime --entitlements packaging/entitlements.plist --sign "Developer ID Application: NAME (TEAMID)" dist/Throughline.app`,
  build the DMG with `bash scripts/build_dmg.sh`, then notarize it with
  `xcrun notarytool submit dist/Throughline-*.dmg --keychain-profile PROFILE --wait`
  and `xcrun stapler staple dist/Throughline-*.dmg`.
  The hardened runtime needs the `com.apple.security.device.audio-input` and
  `com.apple.security.automation.apple-events` entitlements.
- **Windows:** sign `Throughline.exe` with an Authenticode certificate:
  `signtool sign /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 /f cert.pfx /p PASSWORD dist\Throughline\Throughline.exe`.
- Store certificates as GitHub Actions secrets and add the steps to
  `.github/workflows/release.yml` after the Build step.
