# Configuration correctness

All CLI changes validate a typed, independent configuration copy. HTTP origins are normalized, DNS hosts are supported, duplicate origins are merged by the CLI, static prefixes reject traversal and configuration metacharacters, and local ports must differ.

Squid and PAC use the same server registry. Only registered HTTP origins and explicit asset prefixes are routed. Squid permits GET/HEAD, denies other traffic, respects HTTP cache directives and conservatively bypasses storage for Authorization and Cookie requests. Those authenticated requests can still pass through; they do not benefit from persistent caching.

Configuration generations are immutable. A save stages Squid, PAC and Compose files in a random generation folder, validates installed-backend syntax, then switches one current.json pointer with fsync and atomic replace. Failed writes or validation leave the previous pointer intact. Unreferenced generations from an interrupted process are harmless and never automatically activated.

A cross-process file lock protects writes, an expected-state comparison rejects lost updates, and a separate operation lock serializes lifecycle commands. Configuration edits require the installation to be stopped; start validates and applies the chosen generation. This avoids live partial updates and makes rollback independent of service mutation.

Native custom cache directories must be absolute and empty or carry the matching installation ownership marker. Links and junctions are rejected. Changing cache_dir preserves the old objects but does not automatically migrate them.
