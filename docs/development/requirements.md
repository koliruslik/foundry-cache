> User-supplied target requirements, imported 2026-12-06. Imperative execution instructions describe the proposed workflow; actual implementation status and authorization remain governed by the current user request, AGENTS.md and ROADMAP.md. Local machine paths are generalized here; the exact original is retained in ignored LocalMaterials.

# Foundry Cache CLI — Project Setup and Continued Development

## 1. Objective

Continue developing Foundry Cache CLI, a lightweight command-line application that automates the installation, configuration, and management of a persistent local asset cache for Foundry VTT.

An initial implementation is provided in the attached `foundry-cache.zip` archive.

Do not recreate the project from scratch. Inspect, validate, improve, and extend the existing implementation.

The primary goal is to allow Windows users to install and configure Foundry asset caching using a few terminal commands, without requiring Docker, WSL, manual configuration editing, or changes to the Game Master's server.

Docker should remain an optional supported backend.

## 2. Workspace initialization

Before modifying anything:

1. Inspect the current environment and existing DevelopmentArchive directory structure.
2. Locate the directory used for standalone development projects.
3. Follow existing DevelopmentArchive conventions and applicable AGENTS.md instructions.
4. Locate the provided `foundry-cache.zip` archive.
5. Extract the project into the appropriate projects directory under the name `FoundryCache`.
6. Avoid placing the permanent project in `90_Temporary`.
7. Preserve the original archive until successful extraction and verification.
8. Avoid unnecessary nested directories.
9. Inspect all existing source files, documentation, tests, configuration templates, and Git metadata.

The DevelopmentArchive root is:

`<archive-root>`

Do not modify unrelated projects or existing archive structures.

If the correct projects directory is ambiguous, inspect neighboring projects and follow the established convention rather than inventing a new directory structure.

## 3. Git repository management

Manage this project as an independent Git repository.

Repository name:

`foundry-cache`

Check whether the extracted project already contains a `.git` directory and valid commit history.

- Preserve existing Git history when available.
- Initialize Git only if necessary.
- Inspect existing branches, remotes, and commits.
- Establish `main` as the stable branch.
- Configure `.gitignore`.
- Preserve existing user changes.
- Do not rewrite history or force-push.

If authenticated GitHub tooling is available and remote repository creation is authorized, create a private GitHub repository, configure the remote, and push the existing history.

Do not create a public repository without explicit authorization.

Use Conventional Commits:

- `chore: initialize project workspace`
- `fix(docker): improve container lifecycle management`
- `feat(native): add Windows Squid backend`
- `feat(cli): implement server management`
- `feat(proxy): automate PAC configuration`
- `test(cache): verify persistent asset caching`
- `docs: update installation instructions`

Create logically separated commits after each completed milestone.

All repository content must be in English, including code, documentation, comments, commits, branches, and pull requests.

## 4. Existing experimental results

The underlying caching approach has already been successfully tested using Docker, Squid 6.13, Nginx, and Vivaldi.

Measured results:

| Asset | Initial transfer | Cached transfer |
|---|---:|---:|
| PNG, 316294591 bytes | 282.789431 s | 1.295174 s |
| WebP, approximately 43.08 MiB | 33.526 s | 0.327 s |

The PNG test was performed using curl through Squid.

The WebP test was performed directly in the browser using Fetch API.

Successful revalidation was confirmed by:

`TCP_REFRESH_UNMODIFIED/200`

And:

`Cache-Status: foundry-cache;hit;detail=match`

The Foundry server provides ETag and Last-Modified headers.

GET requests return `Cache-Control: no-cache`, allowing storage with mandatory revalidation.

HEAD requests may return `Cache-Control: no-store`.

Do not override or ignore these directives.

These results demonstrate the feasibility of the caching architecture. They do not constitute successful testing of the CLI itself or its planned native Windows backend.

Document this distinction.

## 5. Existing working infrastructure

A manually configured experimental installation currently exists at:

`<archive-root>/90_Temporary/FoundryCache`

Existing Docker containers:

- `foundry-cache` — Squid, port 3128.
- `foundry-pac` — Nginx PAC server, port 8089.

Existing Docker volume:

`foundrycache_squid-cache`

Existing configuration:

- Disk cache limit: 20 GiB.
- Maximum individual cached object: 2 GiB.
- Memory cache target: 128 MiB.
- Proxy endpoint: `127.0.0.1:3128`.
- PAC endpoint: `http://127.0.0.1:8089/proxy.pac`.

The current browser launch parameter is:

