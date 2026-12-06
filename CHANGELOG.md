# Changelog

Changes follow Keep a Changelog and Semantic Versioning. No release has been published.

## [Unreleased]

### Added

- Prompt-free Start Campaign.cmd using the saved campaign and browser, or cache-only mode for a manually configured browser.
- Custom Chromium-compatible executable selection with a Windows file picker and manual path fallback, including failed browser detection.

- Double-click Windows launcher and numbered interactive menu for setup, campaign registration, remembered browser/profile selection, campaign launch and diagnostics.
- Browser --url opens a registered campaign origin after starting the cache through the menu.

- Verified import into the permanent development archive with existing Git history.
- Preserved original inputs outside version control, development requirements, and an implementation audit.
- Project continuation instructions and a roadmap separating imported functionality from untested work.

- Portable Windows Squid 7.8 extraction with a signed-package integrity pin and immutable dependency generations.
- Owned native/Docker lifecycle, independent loopback PAC, health proof and authenticated stop.
- DNS server registry, multiple resource prefixes, typed settings, transactional configuration and rollback.
- Conflict detection, ownership-protected clear, cache-preserving uninstall and pinned-backend verification.
- Browser launch, new-shortcut preview, reversible system PAC, metrics, diagnostics and streamed probes.
- Standalone Windows build/ZIP/checksums, Python packaging, MIT license and CI/build workflows.
- Real native/Docker HTTP tests and headless Chrome/Edge PAC verification; 316 MB synthetic benchmark results.

### Changed

- Documented the next stabilization milestone and the distinction between manual experiment results and CLI validation.

### Fixed

- Browser Cookie requests now permit explicitly public or mandatory-revalidated responses, while retaining Authorization bypass and private/no-store protections.

- Encoded spaces, UTF-8 filenames and punctuation no longer cause Squid asset access denials; ASCII controls and traversal remain blocked.
- Following logs and other read-only commands no longer hold the lifecycle lock or prevent stop/configuration commands.

- Shallow shared defaults, default-port PAC matching, floating images and partial configuration writes.
- Windows cache initialization timing/path handling and long-lived frozen supervisor environment.
- Native dependency publication no longer renames a directory immediately after loading its Cygwin DLLs.
