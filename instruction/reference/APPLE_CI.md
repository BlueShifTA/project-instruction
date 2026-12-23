# Apple CI: Xcode Cloud

For every project with an iOS or macOS app. Working example: the Voce repository
(`projects/ios/ci_scripts`, `Voce.xctestplan`, `docs/apple_cloud_checklist.html`).

## Who runs what

| Check | Where |
|---|---|
| Unit, UI and on-device model tests, Swift packages, swift-format, archive, TestFlight | Xcode Cloud |
| Backend, Python lint, types, image build | GitHub Actions on Linux |
| Same Linux job when GitHub minutes are used up | self-hosted runner (Orin); no Apple builds there |
| Microphone, Bluetooth, calls, camera, speed | real iPhone |

## Workflows

- "Test": changes to `main` and pull requests that touch the app folder. Auto-cancel on.
- "TestFlight": tags beginning with `v`. The release recipe only pushes the tag.
- Pin a major Xcode version, not "Latest Release".
- At 20 of the 25 hours, set "Test" to manual start. The rest is for releases.
- Create the first workflow in Xcode; later ones also work in App Store Connect.

## Scripts in `ci_scripts` (next to the `.xcodeproj`, executable, no `sudo`)

- `ci_post_clone.sh`: install tools (`brew`), generate the project, set the build number from
  `CI_BUILD_NUMBER`, allow build plugins.
- `ci_pre_xcodebuild.sh`: branch on `CI_XCODEBUILD_ACTION`. `build-for-testing` has the source:
  run swift-format and package tests there. `test-without-building` may not: only prepare the
  simulator (`CI_TEST_DESTINATION_UDID`).
- `ci_post_xcodebuild.sh`: coverage gate. Xcode's own report can leave out local packages; read
  the profile with `llvm-cov`.
- A script needs a repository file during tests: put a symbolic link to it in `ci_scripts`.
- A missing file or permission fails the build. Never print a warning and pass.
- Test the scripts with fake `xcrun` and `swift` commands in the normal test suite.

## Time limits

Put time limits per test in a `.xctestplan`. Command-line flags do not reach Xcode Cloud, and a
hung test uses up hours.