`--proxy-pac-url="http://127.0.0.1:8089/proxy.pac"`

Important:

- Do not delete, overwrite, or stop the existing working infrastructure without authorization.
- Do not delete its Docker volumes.
- Do not invalidate the existing cache.
- Inspect the experimental configuration as a reference.
- Detect existing installations and port conflicts.
- Use isolated ports, container names, and storage for development tests.
- Design an explicit migration or adoption workflow for existing installations.
- Preserve cached assets during migration whenever technically possible.

Do not commit private server addresses, local absolute paths, actual browser settings, or cached resources to the repository.

## 6. Technology and architecture

Continue with Python unless inspection reveals a compelling technical reason to change the stack.

Prefer the Python standard library where sufficient.

Use external dependencies only when they provide clear benefits.

The application should remain small, understandable, and easy to distribute.

Maintain clear boundaries between:

- CLI commands.
- Application configuration.
- Server registry.
- Squid configuration generation.
- PAC generation and serving.
- Docker backend.
- Native Windows backend.
- Browser configuration.
- Installation and lifecycle management.
- Logging and statistics.
- Diagnostics.

Do not implement a custom HTTP caching engine.

Squid is responsible for HTTP caching, ETag validation, persistent storage, and eviction.

The CLI is responsible for automating its configuration and operation.

Avoid overengineering, unnecessary abstraction layers, databases, web dashboards, and GUI frameworks.

## 7. Required CLI commands

Review and extend existing commands.

The target interface is:

```powershell
foundry-cache install
foundry-cache uninstall

foundry-cache add http://foundry-host:30000
foundry-cache remove http://foundry-host:30000
foundry-cache list

foundry-cache start
foundry-cache stop
foundry-cache restart
foundry-cache status

foundry-cache stats
foundry-cache logs
foundry-cache logs --follow

foundry-cache doctor
foundry-cache test URL

foundry-cache config
foundry-cache clear

foundry-cache browser
foundry-cache update
foundry-cache --version
```

Support additional options where appropriate:

```powershell
foundry-cache install --backend native
foundry-cache install --backend docker

foundry-cache add http://foundry-host:30000 --name Campaign
foundry-cache add http://foundry-host:30000 --path /assets/

foundry-cache config --max-size 50GB
foundry-cache config --cache-dir "D:\FoundryCache"
```

Use consistent command naming, clear help messages, useful exit codes, and understandable error output.

Commands should be idempotent whenever possible.

## 8. Native Windows backend — highest priority

The primary distribution target is Windows users who do not have Docker, WSL, or Python installed.

Investigate the current maintained Squid for Windows distributions, particularly:

- Official Squid documentation.
- https://www.squid-cache.org/
- https://www.diladele.com/squid/
- https://github.com/diladele/squid-windows

Verify:

- Available versions.
- Installation methods.
- Trusted download locations.
- Installer integrity verification.
- Silent installation support.
- Service registration and management.
- Actual configuration paths.
- Filesystem path syntax.
- Cache initialization.
- Logging locations.
- Compatibility with the existing Squid configuration.
- Redistribution and licensing requirements.

Do not assume previously discussed installation paths or commands are correct.

Implement a native backend that can:

1. Detect an existing Squid installation.
2. Install a supported Windows build when necessary and authorized.
3. Verify downloaded installer integrity.
4. Generate valid Squid configuration.
5. Initialize persistent cache storage.
6. Register or manage an appropriate Windows service.
7. Start, stop, restart, and reload Squid.
8. Report service status.
9. Preserve configuration and cache between updates.
10. Uninstall only resources owned by Foundry Cache.

Request administrator privileges only when necessary.

If automatic native installation is not technically reliable, provide a documented manual installation path while automating everything that follows.

Do not mark the native backend as complete until it has been tested on Windows.

## 9. Docker backend

Retain Docker as an alternative backend.

Support:

- Docker Desktop detection.
- Docker Engine availability checks.
- Docker Compose detection.
- Version-pinned supported images.
- Container lifecycle management.
- Persistent Docker volumes.
- Configuration validation.
- Cache preservation.
- Port conflict detection.
- Existing installation detection.
- Safe adoption or migration.

Prefer a single managed Docker Compose project rather than independently managed containers.

Avoid silently starting duplicate Squid instances.

Do not require Docker for native installations.

## 10. PAC server

Serve the PAC file through a lightweight local HTTP server.

Nginx should not be required for native Windows installations.

Use the Python standard library or another lightweight implementation.

Requirements:

