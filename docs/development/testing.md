# Testing

Run the unit, configuration, PAC server, browser-mock and JavaScript routing suite:

```sh
python -m unittest discover -s tests -v
python -m ruff check foundrycache foundry_cache.py tests
python -m ruff format --check foundrycache foundry_cache.py tests
```

Node is used only to execute PAC JavaScript tests. Without it, that test is explicitly skipped; the application itself has no Node dependency.

## Real engine suites

```powershell
$env:FOUNDRY_TEST_SQUID = "<portable-squid>/Squid/bin/squid.exe"
$env:FOUNDRY_TEST_LARGE = "1"
python -m unittest discover -s tests/integration -p test_native_protocol.py -v
```

For Docker, unset the native-only variable and set FOUNDRY_TEST_BACKEND=docker. Tests allocate a dedicated Compose project and fresh volumes, then remove only those test-owned resources. Linux Compose adds host.docker.internal:host-gateway for the fixture; Docker Desktop retains its built-in host mapping.

The protocol suite checks misses/hits, ETag/Last-Modified, changed validators, private/no-store, Vary, credentials/cookies, revocation, ranges, redirects, interrupted transfers, concurrent requests, restart persistence, scope restrictions and optional large files.

## Frozen executable

Set FOUNDRY_TEST_EXE to the built executable and FOUNDRY_TEST_MSI to the pinned offline MSI, then run test_frozen.py. Set FOUNDRY_TEST_DOWNLOAD=1 to exercise the verified HTTPS download branch instead of offline extraction.

The acceptance driver removes Python and Docker from the executable's PATH. It checks installation, registration, startup, two full asset probes, restart persistence, statistics, stop and cache-preserving uninstall. The Python test driver remains installed on the host; this is not a clean-VM test.

## Browsers

Set FOUNDRY_TEST_BROWSER=chrome or edge and select NativeProtocolTests.test_real_chromium_uses_pac. Each run uses headless mode and a new temporary profile, without changing existing profiles or system proxy settings. The upstream must see a conditional validation and only one body. Vivaldi/PWA and real Foundry gameplay require separate manual verification.

System registry mutation tests replace winreg with a fake. No real system proxy setting is changed by the test suite.
