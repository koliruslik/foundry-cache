# Local verification report

Date: 2026-12-06. Version: 0.1.0.dev1. Scope: implementation diff from imported baseline 2e832d4, including new runtime modules, tests, packaging, configuration and affected documentation.

## Results

| Check | Verified result |
| --- | --- |
| Windows Python 3.13 unit/configuration/PAC/browser-mock/JavaScript suite | 45 passed |
| Linux Python 3.12, source mounted read-only in container | 44 passed; 1 Node-dependent PAC test skipped |
| Native Squid protocol suite with large-file mode | 17 passed; browser opt-in skipped |
| Final native lifecycle/protocol regression in a path containing spaces | 16 passed; large-file and browser opt-ins skipped |
| Docker Squid protocol suite | 16 passed; large-file and browser opt-ins skipped |
| Headless Chrome PAC acceptance | Passed with an isolated temporary profile |
| Headless Edge PAC acceptance | Passed with an isolated temporary profile |
| Frozen Windows EXE acceptance | Passed without Python/Docker in PATH, using actual HTTPS dependency download |
| Frozen flow coverage | Install, register, start, two full probes, restart persistence, stats, stop, update, confirmed clear, start/test again, cache-preserving uninstall |
| Ruff lint and formatting | Passed |
| Runtime source syntax compatibility | Python 3.10 AST parsing passed |
| Python wheel/sdist | Built from a clean copy of the runtime source and pinned packaging configuration |
| Git diff checks and artifact scope | Whitespace checks passed; generated files and original inputs excluded |

The frozen and native tests use paths containing spaces. Stop waits for the authenticated supervisor and its known launcher to exit, preventing open-log cleanup races. Cache ownership metadata binds the directory to the installation and selected Squid binary; a different owner cannot clear it, and binary changes do not silently reuse cache formats.

The tested engines are native Squid 7.8 and the digest-pinned Ubuntu Squid 6.13 image. The portable dependency MSI hash/signature and vendor sources are recorded in native-windows.md.

## Measured behavior

A 316294591-byte synthetic asset under a 6.5 Mbps upstream limit took 389.279442 seconds initially and 7.996998 seconds after conditional revalidation. Across both responses the upstream emitted one full body. The second body came from the local cache after 304. See benchmarks.md for the method and reproduction command. Peak memory and CPU were not sampled.

## Artifacts

- dist/foundry-cache.exe
- dist/foundry-cache-win-x64.zip
- dist/SHA256SUMS
- Python wheel and sdist under dist

The Windows ZIP includes CLI license, Python license, third-party notices and documentation. Squid/Cygwin binaries and original inputs are excluded. SHA256SUMS covers the EXE and ZIP. The artifact remains a local development build; no stable tag or external release was created.

## Boundaries and remaining validation

- Python and Docker were absent from the executable's PATH, but the host was not a clean Windows VM.
- Actual Foundry gameplay, Vivaldi, installed PWA and live system-PAC changes were not tested. Registry mutations were mocked.
- The existing manual proxy/PAC installation, cache volumes, browser profiles and system settings were not modified.
- GitHub Actions are configured but have not run on an authenticated remote repository.
- The native backend deliberately uses an owned user-session process, not the vendor's global service. No autostart or privileged installation.
- Automatic CLI binary replacement, cross-version cache migration and third-party binary bundling remain documented manual paths.
- Requests carrying Cookie/Authorization bypass caching conservatively; HTTPS caching and IPv6 upstreams are unsupported.

R01-H, R02 and the portable R03-N implementation are complete locally. R04-P and R05-U retain their manual environment/release validation gates in ROADMAP.md. These limits are not reported as completed tests.

## Development update 0.1.0.dev2

An actual Foundry asset with a percent-encoded Cyrillic filename exposed a mismatch: Squid URL-path regexes operate on decoded bytes, while PAC sees the encoded URL. The ASCII filename whitelist rejected decoded spaces/UTF-8. A locale-dependent POSIX control class also incorrectly classified UTF-8 bytes in the Windows build.

The generated guard now excludes only ASCII controls, with a separate backslash/traversal denial; PAC permits normal URI punctuation and consistently rejects encoded controls. Regression tests cover encoded spaces, Cyrillic, parentheses, backslash traversal, double encoding and control bytes. Squid 7.8 native and Squid 6.13 Docker suites each passed 18 cases with two opt-in skips. A range probe against the user's reported visible asset returned HTTP 206 and 1024 bytes after applying the fix; this verifies forwarding, not a full cached transfer.

Read-only CLI commands, especially logs --follow, now bypass the lifecycle operation lock. A regression test verifies that log following leaves that lock available. User configuration and cached files are retained.

Updated checks: 46 unit/PAC tests passed; native and Docker protocol suites each passed 18 tests with two opt-in skips; the rebuilt standalone EXE passed its full acceptance flow, including stopping the proxy while a frozen log follower remained open.

Source reference: [Squid 7.8 URL-path matching](https://github.com/squid-cache/squid/blob/SQUID_7_8/src/acl/UrlPath.cc).