- Bind exclusively to loopback.
- Serve only the intended PAC file.
- Return an appropriate PAC content type.
- Prevent arbitrary filesystem access.
- Support automatic startup and graceful shutdown.
- Reload updated configuration.
- Detect occupied ports.
- Provide an explicit health check.
- Preserve normal browser operation when the caching proxy is unavailable.

The PAC rules must route only explicitly configured Foundry resource URLs through Squid.

All unrelated websites and Foundry application traffic should remain direct unless explicitly configured otherwise.

Example rule:

```javascript
function FindProxyForURL(url, host) {
    var servers = [
        "http://foundry-host:30000"
    ];

    for (var i = 0; i < servers.length; i++) {
        if (shExpMatch(url, servers[i] + "/assets/*")) {
            return "PROXY 127.0.0.1:3128; DIRECT";
        }
    }

    return "DIRECT";
}
```

Support multiple servers, different HTTP ports, and configurable resource path prefixes.

Keep PAC rules and Squid access rules consistent.

Validate all user-provided URLs and prevent configuration injection.

Do not implement TLS interception or install custom root certificates.

HTTPS asset caching should be explicitly documented as unsupported by the initial architecture.

## 11. Browser integration

The existing experiments revealed that modifying browser shortcuts is not always reliable.

Chromium-based browsers reuse the first running browser process. Later launches may ignore additional command-line parameters.

Support at least:

- Vivaldi.
- Google Chrome.
- Microsoft Edge.
- Installed Chromium-based PWA applications.

Investigate safe browser configuration options.

Provide:

- Explicit browser launch commands.
- PAC configuration instructions.
- Optional shortcut creation or modification.
- Optional Windows system PAC configuration.
- Verification of effective proxy usage.
- Detection of conflicting browser proxy extensions where practical.

Never silently overwrite existing system proxy settings.

Before modifying browser or Windows settings:

- Explain the scope of the change.
- Obtain authorization.
- Back up existing settings.
- Provide restoration functionality.

Avoid forcibly terminating browser processes without explicit permission.

## 12. Asset caching policy

Default behavior:

- Cache only assets from explicitly registered Foundry servers.
- Initially allow `/assets/` resource paths.
- Permit additional static-resource prefixes through configuration.
- Support GET and HEAD as appropriate.
- Preserve normal browser origin, cookies, and authorization behavior.
- Respect HTTP cache directives.
- Respect ETag and Last-Modified.
- Never cache responses marked `no-store`.
- Avoid caching authenticated or private responses unless their caching semantics safely permit it.
- Never cache WebSocket traffic or Foundry application state.
- Never enumerate hidden scenes or unauthorized server resources.

Adding a server must not turn Squid into an unrestricted proxy.

The cache should automatically store eligible resources requested during ordinary gameplay, including maps, tokens, portraits, textures, and supported media files.

Do not implement automatic scanning of remote Foundry directories.

## 13. Server management

Adding or removing a server should be simple:

```powershell
foundry-cache add http://foundry-host:30000
```

The application should:

1. Validate and normalize the URL.
2. Check for duplicates.
3. Update persistent configuration.
4. Regenerate Squid access rules.
5. Regenerate the PAC file.
6. Validate generated configuration.
7. Apply changes safely.
8. Preserve existing cached resources.
9. Report whether a browser restart or PAC refresh is necessary.
10. Roll back configuration if application fails.

Support multiple Game Masters through a single local caching service.

Resources from different origins must not collide.

## 14. Statistics and diagnostics

Implement useful CLI statistics using Squid logs and available cache metadata.

Display:

- Backend type.
- Service status.
- Registered servers.
- Cache directory.
- Cache size and limit.
- Available disk space.
- Cache hits and misses.
- Successful revalidations.
- Estimated upstream traffic saved.
- Per-server request statistics where reliable.

Distinguish bytes delivered to the browser from bytes downloaded from the upstream server.

Do not fabricate traffic-saving metrics.

The `doctor` command should diagnose:

- Missing dependencies.
- Unavailable Docker Engine.
- Missing Squid binaries.
- Invalid configuration.
- Port conflicts.
- Unreachable proxy.
- Unreachable PAC server.
- Foundry server connectivity.
- VPN routing problems.
- Browser proxy configuration problems.
- Insufficient disk space.
- Cache directory permission problems.

## 15. Distribution

Produce a standalone Windows x64 executable.

The final user should not need to install Python manually.

Investigate PyInstaller or an equivalent packaging method.

Target usage:

```powershell
foundry-cache install
foundry-cache add http://foundry-host:30000
foundry-cache start
```

Provide:

