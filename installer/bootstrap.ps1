# SPDX-License-Identifier: LicenseRef-ABPM
# Windows: sprawdza Node.js i Pythona (proponuje instalacje przez winget), potem uruchamia kreator.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

function Test-Version($command, $arguments, $major, $minor) {
    if (-not (Get-Command $command -ErrorAction SilentlyContinue)) { return $false }
    $text = & $command @arguments 2>&1 | Out-String
    if ($text -notmatch "(\d+)\.(\d+)") { return $false }
    return ([int]$Matches[1] -gt $major) -or (([int]$Matches[1] -eq $major) -and ([int]$Matches[2] -ge $minor))
}

function Install-Missing($name, $id) {
    Write-Host "Brakuje: $name / missing: $name" -ForegroundColor Yellow
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        Write-Host "Zainstaluj $name i uruchom instalator ponownie. / Install $name and run the installer again."
        exit 1
    }
    $answer = Read-Host "Zainstalowac przez winget ($id)? / Install with winget? [t/N]"
    if ($answer -notmatch "^[tTyY]") { exit 1 }
    winget install --exact --id $id --accept-source-agreements --accept-package-agreements
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}

if (-not (Test-Version "node" @("--version") 20 0)) { Install-Missing "Node.js 20+" "OpenJS.NodeJS.LTS" }
if (-not ((Test-Version "py" @("-3", "--version") 3 12) -or (Test-Version "python" @("--version") 3 12))) {
    Install-Missing "Python 3.12+" "Python.Python.3.13"
}

& node (Join-Path $root "installer\install.mjs") @args
exit $LASTEXITCODE
