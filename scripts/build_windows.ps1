param([string]$Python = "python")
$ErrorActionPreference = "Stop"
$repositoryRoot = Split-Path -Parent $PSScriptRoot
Push-Location $repositoryRoot
try {
    foreach ($relative in @("build/pyinstaller", "dist")) {
        $target = Join-Path $repositoryRoot $relative
        if (Test-Path -LiteralPath $target) {
            $resolved = (Resolve-Path -LiteralPath $target).Path
            if (-not $resolved.StartsWith($repositoryRoot + [IO.Path]::DirectorySeparatorChar)) { throw "Generated output escaped repository." }
            $items = @(Get-Item -LiteralPath $resolved -Force) + @(Get-ChildItem -LiteralPath $resolved -Recurse -Force)
            foreach ($item in $items) {
                if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Generated output contains a link; inspect it before building." }
                if ($item.Attributes -band [IO.FileAttributes]::ReadOnly) {
                    $item.Attributes = $item.Attributes -band (-bnot [IO.FileAttributes]::ReadOnly)
                }
            }
        }
    }
    & $Python -m PyInstaller --noconfirm --clean --onefile --noupx --name foundry-cache --distpath dist --workpath build/pyinstaller --specpath build foundry_cache.py
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }
    & "dist/foundry-cache.exe" --version
    if ($LASTEXITCODE -ne 0) { throw "Frozen version check failed." }
    & (Join-Path $PSScriptRoot "package_windows.ps1") -Python $Python
    Write-Output "Local build and checksum ready in dist. No release was published."
}
finally { Pop-Location }
