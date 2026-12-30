# SPDX-License-Identifier: LicenseRef-ABPM
# Windows: przygotowuje Node.js i Pythona bez uprawnień administratora (gdy ich brak, pobiera wersje przenośne
# do katalogu runtime ze sprawdzeniem sum SHA-256), potem otwiera kreator w przeglądarce.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
$root = Split-Path -Parent $PSScriptRoot
$runtime = Join-Path $root "runtime"
$downloads = Join-Path $runtime "download"
$required = Get-Content -Raw (Join-Path $PSScriptRoot "node.json") | ConvertFrom-Json
$minMajor, $minMinor = $required.min -split "\." | ForEach-Object { [int]$_ }
$polish = (Get-UICulture).Name -like "pl*"
$arm = ($env:PROCESSOR_ARCHITECTURE -eq "ARM64") -or ($env:PROCESSOR_ARCHITEW6432 -eq "ARM64")

function Say($pl, $en, $color = "Gray") { Write-Host ("  " + $(if ($polish) { $pl } else { $en })) -ForegroundColor $color }
function Step($n, $pl, $en) { Write-Host ""; Say "[$n/3] $pl" "[$n/3] $en" "Cyan" }

# Windows PowerShell 5.1 przy "Stop" zamienia każdy wpis programu na stderr w błąd kończący skrypt, nawet z 2>$null
# (np. "No runtime installed that matches 3.13" z py.exe), więc sprawdzanie wersji działa przy "Continue".
function Test-Version($command, $arguments, $major, $minor) {
    $ErrorActionPreference = "Continue"
    if (-not (Get-Command $command -ErrorAction SilentlyContinue)) { return $false }
    try { $text = & $command @arguments 2>&1 | Out-String } catch { return $false }
    if ($LASTEXITCODE -ne 0) { return $false }
    if ($text -notmatch "(\d+)\.(\d+)") { return $false }
    return ([int]$Matches[1] -gt $major) -or (([int]$Matches[1] -eq $major) -and ([int]$Matches[2] -ge $minor))
}

function Get-Verified($url, $sha256) {
    New-Item -ItemType Directory -Force $downloads | Out-Null
    $file = Join-Path $downloads ([IO.Path]::GetFileName(([Uri]$url).AbsolutePath))
    Invoke-WebRequest -Uri $url -OutFile $file -UseBasicParsing
    if ((Get-FileHash -Algorithm SHA256 $file).Hash -ne $sha256) {
        Remove-Item -Force $file
        throw "SHA-256: $url"
    }
    return $file
}

function Expand-Zip($zip, $target) {
    New-Item -ItemType Directory -Force $target | Out-Null
    # tar z Windows 10+ rozpakowuje ZIP wielokrotnie szybciej niż Expand-Archive
    $tar = Join-Path $env:SystemRoot "System32\tar.exe"
    if (Test-Path $tar) { & $tar -xf $zip -C $target 2>$null; if ($LASTEXITCODE -eq 0) { return } }
    Expand-Archive -Path $zip -DestinationPath $target -Force
}

function Install-Node {
    $platform = if ($arm) { "win-arm64" } else { "win-x64" }
    $base = "https://nodejs.org/dist/latest-v$($required.download).x/"
    $sums = Invoke-RestMethod -Uri ($base + "SHASUMS256.txt") -UseBasicParsing
    foreach ($line in ($sums -split "`n")) {
        if ($line -match "^([0-9a-f]{64})\s+(node-v[\d.]+-$platform\.zip)\s*$") { $hash = $Matches[1]; $name = $Matches[2]; break }
    }
    if (-not $name) { throw "Node.js $platform" }
    $zip = Get-Verified ($base + $name) $hash
    $unpacked = Join-Path $downloads "node"
    Expand-Zip $zip $unpacked
    # osobny katalog na wersję: starego node.exe może właśnie używać działająca aplikacja
    $target = Join-Path $runtime ($name -replace "-$platform\.zip$", "")
    if (Test-Path $target) { Remove-Item -Recurse -Force $target }
    Move-Item (Join-Path $unpacked ($name -replace "\.zip$", "")) $target
    return (Join-Path $target "node.exe")
}

# Node z katalogu aplikacji w wystarczającej wersji (najnowszy) albo $null
function Find-OwnNode {
    if (-not (Test-Path $runtime)) { return $null }
    return Get-ChildItem $runtime -Directory |
        Where-Object { $_.Name -eq "node" -or $_.Name -like "node-v*" } |
        ForEach-Object { Join-Path $_.FullName "node.exe" } |
        Where-Object { (Test-Path $_) -and (Test-Version $_ @("--version") $minMajor $minMinor) } |
        Sort-Object { [version]((& $_ --version).TrimStart("v")) } -Descending |
        Select-Object -First 1
}

