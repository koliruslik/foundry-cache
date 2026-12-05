# Native Windows backend

Research checked 2026-12-06 against the [vendor download page](https://www.diladele.com/squid/download.html), [vendor source](https://github.com/diladele/squid-windows), [service installer source](https://github.com/diladele/squid-windows/blob/master/src.pack/msi/SquidService.wxs) and [Squid Windows documentation](https://wiki.squid-cache.org/KnowledgeBase/Windows).

## Selected distribution

The tested vendor package is Squid 7.8 x64, built with Cygwin, downloaded from https://www.diladele.com/pkg/squid/7.8/squid-7.8_amd64.msi. The Windows Authenticode signature was Valid and identified Diladele B.V. SHA-256:

```text
a2ba4fde87e7deacab84c13fab20dcc1fb0e226b72fee81612f7cb66022d8cc3
```

That digest is pinned in the CLI. A changed package is refused. HTTPS certificate verification stays enabled. An offline --msi path must match the same digest. This is not a generic arbitrary MSI installer.

## Portable extraction and lifecycle

The CLI reads MSI tables with Windows Installer APIs, extracts embedded cabinet data using expand.exe, and reconstructs validated file paths. It does not run msiexec, MSI custom actions, the vendor service, tray application, firewall rules or certificate setup. It extracts license files along with the runtime. Verified dependency generations are published through vendor/current.json; loaded DLL directories are not renamed. A missing Cygwin dev/shm directory is created inside the owned dependency tree.

Squid runs with -N under a user-session supervisor that owns its Popen handle. The same supervisor serves PAC on loopback and accepts stop only through a token-protected local control endpoint. Stop signals the configured Squid PID file and waits before terminating its own child as a fallback. There is no kill-by-process-name operation.

Why no vendor service: the examined vendor wrapper uses a global Squid process-name scan during stop. Reusing it would not provide the required installation isolation. Service registration and automatic startup are intentionally absent from this portable architecture. Processes stop at user logout; users launch start when needed.

Actual parser, cache initialization, startup, revalidation, restart persistence, 316294591-byte streaming and stop have been tested on Windows. This does not establish clean-VM, real Foundry or browser/PWA compatibility.

## Paths and existing installations

Forward-slash Windows absolute paths work with the tested build. The generator enables configuration_includes_quoted_values only around filesystem directives, after regex directives have been parsed, then disables it again. This supports spaces without changing regex semantics. Native lifecycle and frozen acceptance run in paths containing spaces. Do not change global Cygwin mounts. See the [official quoted-values directive](https://www.squid-cache.org/Doc/config/configuration_includes_quoted_values/).

An explicit --squid-bin can select a separately maintained Squid binary. The CLI does not register, stop or remove its existing service. The operator must ensure that its runtime prerequisites are already configured. Existing cache directories require an exact ownership marker or must be empty; automatic adoption is refused. See migration.md.
