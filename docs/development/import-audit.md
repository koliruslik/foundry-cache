# Workspace import audit

Date: 2026-12-06. Scope: every first-party file in the supplied archive, its Git metadata and the existing five unit tests. This audit records the imported implementation; it does not claim completion of the attached development plan.

Current implementation has advanced beyond this historical baseline; see ROADMAP.md and verification.md.

## Provenance and verification

- Source: user-provided foundry-cache.zip.
- SHA-256: A0EEA1D19B6CF0DDE5FE4C152647EE724A35AF773CF254FC2BCBF44855D8F7DF.
- ZIP CRC and extracted file hashes verified. Unsafe paths and symbolic links rejected before extraction.
- Existing main history preserved: 053e197, 4cc092c, b0ecb23. No origin remote is configured.
- Imported tree was clean. git fsck --full passed.
- python -m unittest discover -s tests -v: 5 tests passed on Windows with Python 3.13.
- No Docker commands, browser changes, service installation, or cache migration were performed.

Original ZIP and task text are retained in ignored LocalMaterials. The original download remains unchanged. The superseded C# prototype is removed; this project continues the supplied Python implementation.

## Current implementation

A single standard-library Python module implements argument parsing, IPv4 HTTP origin validation, JSON state, Squid/PAC/Compose generation, and Docker lifecycle commands. Tests cover URL rejection, two servers, empty configuration and quota validation. CI is configured for Windows and Ubuntu with Python 3.12; CI was not executed during import.

The CLI implements install, add, remove, list, config, start, restart, stop, status, logs, doctor, browser and test. Native Windows, executable packaging, update, uninstall, clear and stats are not implemented. Server names, DNS hosts and custom resource path prefixes are also absent.

## Findings for stabilization

1. **Existing installation conflicts:** generated ports are fixed at 3128 and 8089, without conflict detection or adoption. Do not run install/start against the working experiment. Add isolated development settings and explicit ownership detection before lifecycle integration tests.
2. **Configuration transactions:** individual files are replaced separately and config.json is committed before the remaining outputs. A failure can leave mixed state. Add staging, validation and rollback, plus concurrent-writer protection.
3. **Shared defaults:** load() shallow-copies DEFAULT, allowing mutations of its nested servers list to affect later defaults within one process. Add a regression test and independent defaults.
4. **Mutable images:** ubuntu/squid:latest and nginx:alpine are floating; the replace expression in COMPOSE is a no-op. Verify supported versions and pin them before integration or distribution.
5. **ACL scope:** Squid rules constrain destination IPv4, port, path and method but lack an explicit HTTP protocol ACL. Test absolute URI scheme, alternate host aliases, authentication and cache-directive behavior with a controlled upstream.
6. **PAC default port:** origins normalize to an explicit :80, while browser PAC URLs may omit the default port. Add tests for equivalent origins before claiming reliable browser routing.
7. **Lifecycle and diagnostics:** start and restart have identical behavior and force recreation. doctor requires external curl and Docker; it does not yet diagnose native or browser state. test requests only a 1 KiB range and cannot establish full-object caching.
8. **Security and distribution:** configuration/log output can expose private URLs; no safe diagnostics export, backend abstraction, packaging metadata, license decision or standalone build exists.

These findings are not fixed by the import milestone. R01's historical Done status refers only to the original unit-tested scope; R01-H tracks the outstanding hardening.

## Historical experiment evidence

The user reports a manually configured Squid 6.13/Nginx/Vivaldi experiment:

| Asset | Initial transfer | Cached transfer |
| --- | ---: | ---: |
| PNG, 316294591 bytes | 282.789431 s | 1.295174 s |
| WebP, approximately 43.08 MiB | 33.526 s | 0.327 s |

Reported revalidation markers were TCP_REFRESH_UNMODIFIED/200 and Cache-Status: foundry-cache;hit;detail=match. These measurements were supplied by the user, were not rerun here, and do not validate this CLI or its planned native backend.

The original commit IDs above use SHA-1. See [Git history migration](git-history.md) for their SHA-256 equivalents in the connected GitHub repository.