function Find-OwnPython {
    $dir = Join-Path $runtime "python"
    if (-not (Test-Path $dir)) { return $null }
    $found = Get-ChildItem $dir -Directory | Sort-Object Name -Descending | ForEach-Object { Join-Path $_.FullName "python.exe" } | Where-Object { Test-Path $_ } | Select-Object -First 1
    return $found
}

function Find-SystemPython($version) {
    $ErrorActionPreference = "Continue"
    foreach ($try in @(@("py", "-$version"), @("python"))) {
        if (-not (Get-Command $try[0] -ErrorAction SilentlyContinue)) { continue }
        try { $exe = & $try[0] @($try[1..9]) -c "import sys; print(sys.executable if sys.version.startswith('$version.') else '')" 2>$null } catch { continue }
        if ($LASTEXITCODE -eq 0 -and $exe) { return "$exe".Trim() }
    }
    return $null
}

function Install-Python($version) {
    $triple = if ($arm) { "aarch64-pc-windows-msvc" } else { "x86_64-pc-windows-msvc" }
    $url = "https://github.com/astral-sh/uv/releases/latest/download/uv-$triple.zip"
    $hash = ((Invoke-RestMethod -Uri "$url.sha256" -UseBasicParsing) -split "\s+")[0]
    $zip = Get-Verified $url $hash
    $uvDir = Join-Path $runtime "uv"
    Expand-Zip $zip $uvDir
    $uv = Get-ChildItem $uvDir -Recurse -Filter "uv.exe" | Select-Object -First 1
    # bez skrótów w ~/.local/bin i bez wpisów w rejestrze: Python zostaje tylko w katalogu aplikacji
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $runtime "python"
    $env:UV_PYTHON_INSTALL_BIN = "0"
    $env:UV_PYTHON_INSTALL_REGISTRY = "0"
    $env:UV_CACHE_DIR = Join-Path $uvDir "cache"
    & $uv.FullName python install $version --quiet
    if ($LASTEXITCODE -ne 0) { throw "uv python install $version" }
}

Write-Host ""
Write-Host "  ┌──────────────────────────────────────┐" -ForegroundColor Blue
Write-Host "  │              X B P M                 │" -ForegroundColor Blue
Write-Host "  └──────────────────────────────────────┘" -ForegroundColor Blue
Say "Nie zamykaj tego okna, dopóki instalacja trwa." "Keep this window open while the installation runs." "Yellow"

try {
    Step 1 "Node.js" "Node.js"
    $ownNode = Find-OwnNode
    if ($ownNode) {
        Say "gotowe (katalog aplikacji)" "ready (application folder)" "Green"
    } elseif (Test-Version "node" @("--version") $minMajor $minMinor) {
        Say "gotowe (zainstalowane w systemie)" "ready (installed on this computer)" "Green"
    } else {
        Say "Pobieram wersję przenośną, około 30 MB..." "Downloading the portable version, about 30 MB..."
        $ownNode = Install-Node
        Say "gotowe" "ready" "Green"
    }

    Step 2 "Python" "Python"
    # paczka offline ma koła dla jednej wersji Pythona: wtedy potrzebna jest dokładnie ta
    $manifest = Join-Path $root "offline\manifest.json"
    $wanted = if (Test-Path $manifest) { (Get-Content -Raw $manifest | ConvertFrom-Json).python } else { "3.13" }
    $python = Find-OwnPython
    $system = $null
    if (-not $python) {
        if (Test-Path $manifest) { $system = Find-SystemPython $wanted }
        elseif ((Test-Version "py" @("-3", "--version") 3 12) -or (Test-Version "python" @("--version") 3 12)) { $system = "ok" }
    }
    if ($python) {
        Say "gotowe (katalog aplikacji)" "ready (application folder)" "Green"
    } elseif ($system) {
        if ($system -ne "ok") { $python = $system }
        Say "gotowe (zainstalowane w systemie)" "ready (installed on this computer)" "Green"
    } else {
        Say "Pobieram Pythona $wanted, około 25 MB..." "Downloading Python $wanted, about 25 MB..."
        Install-Python $wanted
        $python = Find-OwnPython
        if (-not $python) { throw "Python $wanted" }
        Say "gotowe" "ready" "Green"
    }
    if ($python) { $env:XBPM_PYTHON = $python }
    if (Test-Path $downloads) { Remove-Item -Recurse -Force $downloads -ErrorAction SilentlyContinue }
} catch {
    Write-Host ""
    Say "Nie udało się przygotować komputera: $($_.Exception.Message)" "Could not prepare the computer: $($_.Exception.Message)" "Red"
    Say "Sprawdź połączenie z internetem i uruchom install.cmd ponownie." "Check the internet connection and run install.cmd again."
    exit 1
}

Step 3 "Kreator instalacji otwiera się w przeglądarce" "The installation wizard opens in your browser"
if ($ownNode) {
    $env:Path = (Split-Path -Parent $ownNode) + ";" + $env:Path
    $node = $ownNode
} else {
    $node = "node"
}
& $node (Join-Path $root "installer\install.mjs") @args
exit $LASTEXITCODE
