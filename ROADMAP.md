# Roadmap

Statuses: Planned, In Progress, Blocked, Done. Historical milestone IDs from the supplied archive are preserved below. "Done" for R01 covers only its original unit-tested generation scope, not the expanded target requirements.

## Imported milestones

- R00: Repository and scope — Done
- R01: CLI, configuration and generation — Done (unit tested)
- R02: Docker backend - Done for isolated Windows Docker Desktop integration; hosted CI not run
- R03: Native Windows backend - Done as a portable user-session backend
- R04: Browser configuration automation - Implemented; Vivaldi/PWA manual validation pending
- R05: Windows executable and release - Local development artifact verified; stable release validation pending

## Continuation milestones

### A00 — Permanent workspace and baseline audit

- Status: Done.
- Objective: replace the canceled prototype with the supplied implementation.
- Requirements: safe extraction, unchanged Git history, original retention, baseline tests and a current-state audit.
- Acceptance criteria: ZIP integrity and extraction verified; git fsck passes; existing tests pass; no existing cache installation modified; documentation committed.
- Dependencies: supplied archive.
- Evidence: docs/development/import-audit.md; 5 unit tests passed on Windows.
- Commit: chore: register imported project in archive.

### R01-H — CLI and configuration hardening

- Status: Done.
- Objective: make generated configuration updates safe before expanding the backends.
- Requirements: independent defaults, strict schema/URL validation, transactional generation and rollback, port conflicts and ownership detection, consistent PAC/Squid rules, verified pinned images.
- Acceptance criteria: regression tests cover invalid input, failed writes, equivalent default-port URLs, repeated operations and conflicts; the experiment remains untouched.
- Dependencies: A00.
- Implementation: validated registry, transactional generations, rollback, writer/lifecycle locks, ownership and conflicts, consistent PAC/Squid policies and digest-pinned Docker image verified.
- Commit: f249c8e plus feat(native): add isolated cache lifecycle and management.

### R03-N — Native Windows research and implementation

- Status: Done.
- Objective: support Windows users without Docker or WSL.
- Requirements: verified Squid 7.8 MSI, SHA-256 and vendor signature; passive extraction, Windows path/runtime prerequisites, cache initialization and owned process lifecycle.
- Design adaptation: use a portable user-session supervisor instead of the vendor global service wrapper. No privileged installation or automatic startup; rationale in native-windows.md.
- Acceptance criteria: isolated Windows startup, cache revalidation/persistence and stop verified; standalone PATH-restricted flow, update, clear and cache-preserving uninstall passed; no privileged installation.
- Dependencies: R01-H.
- Evidence: tests/integration/test_native_protocol.py, test_frozen.py and docs/development/native-windows.md.
- Commit: feat(native): add isolated cache lifecycle and management.

### R04-P — PAC and browser automation

- Status: In Progress.
- Objective: remove the native backend's Nginx requirement and simplify browser setup.
- Requirements: loopback-only PAC HTTP server, exact routing, health checks, process-reuse guidance, authorized browser/system changes with backup and restoration.
- Acceptance criteria: unrelated traffic stays direct; fallback works; Chromium/PWA behavior verified; user settings preserved.
- Dependencies: R01-H and native backend integration for end-to-end acceptance.
- Implemented: loopback-only PAC, HMAC-authenticated health, token-protected stop, JavaScript routing, isolated browser launches, optional new shortcuts, and preview/backup/restore for system PAC.
- Verified: Chrome and Edge headless PAC cache use; registry changes tested with mocks only.
- Remaining: manual Vivaldi, installed PWA and effective system-PAC validation. Existing profiles/settings were not changed.

### R05-U — Diagnostics, distribution and release readiness

- Status: In Progress.
- Objective: provide safe diagnostics and a standalone Windows executable.
- Requirements: reliable statistics, doctor, safe update/uninstall, packaging metadata, license decision, redistribution review, Windows build CI and SHA-256 artifacts.
- Acceptance criteria: a clean Windows system can install, configure and use the cache without Python/Docker/WSL or manual configuration; results verified; external publication separately authorized.
- Dependencies: R03-N, R04-P and controlled HTTP caching integration tests.
- Implemented: privacy-conscious metrics, streamed asset probes, diagnostics, ownership-safe clear/uninstall, pinned-backend verification, MIT (user-confirmed 2026-12-06), Python packaging, standalone Windows EXE/ZIP and SHA-256, CI/build workflows.
- Verified: EXE installs/downloads native Squid, caches/revalidates, restarts, reports statistics, updates/clears and uninstalls while Python/Docker are absent from PATH.
- Remaining: clean Windows VM validation, real Foundry gameplay, Vivaldi/PWA checks and release review. No stable 0.1.0 tag or external release. Automatic CLI binary replacement and cross-version cache migration use documented manual paths.

