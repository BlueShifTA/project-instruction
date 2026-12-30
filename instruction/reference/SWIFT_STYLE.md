# Swift Style (iOS / macOS apps)

Rules for Swift code in projects built from this template. Enforced parts are marked **(hook)** or **(compiler)**; the rest is checked in review. The same principles as the Python side apply: TDD, SOLID, functional tests only, simplicity first, no fabricated APIs.

Baseline: Swift 6.2+, Xcode 26+, iOS 26+ (raise or lower per project, never below what the APIs you use need).

Sources: [Swift API Design Guidelines](https://www.swift.org/documentation/api-design-guidelines/), Swift Evolution SE-0466 (default actor isolation), SE-0461 (nonisolated async runs on the caller), [swift-format](https://github.com/swiftlang/swift-format), [Swift Testing](https://github.com/swiftlang/swift-testing).

---

## 1. Tooling and gates

| Gate | Tool | Where |
|---|---|---|
| Format | `swift format format --in-place` (ships with the toolchain, nothing to install) | pre-commit **(hook)** |
| Lint | `swift format lint --strict`, config `.swift-format` at repo root | pre-commit **(hook)** |
| Bans | `devops/check_swift_bans.py` (print, ObservableObject, @Published, DispatchQueue, @unchecked Sendable, NavigationView, XCTAssert in unit tests) | pre-commit **(hook)** |
| Compiler | Swift 6 language mode, complete concurrency checking, warnings as errors | build settings **(compiler)** |
| Tests | `swift test` (packages), `xcodebuild test` (app + UI tests) | `just test`, CI |

`.swift-format` (repo root): 4-space indent, 120 columns, plus `NeverForceUnwrap`, `NeverUseForceTry`, `NeverUseImplicitlyUnwrappedOptionals`, `UseEarlyExits`, `OmitExplicitReturns` switched on. Change the file, not individual call sites.

SwiftLint is not part of the stack. Add it only when a needed rule exists there and not in swift-format or the ban script; record the reason in the project's decisions log.

Never bypass the hooks (`--no-verify`, `SKIP=`). A false positive is fixed in the checker, with a test.

### Build settings (every target)

```yaml
# XcodeGen project.yml (settings.base)
SWIFT_VERSION: "6.0"
SWIFT_STRICT_CONCURRENCY: complete
SWIFT_TREAT_WARNINGS_AS_ERRORS: YES
GCC_TREAT_WARNINGS_AS_ERRORS: YES
ENABLE_USER_SCRIPT_SANDBOXING: YES
SWIFT_APPROACHABLE_CONCURRENCY: YES        # SE-0461: nonisolated async runs on the caller's actor
SWIFT_DEFAULT_ACTOR_ISOLATION: MainActor   # app target only (SE-0466); packages keep nonisolated
```

Packages (`Package.swift`): `swift-tools-version: 6.2`, `swiftLanguageModes: [.v6]`, `.unsafeFlags` never; turn on the same upcoming features per target with `swiftSettings: [.enableUpcomingFeature("NonisolatedNonsendingByDefault")]` when the package has async code.

Verify the two concurrency settings together in a small test before relying on them; the interaction changed between Xcode 26 betas.

### Project file

- Generate the Xcode project with XcodeGen from `project.yml`; commit both (`project.yml` is the source, the `.xcodeproj` is for Xcode Cloud and GUI users). Never hand-edit `project.pbxproj`.
- One `justfile` entry point: `gen`, `test`, `ui`, `lint`, `format`, `check`.
- Dependencies through SwiftPM only (no CocoaPods, no Carthage). Pin exact versions; every new dependency needs a line in the decisions log saying why the standard library or an Apple framework is not enough.

---

## 2. Architecture

Same layering as the Python template, mapped to Swift modules:

| Layer | Swift home | Rules |
|---|---|---|
| Domain + pure rules | `Packages/<App>Core` | Value types, pure functions. Imports only Foundation. No UI, no I/O, no singletons. 95 %+ coverage. |
| Services (use cases, I/O) | `Packages/<App>Services` | One `protocol` per capability (`Recording`, `Transcribing`, `EntryStore`, `APIClient`), a live implementation and a fake. 85 %+ coverage. |
| UI | app target `<App>/` | SwiftUI views and `@Observable` view models. No business rules; calls services. |
| Composition root | `<App>/AppServices.swift` | The one place concretions are created and injected (DIP). Tests and previews inject fakes here. |

- Dependencies point inward: UI → Services → Core. Core never imports Services or SwiftUI.
- Interfaces are `protocol`s, injected through initialisers. No service locators, no global mutable singletons. Apple singletons (`FileManager.default`, `URLSession.shared`) are wrapped behind a protocol at the service edge.
- Generated code (OpenAPI client via `swift-openapi-generator`) lives in its own target and is never hand-edited. Regenerate after every API change, same rule as Orval on the web side.

---

## 3. Language rules

### Naming and API design

- Follow the Swift API Design Guidelines: clarity at the point of use, `lowerCamelCase` members, `UpperCamelCase` types, no abbreviations, Boolean names read as assertions (`isEmpty`, `hasEntries`).
- Name by role, not type (`let greeting`, not `let string`).
- Argument labels make call sites read as phrases: `entries(on: day)`, `move(_:to:)`.
- Acronyms keep one case: `url`, `apiClient`, `URLSession`.

### Types and access

- `struct` and `enum` by default; `final class` only for identity or reference semantics; `actor` for shared mutable state.
- Every class is `final` unless designed for subclassing.
- Least access: `private` by default, `internal` when the module needs it, `public` only in package APIs. File-scoped helpers are `private`.
- Model closed sets as `enum`s with associated values; no stringly-typed states.
- Avoid default arguments in your own APIs (same rule as Python); explicit beats implicit. Exception: SwiftUI modifiers and documented library-style APIs.

### Optionals and errors

- No force unwrap, no `try!`, no implicitly unwrapped optionals **(hook: swift-format)**. Use `guard let`, `if let`, `??` with a real default, or throw.
- `fatalError` / `preconditionFailure` only for programmer errors that tests prove unreachable; never for user input, network or disk.
- Errors are typed: one `enum` per service (`TranscriberError`), conforming to `Error` and `Sendable`. Use typed throws (`throws(TranscriberError)`) at service boundaries where the set is closed.
- Never swallow errors: no empty `catch {}`; catch the specific case, log, and surface a user-facing state.

### Concurrency

- `async`/`await`, `Task`, `TaskGroup`, `actor`. No `DispatchQueue`, no completion handlers in new code **(hook)**, no `Thread.sleep` (use `Task.sleep(for:)`).
- UI code is on the main actor (app target default isolation). CPU-heavy work moves off it with `@concurrent` functions or an `actor`, never by blocking the main thread.
- Every type that crosses actors is `Sendable` by construction. `@unchecked Sendable` is banned **(hook)**; `nonisolated(unsafe)` needs a comment with the proof and a review.
- Cancellation: long work checks `Task.isCancelled` / `try Task.checkCancellation()`; SwiftUI work starts in `.task {}` so it cancels with the view.
- Inject time: services take a `Clock` (`any Clock<Duration>`) so tests run instantly.

### Logging

- `Logger` from OSLog, one per type: `Logger(subsystem: Bundle.main.bundleIdentifier ?? "app", category: "Recorder")`. `print` is banned **(hook)**.
- Never log personal data; mark interpolations `privacy: .private` unless the value is safe (`\(count, privacy: .public)`).

---

## 4. SwiftUI rules

- State: `@State` for view-owned values and owned `@Observable` models; `@Bindable` to bind into an observable; `@Environment` for app-wide services. `ObservableObject` / `@Published` / `@StateObject` / `@ObservedObject` are banned in new code **(hook)**.
- Navigation: `NavigationStack` with typed paths or one app `Router`; `NavigationView` is banned **(hook)**.
- Views are small and declarative: no networking, no persistence, no date math in `body`. Push it to a view model or service and test it there.
- No `onAppear` for data loading; use `.task {}` (cancels with the view).
- Long-running work never blocks a screen: each waiting part shows its own loading state; the rest stays interactive.
- Design tokens (colours, fonts, spacing) live in one file; no literal colours or font sizes in views.
- Every interactive control has an accessibility label; layouts work at the largest Dynamic Type size; support Reduce Motion.
- Strings go through the String Catalog (`.xcstrings`); no concatenated user-facing sentences.
- Every screen has a `#Preview` with fake services from the composition root.

---

## 5. Persistence, security, privacy

- Local data: SwiftData (or GRDB when SwiftData cannot express the query; record the decision). Model types stay in Services; Core gets plain value types.
- Secrets and tokens: Keychain only. Never `UserDefaults`, never files, never logs. No secrets in the repo or in `Info.plist`; build-time config through `.xcconfig` files that are git-ignored, with a committed `.xcconfig.example`.
- Network: HTTPS only (ATS on, no exceptions). Validate every server response against the generated types.
- Files the user would not expect in a backup are marked `isExcludedFromBackup`.
- Ship a `PrivacyInfo.xcprivacy`; declare required-reason APIs; no third-party analytics or tracking SDKs.

---

## 6. Testing

- Unit and integration tests: **Swift Testing** (`import Testing`, `@Test`, `#expect`, `#require`, `@Suite`). XCTest assertions in unit tests are banned **(hook)**. UI tests and performance metrics stay on XCTest (`XCUIApplication`, `XCTMetric`), in a `*UITests` target.
- Same functional-only rule as `REFACTOR_AND_TESTING.md`: test through the public API and assert observable behaviour. No tests that only check a type exists or a protocol conforms.
- Error paths and edge cases first, happy path second, regression test for every bug.
- Parameterised tests (`@Test(arguments:)`) for tables of inputs with the same expectation.
- Swift Testing runs in parallel: no shared mutable state between tests; each test builds its own fakes. Use `.serialized` only with a comment saying what is shared.
- Fakes over mocks: a fake implements the protocol with real in-memory behaviour (`InMemoryEntryStore`). No mocking frameworks.
- Inject clocks, UUID generators and locale; never `sleep` in tests.
- UI tests: one test per user path, launched with fakes through a launch argument read only by the composition root.
- Coverage: Core 95 %+, Services 85 %+, overall floor 80 % (same as the Python side). Measure with `swift test --enable-code-coverage` / `xcodebuild -enableCodeCoverage YES`.

---

## 7. Do not

- Bypass hooks or turn off warnings-as-errors to get a build through.
- Hand-edit `project.pbxproj` or generated clients.
- Use `print`, `DispatchQueue`, `ObservableObject`, `NavigationView`, force unwrap, `try!`, `@unchecked Sendable`.
- Put business rules in SwiftUI views.
- Add a dependency without a decisions-log entry.
- Store tokens anywhere but the Keychain; log personal data.
- Claim a UI change works without running it in the simulator (and on a device when it touches the mic, camera, sensors or performance).
