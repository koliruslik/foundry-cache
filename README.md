# Foundry Cache CLI

Automate a persistent local HTTP asset cache for Foundry VTT. Squid handles caching and conditional revalidation; this CLI installs an isolated backend, manages server rules and serves a local PAC file. The GM does not need modules or server changes.

Windows x64 has a standalone development executable. Native installation needs neither Docker, WSL nor a separately installed Python. Docker is an optional backend. Current version: **0.1.0.dev5**; this is not a published stable release.

## Windows quick start

For interactive setup, extract the ZIP and double-click **Foundry Cache.cmd** next to the EXE. No Bash or PowerShell script execution-policy change is required. The numbered English menu provides first setup, campaign registration, browser selection, launch, diagnostics, statistics, settings, stop and logs. Enter accepts the displayed default; y/n confirms or declines an operation.

On a new PC choose **1. First setup**. It offers port/quota configuration, installs portable native Squid with confirmation, asks for the campaign HTTP origin and display name, then saves a browser choice. New installations use proxy port 13128 and PAC port 18089 by default. Existing installation settings and caches are retained.

For daily use double-click **Start Campaign.cmd** to start the saved campaign without prompts. Alternatively, choose **4. Start campaign** in the menu, or press Enter. The cache starts before the selected campaign opens. Multiple registered campaigns are selected by number. **0** closes the menu while leaving a running cache available; **8** stops the cache. Launch preferences are stored in menu.json under the installation state directory.

Browser choice includes Vivaldi, Chrome, Edge, **4. Other Chromium browser (.exe)** and **5. Cache only (browser configured manually)**. If automatic detection fails, select an existing browser executable through the Windows file picker or enter its absolute path. Paths with spaces are supported and remembered. Custom automatic launch requires a Chromium-compatible browser; Firefox automatic PAC configuration is unsupported. File-picker cancellation or unavailable Windows Forms falls back to manual text input. Nothing is saved when selection is cancelled.

Browser setup offers either a dedicated cache profile or an explicitly selected existing User Data directory. For an existing profile, fully exit its browser before the first PAC launch. No existing browser is killed and no system proxy settings are changed by the menu. Changing ports later also requires restarting an existing browser so it accepts the new PAC URL.

In cache-only mode, setup prints the PAC argument for your own browser shortcut. Start Campaign.cmd then starts only the cache; it does not open or restart a browser. Start the cache before opening your manually configured browser. The initial PAC change, or a later port change, still requires fully exiting and relaunching an existing Chromium process. Browser proxy settings can also be configured manually outside this app.

Quick launch requires a completed installation, a saved browser/mode, and either one registered campaign or a previously selected registered campaign. Missing settings produce an actionable error instead of opening a browser with guessed settings. With multiple campaigns, use the menu once to select the campaign for later quick launches.

The menu is also available as `.\foundry-cache.exe menu`. Prompt-free launch is also available as `.\foundry-cache.exe quickstart`. The commands below remain available for terminal use.

Extract the Windows x64 ZIP to a directory of your choice and open PowerShell there. Keep its license notices. Check the downloaded artifact against SHA256SUMS, then run:

```powershell
.\foundry-cache.exe install
.\foundry-cache.exe add http://foundry-host:30000 --name Campaign
.\foundry-cache.exe start
.\foundry-cache.exe browser --browser chrome --launch
```

Replace the example origin with a server you are authorized to access. Open the normal remote Foundry URL in the launched browser. This is a forward proxy: you do not replace Foundry's address with localhost. Only registered HTTP static-resource paths use the cache; unrelated websites and application traffic stay direct.

The native installer downloads a signed, SHA-256-pinned Squid 7.8 MSI and extracts its runtime without executing MSI actions, registering services, changing firewall rules or installing certificates. Internet access is required for the first download. Offline installation is available with install --msi <verified-package>.

The browser command launches a separate profile so an existing Chromium process cannot silently discard the PAC flag. It does not terminate browsers or modify existing profiles. You will log into Foundry again in that separate profile.

### Existing cache or occupied ports

The CLI refuses conflicts and never adopts an existing experiment. Configure unused ports before install:

```powershell
.\foundry-cache.exe config --proxy-port 13128 --pac-port 18089
.\foundry-cache.exe install --backend native
```

Use --home <directory> before the command to create an independent installation. [Migration guidance](docs/development/migration.md) preserves the existing installation and cache.

## Commands

| Command | Behavior |
| --- | --- |
| install --backend native\|docker | Prepare the selected isolated backend |
| add URL --name NAME --path /media/ | Register an HTTP origin and optional additional static prefix |
| remove URL / list | Update or inspect the server registry |
| start / stop / restart / status | Manage only this installation; cache survives stop |
| config --max-size 50GB | Set total quota; MB/GB aliases use binary MiB/GiB multiples |
| config --max-object-mib 4096 | Change maximum cached object size; must not exceed quota |
| config --cache-dir PATH | Select an empty or already-owned native cache directory |
| logs / logs --follow | Read privacy-conscious Squid access events |
| stats | Show measured hits, revalidations, delivered bytes, cache size and free space |
| doctor --check-upstream | Check dependencies, ports, owned PAC, disk, permissions and optional server connectivity |
| test URL | Stream an authorized asset twice and report timings; redirects are refused |
| test URL --bytes 1024 | Perform a range probe; this does not prove full-object caching |
| browser | Print the PAC flag and first-process guidance |
| browser --browser edge --launch | Launch an isolated supported browser profile |
| browser --shortcut PATH.lnk | Preview a new Windows shortcut; --confirm creates it without overwriting |
| browser --system-pac | Preview current-user system PAC changes; --confirm applies with backup |
| browser --restore --confirm | Restore the saved system proxy values if no external change occurred |
| clear --confirm | Delete only the current owned cache; preview without --confirm |
| uninstall --confirm | Remove owned runtime resources; retain cache, configuration and dependencies |
| update | Revalidate/reinitialize the pinned backend; CLI executable replacement remains manual |
| --version | Report the CLI version |

