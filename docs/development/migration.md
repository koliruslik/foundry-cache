# Existing installation migration

The CLI never silently adopts a running experiment, container, volume, cache directory or Windows service.

1. Leave the existing proxy, PAC endpoint and cache in place.
2. Choose a separate --home and unused --proxy-port/--pac-port.
3. Install and test the new backend with synthetic or authorized resource URLs.
4. Keep the old cache until a backend-compatible migration is explicitly approved and verified.
5. Change browser/PAC settings only after reviewing the new scope; system PAC has a backup/restore workflow.
6. If migrating disk objects between Squid versions, verify format compatibility and shutdown consistency first. No automated cross-version copy is implemented.

Switching backend preserves the old backend's resources. uninstall removes only owned running resources and the installed marker, preserving cache and configuration. clear --confirm is the separate destructive action for the current owned cache. Docker cache removal verifies the Compose ownership label. Native cache removal verifies the ownership marker and rejects links/junctions.

A dependency or cache location change does not transfer existing cached objects. This is an explicit safe alternative to an unverified automatic migration.
