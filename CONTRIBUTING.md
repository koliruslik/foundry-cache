# Contributing

Read AGENTS.md, ROADMAP.md and docs/development/import-audit.md before making changes. Keep repository content in English. Use the Python standard library where sufficient and avoid implementing a cache engine: Squid owns HTTP caching.

Use short-lived feature/*, fix/* and docs/* branches from main and Conventional Commits. Preserve existing history and user changes. Do not push, create remotes or publish without explicit authorization.

Before committing run python -m unittest discover -s tests -v, review the full iteration diff and update affected documentation. Tests use temporary directories and mocked subprocesses until an isolated integration environment exists. Never run lifecycle tests against an existing cache installation.

PR descriptions use What, optional Reliability and Test plan sections. Report unit tests, controlled integration tests and real Windows end-to-end validation separately.
