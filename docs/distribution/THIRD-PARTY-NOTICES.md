# Third-party notices

Foundry Cache's own code is licensed under MIT.

The standalone executable contains the CPython interpreter and Python standard library under the Python Software Foundation license and its applicable third-party notices. See [Python license and copyright](https://docs.python.org/3/license.html). PyInstaller's distribution exception permits distribution of generated applications; see [PyInstaller licensing](https://pyinstaller.org/en/stable/license.html). Relevant notices accompanying the build must be retained.

Squid, Cygwin, OpenSSL and Diladele components are **not bundled in the executable**. An optional native install downloads the separately signed Diladele Squid 7.8 MSI and extracts its files and license notices without running installer actions. Preserve the extracted license files. Squid/Diladele components use GPL terms; Cygwin and other runtime libraries retain their own licenses. A local checksum is an integrity pin, not a replacement for their licenses or source obligations.

No third-party binary redistribution or public release has been performed. Before redistributing a bundle that includes Squid or its runtime, review and fulfill each component's corresponding-source, license and notice obligations. The default CLI distribution does not embed that bundle.