Stop before changing configuration; start applies the new validated generation. A cache-directory or binary change requires install before start. Old objects are preserved but not automatically migrated. An empty new directory is required when changing cache engine binaries to avoid unverified format migration.

Defaults: proxy 127.0.0.1:3128, PAC http://127.0.0.1:8089/proxy.pac, quota 20 GiB, maximum object 2 GiB, Squid memory cache target 128 MiB. Windows state defaults to %LOCALAPPDATA%/FoundryCache; other systems use ~/.foundry-cache. FOUNDRY_CACHE_HOME or --home overrides it. Configuration, dependency payload and cache remain outside immutable executable files.

## Browser and PWA setup

Vivaldi, Chrome and Edge commands are generated from discovered executable paths. Chrome and Edge PAC behavior was verified in isolated headless profiles; the existing Vivaldi/PWA profile was manually verified to reuse the reported Foundry asset through PAC. Full gameplay and system-PAC changes remain outside that verification.

Use browser to print --proxy-pac-url, and ensure it reaches the first browser process. For an existing profile or PWA, fully exit its owning browser yourself, then launch that browser with the PAC flag. An explicit --profile-dir and --app-id can target an app installed in that profile; normal isolated profiles do not inherit existing PWA installations. Browser proxy extensions or enterprise policies can override effective settings; verify access events and revalidations after setup.

System PAC affects applications using the current user's Windows proxy settings and disables that user's manual proxy while active. The command previews scope first, requires --confirm, backs up exact values and refuses to overwrite later external changes. Restore it before uninstalling. No browser/system setting is changed by install/start.

## Optional Docker backend

Install Docker Desktop with Linux containers (or Docker Engine/Compose on Linux), choose free ports, then install --backend docker. One installation-specific Compose project owns one Squid container and persistent cache/log volumes. The image is pinned by digest. PAC is served by the CLI, so Nginx is not required. No global containers, services or volumes are stopped or deleted.

Native dependency auto-install is Windows-only. Linux/macOS source users can select --squid-bin or use Docker; those native platforms have not been end-to-end validated. Runtime processes do not automatically start at login. No autostart/service changes occur.

## Cache behavior and limits

- HTTP only: HTTPS/TLS interception and custom root certificates are unsupported. HTTPS origins are rejected.
- Registered origins default to /assets/; add explicit additional prefixes when needed. There is no remote directory scanning.
- no-cache is stored only with normal Squid revalidation. no-store and private responses are not forced into storage.
- Requests carrying Authorization bypass caching. Cookie requests can reuse only responses explicitly marked public or unqualified no-cache; no-cache still requires origin validation. Other Cookie responses bypass storage and reuse. Private/no-store and Vary remain respected. Quoted Cache-Control values conservatively bypass Cookie caching.
- WebSocket and Foundry application-state traffic remain direct. Browser authentication behavior is preserved.
- Cache migration, automatic CLI binary upgrade, Windows service registration and automatic startup are not implemented. Dependency/runtime files remain after cache-preserving uninstall.
- Statistics distinguish delivered bytes from upstream bytes. Exact savings and per-server counts are unknown rather than fabricated. Raw URLs and credentials are excluded from the configured access log; review backend diagnostic files before sharing them.
- IPv6 upstream origins are not supported yet.

No clean-VM, actual Foundry gameplay, Vivaldi/PWA or real multi-GM compatibility claim is made.

## Verification and development

The standard library is the only runtime dependency. Source users can run python foundry_cache.py or install the package with pip. Development tools are pinned in requirements-dev.lock.

```powershell
python -m pip install -r requirements-dev.lock
python -m unittest discover -s tests -v
python -m ruff check foundrycache foundry_cache.py tests
python -m ruff format --check foundrycache foundry_cache.py tests
.\scripts\build_windows.ps1
```

See [testing](docs/development/testing.md), [architecture](docs/development/architecture.md), [native research](docs/development/native-windows.md), [benchmark results](docs/development/benchmarks.md), [roadmap](ROADMAP.md) and [requirements](docs/development/requirements.md).

A generated 316294591-byte asset on a simulated 6.5 Mbps upstream took 389.28 s initially and 8.00 s after conditional validation; the full body crossed upstream only once. These are local synthetic results, distinct from the user's earlier manual experiment.

## Troubleshooting and security

Run doctor. An occupied port is not permission to stop another installation: select different ports. A rejected generation leaves the old configuration active. If startup fails, inspect your local runtime/cache logs; never share them without reviewing private data. Cache ownership errors require selecting an empty directory or an explicitly reviewed migration.

Bind only to loopback. Use only authorized servers and a trusted local account. Back up important configuration before manual upgrades. See [SECURITY.md](SECURITY.md), [CONTRIBUTING.md](CONTRIBUTING.md), [MIT license](LICENSE) and [third-party notices](docs/distribution/THIRD-PARTY-NOTICES.md). No remote repository or external release has been published.
