# Foundry Cache CLI

Experimental Docker-backed CLI for a local HTTP Foundry asset cache. Python 3.10+ standard library only. Native Windows support is planned, not implemented.

The supplied project and its Git history have been imported into the permanent archive. See [ROADMAP.md](ROADMAP.md), [import audit](docs/development/import-audit.md), and [development requirements](docs/development/requirements.md). Five original unit tests pass on Windows; Docker, native Windows, browser integration and standalone packaging have not been validated here. The existing experimental cache installation has not been changed.

## Quick start

Requires Python and Docker Desktop with Linux containers. **Do not run alongside an existing proxy on ports 3128 or 8089.** Stop existing containers manually if appropriate; this project does not adopt or delete their volumes. The new cache starts empty. Existing configuration and data remain untouched.

```powershell
python foundry_cache.py install
python foundry_cache.py add http://192.0.2.10:30000
python foundry_cache.py start
python foundry_cache.py status
python foundry_cache.py browser
```

Replace the example IP with your authorized server. Add more servers using `add`; run `start` again to apply changes. The CLI deliberately supports HTTP IPv4 origins and `/assets/` only. HTTPS and other asset paths are not supported. No browser or OS settings are modified automatically. Use the printed PAC parameter in the browser shortcut, fully restart the browser, and check logs.

```powershell
python foundry_cache.py logs --follow
python foundry_cache.py config --quota-mib 51200
python foundry_cache.py start
python foundry_cache.py stop
```

State is stored in `$HOME/.foundry-cache` (override with `FOUNDRY_CACHE_HOME`). Docker volumes persist independently. Do not use `down -v` if you want to keep the cache. Ports are published on localhost only. Use only with servers you are authorized to access and a trusted local machine. Do not share the proxy or its cache. HTTP cache directives are respected; not all assets are cacheable. Docker image tags are currently floating; pin verified versions before distribution.

## Verification

`python -m unittest discover -s tests` checks configuration generation. Docker/Windows integration and packaging are pending; no claim of a tested installer. The previously tested manual Squid setup is separate from this CLI.