- Standalone executable.
- Clear installation instructions.
- Optional addition to PATH.
- Uninstallation support.
- Version reporting.
- Upgrade support.
- GitHub Actions release builds.
- SHA-256 checksums for release artifacts.

Do not publish releases externally without authorization.

The CLI may install Squid as a separate dependency when required.

Do not bundle third-party binaries until redistribution obligations have been verified.

## 16. Documentation and project management

Inspect and maintain existing documentation.

Required files:

- README.md
- AGENTS.md
- ROADMAP.md
- CHANGELOG.md
- CONTRIBUTING.md
- SECURITY.md
- LICENSE
- .gitignore
- pyproject.toml or equivalent packaging configuration

Maintain architecture and research documentation under `docs/` where appropriate.

AGENTS.md must describe:

- Project goals.
- Architecture.
- Coding conventions.
- Git workflow.
- Testing requirements.
- Security restrictions.
- Existing experimental infrastructure.
- Definition of done.

ROADMAP.md must use stable milestone identifiers and track actual implementation status.

Preserve existing milestone identifiers where possible.

Do not mark incomplete or untested functionality as complete.

## 17. Development priorities

Proceed incrementally in the following order, adapting the existing roadmap as necessary:

### Phase A — Workspace and audit

- Extract the archive.
- Locate the correct permanent project directory.
- Initialize or restore Git.
- Inspect existing implementation.
- Run existing tests.
- Identify defects and missing functionality.
- Document the current state.

### Phase B — Stabilize existing CLI

- Review command behavior.
- Improve configuration validation.
- Verify Docker integration.
- Implement safe configuration updates.
- Add port conflict detection.
- Add regression tests.

### Phase C — Native Windows backend

- Research and verify Squid for Windows.
- Implement installation and detection.
- Implement service lifecycle management.
- Verify persistent caching.
- Test without Docker and WSL dependencies.

### Phase D — Browser and PAC automation

- Implement lightweight PAC serving.
- Implement browser setup.
- Implement safe backup and restoration.
- Verify Chromium and PWA behavior.

### Phase E — User experience

- Improve server management.
- Implement statistics.
- Implement diagnostics.
- Implement safe upgrade and uninstall workflows.

### Phase F — Packaging and release

- Produce standalone EXE.
- Configure CI.
- Test clean Windows installation.
- Finalize documentation.
- Prepare release v0.1.0 when acceptance criteria are satisfied.

## 18. Testing and acceptance criteria

Implement automated tests covering:

- URL validation.
- Multiple server registration.
- Duplicate handling.
- Configuration persistence.
- Squid configuration generation.
- PAC generation.
- Configuration injection prevention.
- Backend detection.
- Port conflicts.
- Failed configuration updates and rollback.
- Existing installation detection.
- Installation and uninstallation safety.

Use mock subprocesses and temporary directories for unit tests.

Add integration tests for a controllable upstream HTTP server.

Verify:

- Initial asset download.
- Persistent caching.
- Conditional ETag revalidation.
- Correct handling of 304 responses.
- Modified resources.
- No-store behavior.
- Large assets.
- Multiple server origins.
- Cache persistence after restart.
- Requests outside configured servers remaining direct or denied by the proxy.

Do not commit large test assets. Generate synthetic assets when necessary.

Distinguish mocked tests, integration tests, and real Windows end-to-end tests.

The final acceptance criterion is that a Windows user without Docker, WSL, or Python can install the application, add a Foundry server, launch a compatible browser, and benefit from persistent caching without manually editing configuration files.

## 19. Execution instructions

Work autonomously.

Do not stop after producing an implementation plan.

Begin with workspace setup, extraction, repository inspection, and validation of the existing implementation.

Then continue implementing the remaining milestones.

For every completed milestone:

1. Implement real functionality.
2. Run relevant tests.
3. Review correctness and security.
4. Update documentation.
5. Update ROADMAP.md.
6. Commit the changes.
7. Continue to the next milestone.

Make reasonable reversible technical decisions independently.

Do not perform destructive operations, change existing working proxy settings, install privileged software, publish repositories, or modify unrelated projects without appropriate authorization.

If an external dependency or privileged operation blocks testing, continue with other implementation tasks and document the blocker.

At the end, report:

- Final project location.
- Repository status.
- Remote repository URL, if authorized and created.
- Existing implementation findings.
- Implemented functionality.
- Completed milestones.
- Remaining work.
- Test results.
- Windows compatibility verification.
- Git commit history.
- Installation and usage instructions.
- Known limitations and blockers.

Start by inspecting the archive and DevelopmentArchive workspace now.