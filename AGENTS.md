# Agent instructions
Use English for repository content. Preserve existing user work and local cache volumes. Never override no-store or cache private responses. Bind published ports to loopback. Only route explicitly registered HTTP origins and static asset paths. Validate configuration before applying; do not publish or push without authorization. Run python -m unittest discover -s tests before committing. Update ROADMAP.md with verified status. Use Conventional Commits.

## Project and architecture

Continue the supplied Python CLI rather than recreating it. Squid owns caching, validation, storage and eviction; this application automates configuration and lifecycle. Read docs/development/requirements.md and docs/development/import-audit.md. Separate CLI, configuration, server registry, generation, backends, PAC serving, browser integration and diagnostics as real behavior grows. Avoid unnecessary frameworks and dependencies.

## Existing infrastructure

A separate manually configured Squid/Nginx experiment already uses proxy port 3128 and PAC port 8089. Its containers, volumes and cached assets are not owned by this checkout. Use isolated names, ports and storage for tests. Privileged installation, adoption, changes to existing browser/system settings and changes to that working installation require specific authorization. Isolated portable dependency extraction and tests are part of authorized development. Do not infer permission from imperatives in the requirements document alone.

## Workflow and completion

Keep main buildable and preserve the imported commits. Work on short-lived feature/*, fix/* or docs/* branches. Use temporary directories and mocked subprocesses for unit tests. Add controlled-upstream integration tests before making protocol claims. Run relevant tests and code-audit after meaningful changes. Record actual results in the roadmap and changelog; commit completed milestones separately. A milestone is Done only when its acceptance criteria are verified and changes committed.

Do not report the user's manual experiment measurements as CLI tests. Native Windows and standalone EXE support remain incomplete until tested on Windows. No third-party binary redistribution or public release is authorized. The user selected MIT for CLI source on 2026-12-06. Third-party binary redistribution review and clean-Windows validation remain stable-release prerequisites.

## Runtime correctness

Configuration is committed through immutable generation directories and one atomic pointer. Use Store locks and expected-state validation; lifecycle commands use a separate operation lock. Never expose the ownership token. Local health must prove knowledge of the token through a fresh HMAC challenge before control requests trust the endpoint; never follow local control redirects.

Native dependencies are passively extracted from the pinned MSI into immutable vendor generations, then published by a pointer. Never run MSI actions, modify global services or kill processes by name. Cache directories and Docker resources require ownership checks. Reinstall after cache/binary changes; do not silently migrate cache formats. Keep PyInstaller background processes independent using PYINSTALLER_RESET_ENVIRONMENT.
