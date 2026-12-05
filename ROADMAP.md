# Roadmap

Statuses: Planned, In Progress, Blocked, Done. Historical milestone IDs from the supplied archive are preserved below. "Done" for R01 covers only its original unit-tested generation scope, not the expanded target requirements.

## Imported milestones

- R00: Repository and scope — Done
- R01: CLI, configuration and generation — Done (unit tested)
- R02: Docker backend — Implemented; Windows integration pending
- R03: Native Windows backend — Planned; validate installer, service and paths
- R04: Browser configuration automation — Planned; explicit opt-in
- R05: Windows executable and release — Planned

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

- Status: In Progress.
- Objective: make generated configuration updates safe before expanding the backends.
- Requirements: independent defaults, strict schema/URL validation, transactional generation and rollback, port conflicts and ownership detection, consistent PAC/Squid rules, verified pinned images.
- Acceptance criteria: regression tests cover invalid input, failed writes, equivalent default-port URLs, repeated operations and conflicts; the experiment remains untouched.
- Dependencies: A00.
- Implementation: validated registries, consistent generation and atomic pointer storage implemented; lifecycle integration and regression verification underway.

### R03-N — Native Windows research and implementation

- Status: Planned.
- Objective: support Windows users without Docker or WSL.
- Requirements: verify maintained Squid distributions, download integrity, licensing, paths, initialization and service behavior; provide a manual dependency path if automatic installation is unreliable.
- Acceptance criteria: isolated Windows lifecycle and persistent caching verified; owned-resource-only uninstall; no unapproved privileged installation.
- Dependencies: R01-H.
- Implementation/commit: not started.

### R04-P — PAC and browser automation

- Status: Planned.
- Objective: remove the native backend's Nginx requirement and simplify browser setup.
- Requirements: loopback-only PAC HTTP server, exact routing, health checks, process-reuse guidance, authorized browser/system changes with backup and restoration.
- Acceptance criteria: unrelated traffic stays direct; fallback works; Chromium/PWA behavior verified; user settings preserved.
- Dependencies: R01-H and native backend integration for end-to-end acceptance.
- Implementation/commit: not started.

### R05-U — Diagnostics, distribution and release readiness

- Status: Planned.
- Objective: provide safe diagnostics and a standalone Windows executable.
- Requirements: reliable statistics, doctor, safe update/uninstall, packaging metadata, license decision, redistribution review, Windows build CI and SHA-256 artifacts.
- Acceptance criteria: a clean Windows system can install, configure and use the cache without Python/Docker/WSL or manual configuration; results verified; external publication separately authorized.
- Dependencies: R03-N, R04-P and controlled HTTP caching integration tests.
- Implementation/commit: not started.
