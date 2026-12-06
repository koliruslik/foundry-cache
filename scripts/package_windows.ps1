param([string]$Python = "python")
$ErrorActionPreference = "Stop"
$repositoryRoot = Split-Path -Parent $PSScriptRoot
Push-Location $repositoryRoot
try {
    if (-not (Test-Path -LiteralPath dist/foundry-cache.exe)) { throw "Build the executable first." }
    foreach ($name in @("LICENSE", "README.md", "ROADMAP.md", "SECURITY.md", "CONTRIBUTING.md", "CHANGELOG.md")) {
        Copy-Item -LiteralPath $name -Destination (Join-Path dist $name) -Force
    }
    Copy-Item -LiteralPath docs -Destination dist -Recurse -Force
    Copy-Item -LiteralPath 'launchers/Foundry Cache.cmd' -Destination dist -Force
    Copy-Item -LiteralPath 'launchers/Start Campaign.cmd' -Destination dist -Force
    Copy-Item -LiteralPath docs/distribution/THIRD-PARTY-NOTICES.md -Destination dist/THIRD-PARTY-NOTICES.md -Force
    $pythonRoot = & $Python -c "import sys; print(sys.base_prefix)"
    $pythonLicense = @("LICENSE.txt", "LICENSE_PYTHON.txt", "LICENSE") | ForEach-Object { Join-Path $pythonRoot $_ } | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if (-not $pythonLicense) { throw "Python license file not found; refusing incomplete distribution." }
    Copy-Item -LiteralPath $pythonLicense -Destination dist/PYTHON-LICENSE.txt -Force
    $bundle = @("dist/foundry-cache.exe", "dist/Foundry Cache.cmd", "dist/Start Campaign.cmd", "dist/LICENSE", "dist/README.md", "dist/ROADMAP.md", "dist/SECURITY.md", "dist/CONTRIBUTING.md", "dist/CHANGELOG.md", "dist/THIRD-PARTY-NOTICES.md", "dist/PYTHON-LICENSE.txt", "dist/docs")
    Compress-Archive -LiteralPath $bundle -DestinationPath "dist/foundry-cache-win-x64.zip" -Force
    $checksums = @("dist/foundry-cache.exe", "dist/foundry-cache-win-x64.zip") | ForEach-Object {
        $digest = (Get-FileHash -Algorithm SHA256 -LiteralPath $_).Hash.ToLowerInvariant()
        "$digest  $(Split-Path -Leaf $_)"
    }
    $checksums | Set-Content -LiteralPath "dist/SHA256SUMS" -Encoding ascii
}
finally { Pop-Location }
