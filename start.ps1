# Convenience launcher for My-plane on Windows PowerShell
param(
    [int]$Port = 8765,
    [switch]$OpenBrowser
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ProjectRoot

function Find-WorkingPython {
    $candidates = New-Object System.Collections.Generic.List[string]

    # Prefer real Python installs over Windows Store alias stubs
    $localBin = Join-Path $env:LOCALAPPDATA "Python\bin\python.exe"
    if (Test-Path $localBin) { $candidates.Add($localBin) }

    foreach ($cmdName in @("python", "python3", "py")) {
        $found = Get-Command $cmdName -All -ErrorAction SilentlyContinue
        foreach ($item in $found) {
            if ($item.Source -and ($item.Source -notlike "*\Microsoft\WindowsApps\*")) {
                $candidates.Add($item.Source)
            }
        }
    }

    # Check common Program Files / LocalAppData Python folders
    $searchDirs = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Python"),
        (Join-Path $env:LOCALAPPDATA "Python"),
        "C:\Program Files"
    )
    foreach ($dir in $searchDirs) {
        if (Test-Path $dir) {
            Get-ChildItem -Path $dir -Directory -Filter "Python*" -ErrorAction SilentlyContinue |
                Sort-Object Name -Descending |
                ForEach-Object {
                    $exe = Join-Path $_.FullName "python.exe"
                    if (Test-Path $exe) { $candidates.Add($exe) }
                }
        }
    }

    $seen = @{}
    foreach ($exe in $candidates) {
        if ($seen.ContainsKey($exe)) { continue }
        $seen[$exe] = $true
        try {
            $oldPref = $ErrorActionPreference
            $ErrorActionPreference = "SilentlyContinue"
            if ($exe -like "*\py.exe") {
                & $exe -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" *> $null
            } else {
                & $exe -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" *> $null
            }
            $exit = $LASTEXITCODE
            $ErrorActionPreference = $oldPref
            if ($exit -eq 0) {
                return $exe
            }
        } catch {
            $ErrorActionPreference = $oldPref
        }
    }

    return $null
}

$PythonExe = Find-WorkingPython
if (-not $PythonExe) {
    throw "Working Python 3.10+ was not found. Please install Python 3.10+ from python.org and try again."
}

Write-Host "Using Python: $PythonExe" -ForegroundColor Cyan

$ArgsList = @()
if ($PythonExe -like "*\py.exe") {
    $ArgsList += "-3"
}
$ArgsList += @("run.py", "--port", "$Port")
if ($OpenBrowser) {
    $ArgsList += "--open"
}

& $PythonExe @ArgsList
