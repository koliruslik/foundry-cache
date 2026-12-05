# Architecture

The supplied foundry_cache.py entry point remains available; implementation responsibilities now live in small standard-library modules.

| Module | Responsibility |
| --- | --- |
| cli | Commands, explicit destructive actions and operation serialization |
| config | Origin, prefix, schema and quota validation |
| generation | Consistent Squid, PAC and Compose output |
| storage | Immutable generations, file locks and atomic commit pointer |
| native / windows_msi | Pinned download, integrity verification and passive MSI data extraction |
| backends | Owned native/Docker operations, parser checks, ports and cache ownership |
| runtime | User-session supervisor, loopback PAC and token-protected stop |
| browser | Isolated browser launches, optional new shortcut and reversible system PAC |
| diagnostics | Bounded streaming probes, log statistics and diagnostics |

```mermaid
flowchart LR
    Browser -->|unrelated traffic| Direct[Original website]
    Browser -->|configured HTTP asset prefix| Squid
    Squid -->|ETag / Last-Modified| Foundry
    Squid --> Disk[Persistent Squid cache]
    CLI --> Generation[Validated immutable generation]
    Generation --> Squid
    CLI --> Supervisor
    Supervisor --> PAC[Loopback PAC endpoint]
```

Squid implements cache semantics, ranges, storage and eviction. The CLI does not intercept TLS or rewrite Foundry application content. Native Squid and the optional Docker image have separate cache formats and locations; automatic cross-backend migration is refused.

Management uses terminal commands. The PAC endpoint serves only /proxy.pac and /health and authenticates /control/stop with an installation-local secret. Host/Origin checks resist rebinding and cross-origin control. There is no filesystem HTTP server, cache dashboard or remote administration interface.

The portable Windows backend uses a user-session child process instead of the vendor's global service wrapper. This avoids privileged installation and global process-name termination. No autostart or service registration occurs. The background frozen process resets its PyInstaller environment to own its extracted runtime independently; see [PyInstaller subprocess guidance](https://pyinstaller.org/en/stable/common-issues-and-pitfalls.html).

Cache clearing verifies ownership and requires --confirm. Uninstall preserves cached objects and configuration. Raw URLs and credentials are omitted from the configured access log; exact upstream byte savings and per-server metrics are intentionally unknown.
