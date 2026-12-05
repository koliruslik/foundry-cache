# Verified measurements

Date: 2026-12-06. Platform: Windows 11 x64. Engine: portable Diladele Squid 7.8. Upstream: controlled local Python HTTP server with generated data, ETag and Cache-Control: no-cache. No actual Foundry server was contacted.

| Scenario | First transfer | Revalidated transfer | Upstream body bytes across both |
| --- | ---: | ---: | ---: |
| 316294591 bytes, upstream limited to 6.5 Mbps | 389.279442 s | 7.996998 s | 316294591 |
| Same size, unthrottled loopback, later regression run | 6.970101 s | 8.838298 s | 316294591 |

The controlled upstream counted exactly one full body across each pair. The second response required conditional validation and reused the disk object after 304. On unthrottled loopback, disk reads can be slower than the original loopback transfer; this is not a claim that every cached request is faster.

The first scenario improved elapsed time by approximately 48.7 times under the simulated link limit. No peak-memory or CPU sampling was performed. The upstream and CLI generate/read fixed-size chunks; the response size is not buffered as a full file by the CLI.

## Reproduce

Set FOUNDRY_TEST_SQUID to an installed portable Squid 7.8 executable, then:

```powershell
$env:FOUNDRY_TEST_LARGE = "1"
$env:FOUNDRY_TEST_MBPS = "6.5"
$env:PYTHONPATH = "tests/integration"
python -m unittest test_native_protocol.NativeProtocolTests.test_large_file_streaming -v
```

This creates isolated ports and temporary storage. It takes about seven minutes. Do not substitute the working experiment's cache directory.

The original manually configured Docker/Squid/Vivaldi measurements remain [historical evidence](import-audit.md). They were not rerun against the actual remote server and are not CLI or clean-Windows acceptance results.
