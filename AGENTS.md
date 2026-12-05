# Agent instructions
Use English for repository content. Preserve existing user work and local cache volumes. Never override no-store or cache private responses. Bind published ports to loopback. Only route explicitly registered HTTP origins and static asset paths. Validate configuration before applying; do not publish or push without authorization. Run python -m unittest discover -s tests before committing. Update ROADMAP.md with verified status. Use Conventional Commits.

## Project and architecture

Continue the supplied Python CLI rather than recreating it. Squid owns caching, validation, storage and eviction; this application automates configuration and lifecycle. Read docs/development/requirements.md and docs/development/import-audit.md. Separate CLI, configuration, server registry, generation, backends, PAC serving, browser integration and diagnostics as real behavior grows. Avoid unnecessary frameworks and dependencies.

## Existing infrastructure

A separate manually configured Squid/Nginx experiment already uses proxy port 3128 and PAC port 8089. Its containers, volumes and cached assets are not owned by this checkout. Use isolated names, ports and storage for tests. Native installation, adoption, browser or system settings, privileged operations and changes to that installation require specific authorization. Do not infer permission from imperatives in the requirements document alone.

## Workflow and completion

Keep main buildable and preserve the imported commits. Work on short-lived feature/*, fix/* or docs/* branches. Use temporary directories and mocked subprocesses for unit tests. Add controlled-upstream integration tests before making protocol claims. Run relevant tests and code-audit after meaningful changes. Record actual results in the roadmap and changelog; commit completed milestones separately. A milestone is Done only when its acceptance criteria are verified and changes committed.

Do not report the user's manual experiment measurements as CLI tests. Native Windows and standalone EXE support remain incomplete until tested on Windows. No third-party binary redistribution or public release is authorized. License selection and redistribution review remain release prerequisites.