## Verification ledger - 2026-12-06

- Windows unit/configuration/PAC/browser-mock suite: 45 passed, including actual PAC JavaScript execution.
- Linux Python 3.12 container suite: 44 passed, 1 JavaScript test skipped because Node was absent.
- Native protocol suite: 17 passed with large-file mode, browser test skipped; separate Chrome and Edge headless runs passed. Later lifecycle/HMAC regression: 16 passed, 2 opt-in cases skipped.
- Docker protocol suite: 16 passed, large-file/browser opt-ins skipped.
- Frozen executable acceptance with no Python/Docker on PATH: passed, including actual HTTPS dependency download, persistent revalidation, restart, update, clear and uninstall.
- 316294591-byte controlled benchmark at 6.5 Mbps: 389.279442 s first transfer, 7.996998 s revalidated transfer; upstream body sent exactly once.
- Ruff checks/format and Python wheel/sdist builds passed locally. Hosted GitHub Actions were configured, not executed.
- See docs/development/verification.md for final artifact and scope checks.

## Compatibility fix - 0.1.0.dev2

- Encoded asset names: fixed and verified on native/Docker engines; an actual user-provided visible Foundry asset passed a 1 KiB range probe after the native configuration update.
- Log-follow lifecycle locking: fixed with a regression test; read-only commands do not hold the operation lock.
- Full cached transfer in the user's real game remains to be checked after the asset finishes downloading.

## Browser Cookie fix - 0.1.0.dev3

- A live Vivaldi request was confirmed to use PAC and carry Cookie without Authorization; the blanket Cookie bypass caused full repeated transfers.
- Response-aware store/reuse gates now permit public or unqualified no-cache responses and conservatively reject quoted Cache-Control for Cookie requests. Origin revalidation, Vary, private/no-store and Authorization bypass remain enforced.
- Verified: 46 unit/PAC tests; native and Docker protocol suites each passed 21 tests with 2 opt-in skips. Tests cover session changes, revocation, public reuse, private/no-store, qualified no-cache and rejection of an anonymous fresh entry for a Cookie request.
- Live Vivaldi/PWA cache reuse verified after a complete browser restart: two 45170748-byte responses reported foundry-cache;hit;detail=match in 1.23 s and 1.31 s. This verifies the reported asset, not all gameplay or system PAC settings.

## Interactive launcher - 0.1.0.dev4

- Implemented a double-click Foundry Cache.cmd launcher and menu with first setup, campaign registration/selection, remembered browser/profile, launch, diagnostics, statistics, settings, stop and logs.
- All configuration/lifecycle work uses existing CLI locks and validation. Prompts never hold the operation lock; declining a requested stop preserves running configuration. Exiting the menu leaves a running cache available.
- Verified: 56 unit/PAC/menu tests; native protocol suite 21 passed with 2 opt-in skips; frozen acceptance passed including .cmd invocation, interactive installation/registration and menu diagnostics without Python/Docker on PATH. The interactive installation check reused an already verified dependency payload in an independent installation; downloading remains handled by the existing installer.
- Browser URL/profile argument construction and unregistered-origin rejection were checked with mocks. Actual browser interaction through the new menu is not claimed as a new manual gameplay test.
- Packaged launcher and EXE included in the Windows ZIP; checksums and archive integrity checked. No external publication.

## Browser fallback and quick launch - 0.1.0.dev5

- Added Start Campaign.cmd / quickstart: no prompts, uses the saved registered campaign and browser or explicit cache-only mode. Missing setup fails with guidance; multiple campaigns require a previous selection.
- Added Other Chromium browser with a Windows .exe picker and manual absolute-path fallback. Non-detected named browsers offer this fallback. Paths are validated, saved, and passed as separate subprocess arguments; custom binaries get separate owned profile directories.
- Added cache-only selection: show a PAC flag for the user's own shortcut and start only the cache. The initial PAC flag change still requires a complete browser relaunch; daily cache-only starts do not launch or restart a browser.
- Verified: 64 unit/PAC/browser/menu tests, Ruff lint/format, and full frozen acceptance including menu setup, both .cmd launchers, stopping then prompt-free cache-only start, and lifecycle/cache checks without Python/Docker on PATH. File-picker cancellation/failure and custom launch arguments were mocked; the Windows Forms dialog component was instantiated without showing UI. No arbitrary third-party browser compatibility or new gameplay test is claimed.
